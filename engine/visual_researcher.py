"""3-Tier Semantic Visual Harvester + 20-Article Pre-Scan + OpenCV Smart-Focus + Vision Cataloger."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageEnhance, ImageFilter, ImageStat

from engine.llm_client import call_vision_json

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
BLOCKED_DOMAINS = {
    "shutterstock.com", "gettyimages.com", "alamy.com", "istockphoto.com",
    "dreamstime.com", "123rf.com", "depositphotos.com", "vecteezy.com",
    "ftcdn.net", "adobe.com", "stock.adobe.com", "svgsilh.com", "clipart",
    "pixabay.com", "pexels.com", "freepik.com", "edurev.in", "pinterest.com",
    "ytimg.com", "i.ytimg.com", "youtube.com", "youtu.be", "vimeo.com",
    "bilibili.com", "hdslb.com", "zhimg.com", "sinaimg.cn", "sohu.com",
    "qq.com", "toutiao.com", "byteimg.com", "reddit.com", "redd.it",
    "twimg.com", "threads.net", "tiktok.com", "facebook.com", "instagram.com",
    "fbcdn.net", "theguardian.com", "guim.co.uk", "substackcdn.com",
}
BLOCKED_EXTS = (".png", ".svg", ".gif", ".ico")
BAD_PIXABAY_TAGS = {
    "cartoon", "animation", "3d render", "green screen", "chroma", "abstract background",
    "fractal", "blinds", "curtain", "shutter", "window", "fitness", "yoga", "workout",
    "police", "handcuffs", "jail", "glitch",
}
SLOP_TITLE_WORDS = {
    "reaction", "podcast", "tutorial", "pookie", "disclaimer", "prank", "shorts",
    "tiktok", "meme", "online earning", "whatsapp", "drama", "episode", "trailer",
    "full movie", "bestie", "boyfriend", "girlfriend", "billionaire",
}
COMPETING_BRANDS = {
    "apple", "tesla", "openai", "anthropic", "google", "microsoft",
    "nvidia", "amazon", "meta", "sony", "playstation",
}
ENTITY_VISUAL_MAP: Dict[str, List[str]] = {
    "ai": ["server room data center", "software engineer coding"],
    "gemini": ["artificial intelligence server", "developer coding screen"],
    "google": ["modern tech campus", "data center server"],
    "meta": ["smartphone social media", "modern tech office"],
    "openai": ["server room data center", "futuristic computer screen"],
    "anthropic": ["software engineer coding", "server room"],
    "nvidia": ["computer microchip circuit", "data center server"],
    "apple": ["smartphone technology", "modern tech store"],
    "microsoft": ["modern office computer", "cloud server room"],
    "tesla": ["electric car charging", "modern electric vehicle"],
    "amazon": ["logistics warehouse", "cloud data center"],
    "hacker": ["cybersecurity code", "dark computer screen"],
    "cyber": ["cybersecurity network", "server room"],
    "code": ["software developer coding", "computer monitor code"],
    "data center": ["data center server", "fiber optic cables"],
    "bunker": ["underground concrete tunnel", "military bunker"],
    "nuclear": ["nuclear power plant", "underground facility"],
    "gold": ["gold bullion", "financial trading"],
    "silver": ["silver bullion", "financial market"],
    "stocks": ["stock market chart", "financial trading floor"],
    "market": ["stock market trading", "city financial district"],
    "economy": ["financial district skyline", "shipping port cargo"],
    "export": ["cargo ship container port", "freight shipping"],
    "currency": ["banknotes money", "foreign exchange"],
    "rupiah": ["jakarta skyline", "currency banknotes"],
    "congress": ["capitol building washington", "government hearing"],
    "senate": ["capitol building", "government chamber"],
    "hearing": ["government hearing room", "microphone podium"],
    "ev": ["electric car charging", "modern electric vehicle"],
    "chip": ["semiconductor microchip", "circuit board"],
    "semiconductor": ["semiconductor wafer", "cleanroom lab"],
    "china": ["shanghai skyline", "factory manufacturing"],
    "europe": ["european parliament", "brussels skyline"],
    "finland": ["helsinki skyline", "nordic winter city"],
    "oil": ["oil refinery", "offshore oil rig"],
    "energy": ["solar power plant", "wind turbines"],
    "football": ["soccer stadium", "football pitch"],
    "premier league": ["soccer stadium", "football match"],
    "space": ["rocket launch", "satellite earth orbit"],
    "airport": ["airport terminal", "commercial airplane"],
}
CATEGORY_VISUAL_MAP: Dict[str, List[str]] = {
    "tech": ["modern tech office", "data center server"],
    "ai": ["server room data center", "software engineer coding"],
    "business": ["financial district skyline", "stock market chart"],
    "economy": ["cargo ship port", "financial trading"],
    "finance": ["stock market trading", "banknotes money"],
    "world": ["diplomatic summit", "city skyline aerial"],
    "geopolitics": ["government building", "world map globe"],
    "science": ["research laboratory", "modern telescope"],
    "sports": ["sports stadium", "athlete training"],
}
GENERIC_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "over", "into", "about",
    "made", "says", "public", "building", "change", "color", "order", "orders",
    "local", "state", "faces", "leads", "steps", "force", "forces", "money",
    "world", "global", "report", "shows", "makes", "could", "after", "under",
    "first", "years", "million", "billion", "inside", "secret", "steal",
    "steals", "allow", "allows", "sharp", "today", "news", "two", "new",
}
PREFERRED_DM_CHANNELS = {"news", "tech", "school", "auto"}


def extract_clean_visual_queries(article: Dict[str, Any]) -> List[str]:
    """Return 3-4 clean 2-3 word visual queries from ENTITY_VISUAL_MAP + CATEGORY_VISUAL_MAP (never raw headlines)."""
    title_low = str(article.get("title") or "").lower()
    queries: List[str] = []
    for ent, ql in ENTITY_VISUAL_MAP.items():
        if re.search(rf"\b{re.escape(ent)}\b", title_low):
            queries.extend(ql)
    cat = str(article.get("category") or "").strip().lower()
    for ckey, ql in CATEGORY_VISUAL_MAP.items():
        if ckey in cat:
            queries.extend(ql)
            break
    if not queries:
        queries.extend(["city skyline modern", "editorial newsroom"])
    return list(dict.fromkeys(queries))[:4]


def _is_blocked_url(url: str) -> bool:
    u = (url or "").strip().lower()
    if not u.startswith("https://"):
        return True
    if any(d in u for d in BLOCKED_DOMAINS):
        return True
    path_part = u.split("?", 1)[0].split("#", 1)[0]
    return path_part.endswith(BLOCKED_EXTS)


def title_matches_article(video_title: str, article_title: str) -> bool:
    """Reject non-Latin, slop, or off-topic/competing-brand Dailymotion videos BEFORE downloading."""
    vt = (video_title or "").strip()
    if not vt or re.search(r"[^\x00-\x7F\u00C0-\u024F]", vt):
        return False
    vt_low = vt.lower()
    if any(w in vt_low for w in SLOP_TITLE_WORDS):
        return False
    at_low = (article_title or "").lower()
    vt_tokens = set(re.findall(r"[a-z0-9]{3,}", vt_low)) - GENERIC_STOPWORDS
    at_tokens = set(re.findall(r"[a-z0-9]{3,}", at_low)) - GENERIC_STOPWORDS
    for brand in COMPETING_BRANDS:
        if brand in vt_tokens and brand not in at_tokens:
            return False
    needed = len(at_tokens) if len(at_tokens) <= 2 else 2
    return len(vt_tokens & at_tokens) >= max(1, needed)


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
    for seek in ("2.5", "1.2"):
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", seek, "-i", str(mp4_path), "-vframes", "1", "-q:v", "3", str(thumb_jpg)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if thumb_jpg.exists() and thumb_jpg.stat().st_size > 2000:
                return True
        except Exception:
            continue
    return False


def _thumb_is_clean(thumb_path: Path) -> bool:
    """Reject near-black fade-in frames, tiny thumbnails, or chat/doc screenshots."""
    try:
        with Image.open(thumb_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            if w < 480 or h < 270 or is_chat_or_doc_screenshot(rgb):
                return False
            st = ImageStat.Stat(rgb)
            if (sum(st.mean) / 3.0) < 24.0 or (sum(st.stddev) / 3.0) < 18.0:
                return False
        return True
    except Exception:
        return False


def _make_blurred_backdrop(thumb_path: Path, out_jpg: Path) -> bool:
    """Pre-bake 180x320 dark blurred backdrop JPEG so Remotion renders cinematic_fit 3x faster."""
    try:
        with Image.open(thumb_path) as im:
            rgb = im.convert("RGB").resize((180, 320), Image.Resampling.BILINEAR)
            blurred = rgb.filter(ImageFilter.GaussianBlur(radius=14))
            darkened = ImageEnhance.Brightness(blurred).enhance(0.35)
            darkened.save(out_jpg, format="JPEG", quality=75, optimize=True)
        return out_jpg.exists()
    except Exception:
        return False


def analyze_visual_framing(image_path: Path) -> Tuple[float, str]:
    """Deterministic OpenCV face-box framing: returns (focus_x, 'full_bleed'|'cinematic_fit')."""
    try:
        import cv2  # type: ignore

        img = cv2.imread(str(image_path))
        if img is None:
            return 0.5, "full_bleed"
        h, w = img.shape[:2]
        if w <= 0 or h <= 0:
            return 0.5, "full_bleed"
        aspect = w / float(h)
        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        if not os.path.exists(cascade_path):
            return 0.5, "cinematic_fit" if aspect >= 1.95 else "full_bleed"

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clf = cv2.CascadeClassifier(cascade_path)
        faces = clf.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(45, 45))
        if len(faces) >= 2:
            min_x = min(int(fx) for (fx, _, _, _) in faces)
            max_x = max(int(fx + fw) for (fx, _, fw, _) in faces)
            span = (max_x - min_x) / float(w)
            cx = max(0.15, min(0.85, ((min_x + max_x) / 2.0) / float(w)))
            return (0.5, "cinematic_fit") if span > 0.42 else (round(cx, 3), "full_bleed")
        if len(faces) == 1:
            fx, _, fw, _ = faces[0]
            cx = max(0.12, min(0.88, (fx + fw / 2.0) / float(w)))
            if (fw / float(w)) > 0.45 or aspect > 1.9:
                return round(cx, 3), "cinematic_fit"
            return round(cx, 3), "full_bleed"
        if aspect >= 1.95:
            return 0.5, "cinematic_fit"
    except Exception:
        pass
    return 0.5, "full_bleed"


def _search_dailymotion(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    try:
        r = requests.get(
            "https://api.dailymotion.com/videos",
            params={
                "search": query,
                "fields": "id,title,duration,channel,verified,owner.screenname,thumbnail_480_url",
                "languages": "en",
                "longer_than": "0",
                "shorter_than": "10",
                "limit": str(limit),
                "sort": "relevance",
            },
            headers={"User-Agent": BROWSER_UA},
            timeout=10,
        )
        if r.status_code != 200:
            return []
        hits = [
            v
            for v in (r.json().get("list") or [])
            if 15 <= int(v.get("duration") or 0) <= 600 and v.get("id")
        ]
        hits.sort(
            key=lambda v: (
                1 if str(v.get("channel") or "").lower() in PREFERRED_DM_CHANNELS else 0,
                1 if v.get("verified") else 0,
            ),
            reverse=True,
        )
        return hits
    except requests.RequestException:
        return []


def _quick_bing_photos(query: str, count: int = 10) -> List[str]:
    try:
        br = requests.get(
            "https://www.bing.com/images/async",
            params={
                "q": query,
                "qft": "+filterui:imagesize-large",
                "first": "1",
                "count": str(count),
                "adlt": "strict",
            },
            headers={"User-Agent": BROWSER_UA},
            timeout=8,
        )
        if br.status_code != 200:
            return []
        return [
            u
            for u in re.findall(r'murl&quot;:&quot;(https://[^&]+?)&quot;', br.text)
            if not _is_blocked_url(u)
        ]
    except requests.RequestException:
        return []


def prescan_articles_by_footage(articles: List[Dict[str, Any]], max_scan: int = 20) -> List[Dict[str, Any]]:
    """Fast parallel 0-LLM pre-scan of up to 20 articles, ranking #1 footage-richest article first."""
    pool = [dict(a) for a in articles[:max_scan]]
    if not pool:
        return []

    def _scan_one(art: Dict[str, Any]) -> Dict[str, Any]:
        title = str(art.get("title") or "")
        clean_q = re.sub(r"[^A-Za-z0-9\s]+", " ", title).strip()
        short_q = " ".join(clean_q.split()[:5])
        dm_hits = [
            h
            for h in _search_dailymotion(short_q, limit=6)
            if title_matches_article(str(h.get("title") or ""), title)
        ]
        photo_urls: List[str] = []
        seen = set()

        def _add(u: str) -> None:
            u = str(u or "").strip()
            if u and not _is_blocked_url(u) and u not in seen:
                seen.add(u)
                photo_urls.append(u)

        hero_u = str(art.get("hero_image_url") or "")
        hero_ok = bool(hero_u and not _is_blocked_url(hero_u))
        _add(hero_u)
        for blk in art.get("body_blocks") or []:
            if isinstance(blk, dict) and blk.get("type") == "inline_image":
                _add(str(blk.get("url") or ""))
        vis_qs = extract_clean_visual_queries(art)
        for u in _quick_bing_photos(short_q, count=10) + _quick_bing_photos(vis_qs[0], count=8):
            _add(u)

        dm_news_bonus = sum(
            2 for h in dm_hits if str(h.get("channel") or "").lower() in PREFERRED_DM_CHANNELS
        )
        ent_bonus = 8 if any(re.search(rf"\b{re.escape(ent)}\b", title.lower()) for ent in ENTITY_VISUAL_MAP) else 0
        score = (len(dm_hits) * 5) + dm_news_bonus + ent_bonus + min(len(photo_urls), 12) + (2 if hero_ok else 0)
        art["_prescan"] = {"score": score, "dm_hits": dm_hits, "photo_urls": photo_urls}
        return art

    with ThreadPoolExecutor(max_workers=8) as ex:
        scanned = list(ex.map(_scan_one, pool))
    scanned.sort(key=lambda a: int((a.get("_prescan") or {}).get("score") or 0), reverse=True)
    return scanned


def _scrape_source_og_images(article: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for src in (article.get("sources") or [])[:2]:
        if not isinstance(src, dict):
            continue
        u = str(src.get("url") or "").strip()
        if not u.startswith("https://"):
            continue
        try:
            r = requests.get(u, headers={"User-Agent": BROWSER_UA}, timeout=5)
            if r.status_code == 200:
                m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https://[^"\']+)["\']', r.text, re.I)
                if m and not _is_blocked_url(m.group(1)):
                    out.append(m.group(1))
        except requests.RequestException:
            continue
    return out


def harvest_3tier_candidates(
    article: Dict[str, Any],
    intents: List[str],
    pixabay_key: str,
    work_dir: Path,
    job_assets_dir: Path,
    job_id: str,
    prescan: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Harvest uncropped Tier 1 (Real Video) -> Tier 2 (Real Photo) -> Tier 3 (Pixabay) with Smart-Focus + backdrop."""
    candidates: List[Dict[str, Any]] = []
    article_title = str(article.get("title") or "")
    clean_q = re.sub(r"[^A-Za-z0-9\s]+", " ", article_title).strip()
    ps = prescan if prescan is not None else (article.get("_prescan") or {})

    # Tier 1: Title-verified Dailymotion real news videos (7% edge trim strips TV corner logos)
    dm_hits = ps.get("dm_hits") if isinstance(ps.get("dm_hits"), list) else [
        h for h in _search_dailymotion(" ".join(clean_q.split()[:5]), limit=8)
        if title_matches_article(str(h.get("title") or ""), article_title)
    ]
    for hit in dm_hits[:4]:
        dm_id = str(hit["id"])
        raw = work_dir / f"dm_{dm_id}.mp4"
        out_name = f"t1_{dm_id}.mp4"
        out_mp4 = job_assets_dir / out_name
        try:
            subprocess.run(
                [
                    "yt-dlp", "--no-warnings", "--quiet",
                    "-f", "best[height<=720][ext=mp4]/best[ext=mp4]/best",
                    "--download-sections", "*12-20", "-o", str(raw),
                    f"https://www.dailymotion.com/video/{dm_id}",
                ],
                timeout=40, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(raw), "-t", "6", "-an",
                    "-vf", "crop=iw*0.86:ih*0.86:iw*0.07:ih*0.07,scale=1280:-2,eq=brightness=0.04:contrast=1.05:saturation=1.06,fps=30",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            raw.unlink(missing_ok=True)
            thumb = work_dir / f"thumb_t1_{dm_id}.jpg"
            if out_mp4.exists() and clip_has_real_motion(out_mp4) and _extract_thumb(out_mp4, thumb) and _thumb_is_clean(thumb):
                fx, framing = analyze_visual_framing(thumb)
                bg_name = f"bg_t1_{dm_id}.jpg"
                bg_ok = _make_blurred_backdrop(thumb, job_assets_dir / bg_name)
                candidates.append({
                    "tier": "T1-VID", "kind": "video",
                    "src": f"job_assets/{job_id}/{out_name}",
                    "backdropSrc": f"job_assets/{job_id}/{bg_name}" if bg_ok else "",
                    "thumb": thumb, "focusX": fx, "framing": framing,
                })
        except Exception:
            raw.unlink(missing_ok=True)

    # Tier 2: Clean uncropped real news photos (hero + inline + source og:image + Bing large)
    photo_urls: List[str] = []
    seen_u = set()

    def _add_u(u: str) -> None:
        u = str(u or "").strip()
        if u and not _is_blocked_url(u) and u not in seen_u:
            seen_u.add(u)
            photo_urls.append(u)

    for u in (ps.get("photo_urls") or []):
        _add_u(u)
    _add_u(str(article.get("hero_image_url") or ""))
    for blk in article.get("body_blocks") or []:
        if isinstance(blk, dict) and blk.get("type") == "inline_image":
            _add_u(str(blk.get("url") or ""))
    for u in _scrape_source_og_images(article):
        _add_u(u)
    for q in [" ".join(clean_q.split()[:5]), *(extract_clean_visual_queries(article)[:2])]:
        for u in _quick_bing_photos(q, count=10):
            _add_u(u)

    seen_hashes: set = set()
    for idx, u in enumerate(photo_urls[:30]):
        fname = f"t2_{idx}.jpg"
        dest = job_assets_dir / fname
        try:
            r = requests.get(u, headers={"User-Agent": BROWSER_UA}, timeout=9)
            if r.status_code != 200 or len(r.content) < 7000:
                continue
            raw = dest.with_suffix(".raw")
            raw.write_bytes(r.content)
            with Image.open(raw) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                if w < 520 or h < 320 or is_chat_or_doc_screenshot(rgb):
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
            fx, framing = analyze_visual_framing(dest)
            bg_name = f"bg_t2_{idx}.jpg"
            bg_ok = _make_blurred_backdrop(dest, job_assets_dir / bg_name)
            candidates.append({
                "tier": "T2-IMG", "kind": "photo",
                "src": f"job_assets/{job_id}/{fname}",
                "backdropSrc": f"job_assets/{job_id}/{bg_name}" if bg_ok else "",
                "thumb": dest, "focusX": fx, "framing": framing,
            })
            if len([c for c in candidates if c["tier"] == "T2-IMG"]) >= 14:
                break
        except Exception:
            dest.with_suffix(".raw").unlink(missing_ok=True)

    # Tier 3: Pixabay HD motion fallback using clean entity/category queries (NEVER raw headlines)
    t1_count = len([c for c in candidates if c["tier"] == "T1-VID"])
    if pixabay_key and (len(candidates) < 20 or t1_count < 2):
        px_queries = extract_clean_visual_queries(article)[:3]
        seen_ids = set()
        for q in px_queries[:3]:
            try:
                r = requests.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": pixabay_key, "q": q, "video_type": "film", "per_page": "5", "safesearch": "true"},
                    headers={"User-Agent": BROWSER_UA}, timeout=10,
                )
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
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_mp4), "-t", "6", "-an",
                            "-vf", "scale=1280:-2,eq=brightness=0.06:contrast=1.05:saturation=1.06,fps=30",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4),
                        ],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    raw_mp4.unlink(missing_ok=True)
                    thumb = work_dir / f"thumb_t3_{h['id']}.jpg"
                    if out_mp4.exists() and clip_has_real_motion(out_mp4) and _extract_thumb(out_mp4, thumb) and _thumb_is_clean(thumb):
                        fx, framing = analyze_visual_framing(thumb)
                        bg_name = f"bg_t3_{h['id']}.jpg"
                        bg_ok = _make_blurred_backdrop(thumb, job_assets_dir / bg_name)
                        candidates.append({
                            "tier": "T3-PIX", "kind": "video",
                            "src": f"job_assets/{job_id}/{out_name}",
                            "backdropSrc": f"job_assets/{job_id}/{bg_name}" if bg_ok else "",
                            "thumb": thumb, "focusX": fx, "framing": framing,
                        })
                        if len(candidates) >= 22:
                            break
            except Exception:
                continue

    tier_order = {"T1-VID": 0, "T2-IMG": 1, "T3-PIX": 2}
    candidates.sort(key=lambda c: tier_order.get(c["tier"], 9))
    return candidates[:22]


def catalog_clean_candidates(
    candidates: List[Dict[str, Any]],
    article_title: str,
    work_dir: Path,
) -> Tuple[List[Dict[str, Any]], str]:
    """1-Call Gemini Vision Cataloger BEFORE scriptwriting: filters junk & describes every clean tile."""
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if len(candidates) < 5:
        return [], f"too_few_candidates:{len(candidates)}"

    tiles: List[np.ndarray] = []
    for idx, c in enumerate(candidates):
        img = cv2.imread(str(c["thumb"]))
        if img is None:
            img = np.zeros((180, 320, 3), dtype=np.uint8)
        tile = cv2.resize(img, (320, 180))
        cv2.rectangle(tile, (0, 0), (145, 26), (11, 13, 18), -1)
        cv2.putText(tile, f"[{idx + 1}] {c['tier']}", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (250, 204, 21), 2)
        tiles.append(tile)

    cols = 4
    rows_n = (len(tiles) + cols - 1) // cols
    while len(tiles) < rows_n * cols:
        tiles.append(np.zeros((180, 320, 3), dtype=np.uint8))
    sheet = np.vstack([np.hstack(tiles[r * cols : (r + 1) * cols]) for r in range(rows_n)])
    sheet_path = work_dir / "pre_curation_sheet.jpg"
    cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])

    prompt = (
        f"You are GlobeCue's Visual Director. Story: \"{article_title}\"\n"
        f"Inspect the numbered contact sheet [1..{len(candidates)}].\n"
        "REJECT any tile showing: stock watermarks (Adobe Stock, Getty, Shutterstock, Alamy), "
        "heavy overlaid text/headlines/YouTube thumbnails/Guardian cards, chat/social/webpage screenshots, "
        "unrelated brands/politicians, blurry/dark frames, or talking-head TV studio anchors with big lower-thirds.\n"
        "For EVERY CLEAN, USABLE tile, return:\n"
        "- tile_id: integer\n"
        "- summary: 6-10 word exact description of what is visible\n"
        "- focus_x: horizontal center of main subject/face (0.0=left, 0.5=center, 1.0=right)\n"
        "- framing: \"cinematic_fit\" if wide logo/text/group shot that must NOT be cropped, else \"full_bleed\".\n"
        "Return ONLY JSON: {\"clean\": [{\"tile_id\": 1, \"summary\": \"...\", \"focus_x\": 0.5, \"framing\": \"full_bleed\"}, ...]}"
    )

    res, tag = call_vision_json(prompt, sheet_path, temperature=0.1)
    if not res or not isinstance(res.get("clean"), list):
        return [], f"vision_catalog_failed:{tag}"

    clean_list: List[Dict[str, Any]] = []
    seen_ids: set = set()
    for item in res["clean"]:
        if not isinstance(item, dict):
            continue
        tid = int(item.get("tile_id") or 0)
        if not (1 <= tid <= len(candidates)) or tid in seen_ids:
            continue
        seen_ids.add(tid)
        cand = dict(candidates[tid - 1])
        cv_fx = float(cand.get("focusX") or 0.5)
        cv_framing = str(cand.get("framing") or "full_bleed")
        vis_framing = "cinematic_fit" if item.get("framing") == "cinematic_fit" else "full_bleed"
        vis_fx = max(0.1, min(0.9, float(item.get("focus_x") or 0.5)))
        cand["tile_id"] = tid
        cand["summary"] = str(item.get("summary") or "").strip()[:120]
        cand["framing"] = "cinematic_fit" if (cv_framing == "cinematic_fit" or vis_framing == "cinematic_fit") else "full_bleed"
        cand["focusX"] = cv_fx if cv_fx != 0.5 else round(vis_fx, 3)
        clean_list.append(cand)

    if len(clean_list) < 5:
        return [], f"too_few_clean_tiles:{len(clean_list)}"
    return clean_list, tag


def curate_and_match_visuals(
    candidates: List[Dict[str, Any]],
    beats: List[Dict[str, Any]],
    article_title: str,
    work_dir: Path,
) -> Tuple[bool, List[Dict[str, Any]], str]:
    """Backwards-compatible wrapper mapping clean cataloged tiles onto existing beats."""
    clean_list, tag = catalog_clean_candidates(candidates, article_title, work_dir)
    if not clean_list:
        return False, beats, tag
    updated: List[Dict[str, Any]] = []
    for idx, b in enumerate(beats):
        if idx >= len(clean_list):
            break
        cand = clean_list[idx]
        updated.append({
            **b,
            "kind": cand["kind"],
            "src": cand["src"],
            "backdropSrc": cand.get("backdropSrc", ""),
            "focusX": cand["focusX"],
            "framing": cand["framing"],
        })
    return (len(updated) >= 6), updated, tag
