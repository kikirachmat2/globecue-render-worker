"""Real News Photo Harvester (Serper Google Images + Article Photos) — Zero Stockshots."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from PIL import Image

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
BLOCKED_DOMAINS = {
    "shutterstock.com", "gettyimages.com", "alamy.com", "istockphoto.com",
    "dreamstime.com", "123rf.com", "depositphotos.com", "vecteezy.com",
    "pixabay.com", "pexels.com", "freepik.com", "edurev.in", "pinterest.com",
}


def _is_blocked_url(url: str) -> bool:
    u = url.lower()
    return not u.startswith("https://") or any(d in u for d in BLOCKED_DOMAINS)


def _serper_image_search(query: str, serper_key: str, num: int = 20) -> List[str]:
    if not serper_key:
        return []
    try:
        r = requests.post(
            "https://google.serper.dev/images",
            headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
            json={"q": query, "num": num},
            timeout=15,
        )
        if r.status_code != 200:
            return []
        out: List[str] = []
        for item in r.json().get("images") or []:
            u = str(item.get("imageUrl") or "").strip()
            w = int(item.get("imageWidth") or 0)
            h = int(item.get("imageHeight") or 0)
            if u and not _is_blocked_url(u) and (w == 0 or w >= 550) and (h == 0 or h >= 350):
                out.append(u)
        return out
    except requests.RequestException:
        return []


def _wikimedia_image_search(query: str, limit: int = 12) -> List[str]:
    """Free, keyless Wikimedia Commons real photo search fallback."""
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrnamespace": "6",
                "gsrlimit": str(limit),
                "prop": "imageinfo",
                "iiprop": "url|size",
                "iiurlwidth": "1200",
                "format": "json",
            },
            headers={"User-Agent": BROWSER_UA},
            timeout=12,
        )
        if r.status_code != 200:
            return []
        pages = (r.json().get("query") or {}).get("pages") or {}
        out: List[str] = []
        for p in pages.values():
            info = (p.get("imageinfo") or [{}])[0]
            u = str(info.get("thumburl") or info.get("url") or "").strip()
            w = int(info.get("thumbwidth") or info.get("width") or 0)
            if u.startswith("https://") and (w == 0 or w >= 550):
                out.append(u)
        return out
    except requests.RequestException:
        return []


def collect_article_photo_urls(article: Dict[str, Any], serper_key: str, target_count: int = 18) -> List[str]:
    """Collect hero + inline_image + Serper real news photos (zero stockshots)."""
    urls: List[str] = []
    seen = set()

    def _add(u: str) -> None:
        u = str(u or "").strip()
        if u and u.startswith("https://") and u not in seen and not _is_blocked_url(u):
            seen.add(u)
            urls.append(u)

    _add(str(article.get("hero_image_url") or ""))
    for blk in article.get("body_blocks") or []:
        if isinstance(blk, dict) and blk.get("type") == "inline_image":
            _add(str(blk.get("url") or ""))

    title = re.sub(r"[^A-Za-z0-9\s]+", " ", str(article.get("title") or "")).strip()
    if title and serper_key:
        for q in (title, f"{' '.join(title.split()[:5])} news"):
            for u in _serper_image_search(q, serper_key, num=20):
                _add(u)
                if len(urls) >= target_count:
                    return urls
    if title and len(urls) < 10:
        for wq in (" ".join(title.split()[:4]), " ".join(title.split()[:2])):
            for u in _wikimedia_image_search(wq, limit=15):
                _add(u)
                if len(urls) >= target_count:
                    return urls
    if title and len(urls) < 10:
        try:
            br = requests.get(
                "https://www.bing.com/images/async",
                params={"q": " ".join(title.split()[:5]), "first": "1", "count": "25", "adlt": "strict"},
                headers={"User-Agent": BROWSER_UA},
                timeout=12,
            )
            if br.status_code == 200:
                for m in re.findall(r'murl&quot;:&quot;(https://[^&]+?)&quot;', br.text):
                    _add(m)
                    if len(urls) >= target_count:
                        return urls
        except requests.RequestException:
            pass
    return urls[:target_count]


def research_article_visuals(
    articles: List[Dict[str, Any]],
    serper_key: str,
    min_photos: int = 6,
) -> Optional[Dict[str, Any]]:
    """Pick first article with valid hero_image_url + >= min_photos real news photo candidates."""
    for art in articles:
        hero = str(art.get("hero_image_url") or "").strip()
        if not hero.startswith("https://"):
            continue
        urls = collect_article_photo_urls(art, serper_key, target_count=18)
        if len(urls) >= min_photos:
            return {"article": art, "photo_urls": urls}
    return None


def download_and_normalize_image(url: str, dest_jpg: Path, seen_hashes: Optional[set] = None) -> bool:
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
            from PIL import ImageStat
            st = ImageStat.Stat(rgb)
            if (sum(st.mean) / 3.0) < 22.0 or (sum(st.stddev) / 3.0) < 14.0:
                raw.unlink(missing_ok=True)
                return False
            if max(w, h) > 1920:
                rgb.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            rgb.save(dest_jpg, format="JPEG", quality=92, optimize=True)
        raw.unlink(missing_ok=True)
        if seen_hashes is not None:
            fh = hashlib.md5(dest_jpg.read_bytes()).hexdigest()
            if fh in seen_hashes:
                dest_jpg.unlink(missing_ok=True)
                return False
            seen_hashes.add(fh)
        return True
    except Exception:
        dest_jpg.with_suffix(".raw").unlink(missing_ok=True)
        return False
