"""3-Tier Visual Harvester: (1) Real News Video -> (2) Face-Centered Real Photos -> (3) Pixabay Fallback."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageStat

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BLOCKED_DOMAINS = {
    "shutterstock.com", "gettyimages.com", "alamy.com", "istockphoto.com",
    "dreamstime.com", "123rf.com", "depositphotos.com", "vecteezy.com",
    "pixabay.com", "pexels.com", "freepik.com", "edurev.in", "pinterest.com",
    "ytimg.com", "i.ytimg.com", "bilibili.com", "hdslb.com", "zhimg.com",
    "sinaimg.cn", "sohu.com", "qq.com", "toutiao.com", "byteimg.com",
}
BAD_PIXABAY_TAGS = {
    "cartoon", "animation", "3d render", "green screen", "chroma", "abstract background",
    "fractal", "blinds", "curtain", "shutter", "window", "fitness", "yoga", "workout",
    "police", "handcuffs", "jail", "glitch",
}
ENTITY_VISUAL_MAP: Dict[str, List[str]] = {
    "ai": ["server room data center", "software engineer coding"],
    "meta": ["smartphone social media", "tech office"],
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
                frames.append(cv2.resize(img, (160, 284)))
        cap.release()
        if len(frames) < 2:
            return True
        deltas = [float(np.mean(cv2.absdiff(frames[i], frames[i + 1]))) for i in range(len(frames) - 1)]
        return max(deltas) >= min_delta
    except Exception:
        return True


def _search_dailymotion(query: str, limit: int = 6) -> List[Dict[str, Any]]:
    try:
        r = requests.get(
            "https://api.dailymotion.com/videos",
            params={"search": query, "fields": "id,title,duration", "limit": str(limit), "sort": "relevance"},
            headers={"User-Agent": BROWSER_UA},
            timeout=12,
        )
        if r.status_code != 200:
            return []
        return [
            v for v in (r.json().get("list") or [])
            if 20 <= int(v.get("duration") or 0) <= 600 and v.get("id")
        ]
    except requests.RequestException:
        return []


def _download_ytdlp_segment(dm_id: str, start_s: int, end_s: int, work_dir: Path, out_mp4: Path) -> bool:
    raw = work_dir / f"dm_{dm_id}_{start_s}.mp4"
    try:
        subprocess.run(
            [
                "yt-dlp",
                "--no-warnings",
                "--quiet",
                "-f", "best[height<=720][ext=mp4]/best[ext=mp4]/best",
                "--download-sections", f"*{start_s}-{end_s}",
                "-o", str(raw),
                f"https://www.dailymotion.com/video/{dm_id}",
            ],
            timeout=45,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not raw.exists() or raw.stat().st_size < 30_000:
            return False
        vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=0.04:contrast=1.05:saturation=1.06,fps=30"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw), "-t", "6", "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        raw.unlink(missing_ok=True)
        return out_mp4.exists() and out_mp4.stat().st_size > 20_000 and clip_has_real_motion(out_mp4)
    except Exception:
        raw.unlink(missing_ok=True)
        return False


def harvest_real_news_videos(article: Dict[str, Any], work_dir: Path, job_assets_dir: Path, job_id: str, max_clips: int = 5) -> List[str]:
    """Tier 1: Harvest real news video clips from Dailymotion via yt-dlp."""
    title = re.sub(r"[^A-Za-z0-9\s]+", " ", str(article.get("title") or "")).strip()
    if not title:
        return []
    dm_hits = _search_dailymotion(" ".join(title.split()[:5]), limit=6)
    if not dm_hits:
        dm_hits = _search_dailymotion(" ".join(title.split()[:3]), limit=6)
    rels: List[str] = []
    for hit in dm_hits[:3]:
        dm_id = str(hit["id"])
        dur = int(hit.get("duration") or 60)
        for seg_idx, (st, en) in enumerate(((12, 19), (min(dur - 8, 32), min(dur - 1, 39)))):
            if en - st < 5:
                continue
            fname = f"t1_{dm_id}_{seg_idx}.mp4"
            if _download_ytdlp_segment(dm_id, st, en, work_dir, job_assets_dir / fname):
                rels.append(f"job_assets/{job_id}/{fname}")
                if len(rels) >= max_clips:
                    return rels
    return rels


def _smart_crop_9_16(rgb: Image.Image) -> Image.Image:
    """Center crop 9:16 around detected human face (or center if no face)."""
    w, h = rgb.size
    target_ratio = 9.0 / 16.0
    if (w / max(1, h)) <= target_ratio + 0.02:
        return rgb
    new_w = int(h * target_ratio)
    cx = w // 2
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        gray = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2GRAY)
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = cascade.detectMultiScale(gray, 1.15, 4, minSize=(40, 40))
        if len(faces) > 0:
            fx, _, fw, _ = max(faces, key=lambda f: f[2] * f[3])
            cx = int(fx + fw / 2)
    except Exception:
        pass
    left = max(0, min(w - new_w, cx - new_w // 2))
    return rgb.crop((left, 0, left + new_w, h))


def _download_photo_smart(url: str, dest_jpg: Path, seen_hashes: set) -> bool:
    try:
        r = requests.get(url, headers={"User-Agent": BROWSER_UA}, timeout=12)
        if r.status_code != 200 or len(r.content) < 6000:
            return False
        raw = dest_jpg.with_suffix(".raw")
        raw.write_bytes(r.content)
        with Image.open(raw) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            if w < 500 or h < 320:
                raw.unlink(missing_ok=True)
                return False
            st = ImageStat.Stat(rgb)
            if (sum(st.mean) / 3.0) < 22.0 or (sum(st.stddev) / 3.0) < 14.0:
                raw.unlink(missing_ok=True)
                return False
            cropped = _smart_crop_9_16(rgb)
            cropped.thumbnail((1080, 1920), Image.Resampling.LANCZOS)
            cropped.save(dest_jpg, format="JPEG", quality=92, optimize=True)
        raw.unlink(missing_ok=True)
        fh = hashlib.md5(dest_jpg.read_bytes()).hexdigest()
        if fh in seen_hashes:
            dest_jpg.unlink(missing_ok=True)
            return False
        seen_hashes.add(fh)
        return True
    except Exception:
        dest_jpg.with_suffix(".raw").unlink(missing_ok=True)
        return False


def harvest_real_news_photos(article: Dict[str, Any], job_assets_dir: Path, job_id: str, max_photos: int = 8) -> List[str]:
    """Tier 2: Harvest clean real news photos (hero + inline + Bing) with face-centered 9:16 crop."""
    urls: List[str] = []
    seen = set()

    def _add(u: str) -> None:
        u = str(u or "").strip()
        if u and not _is_blocked_url(u) and u not in seen:
            seen.add(u)
            urls.append(u)

    _add(str(article.get("hero_image_url") or ""))
    for blk in article.get("body_blocks") or []:
        if isinstance(blk, dict) and blk.get("type") == "inline_image":
            _add(str(blk.get("url") or ""))

    title = re.sub(r"[^A-Za-z0-9\s]+", " ", str(article.get("title") or "")).strip()
    if title:
        try:
            br = requests.get(
                "https://www.bing.com/images/async",
                params={"q": f"{' '.join(title.split()[:5])} photo", "first": "1", "count": "20", "adlt": "strict"},
                headers={"User-Agent": BROWSER_UA},
                timeout=12,
            )
            if br.status_code == 200:
                for m in re.findall(r'murl&quot;:&quot;(https://[^&]+?)&quot;', br.text):
                    _add(m)
        except requests.RequestException:
            pass

    rels: List[str] = []
    seen_hashes: set = set()
    for idx, u in enumerate(urls):
        fname = f"t2_{idx}.jpg"
        if _download_photo_smart(u, job_assets_dir / fname, seen_hashes):
            rels.append(f"job_assets/{job_id}/{fname}")
            if len(rels) >= max_photos:
                break
    return rels


def harvest_pixabay_fallback(article: Dict[str, Any], pixabay_key: str, work_dir: Path, job_assets_dir: Path, job_id: str, needed: int) -> List[str]:
    """Tier 3 (Last Resort): Motion-verified Pixabay HD clips only when Tier 1 + Tier 2 < needed."""
    if not pixabay_key or needed <= 0:
        return []
    title = str(article.get("title") or "").lower()
    queries = []
    for ent, ql in ENTITY_VISUAL_MAP.items():
        if re.search(rf"\b{re.escape(ent)}\b", title):
            queries.extend(ql)
    if not queries:
        queries = ["server room data center", "city skyline", "financial trading"]

    rels: List[str] = []
    seen_ids = set()
    for q in queries[:3]:
        try:
            r = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": pixabay_key, "q": q, "video_type": "film", "per_page": "6", "safesearch": "true"},
                headers={"User-Agent": BROWSER_UA},
                timeout=12,
            )
            if r.status_code != 200:
                continue
            for h in r.json().get("hits") or []:
                if h.get("id") in seen_ids:
                    continue
                tags = str(h.get("tags") or "").lower()
                if any(bad in tags for bad in BAD_PIXABAY_TAGS):
                    continue
                med = (h.get("videos") or {}).get("medium") or {}
                url = str(med.get("url") or "")
                if not url or int(med.get("width") or 0) < 1280:
                    continue
                seen_ids.add(h.get("id"))
                raw_mp4 = work_dir / f"px_{h['id']}.mp4"
                out_name = f"t3_{h['id']}.mp4"
                out_mp4 = job_assets_dir / out_name
                with requests.get(url, headers={"User-Agent": BROWSER_UA}, stream=True, timeout=25) as vr:
                    if vr.status_code != 200:
                        continue
                    with open(raw_mp4, "wb") as f:
                        for ch in vr.iter_content(65536):
                            f.write(ch)
                vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=0.08:contrast=1.05:saturation=1.08,fps=30"
                subprocess.run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(raw_mp4), "-t", "7", "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(out_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                raw_mp4.unlink(missing_ok=True)
                if out_mp4.exists() and clip_has_real_motion(out_mp4):
                    rels.append(f"job_assets/{job_id}/{out_name}")
                    if len(rels) >= needed:
                        return rels
        except Exception:
            continue
    return rels


def pick_best_article_for_video(articles: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Scan recent articles and pick the one with the most Tier 1 Dailymotion real news video hits."""
    best_art = None
    best_score = -1
    for art in articles[:8]:
        hero = str(art.get("hero_image_url") or "").strip()
        if not hero.startswith("https://"):
            continue
        title = re.sub(r"[^A-Za-z0-9\s]+", " ", str(art.get("title") or "")).strip()
        hits = len(_search_dailymotion(" ".join(title.split()[:4]), limit=6)) if title else 0
        if hits > best_score:
            best_score = hits
            best_art = art
        if hits >= 4:
            break
    return best_art
