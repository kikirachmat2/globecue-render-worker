"""Fast multi-source real-footage video & photo harvester for GlobeCue Reels."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import quote, urlparse

import requests


def _clean(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def harvest_article_media_obscura(source_url: str, timeout: int = 14) -> Dict[str, List[str]]:
    """Use Obscura (--dump html --wait-until domcontentloaded) to extract direct .mp4/.m3u8 and editorial photos."""
    out: Dict[str, List[str]] = {"videos": [], "photos": []}
    if not source_url or not source_url.startswith(("http://", "https://")):
        return out
    try:
        import obscura_client
        html = obscura_client.fetch_html(source_url, timeout=timeout)
        if html:
            for u in re.findall(r'<meta[^>]+property=["\']og:video(?::secure_url)?["\'][^>]+content=["\']([^"\']+)["\']', html, re.I):
                if u.startswith("http") and not any(b in u.lower() for b in ("pixel", "doubleclick", "analytics")):
                    out["videos"].append(u)
            for u in re.findall(r'"contentUrl"\s*:\s*"(https?://[^"]+\.(?:mp4|m3u8)[^"]*)"', html, re.I):
                out["videos"].append(u)
            for u in re.findall(r'https?://[^"\'\s<>]+\.(?:mp4|m3u8|webm)(?:\?[^"\'\s<>]*)?', html, re.I):
                if not any(b in u.lower() for b in ("pixel", "doubleclick", "analytics")):
                    out["videos"].append(u)
            for u in re.findall(r'https?://[^"\'\s<>]+\.(?:jpg|jpeg|png|webp)(?:\?[^"\'\s<>]*)?', html, re.I):
                ul = u.lower()
                if not any(b in ul for b in ("logo", "icon", "avatar", "favicon", "sprite", "1x1", "badge")):
                    out["photos"].append(u)
    except Exception:
        pass
    out["videos"] = list(dict.fromkeys(out["videos"]))[:4]
    out["photos"] = list(dict.fromkeys(out["photos"]))[:6]
    return out


_BLOCKED_IMG_DOMAINS = (
    "shutterstock.com", "istockphoto.com", "alamy.com", "dreamstime.com",
    "123rf.com", "depositphotos.com", "vecteezy.com", "gettyimages.com",
    "stock.adobe.com", "freepik.com", "pinterest.com", "pinimg.com",
    "behance.net", "dribbble.com", "canva.com", "artstation.com", "deviantart.com",
    "stockcake.com", "pngtree.com", "cleanpng.com", "pngwing.com", "pngitem.com",
    "kindpng.com", "favpng.com", "seekpng.com", "toppng.com", "nicepng.com",
    "vectorstock.com", "clipartmax.com", "clipart", "lovepik.com", "pikbest.com",
    "rawpixel.com", "pxfuel.com", "wallpaperflare.com", "peakpx.com",
    "lexica.art", "prompthero.com", "nightcafe.studio",
    "promeai.pro", "promeai.com", "promeai", "dictionary", "merriam-webster",
    "oxfordlearnersdictionaries", "cambridge.org/dictionary", "padlock",
)


def search_real_photos_ddg(query: str, max_results: int = 8) -> List[Dict[str, str]]:
    """Free DuckDuckGo/Bing image search fallback when Serper/Tavily are exhausted."""
    try:
        from ddgs import DDGS
        res = list(DDGS().images(query[:80], max_results=max(max_results, 20), backend="bing"))
        out: List[Dict[str, str]] = []
        for r in res:
            img = str(r.get("image") or "")
            src = str(r.get("source") or r.get("url") or "")
            if not img.startswith(("http://", "https://")):
                continue
            low = img.lower()
            src_low = src.lower()
            if any(b in low or b in src_low for b in _BLOCKED_IMG_DOMAINS):
                continue
            out.append({"url": img, "source": src})
            if len(out) >= max_results:
                break
        return out
    except Exception:
        return []




def search_real_photos_multi(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    """Combine DDG + Openverse API for diverse, non-duplicate real editorial/CC photos."""
    out: List[Dict[str, str]] = []
    seen_urls: set = set()
    for item in search_real_photos_ddg(query, max_results=max(8, max_results)):
        u = item["url"]
        if u not in seen_urls:
            seen_urls.add(u)
            out.append(item)
    if len(out) >= 6:
        return out[:max_results]
    try:
        ov = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query[:70], "page_size": max(4, max_results // 2)},
            headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
            timeout=5,
        )
        if ov.status_code == 200:
            for r in ov.json().get("results") or []:
                u = str(r.get("url") or "")
                cr = _clean(r.get("creator") or r.get("source") or "Openverse")[:28]
                if u.startswith(("http://", "https://")) and u not in seen_urls:
                    seen_urls.add(u)
                    out.append({"url": u, "source": f"Photo: {cr}"})
    except Exception:
        pass
    return out[:max_results]


def fast_slice_direct_video(
    url: str,
    out_mp4: Path,
    target_dur: float = 6.5,
    start_sec: float = 4.0,
    extra_headers: Optional[str] = None,
) -> bool:
    """Fast HTTP/HLS range-request slice + adaptive CPU normalize."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    preset = os.getenv("REEL_FFMPEG_PRESET", "ultrafast").strip() or "ultrafast"
    low_720 = os.getenv("REEL_LOW_RAM_720P", "1") == "1"
    vf_s = "scale='min(720,iw)':-2,fps=24" if low_720 else "scale='min(1280,iw)':-2,fps=30"
    crf_s = "24" if low_720 else "21"
    threads_s = "2" if low_720 else "0"
    timeout_s = 15 if low_720 else 30
    ua = "GlobeCueNewsBot/1.0 (https://globecue.tech)"
    hdr_args: List[str] = []
    if "dailymotion" in url.lower() or "dmcdn" in url.lower():
        ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        hdr_args = ["-headers", extra_headers or "Referer: https://www.dailymotion.com/\r\nOrigin: https://www.dailymotion.com\r\n"]
    elif extra_headers:
        hdr_args = ["-headers", extra_headers]
    for ss in (start_sec, 1.5, 0.0):
        try:
            cmd = [
                "ffmpeg", "-y", "-rw_timeout", "10000000", "-user_agent", ua, *hdr_args,
                "-ss", f"{ss:.2f}", "-i", url, "-t", f"{target_dur:.2f}",
                "-an", "-vf", vf_s,
                "-c:v", "libx264", "-preset", preset, "-crf", crf_s, "-threads", threads_s, "-pix_fmt", "yuv420p",
                str(out_mp4),
            ]
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout_s, check=False)
            if r.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 25_000:
                return True
        except Exception:
            pass
    out_mp4.unlink(missing_ok=True)
    return False


def search_real_video_candidates(
    query: str,
    broll_query: str,
    seen_vids: set,
    article_url: str = "",
) -> List[Tuple[bytes, Dict[str, Any]]]:
    """Search fast, VPS-reachable real video sources (Article Obscura, Archive.org, NASA, Wikimedia, Pexels, DDG)."""
    cands: List[Tuple[bytes, Dict[str, Any]]] = []
    q_clean = _clean(broll_query or query)[:60]
    kw_list = re.findall(r"[a-zA-Z0-9]{3,}", q_clean)[:3]

    # Tier 1: Actual source article video via Obscura
    if article_url:
        art_media = harvest_article_media_obscura(article_url, timeout=5)
        if art_media["videos"] and art_media["photos"]:
            try:
                tr = requests.get(art_media["photos"][0], timeout=5)
                if tr.status_code == 200 and len(tr.content) > 4000:
                    for idx, vurl in enumerate(art_media["videos"][:2]):
                        vid = f"art_{abs(hash(vurl)) % 10**8}"
                        if vid not in seen_vids:
                            cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": vurl, "courtesy": "Video Courtesy: Source Article"}))
            except Exception:
                pass

    # Tier 2: Internet Archive Direct HD MP4 (3 keywords first, fallback to 2 keywords)
    if kw_list:
        term_candidates = [" AND ".join(kw_list)]
        if len(kw_list) >= 2:
            t2 = " AND ".join(kw_list[:2])
            if t2 != term_candidates[0]:
                term_candidates.append(t2)
        for terms in term_candidates:
            if cands:
                break
            try:
                aq = f'mediatype:movies AND title:({terms}) AND format:"MPEG4" AND year:[2019 TO 2026] AND -collection:tvarchive AND -collection:speedruns AND -collection:classic_cartoons'
                ar = requests.get("https://archive.org/advancedsearch.php", params={"q": aq, "fl[]": ["identifier", "title"], "rows": 4, "output": "json"}, timeout=5)
                if ar.status_code == 200:
                    for doc in ((ar.json().get("response") or {}).get("docs") or [])[:3]:
                        ident = str(doc.get("identifier") or "")
                        vid = f"ia_{ident}"
                        if not ident or vid in seen_vids:
                            continue
                        meta_r = requests.get(f"https://archive.org/metadata/{ident}/files", timeout=5)
                        if meta_r.status_code != 200:
                            continue
                        mp4s = [f["name"] for f in (meta_r.json().get("result") or []) if str(f.get("name") or "").lower().endswith(".mp4")]
                        if not mp4s:
                            continue
                        vurl = f"https://archive.org/download/{ident}/{quote(mp4s[0])}"
                        tr = requests.get(f"https://archive.org/services/img/{ident}", timeout=5)
                        if tr.status_code == 200 and len(tr.content) > 4000:
                            cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": vurl, "courtesy": "Video Courtesy: Internet Archive"}))
            except Exception:
                pass

    if len(cands) >= 5:
        return cands[:8]

    # Tier 3: NASA HD Video Library (STRICTLY gated to science/space/climate/weather queries)
    _nasa_ok = bool(re.search(
        r"\b(nasa|space|rocket|satellite|planet|mars|moon|orbit|earth|climate|ocean|weather|solar|star|galaxy|telescope|astronaut|launch|science|atmosphere|wildfire|hurricane)\b",
        f"{query} {broll_query}",
        re.I,
    ))
    if _nasa_ok and len(cands) < 5 and kw_list:
        try:
            nr = requests.get("https://images-api.nasa.gov/search", params={"q": " ".join(kw_list), "media_type": "video", "page_size": 3}, timeout=5)
            if nr.status_code == 200:
                for item in ((nr.json().get("collection") or {}).get("items") or [])[:2]:
                    nasa_id = str(((item.get("data") or [{}])[0]).get("nasa_id") or "")
                    vid = f"nasa_{nasa_id}"
                    href = str(item.get("href") or "")
                    links = item.get("links") or []
                    turl = str(links[0].get("href") or "") if links else ""
                    if not nasa_id or vid in seen_vids or not href or not turl:
                        continue
                    ar = requests.get(href, timeout=5)
                    mp4s = [u for u in (ar.json() if ar.status_code == 200 else []) if str(u).endswith(".mp4")]
                    if not mp4s:
                        continue
                    best_u = next((u for u in mp4s if "~medium.mp4" in u), mp4s[0])
                    tr = requests.get(turl, timeout=5)
                    if tr.status_code == 200 and len(tr.content) > 4000:
                        cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": best_u, "courtesy": "Video Courtesy: NASA"}))
        except Exception:
            pass

    # Tier 4: Wikimedia Commons Video (clean 1-2 word query)
    if len(cands) < 4 and kw_list:
        try:
            wmv = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                params={"action": "query", "generator": "search", "gsrsearch": f"filetype:video {' '.join(kw_list[:2])}", "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo", "iiprop": "url|thumburl|mime|size", "iiurlwidth": 640, "format": "json"},
                headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
                timeout=5,
            )
            if wmv.status_code == 200:
                for _, pg in ((wmv.json().get("query") or {}).get("pages") or {}).items():
                    ii = (pg.get("imageinfo") or [{}])[0]
                    vurl, turl, mime = str(ii.get("url") or ""), str(ii.get("thumburl") or ""), str(ii.get("mime") or "")
                    vid = f"wm_{pg.get('pageid')}"
                    is_vid = urlparse(vurl).path.lower().endswith((".mp4", ".webm", ".ogv")) or mime.startswith(("video/", "application/ogg"))
                    if vid not in seen_vids and is_vid and int(ii.get("size") or 0) <= 80_000_000 and turl:
                        tr = requests.get(turl, timeout=5, headers={"User-Agent": "GlobeCueNewsBot/1.0"})
                        if tr.status_code == 200 and len(tr.content) > 4000:
                            cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": vurl, "courtesy": "Video Courtesy: Wikimedia Commons"}))
        except Exception:
            pass

    if len(cands) >= 5:
        return cands[:8]

    # Tier 3b: PeerTube / SepiaSearch (federated real news/doc video, keyless)
    if len(cands) < 5 and q_clean:
        try:
            pt = requests.get(
                "https://sepiasearch.org/api/v1/search/videos",
                params={"search": q_clean[:60], "count": 4},
                headers={"User-Agent": "GlobeCueNewsBot/1.0"},
                timeout=5,
            )
            if pt.status_code == 200:
                for v in pt.json().get("data") or []:
                    uuid = str(v.get("uuid") or "")
                    host = str((v.get("account") or {}).get("host") or "")
                    turl = str(v.get("thumbnailUrl") or "")
                    ch = _clean((v.get("channel") or {}).get("displayName") or "PeerTube")[:24]
                    vid = f"pt_{uuid[:12]}"
                    if not uuid or not host or not turl or vid in seen_vids:
                        continue
                    vr = requests.get(f"https://{host}/api/v1/videos/{uuid}", timeout=5)
                    if vr.status_code != 200:
                        continue
                    vj = vr.json()
                    files = vj.get("files") or []
                    if not files and vj.get("streamingPlaylists"):
                        files = (vj["streamingPlaylists"][0].get("files") or [])
                    mp4_u = next((str(f.get("fileUrl") or "") for f in files if str(f.get("fileUrl") or "").endswith(".mp4")), "")
                    if mp4_u:
                        tr = requests.get(turl, timeout=5)
                        if tr.status_code == 200 and len(tr.content) > 4000:
                            cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": mp4_u, "courtesy": f"Video Courtesy: {ch}"}))
        except Exception:
            pass

    # Tier 4b: Mixkit skipped unless real JPEG thumbnail is available (no fake JPEG stubs)

    # Tier 5: Pexels HD Video API (auto-active if PEXELS_API_KEY is set)
    px_key = os.getenv("PEXELS_API_KEY", "").strip()
    if px_key and len(cands) < 4 and q_clean:
        try:
            pr = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": px_key},
                params={"query": q_clean, "per_page": 5, "orientation": "portrait"},
                timeout=5,
            )
            if pr.status_code == 200:
                for v in pr.json().get("videos") or []:
                    vid = f"pexels_{v.get('id')}"
                    turl = str(v.get("image") or "")
                    vfiles = [vf for vf in (v.get("video_files") or []) if vf.get("file_type") == "video/mp4" and int(vf.get("width") or 0) >= 720]
                    if vid not in seen_vids and vfiles and turl:
                        tr = requests.get(turl, timeout=5)
                        if tr.status_code == 200 and len(tr.content) > 4000:
                            cands.append((tr.content, {"kind": "direct_mp4", "vid": vid, "url": vfiles[0]["link"], "courtesy": "Footage: Pexels"}))
        except Exception:
            pass

    return cands[:8]
