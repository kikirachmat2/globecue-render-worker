"""Visual-First Asset Researcher for GlobeCue Editorial v3."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BAD_TAGS = {
    "cartoon", "animation", "3d render", "green screen", "chroma", "abstract background",
    "fractal", "blinds", "curtain", "shutter", "window", "fitness", "yoga", "workout",
    "police", "handcuffs", "jail", "glitch",
}

ENTITY_VISUAL_MAP: Dict[str, List[str]] = {
    "ai": ["server room data center", "software engineer coding"],
    "data center": ["data center server", "fiber optic cables"],
    "playstation": ["video game controller", "gaming setup"],
    "sony": ["gaming console controller", "modern electronics"],
    "ev": ["electric car charging", "modern electric vehicle"],
    "electric": ["electric car charging", "solar power grid"],
    "gold": ["gold bullion", "financial trading"],
    "silver": ["gold bullion", "precious metal"],
    "debt": ["financial trading", "city financial district"],
    "china": ["shanghai skyline", "factory manufacturing"],
    "chinese": ["shanghai skyline", "industrial factory"],
    "cybersecurity": ["cybersecurity code", "server room"],
    "court": ["courthouse", "legal documents"],
    "meta": ["smartphone social media", "tech office"],
    "airport": ["airport terminal", "airplane runway"],
}

GEO_COORDS: Dict[str, Tuple[float, float, str]] = {
    "indonesia": (-2.5, 118.0, "Indonesia"),
    "natuna": (3.9, 108.2, "Natuna, Indonesia"),
    "china": (35.8, 104.1, "China"),
    "chinese": (35.8, 104.1, "China"),
    "beijing": (39.9, 116.4, "Beijing, China"),
    "us": (38.9, -77.0, "United States"),
    "united states": (38.9, -77.0, "United States"),
    "havana": (23.1, -82.3, "Havana, Cuba"),
    "cuba": (21.5, -77.7, "Cuba"),
    "europe": (50.1, 10.4, "Europe"),
    "dutch": (52.3, 4.9, "Netherlands"),
    "netherlands": (52.3, 4.9, "Netherlands"),
    "japan": (36.2, 138.2, "Japan"),
    "tokyo": (35.6, 139.7, "Tokyo, Japan"),
    "uk": (51.5, -0.1, "United Kingdom"),
    "india": (20.5, 78.9, "India"),
}

CATEGORY_FALLBACK_QUERIES = {
    "tech": ["data center server", "engineer laptop office", "semiconductor chip", "modern city technology"],
    "economy": ["stock market trading", "gold bullion finance", "cargo ship port", "city financial district"],
    "world": ["diplomacy government building", "city skyline aerial", "airport security", "newsroom press"],
    "culture": ["gaming controller", "digital screen", "cinema studio", "modern youth"],
    "sports": ["athlete training", "stadium crowd", "boxing ring", "sports arena"],
}


def detect_geo_location(title: str, text: str) -> Optional[Tuple[float, float, str]]:
    blob = f"{title} {text}".lower()
    for kw, coords in GEO_COORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", blob):
            return coords
    return None


def build_pixabay_queries(article: Dict[str, Any]) -> List[str]:
    """Build 5 concrete visual search queries using Entity-to-Visual dictionary + category fallbacks."""
    title = str(article.get("title") or "").lower()
    cat = str(article.get("category") or "world").lower()
    queries: List[str] = []
    for ent, qlist in ENTITY_VISUAL_MAP.items():
        if re.search(rf"\b{re.escape(ent)}\b", title):
            for q in qlist:
                if q not in queries:
                    queries.append(q)
    for q in CATEGORY_FALLBACK_QUERIES.get(cat, CATEGORY_FALLBACK_QUERIES["world"]):
        if q not in queries:
            queries.append(q)
    return queries[:5]


def search_pixabay_videos(query: str, pixabay_key: str, per_page: int = 8) -> List[Dict[str, Any]]:
    if not pixabay_key:
        return []
    try:
        r = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": pixabay_key, "q": query, "video_type": "film", "per_page": str(per_page), "safesearch": "true"},
            headers={"User-Agent": BROWSER_UA},
            timeout=15,
        )
        if r.status_code != 200:
            return []
        hits = r.json().get("hits") or []
        good: List[Dict[str, Any]] = []
        for h in hits:
            tags = str(h.get("tags") or "").lower()
            if any(bad in tags for bad in BAD_TAGS):
                continue
            vids = h.get("videos") or {}
            med = vids.get("medium") or vids.get("large") or {}
            url = str(med.get("url") or "")
            w = int(med.get("width") or 0)
            dur = int(h.get("duration") or 0)
            if url and w >= 1280 and dur >= 5:
                good.append({"id": h.get("id"), "url": url, "width": w, "height": int(med.get("height") or 720), "duration": dur, "tags": tags})
        return good
    except requests.RequestException:
        return []


def research_article_visuals(
    articles: List[Dict[str, Any]],
    pixabay_key: str,
    min_clips: int = 4,
) -> Optional[Dict[str, Any]]:
    """Visual-First Gate: scan articles, verify >= min_clips HD Pixabay videos + Hero Photo BEFORE writing script."""
    for art in articles:
        hero = str(art.get("hero_image_url") or "").strip()
        if not hero.startswith("https://"):
            continue
        queries = build_pixabay_queries(art)
        seen_ids = set()
        clips: List[Dict[str, Any]] = []
        for q in queries:
            for c in search_pixabay_videos(q, pixabay_key):
                if c["id"] not in seen_ids:
                    seen_ids.add(c["id"])
                    clips.append(c)
                if len(clips) >= 6:
                    break
            if len(clips) >= 6:
                break
        if len(clips) >= min_clips:
            return {"article": art, "clips": clips[:6], "queries": queries}
    return None


def download_and_normalize_image(url: str, dest_jpg: Path) -> bool:
    try:
        r = requests.get(url, headers={"User-Agent": BROWSER_UA}, timeout=20)
        if r.status_code != 200 or len(r.content) < 4096:
            return False
        raw = dest_jpg.with_suffix(".raw")
        raw.write_bytes(r.content)
        with Image.open(raw) as im:
            rgb = im.convert("RGB")
            if max(rgb.size) > 1920:
                rgb.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            rgb.save(dest_jpg, format="JPEG", quality=92, optimize=True)
        raw.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def download_and_prepare_clip(url: str, raw_mp4: Path, out_mp4: Path, target_w: int = 1080, target_h: int = 1920) -> bool:
    """Download Pixabay HD clip and normalize to bright, crisp, muted 30fps MP4."""
    try:
        with requests.get(url, headers={"User-Agent": BROWSER_UA}, stream=True, timeout=30) as r:
            if r.status_code != 200:
                return False
            with open(raw_mp4, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
        vf = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},"
            f"eq=brightness=0.08:contrast=1.05:saturation=1.08,"
            f"fps=30"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(raw_mp4),
                "-t",
                "9",
                "-an",
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                str(out_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        raw_mp4.unlink(missing_ok=True)
        if not (out_mp4.exists() and out_mp4.stat().st_size > 20_000):
            return False
        return clip_has_real_motion(out_mp4)
    except Exception:
        raw_mp4.unlink(missing_ok=True)
        return False


def clip_has_real_motion(mp4_path: Path, min_delta: float = 2.2) -> bool:
    """Reject static-camera clips by checking frame-to-frame pixel delta via OpenCV."""
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        cap = cv2.VideoCapture(str(mp4_path))
        frames = []
        for f_idx in (30, 105, 180):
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
