"""3-Tier Semantic Visual Harvester + Pre-Render Vision Curation & Focus-Point Framing."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageStat

from engine.llm_client import call_vision_json

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BLOCKED_DOMAINS = {
    "shutterstock.com", "gettyimages.com", "alamy.com", "istockphoto.com",
    "dreamstime.com", "123rf.com", "depositphotos.com", "vecteezy.com",
    "pixabay.com", "pexels.com", "freepik.com", "edurev.in", "pinterest.com",
    "ytimg.com", "i.ytimg.com", "bilibili.com", "hdslb.com", "zhimg.com",
    "sinaimg.cn", "sohu.com", "qq.com", "toutiao.com", "byteimg.com",
    "reddit.com", "redd.it", "twimg.com", "threads.net",
}
BAD_PIXABAY_TAGS = {
    "cartoon", "animation", "3d render", "green screen", "chroma", "abstract background",
    "fractal", "blinds", "curtain", "shutter", "window", "fitness", "yoga", "workout",
    "police", "handcuffs", "jail", "glitch",
}
SLOP_TITLE_WORDS = {"reaction", "podcast", "tutorial", "pookie", "disclaimer", "prank", "shorts", "tiktok", "meme"}
COMPETING_BRANDS = {"apple", "tesla", "openai", "anthropic", "google", "microsoft", "nvidia", "amazon", "meta", "sony", "playstation"}
ENTITY_VISUAL_MAP: Dict[str, List[str]] = {
    "ai": ["server room data center", "software engineer coding"],
    "meta": ["smartphone social media", "modern tech office"],
    "data center": ["data center server", "fiber optic cables"],
    "playstation": ["video game controller", "gaming setup"],
    "sony": ["gaming console controller", "modern electronics"],
    "ev": ["electric car charging", "modern electric vehicle"],
    "gold": ["gold bullion", "financial trading"],
    "china": ["shanghai skyline", "factory manufacturing"],
    "cybersecurity": ["cybersecurity code", "server room"],
}


def _is_blocked_url(url: str) -> bool:
    u = url.lower()
    return not u.startswith("https://") or any(d in u for d in BLOCKED_DOMAINS)


def title_matches_article(video_title: str, article_title: str) -> bool:
    """Reject non-Latin, slop, or off-topic/competing-brand Dailymotion videos BEFORE downloading."""
    vt = (video_title or "").strip()
    if not vt or re.search(r"[^\x00-\x7F\u00C0-\u024F]", vt):
        return False
    vt_low = vt.lower()
    at_low = (article_title or "").lower()
    vt_tokens = set(re.findall(r"[a-z0-9]{3,}", vt_low))
    at_tokens = {w for w in re.findall(r"[a-z0-9]{3,}", at_low) if w not in {"the", "and", "for", "with", "from", "that", "this", "over", "into", "about", "made", "says"}}
    if vt_tokens & SLOP_TITLE_WORDS:
        return False
    for brand in COMPETING_BRANDS:
        if brand in vt_tokens and brand not in at_tokens:
            return False
    return len(vt_tokens & at_tokens) >= 1


def is_chat_or_doc_screenshot(rgb: Image.Image) -> bool:
    """Detect light-gray/white UI chat, social, or document screenshots."""
    try:
        import numpy as np  # type: ignore

        arr = np.array(rgb.resize((160, 160)), dtype=np.uint8)
        bright_flat = np.all(arr > 218, axis=2)
        if float(np.mean(bright_flat)) > 0.52:
            return True
    except Exception:
        pass
    return False


def clip_has_real_motion(mp4_path: Path, min_delta: float = 2.0) -> bool:
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        cap = cv2.VideoCapture(str(mp4_path))
        frames = []
        for f_idx in (20, 80, 140):
            cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
            ok, img = cap.read()
            if ok and img is not None:
                frames.append(cv2.resize(img, (160, 90)))
        cap.release()
        if len(frames) < 2:
            return True
        deltas = [float(np.mean(cv2.absdiff(frames[i], frames[i + 1]))) for i in range(len(frames) - 1)]
        return max(deltas) >= min_delta
    except Exception:
        return True


def _extract_thumb(mp4_path: Path, thumb_jpg: Path) -> bool:
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "1.5", "-i", str(mp4_path), "-vframes", "1", "-q:v", "3", str(thumb_jpg)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return thumb_jpg.exists()
    except Exception:
        return False


def _search_dailymotion(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    try:
        r = requests.get(
            "https://api.dailymotion.com/videos",
            params={"search": query, "fields": "id,title,duration", "limit": str(limit), "sort": "relevance"},
            headers={"User-Agent": BROWSER_UA},
            timeout=12,
        )
        if r.status_code != 200:
            return []
        return [v for v in (r.json().get("list") or []) if 20 <= int(v.get("duration") or 0) <= 600 and v.get("id")]
    except requests.RequestException:
        return []


def harvest_3tier_candidates(
    article: Dict[str, Any],
    intents: List[str],
    pixabay_key: str,
    work_dir: Path,
    job_assets_dir: Path,
    job_id: str,
) -> List[Dict[str, Any]]:
    """Harvest uncropped Tier 1 (Real Video) -> Tier 2 (Real Photo) -> Tier 3 (Pixabay) candidates with thumbs."""
    candidates: List[Dict[str, Any]] = []
    article_title = str(article.get("title") or "")
    clean_q = re.sub(r"[^A-Za-z0-9\s]+", " ", article_title).strip()

    # Tier 1: Title-verified Dailymotion real news videos (uncropped 1280x720)
    dm_hits = [h for h in _search_dailymotion(" ".join(clean_q.split()[:5]), limit=8) if title_matches_article(str(h.get("title") or ""), article_title)]
    for hit in dm_hits[:2]:
        dm_id = str(hit["id"])
        raw = work_dir / f"dm_{dm_id}.mp4"
        out_name = f"t1_{dm_id}.mp4"
        out_mp4 = job_assets_dir / out_name
        try:
            subprocess.run(
                ["yt-dlp", "--no-warnings", "--quiet", "-f", "best[height<=720][ext=mp4]/best[ext=mp4]/best", "--download-sections", "*12-20", "-o", str(raw), f"https://www.dailymotion.com/video/{dm_id}"],
                timeout=45, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(raw), "-t", "6", "-an", "-vf", "scale=1280:-2,eq=brightness=0.04:contrast=1.05:saturation=1.06,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            raw.unlink(missing_ok=True)
            thumb = work_dir / f"thumb_t1_{dm_id}.jpg"
            if out_mp4.exists() and clip_has_real_motion(out_mp4) and _extract_thumb(out_mp4, thumb):
                candidates.append({"tier": "T1-VID", "kind": "video", "src": f"job_assets/{job_id}/{out_name}", "thumb": thumb})
        except Exception:
            raw.unlink(missing_ok=True)

    # Tier 2: Clean uncropped real news photos (hero + inline + Bing per intent)
    photo_urls: List[str] = []
    seen_u = set()

    def _add_u(u: str) -> None:
        u = str(u or "").strip()
        if u and not _is_blocked_url(u) and u not in seen_u:
            seen_u.add(u)
            photo_urls.append(u)

    _add_u(str(article.get("hero_image_url") or ""))
    for blk in article.get("body_blocks") or []:
        if isinstance(blk, dict) and blk.get("type") == "inline_image":
            _add_u(str(blk.get("url") or ""))
    for q in [" ".join(clean_q.split()[:5]) + " news", *(intents[:2])]:
        try:
            br = requests.get("https://www.bing.com/images/async", params={"q": q, "first": "1", "count": "12", "adlt": "strict"}, headers={"User-Agent": BROWSER_UA}, timeout=10)
            if br.status_code == 200:
                for m in re.findall(r'murl&quot;:&quot;(https://[^&]+?)&quot;', br.text):
                    _add_u(m)
        except requests.RequestException:
            pass

    seen_hashes: set = set()
    for idx, u in enumerate(photo_urls[:18]):
        fname = f"t2_{idx}.jpg"
        dest = job_assets_dir / fname
        try:
            r = requests.get(u, headers={"User-Agent": BROWSER_UA}, timeout=10)
            if r.status_code != 200 or len(r.content) < 6000:
                continue
            raw = dest.with_suffix(".raw")
            raw.write_bytes(r.content)
            with Image.open(raw) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                if w < 500 or h < 320 or is_chat_or_doc_screenshot(rgb):
                    raw.unlink(missing_ok=True)
                    continue
                st = ImageStat.Stat(rgb)
                if (sum(st.mean) / 3.0) < 22.0 or (sum(st.stddev) / 3.0) < 14.0:
                    raw.unlink(missing_ok=True)
                    continue
                if max(w, h) > 1600:
                    rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                rgb.save(dest, format="JPEG", quality=92, optimize=True)
            raw.unlink(missing_ok=True)
            fh = hashlib.md5(dest.read_bytes()).hexdigest()
            if fh in seen_hashes:
                dest.unlink(missing_ok=True)
                continue
            seen_hashes.add(fh)
            candidates.append({"tier": "T2-IMG", "kind": "photo", "src": f"job_assets/{job_id}/{fname}", "thumb": dest})
            if len([c for c in candidates if c["tier"] == "T2-IMG"]) >= 10:
                break
        except Exception:
            dest.with_suffix(".raw").unlink(missing_ok=True)

    # Tier 3: Pixabay fallback if < 10 candidates
    if pixabay_key and len(candidates) < 10:
        px_queries = list(dict.fromkeys([q for ent, ql in ENTITY_VISUAL_MAP.items() if re.search(rf"\b{re.escape(ent)}\b", article_title.lower()) for q in ql] + intents[:2]))
        seen_ids = set()
        for q in px_queries[:3]:
            try:
                r = requests.get("https://pixabay.com/api/videos/", params={"key": pixabay_key, "q": q, "video_type": "film", "per_page": "5", "safesearch": "true"}, headers={"User-Agent": BROWSER_UA}, timeout=10)
                if r.status_code != 200:
                    continue
                for h in r.json().get("hits") or []:
                    if h.get("id") in seen_ids or any(b in str(h.get("tags") or "").lower() for b in BAD_PIXABAY_TAGS):
                        continue
                    med = (h.get("videos") or {}).get("medium") or {}
                    url = str(med.get("url") or "")
                    if not url or int(med.get("width") or 0) < 1280:
                        continue
                    seen_ids.add(h.get("id"))
                    raw_mp4 = work_dir / f"px_{h['id']}.mp4"
                    out_name = f"t3_{h['id']}.mp4"
                    out_mp4 = job_assets_dir / out_name
                    with requests.get(url, headers={"User-Agent": BROWSER_UA}, stream=True, timeout=20) as vr:
                        if vr.status_code != 200:
                            continue
                        with open(raw_mp4, "wb") as f:
                            for ch in vr.iter_content(65536):
                                f.write(ch)
                    subprocess.run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_mp4), "-t", "6", "-an", "-vf", "scale=1280:-2,eq=brightness=0.06:contrast=1.05:saturation=1.06,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    raw_mp4.unlink(missing_ok=True)
                    thumb = work_dir / f"thumb_t3_{h['id']}.jpg"
                    if out_mp4.exists() and clip_has_real_motion(out_mp4) and _extract_thumb(out_mp4, thumb):
                        candidates.append({"tier": "T3-PIX", "kind": "video", "src": f"job_assets/{job_id}/{out_name}", "thumb": thumb})
                        if len(candidates) >= 14:
                            break
            except Exception:
                continue

    return candidates[:16]


def curate_and_match_visuals(
    candidates: List[Dict[str, Any]],
    beats: List[Dict[str, Any]],
    article_title: str,
    work_dir: Path,
) -> Tuple[bool, List[Dict[str, Any]], str]:
    """Fail-closed Vision Contact-Sheet Curation: matches unique KEEP visuals to beats with focus_x & framing."""
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if len(candidates) < max(4, len(beats) - 2):
        return False, beats, f"too_few_candidates:{len(candidates)}"

    tiles: List[np.ndarray] = []
    for idx, c in enumerate(candidates):
        img = cv2.imread(str(c["thumb"]))
        if img is None:
            img = np.zeros((180, 320, 3), dtype=np.uint8)
        tile = cv2.resize(img, (320, 180))
        cv2.rectangle(tile, (0, 0), (145, 28), (11, 13, 18), -1)
        cv2.putText(tile, f"[{idx + 1}] {c['tier']}", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (250, 204, 21), 2)
        tiles.append(tile)

    cols = 4
    rows_n = (len(tiles) + cols - 1) // cols
    while len(tiles) < rows_n * cols:
        tiles.append(np.zeros((180, 320, 3), dtype=np.uint8))
    sheet = np.vstack([np.hstack(tiles[r * cols : (r + 1) * cols]) for r in range(rows_n)])
    sheet_path = work_dir / "pre_curation_sheet.jpg"
    cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])

    beat_list = "\n".join(f"- {b['id']}: \"{b['narration']}\" (intent: {b.get('visual_intent', '')})" for b in beats)
    prompt = (
        f"You are GlobeCue's Visual Director. Story: \"{article_title}\"\n"
        f"Inspect the numbered contact sheet [1..{len(candidates)}].\n"
        "REJECT any tile showing: unrelated company/brand, random TV anchor/YouTuber talking, ANY screenshot of a webpage/document/chat/social-post, ANY image with big overlaid headlines/text (like SCMP/YouTube thumbnails), or blurry/dark frame.\n"
        "Prefer clean photography (T2-IMG without text) and clean moving video (T1-VID / T3-PIX).\n"
        "Assign 1 UNIQUE KEEP tile to EACH beat below (prioritize T1-VID > T2-IMG > T3-PIX, never reuse the same tile_id across beats).\n"
        "For each assignment also output:\n"
        "- focus_x: horizontal center of the main subject/face (0.0=left, 0.5=center, 1.0=right)\n"
        "- framing: \"cinematic_fit\" if wide logo/text/group shot that must NOT be cropped, else \"full_bleed\".\n"
        f"BEATS:\n{beat_list}\n"
        "Return ONLY JSON: {\"assignments\": [{\"beat_id\": \"b1\", \"tile_id\": 1, \"focus_x\": 0.5, \"framing\": \"full_bleed\"}, ...]}"
    )

    res, tag = call_vision_json(prompt, sheet_path, temperature=0.1)
    if not res or not isinstance(res.get("assignments"), list):
        return False, beats, f"pre_curator_failed:{tag}"

    assign_map: Dict[str, Dict[str, Any]] = {}
    used_tiles: set = set()
    for a in res["assignments"]:
        if not isinstance(a, dict):
            continue
        bid = str(a.get("beat_id") or "")
        tid = int(a.get("tile_id") or 0)
        if bid and 1 <= tid <= len(candidates) and tid not in used_tiles:
            used_tiles.add(tid)
            assign_map[bid] = a

    if len(assign_map) < max(4, len(beats) - 1):
        return False, beats, f"insufficient_clean_matches:{len(assign_map)}/{len(beats)}"

    updated: List[Dict[str, Any]] = []
    for b in beats:
        a = assign_map.get(b["id"])
        if not a:
            continue
        cand = candidates[int(a["tile_id"]) - 1]
        updated.append({
            **b,
            "kind": cand["kind"],
            "src": cand["src"],
            "focusX": float(a.get("focus_x") or 0.5),
            "framing": "cinematic_fit" if a.get("framing") == "cinematic_fit" else "full_bleed",
        })
    return True, updated, tag
