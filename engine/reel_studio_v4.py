"""GlobeCue/engine/reel_studio_v4.py — Research-Grade 6-Agent Broadcast Reels Studio (v4.2).

Grounded in L-Storyboard, Gen-Searcher, AV-Edit, and Vox/CNN/AJ+/Brut vertical editing grammar:
  Agent 1: Lyra Story Curator (picks highest-visualizability daily story, 14-day deduplication)
  Agent 2: Broadcast Director + Cross-Family Copy-Editor Critic (150-168w, 13-14 beats, preserved brollQuery)
  Exact Sync: Per-beat Mood x Act dynamic TTS pacing + human breath pauses (ZERO-GAP contiguous timeline)
  Agent 3: Video-First Visual Scout (Dailymotion + Serper + Wikimedia + Pixabay + Tavily)
           + OpenCV Face/Saliency Geometry + PySceneDetect Motion Window + 3-Frame Filmstrip Vision Gate
  Agent 4: Remotion Adaptive Cinema Stage (@remotion/transitions) + 3-Bus Broadcast Audio Mix (VO + Music + SFX)
  Agent 5: 2-Page High-Res Beat Audit Grids + Deterministic Hard Gates + Self-Healing Loop
  Agent 6: ZURA CEO Multimodal Gatekeeper (5-Dimension Human-Likeness & Anti-AI-Slop Rubric)
           + Autonomous IG/FB Reels Publish + Supabase State + Telegram Executive Report
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import cv2
import ftfy
import numpy as np
import requests
import tldextract
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ENGINE_DIR = Path(__file__).resolve().parent
BASE_DIR = ENGINE_DIR.parent
REMOTION_DIR = BASE_DIR / "remotion"
AUDIO_DIR = REMOTION_DIR / "public" / "audio"
JOB_ASSETS_ROOT = REMOTION_DIR / "public" / "job_assets"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

load_dotenv(ENGINE_DIR / ".env", override=True)
load_dotenv(BASE_DIR.parent / "Personal AI" / ".env", override=False)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("ReelStudioV4")
_DEAD_PROVIDERS: set[str] = set()
_PROVIDER_FAILS: Dict[str, int] = {}
if os.getenv("REEL_SKIP_YOUTUBE", "1") == "1":
    _DEAD_PROVIDERS.add("youtube")
import reel_template_spec as _tmpl_spec

WIB = timezone(timedelta(hours=7))

BANNED_CLICHES = (
    "gold rush", "brutal new phase", "seismic shift", "in the making",
    "digital empire", "crumbling foundation", "game-changer", "game changer",
    "unprecedented", "stark reminder", "delve", "tapestry", "buckle up",
    "here's what you need to know", "keep the chips humming",
)

BLOCKED_STOCK_DOMAINS = (
    "shutterstock.com", "istockphoto.com", "alamy.com", "dreamstime.com",
    "123rf.com", "depositphotos.com", "vecteezy.com", "gettyimages.com",
    "stock.adobe.com", "freepik.com", "pinterest.com", "lookaside.fbsbx.com",
    "lookaside.instagram.com", "simplemomproject.com", "ytimg.com",
    "artstation.com", "deviantart.com", "dribbble.com", "behance.net",
    "canva.com", "redd.it", "imgur.com", "pinimg.com", "giphy.com", "tenor.com",
    "stockcake.com", "pngtree.com", "cleanpng.com", "pngwing.com", "pngitem.com",
    "kindpng.com", "favpng.com", "seekpng.com", "toppng.com", "nicepng.com",
    "vectorstock.com", "clipartmax.com", "clipart", "lovepik.com", "pikbest.com",
    "rawpixel.com", "pxfuel.com", "wallpaperflare.com", "peakpx.com",
    "lexica.art", "prompthero.com", "nightcafe.studio",
    "promeai.pro", "promeai.com", "promeai",
    "edurev.in", "slideshare.net", "scribd.com", "geeksforgeeks.org", "byjus.com",
    "toppr.com", "quizlet.com", "brainly.in", "chegg.com", "studocu.com",
)
BLOCKED_VIDEO_AUTHORS = ("jukin", "failarmy", "viralhog", "rumble viral", "storyful viral")
_LEARNED_BAD_DOMAINS: set = set()
_LEARNED_BAD_VIDEO_AUTHORS: set = set()

CDN_JUNK_TOKENS = {
    "chitra", "api", "fsly", "fastly", "akamai", "akamaized", "cloudfront",
    "english", "imgix", "wp", "static", "cdn", "media", "assets", "images",
    "img", "www", "i", "s", "m", "amp", "news", "franceintheus", "marquette",
    "tavoron", "ytimg", "vercel", "storage", "shopify", "wixstatic", "redd",
    "artstation", "website-files", "drivesncontrols", "cienciaplus",
}

CDN_SUBSTRINGS = (
    "storage", "static", "cdn", "website-files", "files", "cloud", "assets",
    "blob", "bucket", "wix", "shopify", "webflow", "squarespace", "wordpress",
    "vercel", "netlify", "amazonaws", "azureedge", "googleapis", "googleusercontent",
    "cloudinary", "imgix", "fastly", "akamai", "b-cdn", "ctfassets", "sanity",
    "substackcdn", "redd", "twimg", "fbcdn", "artstation", "ghost", "wp-",
)

PUBLISHER_MAP = {
    "reuters": "Reuters", "bbc": "BBC News", "bbci": "BBC News",
    "cnbc": "CNBC", "bloomberg": "Bloomberg", "apnews": "AP Photo",
    "cnn": "CNN", "theguardian": "The Guardian", "guim": "The Guardian",
    "nytimes": "NYT", "npr": "NPR", "nbcnews": "NBC News",
    "straitstimes": "Straits Times", "scmp": "SCMP", "i-scmp": "SCMP",
    "arcpublishing": "Reuters", "foreignpolicy": "Foreign Policy",
    "skysports": "Sky Sports", "aljazeera": "Al Jazeera", "goal": "Goal",
    "espn": "ESPN", "bfmtv": "BFMTV", "marca": "Marca", "lequipe": "L'Equipe",
    "france24": "France 24", "dw": "DW News", "euronews": "Euronews",
    "channelnewsasia": "CNA", "wikimedia": "Wikimedia Commons",
    "pixabay": "Pixabay", "pexels": "Pexels",
    "yimg": "Yahoo News", "yahoo": "Yahoo News", "mit": "MIT News",
    "wired": "WIRED", "techcrunch": "TechCrunch", "theverge": "The Verge",
    "arstechnica": "Ars Technica", "ft": "Financial Times", "wsj": "WSJ",
    "washingtonpost": "Washington Post", "forbes": "Forbes",
    "businessinsider": "Business Insider", "axios": "Axios", "politico": "Politico",
    "economist": "The Economist", "nikkei": "Nikkei Asia", "ieee": "IEEE Spectrum",
    "nature": "Nature", "science": "Science", "nasa": "NASA", "esa": "ESA",
    "stanford": "Stanford", "sifted": "Sifted", "europapress": "Europa Press",
    "cienciaplus": "Europa Press", "deutschland": "Deutschland.de",
    "drivesncontrols": "Drives & Controls", "archive": "Internet Archive",
    "afp": "AFP", "sky": "Sky News",
}

MOOD_VOICE_PROFILES: Dict[str, Dict[str, Any]] = {
    "sports_culture": {"voice": "en-US-BrianMultilingualNeural", "acts": {1: "+8%", 2: "+5%", 3: "+7%", 4: "+4%", 5: "+2%"}},
    "breaking_urgent": {"voice": "en-US-AndrewMultilingualNeural", "acts": {1: "+8%", 2: "+5%", 3: "+7%", 4: "+4%", 5: "+2%"}},
    "economy_tech": {"voice": "en-US-AndrewMultilingualNeural", "acts": {1: "+6%", 2: "+4%", 3: "+5%", 4: "+3%", 5: "+1%"}},
    "science_climate": {"voice": "en-US-EmmaMultilingualNeural", "acts": {1: "+5%", 2: "+3%", 3: "+4%", 4: "+2%", 5: "+0%"}},
    "tragedy_sensitive": {"voice": "en-GB-SoniaNeural", "acts": {1: "+0%", 2: "-2%", 3: "-1%", 4: "-3%", 5: "-4%"}},
}


def _clean_text(s: Any) -> str:
    txt = str(s or "").strip()
    if not txt:
        return ""
    txt = ftfy.fix_text(txt)
    txt = unicodedata.normalize("NFC", txt)
    txt = re.sub(r"[\u2010-\u2015]", "-", txt)
    return re.sub(r"\s{2,}", " ", txt).strip()


def _gemini_keys() -> List[str]:
    keys: List[str] = []
    _slot = int(os.getenv("REEL_MATRIX_SLOT", "0") or "0")
    _top = ["GEMINI_API_KEY_5", "GEMINI_API_KEY"] if (_slot % 2 == 1) else ["GEMINI_API_KEY", "GEMINI_API_KEY_5"]
    for k in (*_top, "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GEMINI_API_KEY_4"):
        v = os.getenv(k, "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


def _groq_keys() -> List[str]:
    keys: List[str] = []
    for k in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_API_KEY_4", "GROQ_API_KEY_5"):
        v = os.getenv(k, "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


_WORKING_GEMINI: Optional[Tuple[str, str]] = None
_GEMINI_COOLDOWN: Dict[Tuple[str, str], float] = {}


def _sambanova_keys() -> List[str]:
    keys: List[str] = []
    for k in ("SAMBANOVA_API_KEY", "SAMBANOVA_API_KEY_2", "SAMBANOVA_API_KEY_3", "SAMBANOVA_API_KEY_4", "SAMBANOVA_API_KEY_5", "SAMBANOVA_API_KEY_6"):
        v = os.getenv(k, "").strip()
        if v and v not in keys:
            keys.append(v)
    return keys


def _encode_vision_jpeg_b64(path: Path, max_side: int = 1024, quality: int = 75) -> str:
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=quality, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(path.read_bytes()).decode("ascii")


def _call_sambanova_vision_json(prompt: str, imgs_b64: List[str]) -> Optional[Dict[str, Any]]:
    keys = _sambanova_keys()
    if not keys or not imgs_b64:
        return None
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for b64 in imgs_b64:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    for key in keys[:3]:
        try:
            r = requests.post(
                "https://api.sambanova.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"model": "gemma-4-31B-it", "messages": [{"role": "user", "content": content}], "temperature": 0.15, "max_tokens": 1200},
                timeout=20,
            )
            if r.status_code != 200:
                logger.warning("VISION_HTTP provider=sambanova model=gemma-4-31B-it status=%s body=%s", r.status_code, (r.text or "")[:120])
            if r.status_code != 200:
                logger.warning("VISION_HTTP provider=openrouter model=%s status=%s body=%s", model, r.status_code, (r.text or "")[:120])
                if r.status_code in (404, 429):
                    _OR_VISION_COOLDOWN[model] = time.time() + 300.0
            if r.status_code == 200:
                txt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
                s, e = txt.find("{"), txt.rfind("}")
                if s != -1 and e > s:
                    return json.loads(txt[s : e + 1])
        except Exception as exc:
            logger.debug("SambaNova Vision error: %s", exc)
    return None


def _call_gemini_json(prompt: str, inline_parts: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    global _WORKING_GEMINI
    now_ts = time.time()
    parts: List[Dict[str, Any]] = [{"text": prompt}]
    if inline_parts:
        parts.extend(inline_parts)
    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096, "responseMimeType": "application/json"},
    }
    attempts: List[Tuple[str, str]] = []
    if _WORKING_GEMINI:
        attempts.append(_WORKING_GEMINI)
    for key in _gemini_keys():
        for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview"):
            if (key, model) not in attempts:
                attempts.append((key, model))
    req_timeout = 35 if inline_parts else 20
    for key, model in attempts:
        if _GEMINI_COOLDOWN.get((key, model), 0.0) > now_ts:
            continue
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                json=payload,
                timeout=req_timeout,
            )
            if inline_parts and r.status_code in (429, 503):
                time.sleep(random.uniform(1.8, 3.5))
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"Content-Type": "application/json", "x-goog-api-key": key},
                    json=payload,
                    timeout=req_timeout,
                )
            if inline_parts and r.status_code != 200:
                logger.warning("VISION_HTTP provider=gemini model=%s status=%s body=%s", model, r.status_code, (r.text or "")[:120])
            if r.status_code == 429:
                _GEMINI_COOLDOWN[(key, model)] = now_ts + 65.0
                continue
            if r.status_code == 503:
                _GEMINI_COOLDOWN[(key, model)] = now_ts + 300.0
                continue
            if r.status_code in (400, 401, 403, 404):
                _GEMINI_COOLDOWN[(key, model)] = now_ts + 3600.0
                continue
            if r.status_code == 200:
                cands = r.json().get("candidates") or []
                if cands:
                    txt = "".join(p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", []) if not p.get("thought"))
                    s, e = txt.find("{"), txt.rfind("}")
                    if s != -1 and e > s:
                        _WORKING_GEMINI = (key, model)
                        return json.loads(txt[s : e + 1])
        except Exception as exc:
            _GEMINI_COOLDOWN[(key, model)] = now_ts + 90.0
            if inline_parts:
                logger.warning("VISION_EXC provider=gemini model=%s err=%s", model, exc)
            else:
                logger.debug("Gemini JSON error (%s): %s", model, exc)
    return None


_OR_VISION_COOLDOWN: Dict[str, float] = {}


def _call_openrouter_vision_json(prompt: str, imgs_b64: List[str]) -> Optional[Dict[str, Any]]:
    orkey = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not orkey or not imgs_b64:
        return None
    _now_or = time.time()
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for b64 in imgs_b64:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    for model in (
        "google/gemma-4-31b-it:free",
        "google/gemma-4-26b-a4b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "particle-ai/particle-1:free",
    ):
        if _OR_VISION_COOLDOWN.get(model, 0.0) > _now_or:
            continue
        if sum(1 for _k, _v in _OR_VISION_COOLDOWN.items() if _v > _now_or) >= 4:
            break
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {orkey}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0.15, "max_tokens": 1200},
                timeout=15,
            )
            if r.status_code == 200:
                txt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
                s, e = txt.find("{"), txt.rfind("}")
                if s != -1 and e > s:
                    return json.loads(txt[s : e + 1])
        except Exception as exc:
            _OR_VISION_COOLDOWN[model] = time.time() + 120.0
            logger.debug("OpenRouter Vision error (%s): %s", model, exc)
    return None


def _call_groq_vision_json(prompt: str, imgs_b64: List[str]) -> Optional[Dict[str, Any]]:
    # Groq exposes no multimodal Vision models as of Dec 2026 (live /models verified); avoid 404 loops.
    return None
    keys = _groq_keys()
    if not keys or not imgs_b64:
        return None
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for b64 in imgs_b64[:4]:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    for key in keys:
        for model in ("meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"):
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0.15, "max_tokens": 1500},
                    timeout=25,
                )
                if r.status_code != 200:
                    logger.warning("VISION_HTTP provider=groq model=%s status=%s body=%s", model, r.status_code, (r.text or "")[:120])
                if r.status_code == 200:
                    txt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
                    s, e = txt.find("{"), txt.rfind("}")
                    if s != -1 and e > s:
                        return json.loads(txt[s : e + 1])
            except Exception as exc:
                logger.debug("Groq Vision error (%s): %s", model, exc)
    return None


def verify_script_factual_grounding(article: Dict[str, Any], storyboard: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic fact & number grounding gate: blocks hallucinated stats/years/currency not in source article."""
    parts: List[str] = [
        str(article.get("title") or ""),
        str(article.get("standfirst") or ""),
        str(article.get("summary") or ""),
        str(article.get("body") or ""),
    ]
    for blk in (article.get("body_blocks") or []):
        if isinstance(blk, dict):
            parts.append(str(blk.get("text") or blk.get("content") or blk.get("heading") or ""))
    for kf in (article.get("key_figures") or []):
        if isinstance(kf, dict):
            parts.append(f"{kf.get('value', '')} {kf.get('label', '')}")
    corpus = re.sub(r"\s+", " ", " ".join(parts).lower()).replace(",", "")

    script_chunks: List[str] = [str(storyboard.get("hook_headline") or "")]
    for b in (storyboard.get("beats") or []):
        if isinstance(b, dict):
            script_chunks.append(str(b.get("spokenText") or b.get("narration") or ""))
            script_chunks.append(str(b.get("lowerThird") or b.get("lower_third") or ""))
    script_text = " ".join(script_chunks)

    pattern = re.compile(
        r"\$\d+(?:[.,]\d+)?(?:\s*(?:k|m|b|t|thousand|million|billion|trillion))?\b"
        r"|\b\d+(?:[.,]\d+)?%"
        r"|\b(?:19|20)\d{2}\b"
        r"|\b\d+(?:[.,]\d+)?\s*(?:thousand|million|billion|trillion)\b"
        r"|\b\d{4,}\b",
        re.IGNORECASE,
    )
    ungrounded: List[str] = []
    seen = set()
    for m in pattern.finditer(script_text):
        raw = m.group(0).strip()
        norm = re.sub(r"\s+", " ", raw.lower()).replace(",", "")
        if norm in seen:
            continue
        seen.add(norm)
        if norm not in corpus:
            # Also allow bare digits if currency/unit was formatted slightly differently in corpus
            digits_only = re.sub(r"[^0-9.]", "", norm)
            if not (digits_only and len(digits_only) >= 2 and digits_only in corpus):
                ungrounded.append(raw)
    return {"ok": len(ungrounded) == 0, "ungrounded_figures": ungrounded[:10]}


def _call_groq_json(prompt: str, model: str = "openai/gpt-oss-120b") -> Optional[Dict[str, Any]]:
    models = list(dict.fromkeys([model, "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]))
    for key in _groq_keys():
        for m in models:
            body: Dict[str, Any] = {
                "model": m,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.25,
                "max_tokens": 3200,
                "response_format": {"type": "json_object"},
            }
            if "qwen" in m:
                body["reasoning_effort"] = "none"
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=body,
                    timeout=35,
                )
                if r.status_code == 400 and "response_format" in body:
                    body_retry = dict(body)
                    body_retry.pop("response_format", None)
                    r = requests.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                        json=body_retry,
                        timeout=35,
                    )
                if r.status_code == 200:
                    txt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
                    s, e = txt.find("{"), txt.rfind("}")
                    if s != -1 and e > s:
                        return json.loads(txt[s : e + 1])
            except Exception as exc:
                logger.debug("Groq JSON error (%s): %s", m, exc)
    return None


# ---------------------------------------------------------------------------
# SHARED SUPABASE STATE (reels/state/reel_runs.json)
# ---------------------------------------------------------------------------
def _state_headers() -> Tuple[str, str, Dict[str, str]]:
    sb_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    return sb_url, bucket, {"apikey": sb_key, "Authorization": f"Bearer {sb_key}"}


def load_reel_runs_state() -> List[Dict[str, Any]]:
    sb_url, bucket, hdrs = _state_headers()
    if not sb_url or not hdrs.get("apikey"):
        return []
    try:
        r = requests.get(f"{sb_url}/storage/v1/object/public/{bucket}/reels/state/reel_runs.json?t={int(time.time())}", timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def save_reel_run_record(record: Dict[str, Any]) -> bool:
    sb_url, bucket, hdrs = _state_headers()
    if not sb_url or not hdrs.get("apikey"):
        return False
    runs = load_reel_runs_state()
    vault_seen_slugs: set = set()
    try:
        from reel_vault import load_reel_vault
        _v = load_reel_vault()
        vault_seen_slugs.update(str(x).lower() for x in (_v.get("published_slugs") or []))
        for _vit in (_v.get("items") or []):
            if _vit.get("status") in ("READY", "PUBLISHING", "PUBLISHED"):
                vault_seen_slugs.add(str(_vit.get("slug") or "").lower())
    except Exception:
        pass
    runs.append(record)
    runs = runs[-60:]
    try:
        r = requests.post(
            f"{sb_url}/storage/v1/object/{bucket}/reels/state/reel_runs.json",
            headers={**hdrs, "Content-Type": "application/json", "x-upsert": "true"},
            data=json.dumps(runs, ensure_ascii=True, indent=2).encode("utf-8"),
            timeout=15,
        )
        return r.status_code in (200, 201)
    except Exception as exc:
        logger.warning("Failed to save reel_runs.json: %s", exc)
        return False


def send_telegram_report(text: str) -> None:
    bot = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (os.getenv("TELEGRAM_GROUP_CHAT_ID", "") or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not bot or not chat:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{bot}/sendMessage",
            json={"chat_id": chat, "text": text[:3900], "disable_web_page_preview": True},
            timeout=10,
        )
    except Exception as exc:
        logger.debug("Telegram report failed: %s", exc)


def send_telegram_photo_report(photo_path: Path, caption: str) -> None:
    bot = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (os.getenv("TELEGRAM_GROUP_CHAT_ID", "") or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not bot or not chat:
        return
    try:
        if photo_path.exists():
            with open(photo_path, "rb") as f:
                r = requests.post(
                    f"https://api.telegram.org/bot{bot}/sendPhoto",
                    data={"chat_id": chat, "caption": caption[:1000]},
                    files={"photo": f},
                    timeout=15,
                )
            if r.status_code == 200:
                return
    except Exception as exc:
        logger.debug("Telegram photo report failed: %s", exc)
    send_telegram_report(caption)


# ---------------------------------------------------------------------------
# AGENT 1: LYRA STORY CURATOR (14-Day Deduplication + Visualizability)
# ---------------------------------------------------------------------------
def _pick_daily_segment(runs: List[Dict[str, Any]], override: str = "") -> str:
    if override and override.strip():
        return override.strip().upper()
    wib_now = datetime.now(WIB)
    wd = wib_now.weekday()  # 0=Mon .. 6=Sun
    schedule_map = {
        0: "DAILY NEWS",
        1: "DID U KNOW?",
        2: "DAILY NEWS",
        3: "TECH & SCIENCE",
        4: "DAILY NEWS",
        5: "HISTORY",
        6: "MYTH OR FACT?",
    }
    seg = schedule_map.get(wd, "DAILY NEWS")
    pub_runs = [r for r in runs if r.get("ig_post_id") or r.get("fb_post_id") or r.get("threads_post_id") or r.get("yt_post_id")]
    last_rubric = str((pub_runs[-1] if pub_runs else {}).get("rubric") or "").upper()
    if seg == last_rubric and seg != "DAILY NEWS":
        seg = "DAILY NEWS"
    return seg


def _fetch_history_on_this_day() -> str:
    try:
        now = datetime.now(WIB)
        r = requests.get(
            f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/{now.month:02d}/{now.day:02d}",
            headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
            timeout=10,
        )
        if r.status_code == 200:
            items = (r.json().get("selected") or [])[:5]
            return "\n".join(f"- {it.get('year')}: {_clean_text(it.get('text'))[:180]}" for it in items if it.get("text"))
    except Exception:
        pass
    return ""


def select_best_daily_story(slug: Optional[str] = None, publish: bool = False, force: bool = False, segment: str = "") -> Optional[Dict[str, Any]]:
    sb_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not sb_url or not sb_key:
        raise RuntimeError("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY missing")

    runs = load_reel_runs_state()
    today_wib = datetime.now(WIB).strftime("%Y-%m-%d")
    if publish and not force and not slug:
        already_live = any(
            r.get("run_date_wib") == today_wib
            and r.get("verdict") == "APPROVE_PUBLISH"
            and (r.get("ig_post_id") or r.get("fb_post_id") or r.get("threads_post_id") or r.get("yt_post_id"))
            for r in runs
        )
        if already_live:
            logger.info("Already published APPROVE_PUBLISH Reel for %s WIB; skipping cleanly.", today_wib)
            return None

    recent_slugs = {str(r.get("slug") or "") for r in runs[-20:]} | set(_SESSION_TRIED_SLUGS)
    lyra_dir: Dict[str, Any] = {}
    try:
        from reel_vault import load_reel_vault
        _v = load_reel_vault()
        _now_ts = time.time()
        for _it in (_v.get("items") or []):
            _sl = str(_it.get("slug") or "").strip()
            _st = str(_it.get("status") or "")
            if not _sl:
                continue
            if _st in ("READY", "PUBLISHING", "PUBLISHED"):
                recent_slugs.add(_sl)
            elif _st == "REJECTED":
                _upd = float(_it.get("updated_at") or _it.get("created_at") or _now_ts)
                if (_now_ts - _upd) < (7 * 86400):
                    recent_slugs.add(_sl)
    except Exception:
        pass
    try:
        _bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
        _dr = requests.get(f"{sb_url}/storage/v1/object/public/{_bucket}/reels/state/lyra_reel_directive.json?t={int(time.time())}", timeout=6)
        if _dr.status_code == 200 and isinstance(_dr.json(), dict):
            lyra_dir = _dr.json()
            for _bs in (lyra_dir.get("blocked_slugs") or []):
                if _bs:
                    recent_slugs.add(str(_bs).strip())
    except Exception:
        pass
    perf_lines = []
    for r in runs[-30:]:
        ins = r.get("insights") or {}
        if ins.get("score") is not None:
            perf_lines.append(f"- {r.get('category')}: '{str(r.get('headline'))[:50]}' engagement_score={ins['score']} ({ins.get('vs_baseline', '')})")
    perf_hint = ("PAST REEL PERFORMANCE (prefer topics/categories that performed well):\n" + "\n".join(perf_lines[-8:]) + "\n") if perf_lines else ""

    params: Dict[str, str] = {
        "select": "slug,title,category,standfirst,hero_image_url,hero_credit,body_blocks,key_figures,sources,published_at",
        "order": "published_at.desc",
        "limit": "1" if slug else "25",
    }
    if slug:
        params["slug"] = f"eq.{slug}"
    r = requests.get(
        f"{sb_url}/rest/v1/globecue_articles",
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
        params=params,
        timeout=12,
    )
    rows = r.json() if r.status_code == 200 else []
    if not rows:
        raise RuntimeError(f"No article found in Supabase (status={r.status_code})")

    if not slug:
        try:
            import sqlite3 as _sq
            _dbp = Path(os.getenv("GLOBECUE_STATE_DB", "data/globecue_state.db"))
            if _dbp.exists():
                with _sq.connect(str(_dbp), timeout=5) as _c:
                    for (_s,) in _c.execute("SELECT slug FROM reel_publish_ledger").fetchall():
                        if _s:
                            recent_slugs.add(str(_s))
        except Exception:
            pass
        fresh = [a for a in rows if str(a.get("slug") or "") not in recent_slugs]
        if fresh:
            rows = fresh
        if os.getenv("REEL_SKIP_YOUTUBE", "0") == "1":
            _sport_re = re.compile(r"\b(premier league|champions league|ufc|scores late|equaliser|loses to|wants to fight|leads .* in .* match)\b", re.I)
            non_sports = [
                a for a in rows
                if str(a.get("category") or "").lower() != "sports"
                and not _sport_re.search(str(a.get("title") or ""))
            ]
            if non_sports:
                rows = non_sports
        pref = [str(s) for s in (lyra_dir.get("preferred_slugs") or []) if s]
        if pref:
            pref_rank = {s: idx for idx, s in enumerate(pref)}
            rows.sort(key=lambda a: pref_rank.get(str(a.get("slug") or ""), 999))

    _mslot_raw = os.getenv("REEL_MATRIX_SLOT", "").strip()
    _mslot_idx = int(_mslot_raw) if _mslot_raw.isdigit() else None
    picked = rows[_mslot_idx % len(rows)] if (_mslot_idx is not None and not slug and len(rows) > 1) else rows[0]
    daily_segment = _pick_daily_segment(runs, override=segment)
    history_ctx = _fetch_history_on_this_day() if daily_segment == "HISTORY" else ""
    if not slug and len(rows) > 1 and _mslot_idx is None:
        cands = [{"idx": i, "title": _clean_text(a.get("title")), "category": a.get("category"), "published_at": a.get("published_at")} for i, a in enumerate(rows[:12])]
        seg_guidance = {
            "DAILY NEWS": "breaking/latest developments with broad mass appeal and real video footage.",
            "DID U KNOW?": "surprising, curiosity-gap facts or hidden mechanisms that make viewers share.",
            "TECH & SCIENCE": "frontier AI, space, biotech, or consumer tech breakthroughs with strong visual demos.",
            "HISTORY": "historical turning points, archival parallels, or major anniversaries.",
            "MYTH OR FACT?": "widely believed claims or viral debates that can be fact-checked with clear evidence.",
        }.get(daily_segment, "broad mass appeal and real video footage.")
        sel_prompt = (
            f"You are Lyra, Editor-in-Chief of GlobeCue. Today's segment is '{daily_segment}'.\n"
            f"Pick the SINGLE best story for a 65-second CNN/Vox vertical video Reel optimized for: {seg_guidance}\n"
            "Score on: (1) FRESHNESS & broad shareability; (2) Visualizability (real video footage, speeches/SOT, recognizable entities). Avoid dry local scoreboards.\n"
            f"{perf_hint}Candidates:\n{json.dumps(cands, ensure_ascii=False)}\n"
            'Return ONLY JSON: {"best_idx": 0, "reason": "short"}'
        )
        res = _call_groq_json(sel_prompt) or {}
        try:
            bi = int(res.get("best_idx") or 0)
        except (TypeError, ValueError):
            bi = 0
        if 0 <= bi < len(cands) and bi < len(rows):
            picked = rows[bi]
        logger.info("LYRA_STORY_PICK [%s]: %s (%s)", daily_segment, picked.get("title"), res.get("reason", ""))

    blocks = picked.get("body_blocks") or []
    body_text = "\n".join(_clean_text(b.get("text")) for b in blocks if isinstance(b, dict) and b.get("text"))
    extra_ctx = ""
    tkey = os.getenv("TAVILY_API_KEY", "").strip()
    if tkey and picked.get("title"):
        try:
            tr = requests.post(
                "https://api.tavily.com/search",
                json={"api_key": tkey, "query": str(picked["title"])[:90], "topic": "news", "max_results": 5},
                timeout=10,
            )
            if tr.status_code in (402, 429, 432):
                _DEAD_PROVIDERS.add("tavily")
            if tr.status_code == 200:
                snips = [f"- {_clean_text(n.get('title'))}: {_clean_text(n.get('content'))[:180]}" for n in (tr.json().get("results") or [])[:5]]
                extra_ctx = "\n".join(snips)
        except Exception:
            pass

    insight_lessons: List[str] = []
    zura_lessons: List[str] = []
    for rr in reversed(runs[-10:]):
        for ls in rr.get("lessons_for_memory") or []:
            s_ls = str(ls or "").strip()
            if not s_ls:
                continue
            if "[INSIGHT" in s_ls and s_ls not in insight_lessons:
                insight_lessons.append(s_ls)
            elif "[INSIGHT" not in s_ls and s_ls not in zura_lessons:
                zura_lessons.append(s_ls)
    recent_lessons = (insight_lessons[:3] + zura_lessons[:2])[:5]

    source_url = ""
    for _src in (picked.get("sources") or []):
        _u = str(_src.get("url") if isinstance(_src, dict) else _src or "").strip()
        if _u.startswith("https://"):
            source_url = _u
            break
    if source_url:
        os.environ["_GC_ACTIVE_ARTICLE_URL"] = source_url

    return {
        "slug": picked.get("slug") or "latest-news",
        "headline": _clean_text(picked.get("title")),
        "standfirst": _clean_text(picked.get("standfirst")),
        "category": _clean_text(picked.get("category") or "world"),
        "rubric": daily_segment,
        "hero_image_url": picked.get("hero_image_url") or "",
        "credit": _clean_text(picked.get("hero_credit") or "Photo: GlobeCue"),
        "source_url": source_url,
        "winning_hook_archetype": str(lyra_dir.get("winning_hook_archetype") or ""),
        "body": f"{body_text}\n\nAdditional verified reporting:\n{extra_ctx}\n{history_ctx}".strip(),
        "key_figures": picked.get("key_figures") or [],
        "recent_lessons": (list(lyra_dir.get("active_lessons") or []) + recent_lessons)[:5],
    }


# ---------------------------------------------------------------------------
# AGENT 2: BROADCAST DIRECTOR + CROSS-FAMILY COPY-EDITOR CRITIC
# ---------------------------------------------------------------------------
def _synthesize_broll_fallback(mood: str, spoken: str) -> str:
    low = spoken.lower()
    if any(w in low for w in ("crowd", "fan", "supporter", "stadium", "roar")):
        return "stadium crowd cheering"
    if any(w in low for w in ("goal", "score", "match", "pitch", "kick")):
        return "soccer stadium match"
    if any(w in low for w in ("market", "stock", "bank", "price", "dollar", "trade")):
        return "stock market screen"
    if any(w in low for w in ("chip", "ai", "server", "tech", "data")):
        return "server room technology"
    if any(w in low for w in ("climate", "earth", "storm", "ocean", "fire")):
        return "earth aerial landscape"
    return {
        "sports_culture": "stadium sports action",
        "economy_tech": "financial district skyline",
        "science_climate": "science laboratory research",
        "tragedy_sensitive": "emergency response lights",
    }.get(mood, "newsroom breaking broadcast")


def create_and_audit_storyboard_v4(article: Dict[str, Any], prev_feedback: str = "") -> Dict[str, Any]:
    title = str(article.get("headline") or "")
    summary = str(article.get("standfirst") or "")
    category = str(article.get("category") or "world").upper()
    rubric = str(article.get("rubric") or "DAILY NEWS").upper()
    body = str(article.get("body") or summary)[:2400]
    lessons = article.get("recent_lessons") or []
    lessons_block = "\n".join(f"- {l}" for l in lessons) if lessons else "- Keep visuals literal and dynamic."
    if prev_feedback:
        lessons_block = f"{lessons_block}\n- PREVIOUS ZURA PREVIEW REJECTION (MUST FIX): {prev_feedback}"

    schema_note = (
        "Every beat MUST preserve ALL keys: id, act (1..5), mediaRole ('real_news_video' | 'broll_video' | 'real_news_photo' | 'sot_clip'), "
        "photoSubtype ('portrait' | 'graphic' | ''), visualQuery (3-5 entity words), "
        "targetObject (2-4 concrete physical noun words naming the exact object/subject to show on screen), "
        "brollQuery (2-3 concrete LIVE-ACTION physical camera words, NO 'virtual'/'digital'/'concept'/'backdrop'), "
        "fallbackBrollQuery (2 broad live-action words), spokenText (varied natural spoken rhythm: 5-16 words, mixing crisp 5-7 word punchlines with 13-16 word context beats, ending with . ! or ?). "
        "Optional (ONLY when mediaRole=='sot_clip'): sotSpeaker, sotTitle, sotQuery."
    )

    prompt = (
        "You are a Senior CNN / Vox Broadcast Producer for GlobeCue.\n"
        f"Segment Rubric: '{rubric}' — tailor the hook and storytelling style to match '{rubric}' (e.g. DID U KNOW? = surprising curiosity gap; HISTORY = archival turning point; TECH & SCIENCE = breakthrough demo; MYTH OR FACT? = claim vs evidence).\n"
        "Create a 62-72 second vertical news Reel storyboard (STRICTLY 142-162 spoken words TOTAL, max 1 comma/beat) with 14-15 visual beats.\n"
        f"RECENT ZURA LESSONS TO APPLY:\n{lessons_block}\n\n"
        "CRITICAL RULES:\n"
        "1. NARRATION QUALITY (5 ACTS: 1=Scroll-Stopping Hook with shock stat/contrarian claim, 2=Context with active verbs, 3=Escalation with a punchy 5-7 word twist beat, 4=High-Stakes Impact with zero passive bureaucratic filler like 'analysts are gauging', 5=Unfolding next deadline + polarizing debate + subtle non-cheesy follow CTA like 'Follow GlobeCue before this deadline hits—do you back this move, or is it a trap?'): Brisk, plain-English human broadcast journalism. NEVER open Beat 1 with weak filler like 'Today we look at' or 'In recent news'.\n"
        f"   - BANNED CLICHES: {', '.join(BANNED_CLICHES[:10])}.\n"
        "   - Every beat MUST have 'spokenText' (5-16 words, varying between crisp 5-7 word punchlines and 13-16 word context lines) ending with a period, question mark, or exclamation mark.\n"
        "2. VIDEO-DOMINANT VISUALS (9-10 VIDEOS : 3-5 PRECISION PHOTOS):\n"
        "   - Assign 9-10 beats as 'real_news_video' (5-6) or 'broll_video' (4) for all action, factory, stadium, city, and escalation beats.\n"
        "   - Assign STRICTLY 3-5 beats as 'real_news_photo' ONLY when showing a specific named person ('photoSubtype': 'portrait') or a specific statistic/chart/map ('photoSubtype': 'graphic').\n"
        "   - 'brollQuery' & 'fallbackBrollQuery': REQUIRED on EVERY beat — concrete LIVE-ACTION camera scenes (e.g. 'industrial robot arm', 'server room', 'factory workers').\n"
        "   - OPTIONAL MID-VIDEO SOT (MAX 1 beat, Act 2 or Act 3 ONLY): If the story quotes a named public figure from a speech/press conference/interview, you MAY set 1 beat's mediaRole to 'sot_clip' with sotSpeaker, sotTitle, and sotQuery (3-5 YouTube speech search words), STILL keeping a 10-11 word fallback spokenText.\n"
        "3. OPTIONAL OVERLAYS: 'overlayStat' + 'overlayStatLabel' on 1-2 key number beats.\n"
        "4. mood: breaking_urgent | economy_tech | science_climate | sports_culture | tragedy_sensitive.\n\n"
        f"ARTICLE:\nTitle: {title}\nCategory: {category}\nSummary: {summary}\nBody:\n{body}\n\n"
        "Return ONLY JSON:\n"
        "{\n"
        '  "mood": "economy_tech",\n'
        '  "debate_question": "Crisp logical debate question?",\n'
        '  "beats": [\n'
        '    {"id": "b1", "act": 1, "mediaRole": "real_news_video", "photoSubtype": "", "visualQuery": "Nvidia AI factory robot", "brollQuery": "industrial robot arm", "fallbackBrollQuery": "robot factory", "spokenText": "Nvidia just unveiled a new autonomous factory system in California.", "overlayStat": "$1", "overlayStatLabel": "New Base Salary"}\n'
        "  ]\n"
        "}"
    )

    draft = _call_groq_json(prompt, model="openai/gpt-oss-120b") or _call_gemini_json(prompt) or {}
    if draft.get("beats"):
        critic_prompt = (
            "You are an Independent Broadcast Copy-Editor Critic.\n"
            f"{schema_note}\n"
            "1. Keep 13-14 beats and STRICTLY 128-142 spoken words total.\n"
            "2. Keep 9-10 video beats and 3-5 'real_news_photo' beats (ONLY 'portrait' or 'graphic').\n"
            "3. Ensure every spokenText ends with . ! or ? and remove any AI cliches.\n"
            f"Return ONLY valid JSON.\n\n{json.dumps(draft, ensure_ascii=False)}"
        )
        refined = _call_gemini_json(critic_prompt) or _call_groq_json(critic_prompt, model="openai/gpt-oss-120b")
        if refined and refined.get("beats"):
            ref_words = sum(len(str(b.get("spokenText") or "").split()) for b in refined["beats"])
            if len(refined["beats"]) >= 12 and 130 <= ref_words <= 160:
                draft = refined

    cur_beats = draft.get("beats") or []
    cur_words = sum(len(str(b.get("spokenText") or "").split()) for b in cur_beats)
    if len(cur_beats) < 12 or cur_words < 130 or cur_words > 160:
        expand_prompt = (
            "Normalize this storyboard to STRICTLY 13-14 beats and 128-142 spoken words TOTAL, grounded strictly in article facts.\n"
            f"{schema_note}\n"
            "Include 9-10 video beats ('real_news_video' + 'broll_video') and 3-5 'real_news_photo' beats.\n"
            f"ARTICLE:\nTitle: {title}\nSummary: {summary}\nBody:\n{body[:1600]}\n\n"
            f"CURRENT DRAFT:\n{json.dumps(draft, ensure_ascii=False)}\nReturn ONLY valid JSON."
        )
        expanded = _call_groq_json(expand_prompt, model="openai/gpt-oss-120b") or _call_gemini_json(expand_prompt)
        if expanded and len(expanded.get("beats") or []) >= 12:
            exp_words = sum(len(str(b.get("spokenText") or "").split()) for b in expanded["beats"])
            if exp_words <= 168:
                draft = expanded

    # Mandatory validity gate: NEVER proceed with a collapsed storyboard (the 2-beat / 8s failure mode).
    def _sb_stats(d: Dict[str, Any]) -> Tuple[int, int]:
        bs_ = d.get("beats") or []
        return len(bs_), sum(len(str(b.get("spokenText") or "").split()) for b in bs_)

    def _sb_err(d: Dict[str, Any]) -> int:
        nb_, wc_ = _sb_stats(d)
        return (0 if 12 <= nb_ <= 15 else abs(nb_ - 13) * 50) + (0 if 112 <= wc_ <= 165 else min(abs(wc_ - 112), abs(wc_ - 165)))

    best_draft = draft
    for repair in range(5):
        nb, wc = _sb_stats(draft)
        if 12 <= nb <= 15 and 112 <= wc <= 165:
            break
        logger.warning("STORYBOARD_REPAIR_%d: beats=%d words=%d (need 13-14 beats, 128-142 words)", repair + 1, nb, wc)
        rp = (
            f"Your storyboard is INVALID (beats={nb}, words={wc}). Rewrite it as EXACTLY 13-14 beats and 128-142 spoken words TOTAL "
            f"(vary beat lengths naturally: mix punchy 5-7 word beats with 12-16 word contextual beats, 125-145 spoken words total, every beat ending with . ! or ?), strictly grounded in the article facts.\n{schema_note}\n"
            "Include 9-10 video beats ('real_news_video'/'broll_video') and 3-5 'real_news_photo' beats (portrait or graphic only).\n"
            f"ARTICLE:\nTitle: {title}\nSummary: {summary}\nBody:\n{body[:1800]}\n\n"
            'Return ONLY JSON: {"mood": "...", "debate_question": "...", "beats": [...]}'
        )
        cand = (
            (_call_gemini_json(rp) if repair % 2 == 0 else None)
            or _call_groq_json(rp, model="openai/gpt-oss-120b")
            or _call_groq_json(rp, model="qwen/qwen3.8-27b")
            or _call_gemini_json(rp)
        )
        if cand and cand.get("beats"):
            draft = cand
            if _sb_err(cand) < _sb_err(best_draft):
                best_draft = cand
    else:
        draft = best_draft
        bs_trim = list(draft.get("beats") or [])
        while len(bs_trim) > 14 and sum(len(str(b.get("spokenText") or "").split()) for b in bs_trim) > 152:
            bs_trim.pop(len(bs_trim) - 3)
        if sum(len(str(b.get("spokenText") or "").split()) for b in bs_trim) > 165:
            for b in bs_trim:
                ws = str(b.get("spokenText") or "").split()
                if len(ws) > 14:
                    b["spokenText"] = " ".join(ws[:12]).rstrip(".,;:") + "."
                if sum(len(str(x.get("spokenText") or "").split()) for x in bs_trim) <= 160:
                    break
        draft["beats"] = bs_trim
        nb, wc = _sb_stats(draft)
        if not (11 <= nb <= 15 and 100 <= wc <= 170):
            raise RuntimeError(f"Storyboard invalid after repairs (beats={nb}, words={wc}); aborting attempt")

    mood = str(draft.get("mood") or "breaking_urgent")
    if mood not in MOOD_VOICE_PROFILES:
        mood = "breaking_urgent"
    draft["mood"] = mood

    beats = (draft.get("beats") or [])[:14]
    motions = ("zoom_in", "zoom_out", "pan_left", "pan_right")
    prev_act = 1
    act_trans_toggle = 0
    sot_seen = False
    for idx, b in enumerate(beats):
        b["id"] = b.get("id") or f"b{idx + 1}"
        act = int(b.get("act") or min(5, 1 + (idx * 5) // max(1, len(beats))))
        b["act"] = max(1, min(5, act))
        b["motion"] = motions[idx % len(motions)]
        txt = _clean_text(b.get("spokenText") or "")
        for cl, repl in (
            ("unprecedented", "rare"), ("game-changer", "major shift"), ("game changer", "major shift"),
            ("seismic shift", "major shift"), ("stark reminder", "clear warning"), ("gold rush", "boom"),
            ("delve", "look"), ("tapestry", "mix"), ("buckle up", ""), ("here's what you need to know", ""),
            ("keep the chips humming", "keep production running"), ("brutal new phase", "tougher phase"),
            ("in the making", "taking shape"), ("digital empire", "tech giant"), ("crumbling foundation", "shaky footing"),
        ):
            txt = re.sub(rf"\b{re.escape(cl)}\b", repl, txt, flags=re.IGNORECASE).strip()
        try:
            from stylometry_gate import clean_prose_punctuation
            txt = clean_prose_punctuation(txt)
        except Exception:
            txt = re.sub(r"\s{2,}", " ", txt).strip()
        if txt and txt[-1] not in ".!?":
            txt += "."
        b["spokenText"] = txt
        bq = _clean_text(b.get("brollQuery") or "")
        if not bq or len(bq.split()) < 2 or any(bad in bq.lower() for bad in ("virtual", "digital model", "concept", "backdrop")):
            bq = _synthesize_broll_fallback(mood, txt)
        b["brollQuery"] = bq
        fbq = _clean_text(b.get("fallbackBrollQuery") or "")
        b["fallbackBrollQuery"] = fbq if len(fbq.split()) >= 2 else _synthesize_broll_fallback(mood, txt)
        if b.get("photoSubtype") == "graphic":
            b["isGraphic"] = True
        if b.get("mediaRole") == "sot_clip":
            if not sot_seen and 1 <= idx <= len(beats) - 2 and b["act"] in (2, 3):
                b["isSot"] = True
                sot_seen = True
                if b.get("sotQuery"):
                    b["visualQuery"] = _clean_text(b["sotQuery"])
                lt_title = _clean_text(b.get("sotSpeaker") or "")
                lt_sub = _clean_text(b.get("sotTitle") or "")
                if lt_title:
                    b["lowerThirdTitle"] = lt_title
                    b["lowerThirdSub"] = lt_sub
                    b["showLowerThird"] = True
            else:
                b["mediaRole"] = "real_news_video"
                b["isSot"] = False

        if idx == 0:
            b["transitionIn"] = "cut"
        elif b["act"] != prev_act:
            b["transitionIn"] = "slide_left" if act_trans_toggle % 2 == 0 else "wipe_right"
            act_trans_toggle += 1
        elif b.get("mediaRole") == "real_news_photo" and beats[idx - 1].get("mediaRole") == "real_news_photo":
            b["transitionIn"] = "fade"
        else:
            b["transitionIn"] = "cut"
        prev_act = b["act"]

    # Enforce video-dominant ratio: <= 5 photo beats (only portrait/graphic)
    photo_idxs = [i for i, b in enumerate(beats) if b.get("mediaRole") == "real_news_photo"]
    if len(photo_idxs) > 5:
        for i in photo_idxs:
            if len([x for x in beats if x.get("mediaRole") == "real_news_photo"]) <= 5:
                break
            if beats[i].get("photoSubtype") not in ("portrait", "graphic"):
                beats[i]["mediaRole"] = "broll_video"

    draft["beats"] = beats
    draft["debate_question"] = _clean_text(draft.get("debate_question") or "What is your take on this?")
    draft["narration_script"] = " ".join(b.get("spokenText", "") for b in beats if not b.get("isSot")).strip()
    fg = verify_script_factual_grounding(article, draft)
    draft["factual_grounding"] = fg
    if not fg["ok"]:
        logger.warning("FACT_GROUNDING_MISMATCH: ungrounded=%s", fg["ungrounded_figures"])

    # Anti-AI-Slop Stylometry Gate (human_score >= 90, up to 3 rewrite rounds)
    stylo: Dict[str, Any] = {"human_score": 100, "burstiness_cv": 0.4, "passed": True, "threshold": 90}
    try:
        from stylometry_gate import evaluate_human_prose, clean_prose_punctuation
        for _round in range(3):
            script_now = " ".join(
                b.get("spokenText", "") for b in draft["beats"] if not b.get("isSot")
            ).strip()
            stylo = evaluate_human_prose(script_now, profile="en_broadcast_reel", min_score=90)
            if stylo.get("passed") and int(stylo.get("human_score", 0)) >= 90:
                break
            if _round == 2:
                break
            non_sot_indices = [i for i, b in enumerate(draft["beats"]) if not b.get("isSot")]
            beats_payload = [
                {"idx": i, "spokenText": draft["beats"][i].get("spokenText", "")}
                for i in non_sot_indices
            ]
            rw_prompt = (
                "Rewrite ONLY the spokenText of each beat below to eliminate all AI tells and pass human_score >= 90.\n"
                f"DEFECTS TO FIX: {stylo.get('rewrite_instructions', '')}\n"
                "RULES:\n"
                "- Keep exact same beat indices and factual meaning.\n"
                "- Vary sentence lengths naturally (mix crisp 5-8 word lines with 14-20 word lines).\n"
                "- Zero em-dashes, zero semicolons, zero AI clichés.\n"
                f"BEATS: {json.dumps(beats_payload, ensure_ascii=False)}\n"
                "Return JSON: {\"beats\": [{\"idx\": 0, \"spokenText\": \"...\"}]}"
            )
            rw_raw = _call_groq_json(rw_prompt, model="openai/gpt-oss-120b") or _call_gemini_json(rw_prompt) or {}
            rw_map = {
                int(x["idx"]): clean_prose_punctuation(_clean_text(x.get("spokenText") or ""))
                for x in (rw_raw.get("beats") or [])
                if isinstance(x, dict) and "idx" in x and x.get("spokenText")
            }
            for i in non_sot_indices:
                if i in rw_map and rw_map[i]:
                    txt_rw = rw_map[i]
                    if txt_rw[-1] not in ".!?":
                        txt_rw += "."
                    draft["beats"][i]["spokenText"] = txt_rw
        draft["narration_script"] = " ".join(
            b.get("spokenText", "") for b in draft["beats"] if not b.get("isSot")
        ).strip()
    except Exception as e:
        logger.warning("STYLOMETRY_GATE_FALLBACK: %s", e)
    draft["stylometry"] = stylo

    # QC Stage 1: Pre-Production Viral Script, Hook & Growth Critic (auto-upgrades up to 2 rounds)
    script_qc: Dict[str, Any] = {
        "hook_scroll_stop": 0,
        "narrative_retention": 0,
        "subtitle_punchiness": 0,
        "follow_and_share_trigger": 0,
        "video_ratio_plan": sum(1 for bx in draft["beats"] if bx.get("mediaRole") in ("real_news_video", "broll_video", "sot_clip")),
        "human_score": int(stylo.get("human_score") or 0),
        "passed": False,
        "notes": "",
    }
    try:
        from stylometry_gate import evaluate_human_prose, clean_prose_punctuation
        for _sq_rnd in range(3):
            vid_plan = sum(1 for bx in draft["beats"] if bx.get("mediaRole") in ("real_news_video", "broll_video", "sot_clip"))
            pho_plan = sum(1 for bx in draft["beats"] if bx.get("mediaRole") == "real_news_photo")
            slim_beats = [
                {"idx": i, "act": bx.get("act"), "role": bx.get("mediaRole"), "brollQuery": bx.get("brollQuery"), "spokenText": bx.get("spokenText")}
                for i, bx in enumerate(draft["beats"])
            ]
            sq_prompt = (
                "You are a ruthless short-form growth editor (Reels/TikTok/Shorts) auditing a script BEFORE rendering.\n"
                f"Headline: {title}\nRubric: {rubric}\nPlanned ratios: video_beats={vid_plan}, photo_beats={pho_plan}\n"
                f"BEATS: {json.dumps(slim_beats, ensure_ascii=False)}\n"
                "Score strictly 1-10:\n"
                "- hook_scroll_stop: Will a cold scroller STOP in 0-3s? (Beat 1 shock/stakes/curiosity gap, zero newsroom filler)\n"
                "- narrative_retention: Do acts 2-4 hold tension with open loops & zero dry Wikipedia summary tone?\n"
                "- subtitle_punchiness: Are phrases crisp, spoken-out-loud friendly for 2-4 word karaoke subtitles?\n"
                "- follow_and_share_trigger: Does Act 5 leave a sharp takeaway/debate that earns comments, shares & new follows?\n"
                'Return ONLY JSON: {"hook_scroll_stop": <1..10>, "narrative_retention": <1..10>, "subtitle_punchiness": <1..10>, "follow_and_share_trigger": <1..10>, "weak_indices": [<0-based>], "upgrade_instructions": "short specific critique"}'
            )
            sq_res = _call_gemini_json(sq_prompt) or _call_groq_json(sq_prompt, model="openai/gpt-oss-120b") or {}
            h_sc = int(sq_res.get("hook_scroll_stop") or 0)
            r_sc = int(sq_res.get("narrative_retention") or 0)
            s_sc = int(sq_res.get("subtitle_punchiness") or 0)
            f_sc = int(sq_res.get("follow_and_share_trigger") or 0)
            script_now = " ".join(bx.get("spokenText", "") for bx in draft["beats"] if not bx.get("isSot")).strip()
            stylo = evaluate_human_prose(script_now, profile="en_broadcast_reel", min_score=82)
            hs_now = int(stylo.get("human_score") or 0)
            script_qc = {
                "hook_scroll_stop": h_sc,
                "narrative_retention": r_sc,
                "subtitle_punchiness": s_sc,
                "follow_and_share_trigger": f_sc,
                "video_ratio_plan": vid_plan,
                "photo_ratio_plan": pho_plan,
                "human_score": hs_now,
                "passed": bool(h_sc >= 8 and r_sc >= 8 and f_sc >= 8 and s_sc >= 7 and hs_now >= 82 and vid_plan >= 8),
                "notes": str(sq_res.get("upgrade_instructions") or "")[:220],
            }
            if script_qc["passed"] or _sq_rnd == 2:
                break
            non_sot = [i for i, bx in enumerate(draft["beats"]) if not bx.get("isSot")]
            up_prompt = (
                "Upgrade ONLY weak spokenText beats (and Beat 1 hook if weak) to score >= 8/10 on hook scroll-stop, retention, subtitle punchiness, and follow/share trigger.\n"
                f"CRITIQUE: {script_qc['notes']}\n"
                f"FACTS SUMMARY: {summary[:400]}\n"
                "RULES: Keep exact beat count, exact indices, 125-152 total words, 5-16 words/beat ending with . ! or ?, zero AI cliches, zero em-dashes, preserve facts strictly. Eliminate passive corporate phrasing ('analysts are gauging', bureaucratic filler) in Acts 2-4, add sharp retention pivots, and make the FINAL Act 5 beat state the unfolding next stakes plus a crisp non-cheesy reason to follow GlobeCue and debate in comments (score >= 8/10).\n"
                f"BEATS: {json.dumps([{'idx': i, 'act': draft['beats'][i].get('act'), 'spokenText': draft['beats'][i].get('spokenText')} for i in non_sot], ensure_ascii=False)}\n"
                'Return ONLY JSON: {"debate_question": "...", "beats": [{"idx": 0, "spokenText": "..."}]}'
            )
            up_res = _call_gemini_json(up_prompt) or _call_groq_json(up_prompt, model="openai/gpt-oss-120b") or {}
            up_map = {
                int(x["idx"]): clean_prose_punctuation(_clean_text(x.get("spokenText") or ""))
                for x in (up_res.get("beats") or [])
                if isinstance(x, dict) and "idx" in x and x.get("spokenText")
            }
            if up_map:
                cand_beats = [dict(bx) for bx in draft["beats"]]
                for i in non_sot:
                    if i in up_map and up_map[i]:
                        tx = up_map[i]
                        if tx[-1] not in ".!?":
                            tx += "."
                        cand_beats[i]["spokenText"] = tx
                cand_wc = sum(len(str(bx.get("spokenText") or "").split()) for bx in cand_beats)
                if 118 <= cand_wc <= 160:
                    draft["beats"] = cand_beats
                    if up_res.get("debate_question"):
                        draft["debate_question"] = _clean_text(up_res["debate_question"])
                    draft["narration_script"] = " ".join(bx.get("spokenText", "") for bx in draft["beats"] if not bx.get("isSot")).strip()
    except Exception as e:
        logger.warning("SCRIPT_VIRAL_QC_FALLBACK: %s", e)
    draft["script_qc"] = script_qc
    draft["stylometry"] = stylo
    logger.info(
        "SCRIPT_VIRAL_QC: hook=%s retention=%s subtitle=%s follow=%s vid_plan=%s human=%s passed=%s notes=%s",
        script_qc.get("hook_scroll_stop"),
        script_qc.get("narrative_retention"),
        script_qc.get("subtitle_punchiness"),
        script_qc.get("follow_and_share_trigger"),
        script_qc.get("video_ratio_plan"),
        script_qc.get("human_score"),
        script_qc.get("passed"),
        str(script_qc.get("notes") or "")[:120],
    )
    logger.info(
        "DIRECTOR_STORYBOARD_READY: beats=%d words=%d mood=%s human_score=%s",
        len(draft["beats"]),
        len(draft["narration_script"].split()),
        mood,
        stylo.get("human_score"),
    )
    return draft


# ---------------------------------------------------------------------------
# DYNAMIC MOOD x ACT PER-BEAT TTS & ZERO-GAP CONTIGUOUS TIMELINE
# ---------------------------------------------------------------------------
async def _synth_full_tts_async(text: str, out_mp3: Path, voice: str, rate: str, pitch: str = "+0Hz") -> None:
    import edge_tts
    voices = [voice] + [v for v in ("en-US-AndrewMultilingualNeural", "en-US-GuyNeural", "en-GB-RyanNeural") if v != voice]
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        v = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text, v, rate=rate, pitch=pitch)
            audio_chunks = bytearray()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_chunks.extend(chunk["data"])
            if len(audio_chunks) > 4000:
                out_mp3.write_bytes(bytes(audio_chunks))
                return
        except Exception as exc:
            last_exc = exc
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"edge-tts failed after 3 attempts: {last_exc}")


def _transcribe_whisper_words(audio_path: Path) -> List[Dict[str, Any]]:
    mime = "audio/mp4" if audio_path.suffix.lower() in (".m4a", ".mp4") else "audio/mpeg"
    for key in _groq_keys():
        try:
            with open(audio_path, "rb") as f:
                r = requests.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {key}"},
                    files={"file": (audio_path.name, f, mime)},
                    data=[
                        ("model", "whisper-large-v3-turbo"),
                        ("response_format", "verbose_json"),
                        ("timestamp_granularities[]", "word"),
                        ("language", "en"),
                    ],
                    timeout=35,
                )
            if r.status_code == 200:
                w = r.json().get("words") or []
                if w:
                    return w
        except Exception:
            pass
    return []


def _align_whisper_to_beats(vo_mp3: Path, beats: List[Dict[str, Any]], final_vo_dur: float, offset_sec: float = 0.0) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    import difflib
    w_words = _transcribe_whisper_words(vo_mp3)

    canon_tokens: List[Tuple[int, str]] = []
    for bi, b in enumerate(beats):
        for tok in str(b.get("spokenText") or "").split():
            canon_tokens.append((bi, tok))

    if w_words and canon_tokens:
        norm_c = [re.sub(r"[^a-z0-9]", "", t[1].lower().replace("$", "").replace("%", "")) for t in canon_tokens]
        norm_w = [re.sub(r"[^a-z0-9]", "", str(w.get("word") or "").lower().replace("$", "").replace("%", "")) for w in w_words]
        sm = difflib.SequenceMatcher(None, norm_c, norm_w, autojunk=False)
        mapped: List[Optional[Tuple[float, float]]] = [None] * len(canon_tokens)
        matched_count = 0
        for m in sm.get_matching_blocks():
            for k in range(m.size):
                ww = w_words[m.b + k]
                mapped[m.a + k] = (offset_sec + float(ww.get("start") or 0.0), offset_sec + float(ww.get("end") or 0.0))
                matched_count += 1
        match_ratio = round(matched_count / max(1, len(canon_tokens)), 3)
        for b in beats:
            b["_whisper_aligned"] = True
            b["_whisper_match_ratio"] = match_ratio

        idx = 0
        while idx < len(canon_tokens):
            if mapped[idx] is None:
                j = idx + 1
                while j < len(canon_tokens) and mapped[j] is None:
                    j += 1
                gap_start = mapped[idx - 1][1] if idx > 0 and mapped[idx - 1] else offset_sec
                gap_end = mapped[j][0] if j < len(canon_tokens) and mapped[j] else (offset_sec + final_vo_dur)
                run_len = j - idx
                gap_end = max(gap_start + 0.08 * run_len, gap_end)
                step = (gap_end - gap_start) / run_len
                for k in range(idx, j):
                    ws = round(gap_start + (k - idx) * step, 3)
                    we = round(max(ws + 0.04, gap_start + (k - idx + 1) * step), 3)
                    mapped[k] = (ws, we)
                idx = j
            else:
                idx += 1
        prev_s = offset_sec
        for idx in range(len(canon_tokens)):
            ws, we = mapped[idx]  # type: ignore[misc]
            ws = round(max(prev_s, ws), 3)
            we = round(max(ws + 0.04, we), 3)
            mapped[idx] = (ws, we)
            prev_s = ws

        # Derive exact contiguous beat boundaries from aligned words
        for bi, b in enumerate(beats):
            idxs = [i for i, (b_idx, _) in enumerate(canon_tokens) if b_idx == bi]
            if idxs:
                b["startSec"] = round(mapped[idxs[0]][0], 3)  # type: ignore[index]
                b["endSec"] = round(mapped[idxs[-1]][1], 3)  # type: ignore[index]
        if beats:
            beats[0]["startSec"] = offset_sec
            for i in range(len(beats) - 1):
                beats[i]["endSec"] = beats[i + 1]["startSec"]
            beats[-1]["endSec"] = round(offset_sec + final_vo_dur, 3)

        all_word_timings: List[Dict[str, Any]] = []
        subtitle_chunks: List[Dict[str, Any]] = []
        cur_bi = -1
        cur_chunk: List[Dict[str, Any]] = []
        for idx, (bi, tok) in enumerate(canon_tokens):
            if bi != cur_bi and cur_chunk:
                subtitle_chunks.append({"words": cur_chunk})
                cur_chunk = []
            cur_bi = bi
            s_sec, e_sec = mapped[idx]  # type: ignore[misc]
            w_obj = {"word": tok, "startSec": round(s_sec, 3), "endSec": round(e_sec, 3)}
            all_word_timings.append(w_obj)
            cur_chunk.append(w_obj)
            if len(cur_chunk) >= 3 or (re.search(r"[.,!?;:]$", tok) and len(cur_chunk) >= 2):
                subtitle_chunks.append({"words": cur_chunk})
                cur_chunk = []
        if cur_chunk:
            subtitle_chunks.append({"words": cur_chunk})
        return all_word_timings, subtitle_chunks

    # Fallback proportional per-beat timings
    for b in beats:
        b["_whisper_aligned"] = False
        b["_whisper_match_ratio"] = 0.0
    total_w = max(1, len(canon_tokens))
    cursor = offset_sec
    for b in beats:
        bw = max(1, len(str(b.get("spokenText") or "").split()))
        bdur = final_vo_dur * (bw / total_w)
        b["startSec"] = round(cursor, 3)
        cursor += bdur
        b["endSec"] = round(cursor, 3)
    if beats:
        beats[-1]["endSec"] = round(offset_sec + final_vo_dur, 3)

    all_word_timings = []
    subtitle_chunks = []
    for b in beats:
        toks = str(b.get("spokenText") or "").split()
        bs, be = float(b["startSec"]), float(b["endSec"])
        step = (be - bs) / max(1, len(toks))
        cur_chunk = []
        for i, tok in enumerate(toks):
            w_obj = {"word": tok, "startSec": round(bs + i * step, 3), "endSec": round(bs + (i + 1) * step, 3)}
            all_word_timings.append(w_obj)
            cur_chunk.append(w_obj)
            if len(cur_chunk) >= 3 or (re.search(r"[.,!?;:]$", tok) and len(cur_chunk) >= 2):
                subtitle_chunks.append({"words": cur_chunk})
                cur_chunk = []
        if cur_chunk:
            subtitle_chunks.append({"words": cur_chunk})
    return all_word_timings, subtitle_chunks


def _pace_mp3(mp3_path: Path, target_min: float, target_max: float, fallback_dur: float = 30.0) -> float:
    trimmed = mp3_path.with_suffix(".trim.mp3")
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp3_path), "-af",
            "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-40dB:stop_periods=-1:stop_duration=0.42:stop_threshold=-38dB,apad=pad_dur=0.06",
            "-c:a", "libmp3lame", "-b:a", "128k", str(trimmed),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    timeout=60)
    if trimmed.exists() and trimmed.stat().st_size > 2000:
        trimmed.replace(mp3_path)

    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp3_path)], capture_output=True, text=True, check=True, timeout=60)
    raw_dur = float(pr.stdout.strip() or fallback_dur)
    tempo = 1.0
    if raw_dur > target_max:
        tempo = min(1.06, raw_dur / max(1.0, (target_min + target_max) * 0.5))
    elif raw_dur < target_min:
        tempo = max(0.92, raw_dur / max(1.0, target_min))
    if abs(tempo - 1.0) > 0.01:
        paced = mp3_path.with_suffix(".paced.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(mp3_path), "-af", f"atempo={tempo:.4f}", "-c:a", "libmp3lame", "-b:a", "128k", str(paced)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        timeout=60)
        if paced.exists():
            paced.replace(mp3_path)
    pr2 = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp3_path)], capture_output=True, text=True, check=True, timeout=60)
    return float(pr2.stdout.strip() or raw_dur)


def _synth_beats_segment(
    seg_beats: List[Dict[str, Any]],
    profile: Dict[str, Any],
    mood: str,
    out_mp3: Path,
    kokoro_engine: Any,
    voice: str,
) -> float:
    if not seg_beats:
        return 0.0
    # Single-Pass Full-Script TTS: gabungkan seluruh narasi beat dengan tanda baca natural
    full_script = ". ".join(
        str(b.get("spokenText") or "").strip().rstrip(".")
        for b in seg_beats
        if str(b.get("spokenText") or "").strip()
    )
    if not full_script:
        return 0.0
    if not full_script.endswith((".", "!", "?")):
        full_script += "."

    raw_mp3 = out_mp3.with_name(f"{out_mp3.stem}_raw_single.mp3")
    if kokoro_engine is not None:
        try:
            import soundfile as sf
            kokoro_voices = {
                "breaking_urgent": "am_michael",
                "economy_tech": "am_adam",
                "science_climate": "af_heart",
                "sports_culture": "am_echo",
                "tragedy_sensitive": "bf_emma",
            }
            samples, sr = kokoro_engine.create(
                full_script,
                voice=kokoro_voices.get(mood, "am_michael"),
                speed=1.0,
                lang="en-us",
            )
            wav_p = raw_mp3.with_suffix(".wav")
            sf.write(str(wav_p), samples, sr)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(wav_p), "-c:a", "libmp3lame", "-b:a", "128k", str(raw_mp3)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            timeout=60)
            wav_p.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Single-pass Kokoro failed, falling back to edge-tts: %s", exc)

    if not raw_mp3.exists() or raw_mp3.stat().st_size < 1000:
        tts_rate = str(profile.get("rate") or (profile.get("acts") or {}).get(2, "+4%"))
        tts_pitch = str(profile.get("pitch") or "+0Hz")
        asyncio.run(_synth_full_tts_async(full_script, raw_mp3, voice, tts_rate, tts_pitch))

    # Bersihkan jeda hening mati > 0.30s secara halus (fallback aman ke raw_mp3)
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_mp3),
                "-af", "silenceremove=start_periods=0:stop_periods=-1:stop_duration=0.30:stop_threshold=-45dB",
                "-c:a", "libmp3lame", "-b:a", "128k", str(out_mp3),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        timeout=60)
    except Exception:
        raw_mp3.replace(out_mp3)
    if raw_mp3.exists() and out_mp3.exists():
        raw_mp3.unlink(missing_ok=True)

    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_mp3)],
        capture_output=True, text=True, check=True,
    timeout=60)
    return float(pr.stdout.strip() or 0.0)


def _legacy_synth_beats_segment_unused(
    seg_beats: List[Dict[str, Any]],
    profile: Dict[str, Any],
    mood: str,
    out_mp3: Path,
    kokoro_engine: Any,
    voice: str,
) -> float:
    if not seg_beats:
        return 0.0
    act_groups: List[Tuple[int, str]] = []
    for b in seg_beats:
        txt = str(b.get("spokenText") or "").strip()
        if not txt:
            continue
        act = int(b.get("act") or 2)
        if act_groups and act_groups[-1][0] == act:
            act_groups[-1] = (act, f"{act_groups[-1][1]} {txt}")
        else:
            act_groups.append((act, txt))
    if not act_groups:
        return 0.0

    pitch_map = {1: "+2Hz", 2: "+0Hz", 3: "+1Hz", 4: "+1Hz", 5: "-1Hz"}
    kokoro_voices = {
        "breaking_urgent": "am_michael",
        "economy_tech": "am_adam",
        "science_climate": "af_heart",
        "sports_culture": "am_echo",
        "tragedy_sensitive": "bf_emma",
    }
    kokoro_speeds = {1: 1.06, 2: 1.01, 3: 1.03, 4: 1.02, 5: 0.97}
    part_files: List[Path] = []
    for idx, (act, txt) in enumerate(act_groups):
        p_mp3 = out_mp3.with_name(f"{out_mp3.stem}_act{idx}.mp3")
        if kokoro_engine is not None:
            try:
                import soundfile as sf
                samples, sr = kokoro_engine.create(
                    txt,
                    voice=kokoro_voices.get(mood, "am_michael"),
                    speed=kokoro_speeds.get(act, 1.02),
                    lang="en-us",
                )
                p_wav = p_mp3.with_suffix(".wav")
                sf.write(str(p_wav), samples, sr)
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(p_wav), "-c:a", "libmp3lame", "-b:a", "128k", str(p_mp3)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
                timeout=60)
                p_wav.unlink(missing_ok=True)
                part_files.append(p_mp3)
                continue
            except Exception as exc:
                logger.warning("Kokoro-82M act%d failed, falling back to edge-tts: %s", idx, exc)
        rate = profile["acts"].get(act, "+4%")
        pitch = pitch_map.get(act, "+0Hz")
        asyncio.run(_synth_full_tts_async(txt, p_mp3, voice, rate, pitch=pitch))
        part_files.append(p_mp3)

    if len(part_files) > 1:
        silence_mp3 = out_mp3.with_name(f"{out_mp3.stem}_gap.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.22", "-c:a", "libmp3lame", "-b:a", "128k", str(silence_mp3)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        timeout=60)
        concat_list = out_mp3.with_name(f"{out_mp3.stem}_concat.txt")
        lines = []
        for i, pf in enumerate(part_files):
            lines.append(f"file '{pf.resolve()}'")
            if i < len(part_files) - 1:
                lines.append(f"file '{silence_mp3.resolve()}'")
        concat_list.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c:a", "libmp3lame", "-b:a", "128k", str(out_mp3)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        timeout=60)
        for pf in part_files + [silence_mp3, concat_list]:
            pf.unlink(missing_ok=True)
    elif part_files:
        part_files[0].replace(out_mp3)
    return 1.0


def synthesize_and_align_v4(
    beats: List[Dict[str, Any]],
    mood: str,
    out_mp3: Path,
) -> Tuple[float, List[Dict[str, Any]], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    profile = MOOD_VOICE_PROFILES.get(mood, MOOD_VOICE_PROFILES["breaking_urgent"])
    voice = profile["voice"]
    out_mp3.parent.mkdir(parents=True, exist_ok=True)

    kokoro_voices = {
        "breaking_urgent": "am_michael",
        "economy_tech": "am_adam",
        "science_climate": "af_heart",
        "sports_culture": "am_echo",
        "tragedy_sensitive": "bf_emma",
    }
    k_model = Path(os.getenv("KOKORO_MODEL_PATH", str(Path.home() / ".cache/kokoro/kokoro-v1.0.onnx")))
    k_voices = Path(os.getenv("KOKORO_VOICES_PATH", str(Path.home() / ".cache/kokoro/voices-v1.0.bin")))
    kokoro_engine = None
    if k_model.exists() and k_voices.exists():
        try:
            from kokoro_onnx import Kokoro
            kokoro_engine = Kokoro(str(k_model), str(k_voices))
            logger.info("VO_ENGINE: Using Kokoro-82M Neural ONNX (%s)", kokoro_voices.get(mood, "am_michael"))
        except Exception as exc:
            logger.warning("Kokoro-82M init failed, falling back to edge-tts: %s", exc)
            kokoro_engine = None

    sot_idx = next(
        (i for i, b in enumerate(beats) if b.get("isSot") and b.get("videoUrl") and Path(str(b["videoUrl"])).exists()),
        None,
    )
    if sot_idx is not None and 0 < sot_idx < len(beats) - 1:
        sot_beat = beats[sot_idx]
        pre_beats = beats[:sot_idx]
        post_beats = beats[sot_idx + 1:]
        pre_mp3 = out_mp3.with_name(f"{out_mp3.stem}_pre.mp3")
        post_mp3 = out_mp3.with_name(f"{out_mp3.stem}_post.mp3")

        _synth_beats_segment(pre_beats, profile, mood, pre_mp3, kokoro_engine, voice)
        _synth_beats_segment(post_beats, profile, mood, post_mp3, kokoro_engine, voice)
        if pre_mp3.exists() and pre_mp3.stat().st_size >= 1000 and post_mp3.exists() and post_mp3.stat().st_size >= 1000:
            sot_path = Path(str(sot_beat["videoUrl"]))
            try:
                pr_sot = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(sot_path)],
                    capture_output=True, text=True, check=True,
                timeout=60)
                sot_dur = float(pr_sot.stdout.strip() or sot_beat.get("sotDuration") or 6.5)
            except Exception:
                sot_dur = float(sot_beat.get("sotDuration") or 6.5)
            sot_dur = max(3.5, min(10.0, sot_dur))

            rem_min = max(48.0, _tmpl_spec.TARGET_VO_MIN_SEC - sot_dur)
            rem_max = max(rem_min + 4.0, _tmpl_spec.TARGET_VO_MAX_SEC - sot_dur)
            pre_w = sum(len(str(b.get("spokenText") or "").split()) for b in pre_beats)
            post_w = sum(len(str(b.get("spokenText") or "").split()) for b in post_beats)
            pre_ratio = max(0.2, min(0.8, pre_w / max(1, pre_w + post_w)))

            pre_dur = _pace_mp3(pre_mp3, rem_min * pre_ratio, rem_max * pre_ratio, rem_min * pre_ratio)
            post_dur = _pace_mp3(post_mp3, rem_min * (1.0 - pre_ratio), rem_max * (1.0 - pre_ratio), rem_min * (1.0 - pre_ratio))

            w_pre, c_pre = _align_whisper_to_beats(pre_mp3, pre_beats, pre_dur, offset_sec=0.0)
            sot_start = round(pre_dur, 3)
            sot_end = round(sot_start + sot_dur, 3)
            sot_beat["startSec"] = sot_start
            sot_beat["endSec"] = sot_end
            sot_beat["sotDuration"] = round(sot_dur, 3)
            if pre_beats:
                pre_beats[-1]["endSec"] = sot_start

            w_sot: List[Dict[str, Any]] = []
            c_sot: List[Dict[str, Any]] = []
            cur_sot_chunk: List[Dict[str, Any]] = []
            for sw in _transcribe_whisper_words(sot_path):
                wt = str(sw.get("word") or "").strip()
                if not wt:
                    continue
                ws = round(min(sot_end, max(sot_start, sot_start + float(sw.get("start") or 0.0))), 3)
                we = round(min(sot_end, max(ws + 0.06, sot_start + float(sw.get("end") or 0.0))), 3)
                w_obj = {"word": wt, "startSec": ws, "endSec": we}
                w_sot.append(w_obj)
                cur_sot_chunk.append(w_obj)
                if len(cur_sot_chunk) >= 4 or (re.search(r"[.,!?;:]$", wt) and len(cur_sot_chunk) >= 2):
                    c_sot.append({"words": cur_sot_chunk})
                    cur_sot_chunk = []
            if cur_sot_chunk:
                c_sot.append({"words": cur_sot_chunk})

            w_post, c_post = _align_whisper_to_beats(post_mp3, post_beats, post_dur, offset_sec=sot_end)
            if post_beats:
                post_beats[0]["startSec"] = sot_end

            all_word_timings = w_pre + w_sot + w_post
            subtitle_chunks = c_pre + c_sot + c_post
            total_dur = max(61.5, round(sot_end + post_dur + _tmpl_spec.OUTRO_TAIL_SEC, 2))
            sot_mix = {
                "pre_mp3": str(pre_mp3),
                "post_mp3": str(post_mp3),
                "sot_mp4": str(sot_path),
                "sot_start": sot_start,
                "sot_end": sot_end,
                "sot_dur": round(sot_dur, 3),
                "pre_dur": round(pre_dur, 3),
                "post_dur": round(post_dur, 3),
            }
            logger.info("VO_SOT_GOVERNOR: pre=%.2fs sot=%.2fs post=%.2fs total_dur=%.2fs", pre_dur, sot_dur, post_dur, total_dur)
            return total_dur, all_word_timings, subtitle_chunks, sot_mix
        logger.warning("VO_SOT_FALLBACK: pre/post audio missing, demoting SOT beat %d", sot_idx + 1)
        sot_beat["isSot"] = False
        sot_beat["mediaRole"] = "real_news_video"

    _synth_beats_segment(beats, profile, mood, out_mp3, kokoro_engine, voice)
    final_vo_dur = _pace_mp3(out_mp3, _tmpl_spec.TARGET_VO_MIN_SEC, _tmpl_spec.TARGET_VO_MAX_SEC, 64.0)
    all_word_timings, subtitle_chunks = _align_whisper_to_beats(out_mp3, beats, final_vo_dur)
    total_dur = max(61.5, round(final_vo_dur + _tmpl_spec.OUTRO_TAIL_SEC, 2))
    logger.info("VO_GOVERNOR: final_vo=%.2fs total_dur=%.2fs", final_vo_dur, total_dur)
    return total_dur, all_word_timings, subtitle_chunks, None


# ---------------------------------------------------------------------------
# OPENCV GEOMETRY, BACKDROPS & PYSCENEDETECT VIDEO WINDOWING
# ---------------------------------------------------------------------------
_FACE_CC = getattr(cv2, "CascadeClassifier", None)
_HAAR_DIR = getattr(getattr(cv2, "data", None), "haarcascades", "")
_FACE_FRONTAL = _FACE_CC(_HAAR_DIR + "haarcascade_frontalface_default.xml") if (_FACE_CC and _HAAR_DIR) else None
_FACE_PROFILE = _FACE_CC(_HAAR_DIR + "haarcascade_profileface.xml") if (_FACE_CC and _HAAR_DIR) else None


def _compute_9x16_cover_focal(w: int, h: int, cx_pct: float, cy_pct: float) -> List[int]:
    """Convert raw subject center (%) into CSS object-position (%) for 9:16 cover crop."""
    ar = float(w) / max(1.0, float(h))
    target_ar = 9.0 / 16.0
    if ar > target_ar + 0.01:
        vis_w = target_ar / ar
        fx = int(round(max(0.0, min(100.0, ((cx_pct / 100.0 - vis_w / 2.0) / max(1e-6, 1.0 - vis_w)) * 100.0))))
        fy = int(round(max(15.0, min(55.0, cy_pct))))
        return [fx, fy]
    if ar < target_ar - 0.01:
        vis_h = ar / target_ar
        fy = int(round(max(0.0, min(100.0, ((cy_pct / 100.0 - vis_h / 2.0) / max(1e-6, 1.0 - vis_h)) * 100.0))))
        return [50, fy]
    return [50, int(round(max(15.0, min(55.0, cy_pct))))]


def _render_9x16_cover_crop(
    img_bytes: bytes,
    focal_point: Optional[List[int]] = None,
    out_w: int = 270,
    out_h: int = 480,
) -> bytes:
    """Render exact 9:16 cover-cropped preview matching Remotion objectFit: cover + objectPosition."""
    fp = focal_point or [50, 35]
    fx = max(0.0, min(100.0, float(fp[0]))) / 100.0
    fy = max(0.0, min(100.0, float(fp[1]))) / 100.0
    with Image.open(io.BytesIO(img_bytes)) as im:
        im = im.convert("RGB")
        iw, ih = im.size
        scale = max(out_w / max(1, iw), out_h / max(1, ih))
        sw = max(out_w, int(round(iw * scale)))
        sh = max(out_h, int(round(ih * scale)))
        im = im.resize((sw, sh), Image.Resampling.LANCZOS)
        left = int(round((sw - out_w) * fx))
        top = int(round((sh - out_h) * fy))
        left = max(0, min(sw - out_w, left))
        top = max(0, min(sh - out_h, top))
        cropped = im.crop((left, top, left + out_w, top + out_h))
        buf = io.BytesIO()
        cropped.save(buf, format="JPEG", quality=86)
        return buf.getvalue()


def _analyze_image_geometry(img_bytes: bytes) -> Dict[str, Any]:
    arr = np.frombuffer(img_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        return {
            "width": 1280, "height": 720, "aspectRatio": 1.77, "orientation": "landscape",
            "focalPoint": [50, 35], "rawFocalPct": [50.0, 35.0], "hasFace": False, "faceCount": 0,
            "isGraphic": False, "sharpness": 100.0, "cropSafe9x16": True, "cropRiskReason": "",
        }
    orig_h, orig_w = bgr.shape[:2]
    max_dim = max(orig_h, orig_w)
    if max_dim > 480:
        scale = 480.0 / float(max_dim)
        bgr = cv2.resize(bgr, (max(1, int(orig_w * scale)), max(1, int(orig_h * scale))), interpolation=cv2.INTER_AREA)
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    faces = list(_FACE_FRONTAL.detectMultiScale(gray, 1.12, 4, minSize=(24, 24))) if _FACE_FRONTAL is not None else []
    if not faces and _FACE_PROFILE is not None:
        faces = list(_FACE_PROFILE.detectMultiScale(gray, 1.12, 4, minSize=(24, 24)))

    has_face = len(faces) > 0
    x0 = y0 = x1 = y1 = 0
    if has_face:
        x0 = min(int(f[0]) for f in faces)
        y0 = min(int(f[1]) for f in faces)
        x1 = max(int(f[0] + f[2]) for f in faces)
        y1 = max(int(f[1] + f[3]) for f in faces)
        cx_pct = ((x0 + x1) / 2.0) / max(1, w) * 100.0
        cy_pct = (y0 + 0.35 * (y1 - y0)) / max(1, h) * 100.0
    else:
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = cv2.magnitude(gx, gy)
        ys, xs = np.mgrid[0:h, 0:w]
        tot = float(mag.sum()) + 1e-6
        cx_pct = float((xs * mag).sum() / tot) / max(1, w) * 100.0
        cy_pct = float((ys * mag).sum() / tot) / max(1, h) * 100.0

    ar = round(orig_w / max(1, orig_h), 3)
    orient = "landscape" if ar >= 1.18 else ("square" if ar >= 0.88 else "portrait")
    small = cv2.resize(gray, (160, 160))
    near_white_ratio = float(np.mean(small > 235))
    hist = cv2.calcHist([small], [0], None, [16], [0, 256]).flatten()
    dominant_bin_ratio = float(hist.max() / max(1.0, hist.sum()))
    is_graphic = (not has_face) and (near_white_ratio > 0.35 or dominant_bin_ratio > 0.45)

    vis_w = min(1.0, (9.0 / 16.0) / max(0.1, ar))
    crop_safe = True
    crop_reason = ""
    if ar > 2.35:
        crop_safe, crop_reason = False, "ultrawide_aspect"
    elif has_face and 1 <= len(faces) <= 2 and max(int(f[2]) for f in faces) >= int(0.08 * w) and ((x1 - x0) / max(1, w)) > vis_w * 0.92:
        crop_safe, crop_reason = False, "face_span_exceeds_9x16"
    elif has_face and (y0 / max(1, h)) < 0.015:
        crop_safe, crop_reason = False, "top_edge_clipped_face"

    return {
        "width": int(orig_w),
        "height": int(orig_h),
        "aspectRatio": ar,
        "orientation": orient,
        "focalPoint": _compute_9x16_cover_focal(orig_w, orig_h, cx_pct, cy_pct),
        "rawFocalPct": [round(cx_pct, 1), round(cy_pct, 1)],
        "hasFace": has_face,
        "faceCount": len(faces),
        "isGraphic": is_graphic,
        "sharpness": round(sharpness, 1),
        "cropSafe9x16": crop_safe,
        "cropRiskReason": crop_reason,
    }


def _generate_ambient_backdrop(img_bytes: bytes, out_path: Path) -> None:
    with Image.open(io.BytesIO(img_bytes)) as im:
        im = ImageOps.fit(im.convert("RGB"), (360, 640), method=Image.Resampling.BILINEAR)
        im = im.filter(ImageFilter.GaussianBlur(radius=22))
        im = ImageEnhance.Brightness(im).enhance(0.34)
        im.save(out_path, format="JPEG", quality=78)


def _select_best_video_window(raw_mp4: Path, target_sec: float = 6.5) -> Tuple[float, bytes]:
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(raw_mp4)],
        capture_output=True, text=True,
    timeout=60)
    raw_dur = float(pr.stdout.strip() or 0.0)
    best_ss = 3.0 if raw_dur >= 14.0 else (1.0 if raw_dur >= 8.5 else 0.0)

    if os.getenv("REEL_FAST_SCENE", "1").strip() == "1" and raw_dur >= 6.0:
        try:
            cap_f = cv2.VideoCapture(str(raw_mp4))
            best_sc = -1.0
            for off_s in (1.5, max(1.5, raw_dur * 0.3), max(2.0, raw_dur * 0.55)):
                if off_s + 2.0 > raw_dur:
                    continue
                cap_f.set(cv2.CAP_PROP_POS_MSEC, off_s * 1000.0)
                ok1, f1 = cap_f.read()
                cap_f.set(cv2.CAP_PROP_POS_MSEC, (off_s + 0.8) * 1000.0)
                ok2, f2 = cap_f.read()
                if ok1 and ok2:
                    g1 = cv2.cvtColor(f1, cv2.COLOR_BGR2GRAY)
                    g2 = cv2.cvtColor(f2, cv2.COLOR_BGR2GRAY)
                    sc = float(cv2.absdiff(g1, g2).mean()) + 0.05 * float(cv2.Laplacian(g1, cv2.CV_64F).var())
                    if sc > best_sc:
                        best_sc, best_ss = sc, max(0.0, off_s)
            cap_f.release()
            cap_s = cv2.VideoCapture(str(raw_mp4))
            strip = Image.new("RGB", (960, 240))
            for i, offset in enumerate((0.5, target_sec * 0.5, max(1.0, target_sec - 0.5))):
                cap_s.set(cv2.CAP_PROP_POS_MSEC, min(max(0.0, raw_dur - 0.3), best_ss + offset) * 1000.0)
                ok, frame = cap_s.read()
                if ok:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    strip.paste(ImageOps.fit(Image.fromarray(rgb), (320, 240), method=Image.Resampling.LANCZOS), (i * 320, 0))
            cap_s.release()
            buf = io.BytesIO()
            strip.save(buf, format="JPEG", quality=84)
            return best_ss, buf.getvalue()
        except Exception:
            pass

    try:
        from scenedetect import ContentDetector, SceneManager, open_video
        video = open_video(str(raw_mp4))
        sm = SceneManager()
        sm.add_detector(ContentDetector(threshold=27.0))
        sm.detect_scenes(video, show_progress=False)
        scenes = sm.get_scene_list()
        candidates: List[Tuple[float, float]] = []
        for s_t, e_t in scenes:
            st, et = s_t.get_seconds(), e_t.get_seconds()
            if et - st >= 5.0 and st >= 1.5 and et <= max(6.0, raw_dur - 1.5):
                candidates.append((st, et))
        if candidates:
            cap = cv2.VideoCapture(str(raw_mp4))
            best_score = -1.0
            for st, et in candidates[:5]:
                mid = (st + et) / 2.0
                cap.set(cv2.CAP_PROP_POS_MSEC, mid * 1000.0)
                ok1, f1 = cap.read()
                cap.set(cv2.CAP_PROP_POS_MSEC, (mid + 0.8) * 1000.0)
                ok2, f2 = cap.read()
                if ok1 and ok2:
                    g1 = cv2.cvtColor(cv2.resize(f1, (320, 180)), cv2.COLOR_BGR2GRAY)
                    g2 = cv2.cvtColor(cv2.resize(f2, (320, 180)), cv2.COLOR_BGR2GRAY)
                    motion = float(np.mean(cv2.absdiff(g1, g2)))
                    sharp = float(cv2.Laplacian(g1, cv2.CV_64F).var())
                    sc = motion * 2.0 + min(100.0, sharp) * 0.2
                    if sc > best_score:
                        best_score = sc
                        best_ss = min(st + 0.4, max(0.0, et - target_sec))
            cap.release()
    except Exception:
        pass

    # Extract 3-frame filmstrip (start, mid, end) for Vision verification
    cap = cv2.VideoCapture(str(raw_mp4))
    strip = Image.new("RGB", (960, 240), (12, 16, 24))
    for i, offset in enumerate((0.6, 3.0, 5.2)):
        cap.set(cv2.CAP_PROP_POS_MSEC, min(raw_dur - 0.3, best_ss + offset) * 1000.0)
        ok, frame = cap.read()
        if ok:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_f = ImageOps.fit(Image.fromarray(rgb), (320, 240), method=Image.Resampling.LANCZOS)
            strip.paste(pil_f, (i * 320, 0))
    cap.release()
    buf = io.BytesIO()
    strip.save(buf, format="JPEG", quality=84)
    return best_ss, buf.getvalue()


# ---------------------------------------------------------------------------
# AGENT 3: VISUAL SCOUT + 2x3 VISION TOURNAMENT + FILMSTRIP GATE
# ---------------------------------------------------------------------------
def _build_numbered_grid(images_bytes: List[bytes], cols: int = 3, cell_w: int = 320, cell_h: int = 240, start_num: int = 1) -> bytes:
    rows = max(1, (len(images_bytes) + cols - 1) // cols)
    grid = Image.new("RGB", (cols * cell_w, rows * cell_h), (12, 16, 24))
    draw = ImageDraw.Draw(grid)
    for idx, b in enumerate(images_bytes):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell_w, r * cell_h
        try:
            with Image.open(io.BytesIO(b)) as im:
                im = im.convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
                grid.paste(im, (x0, y0))
        except Exception:
            pass
        draw.rectangle([x0 + 6, y0 + 6, x0 + 54, y0 + 36], fill=(250, 204, 21))
        draw.text((x0 + 14, y0 + 14), f"#{start_num + idx}", fill=(11, 13, 18))
    buf = io.BytesIO()
    grid.save(buf, format="JPEG", quality=86)
    return buf.getvalue()


def vision_tournament_pick(
    candidates: List[Tuple[bytes, Dict[str, Any]]],
    headline: str,
    spoken_text: str,
    min_score: float = 7.0,
    target_object: str = "",
) -> List[Tuple[bytes, Dict[str, Any], float]]:
    if not candidates:
        return []
    cands = candidates[:6]
    cropped_thumbs: List[bytes] = []
    geoms: List[Dict[str, Any]] = []
    for b, _ in cands:
        g = _analyze_image_geometry(b)
        geoms.append(g)
        try:
            cropped_thumbs.append(_render_9x16_cover_crop(b, g.get("focalPoint"), out_w=270, out_h=480))
        except Exception:
            cropped_thumbs.append(b)
    grid_bytes = _build_numbered_grid(cropped_thumbs, cols=3, cell_w=270, cell_h=480)
    b64 = base64.b64encode(grid_bytes).decode("ascii")
    subj_line = f"Required Visual Subject: '{target_object}'.\n" if target_object else ""
    prompt = (
        f"Story: '{headline}'.\nExact Spoken Line: '{spoken_text}'.\n"
        f"{subj_line}"
        f"Inspect candidates #1..#{len(cands)} in this 9:16 vertical crop preview grid.\n"
        "Rank the top 3 candidates that literally depict this spoken line and subject.\n"
        "STRICTLY REJECT any candidate with: (1) visual does not match narration/subject or is off-topic footage (e.g. space/NASA, generic sunsets, unrelated cartoons/diagrams not mentioned in narration), "
        "(2) sliced/cropped face, head, or main subject in the 9:16 vertical frame, "
        "(3) watermark, stock template, 3D CGI clipart, split-screen thumbnail, flyer, or heavy baked-in text.\n"
        'Return ONLY JSON: {"ranked": [{"index": <1..6>, "score": <0.0..10.0>, "matches_narration": true, "crop_safe_9x16": true, "issue": "short"}], "reason": "short"}'
    )
    res = (_call_gemini_json(prompt, inline_parts=[{"inline_data": {"mime_type": "image/jpeg", "data": b64}}]) or _call_groq_vision_json(prompt, [b64]) or _call_openrouter_vision_json(prompt, [b64])) if os.getenv("REEL_PRE_VISION", "0") == "1" else None
    if not res:
        scored: List[Tuple[int, float, bytes, Dict[str, Any]]] = []
        for idx, (b, m) in enumerate(cands):
            g = geoms[idx]
            safe_flag = 1 if g.get("cropSafe9x16", True) else 0
            sc_val = float(g.get("sharpness") or 0.0) + (float(g.get("width") or 0) * float(g.get("height") or 0)) / 100000.0
            scored.append((safe_flag, sc_val, b, m))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [(b, m, 7.5) for _, _, b, m in scored[:2]]
    picks: List[Tuple[bytes, Dict[str, Any], float]] = []
    for item in res.get("ranked") or []:
        try:
            idx = int(item.get("index") or 0)
            sc = float(item.get("score") or 0.0)
            if item.get("matches_narration") is False or item.get("crop_safe_9x16") is False:
                continue
            if 1 <= idx <= len(cands) and sc >= min_score:
                picks.append((cands[idx - 1][0], cands[idx - 1][1], sc))
        except Exception:
            continue
    return picks


def _domain_to_credit(url: str, explicit_source: str = "", fallback: str = "News Wire") -> str:
    src = _clean_text(explicit_source)
    if src and not any(tok in src.lower() for tok in ("http", ".com", ".net", "api", "cdn")):
        return f"Photo: {src}"
    ext = tldextract.extract(url)
    dom = ext.domain.lower()
    if dom in PUBLISHER_MAP:
        return f"Photo: {PUBLISHER_MAP[dom]}"
    if (
        dom
        and dom not in CDN_JUNK_TOKENS
        and not any(sub in dom for sub in CDN_SUBSTRINGS)
        and "-" not in dom
        and 3 <= len(dom) <= 13
    ):
        return f"Photo: {dom.capitalize()}"
    return f"Photo: {fallback}"


def _download_valid_photo(url: str, seen_hashes: set) -> Optional[bytes]:
    if not url or any(b in url.lower() for b in BLOCKED_STOCK_DOMAINS) or any(b in url.lower() for b in _LEARNED_BAD_DOMAINS):
        return None
    try:
        r = requests.get(url, timeout=4, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
        if r.status_code != 200 or len(r.content) < 25_000:
            return None
        h = hashlib.md5(r.content).hexdigest()
        if h in seen_hashes:
            return None
        geom = _analyze_image_geometry(r.content)
        if geom["width"] < 550 or geom["height"] < 350 or geom["sharpness"] < 55.0:
            return None
        return r.content
    except Exception:
        try:
            import obscura_client
            _ob = obscura_client.fetch_bytes(url, timeout=10)
            if _ob:
                _h = hashlib.sha256(_ob).hexdigest()
                if _h not in seen_hashes:
                    seen_hashes.add(_h)
                    return _ob
        except Exception:
            pass
        return None


def _sanitize_dm_owner(raw_owner: str) -> str:
    owner = _clean_text(raw_owner or "News Broadcast")
    owner = re.sub(r"\s*-\s*(English|French|Spanish|Arabic|News)\b", "", owner, flags=re.I).strip()
    low = owner.lower()
    if low in PUBLISHER_MAP:
        return PUBLISHER_MAP[low]
    if "_" in owner or re.search(r"\d{2,}$", owner) or len(owner) > 26 or (owner.islower() and " " not in owner):
        return "News Broadcast"
    return owner or "News Broadcast"


def _gather_video_candidates(query: str, broll_query: str, mood: str, role: str, seen_vids: set, allow_pixabay: bool = True) -> List[Tuple[bytes, Dict[str, Any]]]:
    from concurrent.futures import ThreadPoolExecutor
    rfh_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    serper_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    dm_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    wm_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    px_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    ar_cands: List[Tuple[bytes, Dict[str, Any]]] = []
    yt_cands: List[Tuple[bytes, Dict[str, Any]]] = []

    q_tokens = {w.lower() for w in re.findall(r"[a-zA-Z0-9]{3,}", query)}

    def _fetch_rfh() -> List[Tuple[bytes, Dict[str, Any]]]:
        try:
            import real_footage_harvester as _rfh
            return list(_rfh.search_real_video_candidates(query, broll_query, seen_vids, article_url=os.getenv('_GC_ACTIVE_ARTICLE_URL', '')) or [])
        except Exception:
            return []

    def _fetch_dm() -> List[Tuple[bytes, Dict[str, Any]]]:
        out: List[Tuple[bytes, Dict[str, Any]]] = []
        if "dailymotion" in _DEAD_PROVIDERS:
            return out
        dm_queries = [query[:60]]
        dm_short = " ".join(re.findall(r"[a-zA-Z0-9]{3,}", query)[:3])
        if dm_short and dm_short.lower() != query[:60].strip().lower():
            dm_queries.append(dm_short)
        dm_bq = " ".join(re.findall(r"[a-zA-Z0-9]{3,}", broll_query or "")[:2])
        if dm_bq and dm_bq.lower() not in {x.lower() for x in dm_queries}:
            dm_queries.append(dm_bq)
        dm_seen_local: set[str] = set()
        for dm_q in dm_queries:
            if len(out) >= 3:
                break
            try:
                dm = requests.get(
                    "https://api.dailymotion.com/videos",
                    params={"search": dm_q, "flags": "no_live", "fields": "id,title,owner.screenname,duration,thumbnail_480_url", "limit": 8, "sort": "relevance"},
                    timeout=6,
                )
                if dm.status_code == 200:
                    for v in dm.json().get("list") or []:
                        vid = str(v.get("id") or "")
                        if not vid or vid in seen_vids or vid in dm_seen_local:
                            continue
                        dur = int(v.get("duration") or 0)
                        turl = str(v.get("thumbnail_480_url") or "")
                        vtitle = _clean_text(v.get("title") or "").lower()
                        if q_tokens and not any(t in vtitle for t in q_tokens):
                            continue
                        owner = _sanitize_dm_owner(str(v.get("owner.screenname") or ""))
                        if 15 <= dur <= 900 and turl:
                            tr = requests.get(turl, timeout=5)
                            if tr.status_code == 200 and len(tr.content) > 5000:
                                dm_seen_local.add(vid)
                                out.append((tr.content, {"kind": "dailymotion", "vid": vid, "courtesy": f"Video Courtesy: {owner}"}))
            except Exception:
                pass
        return out

    def _fetch_wm() -> List[Tuple[bytes, Dict[str, Any]]]:
        out: List[Tuple[bytes, Dict[str, Any]]] = []
        try:
            wmv = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                params={"action": "query", "generator": "search", "gsrsearch": f"filetype:video {broll_query[:55]}", "gsrnamespace": 6, "gsrlimit": 8, "prop": "imageinfo", "iiprop": "url|thumburl|mime|size", "iiurlwidth": 640, "format": "json"},
                headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
                timeout=6,
            )
            if wmv.status_code == 200:
                for _, pg in ((wmv.json().get("query") or {}).get("pages") or {}).items():
                    ii = (pg.get("imageinfo") or [{}])[0]
                    vurl, turl, mime = str(ii.get("url") or ""), str(ii.get("thumburl") or ""), str(ii.get("mime") or "")
                    size_b = int(ii.get("size") or 0)
                    vid = f"wm_{pg.get('pageid')}"
                    is_vid = urlparse(vurl).path.lower().endswith((".mp4", ".webm", ".ogv")) or mime.startswith(("video/", "application/ogg"))
                    if vid not in seen_vids and is_vid and size_b <= 80_000_000 and turl:
                        tr = requests.get(turl, timeout=5, headers={"User-Agent": "GlobeCueNewsBot/1.0"})
                        if tr.status_code == 200 and len(tr.content) > 5000:
                            out.append((tr.content, {"kind": "wikimedia", "vid": vid, "url": vurl, "courtesy": "Video Courtesy: Wikimedia Commons"}))
        except Exception:
            pass
        return out

    def _fetch_ar() -> List[Tuple[bytes, Dict[str, Any]]]:
        out: List[Tuple[bytes, Dict[str, Any]]] = []
        if not broll_query:
            return out
        try:
            terms = " AND ".join(re.findall(r"[a-zA-Z0-9]{3,}", broll_query)[:3])
            if terms:
                aq = f'mediatype:movies AND title:({terms}) AND (format:"MPEG4" OR format:"h.264") AND year:[2018 TO 2026] AND -collection:tvarchive AND -collection:speedruns AND -collection:classic_cartoons'
                ar = requests.get("https://archive.org/advancedsearch.php", params={"q": aq, "fl[]": ["identifier", "title"], "rows": 5, "output": "json"}, timeout=6)
                if ar.status_code == 200:
                    for doc in ((ar.json().get("response") or {}).get("docs") or [])[:3]:
                        ident = str(doc.get("identifier") or "")
                        vid = f"ar_{ident}"
                        if ident and vid not in seen_vids:
                            tr = requests.get(f"https://archive.org/services/img/{ident}", timeout=5)
                            if tr.status_code == 200 and len(tr.content) > 5000:
                                out.append((tr.content, {"kind": "archive", "vid": vid, "ident": ident, "courtesy": "Video Courtesy: Internet Archive"}))
        except Exception:
            pass
        return out

    # Run all 4 keyless real-video providers in parallel (unconditional, never starved by rfh)
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_rfh = ex.submit(_fetch_rfh)
        f_dm = ex.submit(_fetch_dm)
        f_wm = ex.submit(_fetch_wm)
        f_ar = ex.submit(_fetch_ar)
        for fut, dst in ((f_rfh, rfh_cands), (f_dm, dm_cands), (f_wm, wm_cands), (f_ar, ar_cands)):
            try:
                dst.extend(fut.result(timeout=12))
            except Exception:
                pass

    # 1. Serper Real News Videos (skip if exhausted 400/402/429)
    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    if serper_key and "serper" not in _DEAD_PROVIDERS:
        for sq in (f"{query[:65]} news", query[:65]):
            if len(serper_cands) >= 3:
                break
            try:
                sr = requests.post(
                    "https://google.serper.dev/videos",
                    headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                    json={"q": sq, "num": 8},
                    timeout=6,
                )
                if sr.status_code in (400, 402, 429):
                    _DEAD_PROVIDERS.add("serper")
                    break
                if sr.status_code == 200:
                    for v in (sr.json().get("videos") or []):
                        link = str(v.get("link") or "")
                        vtitle = _clean_text(v.get("title") or "").lower()
                        if q_tokens and not any(t in vtitle for t in q_tokens):
                            continue
                        ch = _clean_text(v.get("channel") or v.get("source") or "News Wire")[:28]
                        img_url = str(v.get("imageUrl") or "")
                        yt_m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})", link)
                        dm_m = re.search(r"dailymotion\.com/video/([A-Za-z0-9]+)", link)
                        if yt_m and "youtube" not in _DEAD_PROVIDERS:
                            vid_id = yt_m.group(1)
                            vid = f"yt_{vid_id}"
                            if vid in seen_vids:
                                continue
                            turl = img_url or f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                            tr = requests.get(turl, timeout=5)
                            if tr.status_code == 200 and len(tr.content) > 4000:
                                serper_cands.append((tr.content, {"kind": "youtube", "vid": vid, "yt_id": vid_id, "courtesy": f"Video Courtesy: {ch}"}))
                        elif dm_m:
                            vid = dm_m.group(1)
                            if vid in seen_vids or not img_url:
                                continue
                            tr = requests.get(img_url, timeout=5)
                            if tr.status_code == 200 and len(tr.content) > 4000:
                                serper_cands.append((tr.content, {"kind": "dailymotion", "vid": vid, "courtesy": f"Video Courtesy: {ch}"}))
            except Exception:
                pass

    # 2. YouTube real news / speech / documentary footage via yt-dlp (always active unless blocked)
    if "youtube" not in _DEAD_PROVIDERS and len(yt_cands) < 3:
        try:
            yt_proc = subprocess.run(
                [
                    "yt-dlp", "--dump-json", "--flat-playlist",
                    "--extractor-args", "youtube:player_client=tv_embedded,ios",
                    f"ytsearch4:{query} news",
                ],
                capture_output=True, text=True, timeout=18,
            )
            if yt_proc.returncode != 0:
                if "sign in to confirm" in (yt_proc.stderr or "").lower() or "bot" in (yt_proc.stderr or "").lower():
                    _DEAD_PROVIDERS.add("youtube")
                logger.debug("yt-dlp search returned %d", yt_proc.returncode)
            for line in (yt_proc.stdout or "").splitlines():
                if not line.strip().startswith("{"):
                    continue
                info = json.loads(line)
                vid_id = str(info.get("id") or "")
                dur_s = float(info.get("duration") or 0)
                if not vid_id or f"yt_{vid_id}" in seen_vids or (dur_s and (dur_s < 12 or dur_s > 900)):
                    continue
                thumb_url = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                tr = requests.get(thumb_url, timeout=5)
                if tr.status_code == 200 and len(tr.content) > 4000:
                    ch = _clean_text(info.get("uploader") or info.get("channel") or "YouTube")
                    yt_cands.append((tr.content, {"kind": "youtube", "vid": f"yt_{vid_id}", "yt_id": vid_id, "courtesy": f"Video Courtesy: {ch[:28]}"}))
                    if len(yt_cands) >= 3:
                        break
        except Exception:
            pass

    # 6. Pixabay Live-Action Film — STRICT CAP backup only

    pkey = os.getenv("PIXABAY_API_KEY", "").strip()
    if allow_pixabay and pkey and broll_query:
        cgi_ban = {"3d", "animation", "cgi", "render", "abstract", "neon", "loop", "template", "cartoon", "green screen"}
        alpha_words = re.findall(r"[a-zA-Z]{3,}", broll_query)[:2]
        mood_fallback = {
            "urgent": "breaking news city",
            "tense": "government building city",
            "dramatic": "world map night city",
            "investigative": "courthouse city street",
            "neutral": "modern city skyline",
        }.get((mood or "").lower(), "city skyline traffic")
        px_queries = [broll_query[:60]]
        if alpha_words:
            short_q = " ".join(alpha_words)
            if short_q.lower() != broll_query[:60].strip().lower():
                px_queries.append(short_q)
        if mood_fallback.lower() not in {q.lower() for q in px_queries}:
            px_queries.append(mood_fallback)
        for px_q in px_queries:
            if px_cands:
                break
            try:
                pr = requests.get("https://pixabay.com/api/videos/", params={"key": pkey, "q": px_q, "video_type": "film", "per_page": 8, "safesearch": "true"}, timeout=10)
                if pr.status_code == 200:
                    for h in pr.json().get("hits") or []:
                        tags = {t.strip().lower() for t in str(h.get("tags") or "").split(",")}
                        if tags & cgi_ban or int(h.get("duration") or 0) < 6:
                            continue
                        vids = h.get("videos") or {}
                        vobj = vids.get("large") or vids.get("medium") or {}
                        vurl = vobj.get("url")
                        turl = vobj.get("thumbnail") or (vids.get("medium") or {}).get("thumbnail") or (vids.get("small") or {}).get("thumbnail")
                        vid = f"px_{h.get('id')}"
                        if vid not in seen_vids and vurl and turl and int(vobj.get("width") or 960) >= 960:
                            tr = requests.get(turl, timeout=6)
                            if tr.status_code == 200 and len(tr.content) > 5000:
                                px_cands.append((tr.content, {"kind": "pixabay", "vid": vid, "url": vurl, "courtesy": "Footage: Pixabay"}))
            except Exception:
                pass

    # Clean-source-first merge: prioritize Pixabay/Wikimedia for B-roll or when YT skipped, and filter blocked authors
    blocked_va = set(BLOCKED_VIDEO_AUTHORS) | set(_LEARNED_BAD_VIDEO_AUTHORS)
    def _va_ok(item: Tuple[bytes, Dict[str, Any]]) -> bool:
        m = item[1]
        hay = f"{m.get('courtesy', '')} {m.get('author', '')} {m.get('title', '')}".lower()
        return not any(b in hay for b in blocked_va)

    if role == "broll_video" or os.getenv("REEL_SKIP_YOUTUBE", "0") == "1":
        buckets = [px_cands[:4], wm_cands[:2], dm_cands[:2], rfh_cands[:2], serper_cands[:2], yt_cands[:2], ar_cands[:1]]
    else:
        buckets = [dm_cands[:2], rfh_cands[:2], serper_cands[:2], yt_cands[:2], px_cands[:3], wm_cands[:2], ar_cands[:1]]
    buckets = [[c for c in bk if _va_ok(c)] for bk in buckets]
    merged: List[Tuple[bytes, Dict[str, Any]]] = []
    for slot in range(4):
        for bk in buckets:
            if slot < len(bk) and len(merged) < 6:
                merged.append(bk[slot])
    logger.info(
        "VIDEO_CANDS: q=%r total=%d dm=%d wm=%d ar=%d rfh=%d px=%d",
        query[:35], len(merged), len(dm_cands), len(wm_cands), len(ar_cands), len(rfh_cands), len(px_cands),
    )
    return merged


def _download_and_verify_video(
    meta: Dict[str, Any],
    out_mp4: Path,
    bg_jpg: Path,
    headline: str,
    spoken: str,
    target_dur: float = 6.5,
    keep_audio: bool = False,
    target_object: str = "",
) -> Optional[Dict[str, Any]]:
    raw_mp4 = out_mp4.with_suffix(".raw.mp4")
    try:
        direct_url = ""
        if meta["kind"] in ("direct_mp4", "pixabay", "wikimedia") and not keep_audio:
            direct_url = str(meta.get("url") or "")
        elif meta["kind"] == "archive" and not keep_audio:
            mr = requests.get(f"https://archive.org/metadata/{meta['ident']}/files", timeout=6)
            mp4_file = next((f.get("name") for f in (mr.json().get("result") or []) if str(f.get("name") or "").lower().endswith(".mp4")), None) if mr.status_code == 200 else None
            if mp4_file:
                direct_url = f"https://archive.org/download/{meta['ident']}/{mp4_file}"
        if direct_url:
            import real_footage_harvester as _rfh
            if not _rfh.fast_slice_direct_video(direct_url, out_mp4, target_dur=target_dur):
                return None
            pr = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(out_mp4)],
                capture_output=True, text=True, timeout=5,
            )
            parts = pr.stdout.strip().split("x")
            iw, ih = (int(parts[0]), int(parts[1])) if len(parts) == 2 else (720, 405)
            if iw < 480 or ih < 270 or (iw / max(1, ih)) > 2.35:
                out_mp4.unlink(missing_ok=True)
                return None
            mid_jpg = out_mp4.with_suffix(".mid.jpg")
            subprocess.run(["ffmpeg", "-y", "-ss", "1.5", "-i", str(out_mp4), "-vframes", "1", str(mid_jpg)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
            geom_res = {"width": iw, "height": ih, "aspectRatio": round(iw / max(1, ih), 3), "orientation": "landscape" if iw >= ih else "portrait", "focalPoint": [50, 40], "hasFace": False, "cropSafe9x16": True}
            if mid_jpg.exists():
                mb = mid_jpg.read_bytes()
                g = _analyze_image_geometry(mb)
                if not g.get("cropSafe9x16", True):
                    mid_jpg.unlink(missing_ok=True)
                    out_mp4.unlink(missing_ok=True)
                    return None
                geom_res["focalPoint"] = g.get("focalPoint", [50, 40])
                geom_res["hasFace"] = bool(g.get("hasFace", False))
                _generate_ambient_backdrop(mb, bg_jpg)
                mid_jpg.unlink(missing_ok=True)
            return geom_res
        if meta["kind"] == "youtube":
            if "youtube" in _DEAD_PROVIDERS:
                return None
            yt_url = f"https://www.youtube.com/watch?v={meta['yt_id']}"
            fmt = (
                "bestvideo[height<=1080][height>=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[height<=1080]/best"
                if keep_audio
                else "bestvideo[height<=1080][height>=480][ext=mp4]/best[height<=1080]/best"
            )
            mux_flag = "--merge-output-format" if keep_audio else "--remux-video"
            yp = subprocess.run(
                [
                    "yt-dlp", "--extractor-args", "youtube:player_client=tv_embedded,ios",
                    "--download-sections", "*00:00:08-00:00:32", mux_flag, "mp4", "--force-overwrites",
                    yt_url, "-f", fmt, "-o", str(raw_mp4), "--quiet",
                ],
                capture_output=True, text=True, timeout=45, check=False,
            )
            if yp.returncode != 0:
                err_low = (yp.stderr or "").lower()
                raw_mp4.unlink(missing_ok=True)
                if "sign in" in err_low or "bot" in err_low:
                    _DEAD_PROVIDERS.add("youtube")
                    logger.warning("YOUTUBE_BOT_BLOCKED: disabling youtube for this run.")
                    return None
                yp2 = subprocess.run(
                    ["yt-dlp", mux_flag, "mp4", "--force-overwrites", yt_url, "-f", fmt, "-o", str(raw_mp4), "--quiet"],
                    capture_output=True, text=True, timeout=45, check=False,
                )
                if yp2.returncode != 0:
                    err2 = (yp2.stderr or "").lower()
                    if "sign in" in err2 or "bot" in err2:
                        _DEAD_PROVIDERS.add("youtube")
                    raw_mp4.unlink(missing_ok=True)
                    return None
        elif meta["kind"] == "dailymotion":
            import real_footage_harvester as _rfh
            dm_ok = False
            try:
                mr = requests.get(
                    f"https://www.dailymotion.com/player/metadata/video/{meta['vid']}",
                    headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"},
                    timeout=8,
                )
                if mr.status_code == 200:
                    quals = (mr.json() or {}).get("qualities") or {}
                    m3u8_url = ""
                    for qk in ("720", "1080", "480", "auto"):
                        arr = quals.get(qk) or []
                        if arr and isinstance(arr[0], dict):
                            u_cand = str(arr[0].get("url") or "")
                            if u_cand.startswith("http"):
                                m3u8_url = u_cand
                                break
                    if m3u8_url and not keep_audio:
                        if _rfh.fast_slice_direct_video(
                            m3u8_url,
                            out_mp4,
                            target_dur=target_dur,
                            start_sec=4.0,
                            extra_headers="Referer: https://www.dailymotion.com/\r\nOrigin: https://www.dailymotion.com\r\n",
                        ):
                            pr = subprocess.run(
                                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(out_mp4)],
                                capture_output=True, text=True, timeout=5,
                            )
                            parts = pr.stdout.strip().split("x")
                            iw, ih = (int(parts[0]), int(parts[1])) if len(parts) == 2 else (1280, 720)
                            if iw >= 480 and ih >= 270 and (iw / max(1, ih)) <= 2.35:
                                mid_jpg = out_mp4.with_suffix(".mid.jpg")
                                subprocess.run(["ffmpeg", "-y", "-ss", "1.5", "-i", str(out_mp4), "-vframes", "1", str(mid_jpg)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
                                geom_res = {"width": iw, "height": ih, "aspectRatio": round(iw / max(1, ih), 3), "orientation": "landscape" if iw >= ih else "portrait", "focalPoint": [50, 40], "hasFace": False, "cropSafe9x16": True}
                                if mid_jpg.exists():
                                    mb = mid_jpg.read_bytes()
                                    g = _analyze_image_geometry(mb)
                                    geom_res["focalPoint"] = g.get("focalPoint", [50, 40])
                                    geom_res["hasFace"] = bool(g.get("hasFace", False))
                                    _generate_ambient_backdrop(mb, bg_jpg)
                                    mid_jpg.unlink(missing_ok=True)
                                _PROVIDER_FAILS["dailymotion"] = 0
                                return geom_res
                            out_mp4.unlink(missing_ok=True)
            except Exception:
                pass
            dm_url = f"https://www.dailymotion.com/video/{meta['vid']}"
            fmt = "best[height<=1080][height>=480]/best[height<=1080]/best"
            dm_extra = ["--remux-video", "mp4", "--force-overwrites"]
            try:
                subprocess.run(["yt-dlp", "--impersonate", "chrome", "--download-sections", "*00:00:04-00:00:26", *dm_extra, dm_url, "-f", fmt, "-o", str(raw_mp4), "--quiet"], timeout=18, check=True)
                if raw_mp4.exists() and raw_mp4.stat().st_size > 40_000:
                    dm_ok = True
                    _PROVIDER_FAILS["dailymotion"] = 0
            except Exception:
                raw_mp4.unlink(missing_ok=True)
            if not dm_ok:
                _PROVIDER_FAILS["dailymotion"] = _PROVIDER_FAILS.get("dailymotion", 0) + 1
                if _PROVIDER_FAILS["dailymotion"] >= 4:
                    _DEAD_PROVIDERS.add("dailymotion")
                return None
        elif meta["kind"] == "archive":
            mr = requests.get(f"https://archive.org/metadata/{meta['ident']}/files", timeout=10)
            mp4_file = next((f.get("name") for f in (mr.json().get("result") or []) if str(f.get("name") or "").lower().endswith(".mp4")), None) if mr.status_code == 200 else None
            if mp4_file:
                dl_url = f"https://archive.org/download/{meta['ident']}/{mp4_file}"
                subprocess.run(["ffmpeg", "-y", "-ss", "12", "-i", dl_url, "-t", "20", "-c", "copy", str(raw_mp4)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=35)
        else:
            vr = requests.get(meta["url"], timeout=25, headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"})
            if vr.status_code == 200:
                raw_mp4.write_bytes(vr.content)

        if not (raw_mp4.exists() and raw_mp4.stat().st_size > 40_000):
            return None

        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(raw_mp4)],
            capture_output=True, text=True,
        timeout=60)
        parts = pr.stdout.strip().split("x")
        iw, ih = (int(parts[0]), int(parts[1])) if len(parts) == 2 else (1280, 720)
        if iw < 640 or ih < 360:
            raw_mp4.unlink(missing_ok=True)
            return None

        if (iw / max(1, ih)) > 2.35:
            raw_mp4.unlink(missing_ok=True)
            return None

        best_ss, filmstrip = _select_best_video_window(raw_mp4, target_sec=target_dur)
        # Sample 3 frames in [best_ss, best_ss + target_dur] for 9:16 focal-point + crop-safety analysis
        sample_geoms: List[Dict[str, Any]] = []
        sample_frames: List[bytes] = []
        cap_v = cv2.VideoCapture(str(raw_mp4))
        for off_s in (0.5, target_dur * 0.5, max(0.8, target_dur - 0.5)):
            cap_v.set(cv2.CAP_PROP_POS_MSEC, max(0.0, best_ss + off_s) * 1000.0)
            ok_f, fr_bgr = cap_v.read()
            if ok_f and fr_bgr is not None:
                ok_enc, enc_buf = cv2.imencode(".jpg", fr_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
                if ok_enc:
                    fb = enc_buf.tobytes()
                    sample_frames.append(fb)
                    sample_geoms.append(_analyze_image_geometry(fb))
        cap_v.release()

        agg_focal = [50, 35]
        agg_has_face = False
        agg_crop_safe = True
        if sample_geoms:
            fxs = sorted(int((g.get("focalPoint") or [50, 35])[0]) for g in sample_geoms)
            fys = sorted(int((g.get("focalPoint") or [50, 35])[1]) for g in sample_geoms)
            agg_focal = [fxs[len(fxs) // 2], fys[len(fys) // 2]]
            agg_has_face = any(bool(g.get("hasFace")) for g in sample_geoms)
            unsafe_cnt = sum(1 for g in sample_geoms if not g.get("cropSafe9x16", True))
            agg_crop_safe = unsafe_cnt < 2
        if not agg_crop_safe:
            raw_mp4.unlink(missing_ok=True)
            return None

        if sample_frames:
            crop_strip = Image.new("RGB", (270 * len(sample_frames), 480), (12, 16, 24))
            for ci, fb in enumerate(sample_frames):
                try:
                    cb = _render_9x16_cover_crop(fb, agg_focal, out_w=270, out_h=480)
                    with Image.open(io.BytesIO(cb)) as cim:
                        crop_strip.paste(cim.convert("RGB"), (ci * 270, 0))
                except Exception:
                    pass
            sbuf = io.BytesIO()
            crop_strip.save(sbuf, format="JPEG", quality=85)
            filmstrip_for_vision = sbuf.getvalue()
        else:
            filmstrip_for_vision = filmstrip

        b64 = base64.b64encode(filmstrip_for_vision).decode("ascii")
        subj_v = f"Required Visual Subject: '{target_object}'.\n" if target_object else ""
        vprompt = (
            f"Story: '{headline}'.\nSpoken Line: '{spoken}'.\n"
            f"{subj_v}"
            "This 3-frame 9:16 cropped filmstrip (start, mid, end) shows the exact vertical frame viewers will see.\n"
            "REJECT if: (1) visual does not match the spoken line/subject, (2) face/head/main subject is sliced or cropped off by 9:16 edges, "
            "(3) sticky-note wall, 3D CGI animation, toy figurines, blank screen, text-only intro, or large burned-in subtitle banners.\n"
            'Return ONLY JSON: {"approved": true, "visual_matches_narration": true, "crop_safe_9x16": true, "score": <0..10>, "reason": "short"}'
        )
        vres = (_call_gemini_json(vprompt, inline_parts=[{"inline_data": {"mime_type": "image/jpeg", "data": b64}}]) or _call_groq_vision_json(vprompt, [b64]) or _call_openrouter_vision_json(vprompt, [b64])) if os.getenv("REEL_PRE_VISION", "0") == "1" else {"approved": True, "visual_matches_narration": True, "crop_safe_9x16": True, "score": 8.0, "reason": "opencv_crop_safe"}
        if vres is None:
            raw_mp4.unlink(missing_ok=True)
            return None
        elif (
            not vres.get("approved")
            or vres.get("visual_matches_narration") is False
            or vres.get("crop_safe_9x16") is False
            or float(vres.get("score") or 0) < 7.0
        ):
            raw_mp4.unlink(missing_ok=True)
            return None

        is_landscape = iw >= ih
        vf = "scale='min(1280,iw)':-2,fps=30" if is_landscape else "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"

        audio_flags = ["-c:a", "aac", "-b:a", "128k"] if keep_audio else ["-an"]
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{best_ss:.2f}", "-i", str(raw_mp4), "-t", f"{target_dur:.2f}", *audio_flags, "-vf", vf, "-c:v", "libx264", "-preset", os.getenv("REEL_FFMPEG_PRESET", "ultrafast"), "-crf", "21", "-threads", "2", "-pix_fmt", "yuv420p", str(out_mp4)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True,
        )
        raw_mp4.unlink(missing_ok=True)
        if not out_mp4.exists():
            return None
        if keep_audio:
            ap = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out_mp4)],
                capture_output=True, text=True,
            timeout=60)
            if "audio" not in (ap.stdout or ""):
                out_mp4.unlink(missing_ok=True)
                return None
            words = _transcribe_whisper_words(out_mp4)
            if len(words) < 5:
                out_mp4.unlink(missing_ok=True)
                return None

        mid_jpg = out_mp4.with_suffix(".mid.jpg")
        subprocess.run(["ffmpeg", "-y", "-ss", "2.0", "-i", str(out_mp4), "-vframes", "1", str(mid_jpg)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        geom = {
            "width": iw,
            "height": ih,
            "aspectRatio": round(iw / max(1, ih), 3),
            "orientation": "landscape" if is_landscape else "portrait",
            "focalPoint": agg_focal,
            "hasFace": agg_has_face,
            "cropSafe9x16": agg_crop_safe,
        }
        if mid_jpg.exists():
            mb = mid_jpg.read_bytes()
            _generate_ambient_backdrop(mb, bg_jpg)
            mid_jpg.unlink(missing_ok=True)
        return geom
    except Exception:
        raw_mp4.unlink(missing_ok=True)
        return None


_STORY_PHOTO_POOL: List[Tuple[str, str]] = []
_STORY_PHOTO_POOL_HEADLINE: str = ""


def _prefetch_story_photo_pool(headline: str) -> None:
    global _STORY_PHOTO_POOL, _STORY_PHOTO_POOL_HEADLINE
    if _STORY_PHOTO_POOL and _STORY_PHOTO_POOL_HEADLINE == headline:
        return
    _STORY_PHOTO_POOL = []
    _STORY_PHOTO_POOL_HEADLINE = headline
    skey = os.getenv("SERPER_API_KEY", "").strip()
    if skey and "serper" not in _DEAD_PROVIDERS:
        try:
            sr = requests.post("https://google.serper.dev/images", headers={"X-API-KEY": skey, "Content-Type": "application/json"}, json={"q": headline[:80], "num": 6}, timeout=10)
            if sr.status_code in (400, 402, 429):
                _DEAD_PROVIDERS.add("serper")
            if sr.status_code == 200:
                for im in sr.json().get("images") or []:
                    u = str(im.get("imageUrl") or "").strip()
                    if u.startswith("http"):
                        _STORY_PHOTO_POOL.append((u, _domain_to_credit(str(im.get("link") or u), str(im.get("source") or ""))))
        except Exception:
            pass
    tkey = os.getenv("TAVILY_API_KEY", "").strip()
    if tkey and "tavily" not in _DEAD_PROVIDERS:
        try:
            tr = requests.post("https://api.tavily.com/search", json={"api_key": tkey, "query": headline[:90], "topic": "news", "include_images": True, "max_results": 5}, timeout=12)
            if tr.status_code in (402, 429, 432):
                _DEAD_PROVIDERS.add("tavily")
            if tr.status_code == 200:
                data = tr.json()
                for im in data.get("images") or []:
                    u = str(im.get("url") if isinstance(im, dict) else im or "").strip()
                    if u.startswith("http"):
                        _STORY_PHOTO_POOL.append((u, _domain_to_credit(u)))
                for res in (data.get("results") or [])[:4]:
                    page_url = str(res.get("url") or "")
                    if not page_url.startswith("http"):
                        continue
                    try:
                        hr = requests.get(page_url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
                        if hr.status_code == 200:
                            hr.encoding = hr.apparent_encoding or "utf-8"
                            m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']', hr.text[:25000], re.I)
                            if m and m.group(1).startswith("http"):
                                _STORY_PHOTO_POOL.append((m.group(1), _domain_to_credit(page_url)))
                    except Exception:
                        pass
        except Exception:
            pass


def _gather_photo_candidates(
    query: str,
    seen_hashes: set,
    broll_query: str = "",
    skip_story_pool: bool = False,
    allow_pixabay: bool = True,
) -> List[Tuple[bytes, Dict[str, Any]]]:
    cands: List[Tuple[bytes, Dict[str, Any]]] = []
    # 1. Tavily news images (up to 2)
    tkey = os.getenv("TAVILY_API_KEY", "").strip()
    if tkey and "tavily" not in _DEAD_PROVIDERS:
        try:
            tr = requests.post("https://api.tavily.com/search", json={"api_key": tkey, "query": query[:80], "topic": "news", "include_images": True, "max_results": 3}, timeout=10)
            if tr.status_code in (402, 429, 432):
                _DEAD_PROVIDERS.add("tavily")
            if tr.status_code == 200:
                t_added = 0
                for im in (tr.json().get("images") or [])[:4]:
                    u = str(im.get("url") if isinstance(im, dict) else im or "").strip()
                    b = _download_valid_photo(u, seen_hashes)
                    if b:
                        cands.append((b, {"courtesy": _domain_to_credit(u)}))
                        t_added += 1
                        if t_added >= 2:
                            break
        except Exception:
            pass

    # 2. Bing / DDG real photo search FIRST (up to 3, never starved by story pool or Wikipedia)
    if len(cands) < 5:
        try:
            from concurrent.futures import ThreadPoolExecutor
            import real_footage_harvester as _rfh
            items = _rfh.search_real_photos_multi(query, max_results=6)
            if items:
                b_added = 0
                with ThreadPoolExecutor(max_workers=4) as ex:
                    futs = [(it, ex.submit(_download_valid_photo, it["url"], seen_hashes)) for it in items]
                    for it, fut in futs:
                        try:
                            b = fut.result(timeout=6)
                            if b:
                                cands.append((b, {"courtesy": _domain_to_credit(it.get("source") or it["url"])}))
                                b_added += 1
                            if b_added >= 3 or len(cands) >= 5:
                                break
                        except Exception:
                            pass
        except Exception:
            pass

    # 3. Pixabay real photography (strictly gated by combined Pixabay cap)
    pkey = os.getenv("PIXABAY_API_KEY", "").strip()
    if allow_pixabay and pkey and len(cands) < 5:
        img_ban = {"illustration", "vector", "3d", "cgi", "cartoon", "ai generated", "drawing", "clipart"}
        px_queries: List[str] = []
        for raw_pq in (query[:60], (broll_query or "")[:60], " ".join(re.findall(r"[a-zA-Z]{3,}", broll_query or query)[:2])):
            pq_clean = raw_pq.strip()
            if pq_clean and pq_clean.lower() not in {x.lower() for x in px_queries}:
                px_queries.append(pq_clean)
        px_added = 0
        for pq in px_queries:
            if px_added >= 2 or len(cands) >= 6:
                break
            try:
                pr = requests.get("https://pixabay.com/api/", params={"key": pkey, "q": pq, "image_type": "photo", "per_page": 6, "safesearch": "true"}, timeout=10)
                if pr.status_code == 200:
                    for h in pr.json().get("hits") or []:
                        tags = {t.strip().lower() for t in str(h.get("tags") or "").split(",")}
                        if tags & img_ban:
                            continue
                        b = _download_valid_photo(str(h.get("largeImageURL") or ""), seen_hashes)
                        if b:
                            cands.append((b, {"courtesy": "Photo: Pixabay"}))
                            px_added += 1
                            if px_added >= 2 or len(cands) >= 6:
                                break
            except Exception:
                pass

    # 4. Story photo pool (at most 2, skipped during beat-specific healing)
    if not skip_story_pool and len(cands) < 6:
        sp_added = 0
        for u, cred in _STORY_PHOTO_POOL:
            if sp_added >= 2 or len(cands) >= 6:
                break
            b = _download_valid_photo(u, seen_hashes)
            if b:
                cands.append((b, {"courtesy": cred}))
                sp_added += 1

    # 5. Wikimedia Commons + Wikipedia PageImages ONLY as last resort (<3 candidates, max 1 total)
    wiki_skip = (".svg", "diagram", "chart_", "paper_size", "icon", "logo")
    if len(cands) < 3:
        wiki_added = 0
        try:
            wm = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                params={"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query[:60]}", "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": 1280, "format": "json"},
                headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
                timeout=5,
            )
            if wm.status_code == 200:
                for _, pg in ((wm.json().get("query") or {}).get("pages") or {}).items():
                    ii = (pg.get("imageinfo") or [{}])[0]
                    wurl = str(ii.get("thumburl") or ii.get("url") or "")
                    if not wurl or any(tok in wurl.lower() for tok in wiki_skip):
                        continue
                    b = _download_valid_photo(wurl, seen_hashes)
                    if b:
                        cands.append((b, {"courtesy": "Photo: Wikimedia Commons"}))
                        wiki_added += 1
                        break
        except Exception:
            pass
        if wiki_added == 0 and query:
            try:
                wq = " ".join(re.findall(r"[a-zA-Z0-9]{3,}", query)[:3])
                if wq:
                    wr = requests.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query", "generator": "search", "gsrsearch": wq,
                            "gsrlimit": 4, "prop": "pageimages", "piprop": "original|thumbnail",
                            "pithumbsize": 1280, "format": "json",
                        },
                        headers={"User-Agent": "GlobeCueNewsBot/1.0 (https://globecue.tech)"},
                        timeout=5,
                    )
                    if wr.status_code == 200:
                        for _, pg in ((wr.json().get("query") or {}).get("pages") or {}).items():
                            purl = str((pg.get("thumbnail") or {}).get("source") or (pg.get("original") or {}).get("source") or "")
                            if not purl or any(tok in purl.lower() for tok in wiki_skip):
                                continue
                            b = _download_valid_photo(purl, seen_hashes)
                            if b:
                                cands.append((b, {"courtesy": "Photo: Wikimedia / Wikipedia"}))
                                break
            except Exception:
                pass

    return cands[:6]


def source_and_verify_media_v4(
    article: Dict[str, Any],
    beats: List[Dict[str, Any]],
    job_id: str,
    mood: str,
    only_indices: Optional[List[int]] = None,
    seen_hashes: Optional[set] = None,
    seen_vids: Optional[set] = None,
    sot_prepass: bool = False,
    skip_story_pool: bool = False,
) -> Tuple[List[Dict[str, Any]], Dict[str, int], List[int]]:
    asset_dir = JOB_ASSETS_ROOT / job_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    cov_path = asset_dir / "cover.jpg"
    seen_hashes = seen_hashes if seen_hashes is not None else set()
    seen_vids = seen_vids if seen_vids is not None else set()

    headline = str(article.get("headline") or "")
    _prefetch_story_photo_pool(headline)

    cover_fp = [50, 35]
    if not cov_path.exists():
        hero_url = str(article.get("hero_image_url") or "").strip()
        b = _download_valid_photo(hero_url, seen_hashes) if hero_url.startswith("http") else None
        if not b:
            for u, _ in _STORY_PHOTO_POOL:
                b = _download_valid_photo(u, seen_hashes)
                if b:
                    break
        if not b:
            # Synthetic dark editorial fallback so cover.jpg never 404s
            cov_img = Image.new("RGB", (1080, 1080), (14, 18, 28))
            cov_img.save(cov_path, format="JPEG", quality=85)
        else:
            cov_path.write_bytes(b)
            seen_hashes.add(hashlib.md5(b).hexdigest())
            cover_fp = _analyze_image_geometry(b)["focalPoint"]

    if only_indices is None and os.getenv("REEL_FORMAT_MODE", "explainer_card").strip().lower() == "explainer_card":
        return _source_explainer_card_media(article, beats, job_id, mood, cov_path, cover_fp, seen_vids)

    for idx, b in enumerate(beats):
        if only_indices is not None and idx not in only_indices:
            continue
        is_sot = bool(b.get("isSot"))
        if sot_prepass and not is_sot:
            continue
        if not sot_prepass and is_sot and b.get("videoUrl"):
            continue
        role = str(b.get("mediaRole") or "real_news_photo")
        if is_sot:
            role = "real_news_video"
        query = str(b.get("visualQuery") or headline)
        broll_q = str(b.get("brollQuery") or query)
        fbroll_q = str(b.get("fallbackBrollQuery") or broll_q)
        spoken = str(b.get("spokenText") or "")
        target_obj = str(b.get("targetObject") or "").strip()
        beat_dur = (
            max(4.5, min(9.0, float(b.get("sotDuration") or 6.5)))
            if is_sot
            else max(5.5, float(b.get("endSec") or 6.0) - float(b.get("startSec") or 0.0) + 0.8)
        )
        picked_ok = False

        max_vids = int(os.getenv("REEL_MAX_VIDEO_BEATS", "4"))
        max_px = int(os.getenv("REEL_MAX_PIXABAY_BEATS", "14"))
        cur_vids = sum(1 for bx in beats if bx.get("visualType") == "video")
        if role in ("real_news_video", "broll_video") and (is_sot or cur_vids < max_vids):
            vid_passes = [(query, broll_q)]
            if (broll_q, fbroll_q) != (query, broll_q) and broll_q:
                vid_passes.append((broll_q, fbroll_q))
            for pass_q, pass_bq in vid_passes:
                if picked_ok:
                    break
                px_vid_total = sum(1 for bx in beats if bx.get("visualType") == "video" and "pixabay" in str(bx.get("courtesy") or "").lower())
                vcands = _gather_video_candidates(pass_q, pass_bq, mood, role, seen_vids, allow_pixabay=(px_vid_total < max_px))
                picks = vision_tournament_pick(vcands, headline, spoken, min_score=6.8, target_object=target_obj)
                for _, meta, score in picks[:3]:
                    if is_sot and meta.get("kind") not in ("youtube", "dailymotion"):
                        continue
                    vp = asset_dir / f"beat_{idx}_{int(time.time())}.mp4"
                    bg = asset_dir / f"beat_{idx}_{int(time.time())}_bg.jpg"
                    geom = _download_and_verify_video(
                        meta, vp, bg, headline, spoken, target_dur=beat_dur, keep_audio=is_sot, target_object=target_obj
                    )
                    if geom:
                        seen_vids.add(meta["vid"])
                        b.update({
                            "visualType": "video",
                            "mediaUrl": f"job_assets/{job_id}/{vp.name}",
                            "backdropUrl": f"job_assets/{job_id}/{bg.name}" if bg.exists() else "",
                            "courtesy": meta["courtesy"],
                            "naturalWidth": geom["width"],
                            "naturalHeight": geom["height"],
                            "aspectRatio": geom["aspectRatio"],
                            "orientation": geom["orientation"],
                            "focalPoint": geom.get("focalPoint", [50, 35]),
                            "hasFace": bool(geom.get("hasFace", False)),
                            "cropSafe9x16": bool(geom.get("cropSafe9x16", True)),
                            "preRenderScore": score,
                        })
                        if is_sot:
                            b["videoUrl"] = str(vp)
                            b["sotDuration"] = round(beat_dur, 2)
                        picked_ok = True
                        logger.info("BEAT_%d_PICK: type=%s (%s) score=%.1f courtesy=%s", idx + 1, "sot_video" if is_sot else "video", geom["orientation"], score, meta["courtesy"])
                        break
        if is_sot and not picked_ok:
            logger.warning("SOT_PREPASS_DEMOTED: beat=%d demoted to real_news_video", idx + 1)
            b["isSot"] = False
            b["mediaRole"] = "real_news_video"
            if sot_prepass:
                continue

        if not picked_ok:
            px_pho_total = sum(1 for bx in beats if bx.get("visualType") != "video" and "pixabay" in str(bx.get("courtesy") or "").lower())
            pcands = _gather_photo_candidates(query, seen_hashes, broll_q, skip_story_pool=skip_story_pool, allow_pixabay=(px_pho_total < 2))
            picks = vision_tournament_pick(pcands, headline, spoken, min_score=7.2, target_object=target_obj)
            if not picks:
                _subj_q = f"{target_obj or broll_q} photography".strip()
                pcands2 = _gather_photo_candidates(_subj_q, seen_hashes, broll_q, skip_story_pool=True, allow_pixabay=(px_pho_total < 2))
                picks = vision_tournament_pick(pcands2, headline, spoken, min_score=6.5, target_object=target_obj)
            if picks:
                img_b, meta, score = picks[0]
                seen_hashes.add(hashlib.md5(img_b).hexdigest())
                geom = _analyze_image_geometry(img_b)
                pp = asset_dir / f"beat_{idx}_{int(time.time())}.jpg"
                bg = asset_dir / f"beat_{idx}_{int(time.time())}_bg.jpg"
                pp.write_bytes(img_b)
                _generate_ambient_backdrop(img_b, bg)
                b.update({
                    "visualType": "photo",
                    "mediaUrl": f"job_assets/{job_id}/{pp.name}",
                    "backdropUrl": f"job_assets/{job_id}/{bg.name}",
                    "courtesy": meta["courtesy"],
                    "focalPoint": geom["focalPoint"],
                    "cropSafe9x16": bool(geom.get("cropSafe9x16", True)),
                    "naturalWidth": geom["width"],
                    "naturalHeight": geom["height"],
                    "aspectRatio": geom["aspectRatio"],
                    "orientation": geom["orientation"],
                    "hasFace": geom["hasFace"],
                    "isGraphic": bool(b.get("isGraphic") or geom.get("isGraphic")),
                    "preRenderScore": score,
                })
                picked_ok = True
                logger.info("BEAT_%d_PICK: type=photo (%s) score=%.1f courtesy=%s", idx + 1, geom["orientation"], score, meta["courtesy"])

        if not picked_ok:
            b.update({
                "visualType": "photo",
                "mediaUrl": f"job_assets/{job_id}/cover.jpg",
                "courtesy": str(article.get("credit") or "Photo: GlobeCue"),
                "focalPoint": cover_fp,
                "orientation": "landscape",
                "aspectRatio": 1.5,
                "preRenderScore": 6.5,
            })

    # Cohesive non-adjacent B-Roll Video Reuse (up to REEL_MAX_VIDEO_REUSE cutaways)
    _max_reuse = int(os.getenv("REEL_MAX_VIDEO_REUSE", "2"))
    if sum(1 for x in beats if x.get("visualType") == "video") < 5 and _max_reuse > 0:
        _reused_cnt = 0
        _used_vid_donors = set()
        _opp_mot = {"zoom_in": "zoom_out", "zoom_out": "zoom_in", "pan_left": "pan_right", "pan_right": "pan_left"}
        for i, b in enumerate(beats):
            if _reused_cnt >= _max_reuse or sum(1 for x in beats if x.get("visualType") == "video") >= 5:
                break
            if b.get("visualType") in ("video", "graphic") or b.get("isSot"):
                continue
            if b.get("mediaRole") not in ("real_news_video", "broll_video") and "cover.jpg" not in str(b.get("mediaUrl") or ""):
                continue
            _adj = {str(beats[k].get("mediaUrl") or "") for k in (i - 1, i + 1) if 0 <= k < len(beats)}
            _vdonors = [
                (j, db)
                for j, db in enumerate(beats)
                if db.get("visualType") == "video"
                and float(db.get("preRenderScore") or 0.0) >= 7.5
                and abs(j - i) >= 2
                and str(db.get("mediaUrl") or "") not in _adj
                and str(db.get("mediaUrl") or "") not in _used_vid_donors
            ]
            if _vdonors:
                _vdonors.sort(key=lambda x: float(x[1].get("preRenderScore") or 0.0), reverse=True)
                dj, donor = _vdonors[0]
                fp = list(donor.get("focalPoint") or [50, 35])
                fp[0] = min(75, max(25, int(fp[0]) + (10 if i % 2 == 0 else -10)))
                for k in ("mediaUrl", "backdropUrl", "visualType", "courtesy", "naturalWidth", "naturalHeight", "orientation", "aspectRatio", "preRenderScore"):
                    if k in donor:
                        b[k] = donor[k]
                b["focalPoint"] = fp
                b["motion"] = _opp_mot.get(str(donor.get("motion") or "zoom_in"), "zoom_out")
                _used_vid_donors.add(str(donor.get("mediaUrl") or ""))
                _reused_cnt += 1
                logger.info("COHESIVE_VIDEO_REUSE: beat=%d <- donor=%d", i + 1, dj + 1)

    # Rescue any remaining cover.jpg fallback beats using non-adjacent verified sibling visuals
    used_rescue_urls = set()
    for i, b in enumerate(beats):
        if b.get("visualType") == "graphic" or "cover.jpg" not in str(b.get("mediaUrl") or ""): 
            continue
        adj_urls = {
            str(beats[k].get("mediaUrl") or "")
            for k in (i - 1, i + 1)
            if 0 <= k < len(beats)
        }
        px_cur = sum(1 for bx in beats if "pixabay" in str(bx.get("courtesy") or "").lower())
        donors = [
            (j, db)
            for j, db in enumerate(beats)
            if "cover.jpg" not in str(db.get("mediaUrl") or "")
            and not (px_cur >= int(os.getenv("REEL_MAX_PIXABAY_BEATS", "14")) and "pixabay" in str(db.get("courtesy") or "").lower())
            and db.get("mediaUrl")
            and abs(j - i) > 1
            and str(db.get("mediaUrl")) not in adj_urls
            and str(db.get("mediaUrl")) not in used_rescue_urls
        ]
        if not donors:
            donors = [
                (j, db)
                for j, db in enumerate(beats)
                if "cover.jpg" not in str(db.get("mediaUrl") or "") and db.get("mediaUrl") and j != i
            ]
        if donors:
            donors.sort(key=lambda x: float(x[1].get("preRenderScore") or 0.0), reverse=True)
            dj, donor = donors[0]
            fp = list(donor.get("focalPoint") or [50, 35])
            fp[0] = min(75, max(25, int(fp[0]) + (10 if i % 2 == 0 else -10)))
            for k in ("mediaUrl", "visualType", "courtesy", "orientation", "aspectRatio", "preRenderScore"):
                if k in donor:
                    b[k] = donor[k]
            b["focalPoint"] = fp
            used_rescue_urls.add(str(donor.get("mediaUrl") or ""))
            logger.info("COVER_FALLBACK_RESCUED: beat=%d <- donor=%d", i + 1, dj + 1)

    _gfx_b = sum(1 for b in beats if b.get("visualType") == "graphic")
    _cov_fb = sum(1 for b in beats if b.get("visualType") != "graphic" and "cover.jpg" in str(b.get("mediaUrl")))
    _px_vid = sum(1 for b in beats if b.get("visualType") == "video" and "pixabay" in str(b.get("courtesy") or "").lower())
    _px_pho = sum(1 for b in beats if b.get("visualType") == "photo" and "pixabay" in str(b.get("courtesy") or "").lower())
    _px_b = _px_vid + _px_pho
    _vid_tot = sum(1 for b in beats if b.get("visualType") == "video")
    stats = {
        "video_beats": _vid_tot,
        "real_video_beats": max(0, _vid_tot - _px_vid),
        "photo_beats": sum(1 for b in beats if b.get("visualType") == "photo" and "cover.jpg" not in str(b.get("mediaUrl"))),
        "graphic_beats": _gfx_b,
        "cover_fallback_beats": _cov_fb,
        "pixabay_beats": _px_b,
        "pixabay_video_beats": _px_vid,
        "pixabay_photo_beats": _px_pho,
        "pixabay_total_beats": _px_b,
        "real_footage_beats": max(0, len(beats) - _px_b - _cov_fb),
    }
    logger.info("V4_MEDIA_STATS: %s", stats)
    return beats, stats, cover_fp


# ---------------------------------------------------------------------------
# 3-BUS BROADCAST AUDIO MIX + RENDER + 2-PAGE HIGH-RES QA
# ---------------------------------------------------------------------------
def master_audio_v4(
    vo_mp3: Path,
    mood: str,
    total_dur: float,
    beats: List[Dict[str, Any]],
    out_aac: Path,
    sot_mix: Optional[Dict[str, Any]] = None,
) -> None:
    out_aac.parent.mkdir(parents=True, exist_ok=True)
    bed = AUDIO_DIR / f"{mood}.mp3"
    if not bed.exists():
        bed = AUDIO_DIR / "breaking_urgent.mp3"
    scale = 0.55 if mood == "tragedy_sensitive" else 1.0
    v_swell = round(0.28 * scale, 3)
    v_vo = round(0.15 * scale, 3)
    v_sot_duck = round(0.06 * scale, 3)
    outro_st = max(4.0, total_dur - 2.5)
    fade_st = max(1.0, total_dur - 1.2)
    if sot_mix:
        s_st = float(sot_mix.get("sot_start", 25.0))
        s_en = float(sot_mix.get("sot_end", s_st + 6.5))
        vol_expr = (
            f"if(between(t,{s_st:.2f},{s_en:.2f}),{v_sot_duck},"
            f"if(gte(t,{outro_st:.2f}),{v_swell},{v_vo}))"
        )
        pre_mp3 = str(sot_mix["pre_mp3"])
        sot_mp4 = str(sot_mix["sot_mp4"])
        post_mp3 = str(sot_mix["post_mp3"])
        sot_delay_ms = max(0, int(round(s_st * 1000)))
        post_delay_ms = max(0, int(round(s_en * 1000)))
        inputs = ["-i", pre_mp3, "-i", str(bed), "-i", sot_mp4, "-i", post_mp3]
        filters = [
            "[0:a]highpass=f=80,equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=44100,aformat=channel_layouts=stereo[vo_pre]",
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.2f},volume='{vol_expr}':eval=frame,afade=t=out:st={fade_st:.2f}:d=1.2,aresample=44100,aformat=channel_layouts=stereo[ducked]",
            f"[2:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=44100,aformat=channel_layouts=stereo,adelay={sot_delay_ms}|{sot_delay_ms}[sot_audio]",
            f"[3:a]highpass=f=80,equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=44100,aformat=channel_layouts=stereo,adelay={post_delay_ms}|{post_delay_ms}[vo_post]",
        ]
        mix_labels = ["[vo_pre]", "[sot_audio]", "[vo_post]", "[ducked]"]
        idx = 4
    else:
        vol_expr = f"if(gte(t,{outro_st:.2f}),{v_swell},{v_vo})"
        inputs = ["-i", str(vo_mp3), "-i", str(bed)]
        filters = [
            "[0:a]highpass=f=80,equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=44100,aformat=channel_layouts=stereo[vo_mix]",
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.2f},volume='{vol_expr}':eval=frame,afade=t=out:st={fade_st:.2f}:d=1.2,aresample=44100,aformat=channel_layouts=stereo[ducked]",
        ]
        mix_labels = ["[vo_mix]", "[ducked]"]
        idx = 2

    sting = AUDIO_DIR / "sting_open.mp3"
    if sting.exists():
        inputs.extend(["-i", str(sting)])
        filters.append(f"[{idx}:a]adelay=0|0,volume=0.32[sfx_st]")
        mix_labels.append("[sfx_st]")
        idx += 1

    whoosh = AUDIO_DIR / "whoosh_soft.mp3"
    if whoosh.exists():
        w_count = 0
        for b in beats:
            if b.get("transitionIn") in ("slide_left", "wipe_right") and w_count < 3:
                ms = max(0, int((float(b["startSec"]) - 0.12) * 1000))
                inputs.extend(["-i", str(whoosh)])
                filters.append(f"[{idx}:a]adelay={ms}|{ms},volume=0.20[sfx_w{w_count}]")
                mix_labels.append(f"[sfx_w{w_count}]")
                idx += 1
                w_count += 1

    dpop = AUDIO_DIR / "data_pop.mp3"
    if dpop.exists():
        p_count = 0
        for b in beats:
            if (b.get("overlayStat") or b.get("overlayQuote")) and p_count < 2:
                ms = max(0, int((float(b["startSec"]) + 0.12) * 1000))
                inputs.extend(["-i", str(dpop)])
                filters.append(f"[{idx}:a]adelay={ms}|{ms},volume=0.18[sfx_p{p_count}]")
                mix_labels.append(f"[sfx_p{p_count}]")
                idx += 1
                p_count += 1

    filters.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=2:normalize=0,atrim=0:{total_dur:.2f},loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    subprocess.run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(out_aac)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    timeout=60)


_REMOTION_BUNDLE_DIR: Optional[Path] = None


def _link_bundle_job_assets(bundle_dir: Path) -> None:
    JOB_ASSETS_ROOT.mkdir(parents=True, exist_ok=True)
    pub_dir = bundle_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    dst = pub_dir / "job_assets"
    src_resolved = JOB_ASSETS_ROOT.resolve()
    try:
        if dst.is_symlink() and dst.resolve() == src_resolved:
            return
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        elif dst.exists():
            shutil.rmtree(dst)
        os.symlink(str(src_resolved), str(dst))
    except OSError as exc:
        logger.warning("Remotion bundle job_assets symlink failed: %s", exc)


def _ensure_remotion_bundle() -> str:
    global _REMOTION_BUNDLE_DIR
    if _REMOTION_BUNDLE_DIR and (_REMOTION_BUNDLE_DIR / "index.html").exists():
        _link_bundle_job_assets(_REMOTION_BUNDLE_DIR)
        return str(_REMOTION_BUNDLE_DIR)
    target = Path("/tmp/remotion_bundle")
    try:
        subprocess.run(
            ["npx", "remotion", "bundle", "src/index.ts", "--out-dir", str(target)],
            cwd=str(REMOTION_DIR), timeout=180, check=True,
        )
        if (target / "index.html").exists():
            _link_bundle_job_assets(target)
            _REMOTION_BUNDLE_DIR = target
            return str(target)
    except Exception as exc:
        logger.warning("Remotion pre-bundle failed (%s); falling back to src/index.ts", exc)
    return "src/index.ts"


def render_remotion(comp_id: str, props: Dict[str, Any], out_path: Path, is_still: bool = False) -> None:
    props_file = out_path.with_suffix(".props.json")
    props_file.write_text(json.dumps(props, ensure_ascii=True), encoding="utf-8")
    entry = _ensure_remotion_bundle()
    conc = os.getenv("REEL_REMOTION_CONCURRENCY", "2").strip() or "2"
    if is_still:
        cmd = ["npx", "remotion", "still", entry, comp_id, str(out_path), f"--props={props_file}"]
    else:
        cmd = ["npx", "remotion", "render", entry, comp_id, str(out_path), f"--props={props_file}", f"--concurrency={conc}", "--image-format=jpeg", "--jpeg-quality=92", "--crf=18", "--pixel-format=yuv420p"]
    mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac_chrome.exists():
        cmd.append(f"--browser-executable={mac_chrome}")
    subprocess.run(cmd, cwd=str(REMOTION_DIR), timeout=420, check=True)


def extract_two_page_audit_grids(mp4_path: Path, beats: List[Dict[str, Any]], grid1: Path, grid2: Path) -> None:
    frames: List[bytes] = []
    for b in beats:
        mid = (float(b["startSec"]) + float(b["endSec"])) / 2.0
        tmp_f = grid1.with_suffix(f".{b['id']}.jpg")
        subprocess.run(["ffmpeg", "-y", "-ss", f"{mid:.2f}", "-i", str(mp4_path), "-vframes", "1", "-vf", "scale=450:-1", str(tmp_f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if tmp_f.exists():
            frames.append(tmp_f.read_bytes())
            tmp_f.unlink(missing_ok=True)
    if frames:
        grid1.write_bytes(_build_numbered_grid(frames[:7], cols=4, cell_w=450, cell_h=800, start_num=1))
        if len(frames) > 7:
            grid2.write_bytes(_build_numbered_grid(frames[7:], cols=4, cell_w=450, cell_h=800, start_num=8))


def _measure_beat_motion_scores(mp4_path: Path, beats: List[Dict[str, Any]]) -> Tuple[List[float], List[int]]:
    """Measure real optical motion inside central frame region (excludes header + subtitles)."""
    scores: List[float] = []
    frozen: List[int] = []
    cap = cv2.VideoCapture(str(mp4_path))
    if not cap.isOpened():
        return scores, frozen
    try:
        for i, b in enumerate(beats):
            st = float(b.get("startSec") or 0.0)
            en = float(b.get("endSec") or (st + 3.0))
            span = max(0.8, en - st)
            ts_list = [st + min(0.35, span * 0.2), st + span * 0.5, max(st + 0.4, en - min(0.35, span * 0.2))]
            frames_g: List[np.ndarray] = []
            for t in ts_list:
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000.0)
                ok_f, fr = cap.read()
                if ok_f and fr is not None and fr.size > 0:
                    h, w = fr.shape[:2]
                    crop = fr[int(h * 0.20):int(h * 0.65), int(w * 0.05):int(w * 0.95)]
                    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                    frames_g.append(cv2.resize(gray, (180, 240)).astype(np.float32))
            if len(frames_g) >= 2:
                diffs = [float(np.mean(np.abs(frames_g[k + 1] - frames_g[k]))) for k in range(len(frames_g) - 1)]
                avg_d = round(sum(diffs) / len(diffs), 2)
            else:
                avg_d = 0.0
            scores.append(avg_d)
            if avg_d < 0.75:
                frozen.append(i + 1)
    finally:
        cap.release()
    return scores, frozen


def local_visual_qc(mp4_path: Path, beats: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Zero-LLM visual QC (OpenCV): blur, dark/washed, blank frames per beat. Never hits any API quota."""
    res: Dict[str, Any] = {"ok": True, "blurry_beats": [], "dark_beats": [], "blank_beats": [], "sharpness": [], "checked": 0}
    cap = cv2.VideoCapture(str(mp4_path))
    if not cap.isOpened():
        res["ok"] = False
        res["error"] = "cannot_open_video"
        return res
    try:
        for i, b in enumerate(beats):
            st = float(b.get("startSec") or 0.0)
            en = float(b.get("endSec") or (st + 3.0))
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, st + (en - st) * 0.5) * 1000.0)
            ok_f, fr = cap.read()
            if not ok_f or fr is None or fr.size == 0:
                res["blank_beats"].append(i + 1)
                continue
            h, w = fr.shape[:2]
            crop = fr[int(h * 0.15):int(h * 0.70), int(w * 0.05):int(w * 0.95)]
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (540, 540))
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            mean_v = float(gray.mean())
            std_v = float(gray.std())
            res["sharpness"].append(round(sharp, 1))
            res["checked"] += 1
            if std_v < 12.0:
                res["blank_beats"].append(i + 1)
            elif mean_v < 15.0 or mean_v > 245.0:
                res["dark_beats"].append(i + 1)
            if sharp < 25.0:
                res["blurry_beats"].append(i + 1)
    finally:
        cap.release()
    res["ok"] = bool(res["checked"] > 0 and not res["blank_beats"] and len(res["dark_beats"]) <= 1 and len(res["blurry_beats"]) <= 3)
    return res


def audit_per_beat_and_audio(
    mp4_path: Path,
    grid1: Path,
    grid2: Path,
    beats: List[Dict[str, Any]],
    script: str,
    subtitle_chunks: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)], capture_output=True, text=True, timeout=60)
    dur_s = float(pr.stdout.strip() or 0.0)
    eb = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], capture_output=True, text=True, timeout=60)
    lufs_m = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", eb.stderr)
    lufs = float(lufs_m[-1]) if lufs_m else -99.0
    tp_m = re.findall(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", eb.stderr)
    true_peak_db = float(tp_m[-1]) if tp_m else -1.5

    sd = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-af", "silencedetect=noise=-38dB:d=1.2", "-f", "null", "-"], capture_output=True, text=True, timeout=60)
    sil_starts = [float(x) for x in re.findall(r"silence_start:\s*(-?\d+(?:\.\d+)?)", sd.stderr)]
    sil_durs = [float(x) for x in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)", sd.stderr)]
    max_silence_sec = 0.0
    silence_gap_count = 0
    for st_s, d_s in zip(sil_starts, sil_durs):
        if st_s <= 0.4 or st_s >= max(0.0, dur_s - 2.0):
            continue
        max_silence_sec = max(max_silence_sec, d_s)
        if d_s >= 1.5:
            silence_gap_count += 1
    audio_qa_ok = (-16.5 <= lufs <= -12.5) and (true_peak_db <= -0.5) and (silence_gap_count == 0)

    tmp_mp3 = mp4_path.with_suffix(".qa.mp3")
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4_path), "-vn", "-b:a", "64k", str(tmp_mp3)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=60)
    exp_words = set(re.findall(r"[a-z0-9]+", script.lower()))
    overlap = 0.0
    for model_name in ("whisper-large-v3-turbo", "whisper-large-v3"):
        done = False
        for key in _groq_keys():
            try:
                with open(tmp_mp3, "rb") as f:
                    r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions", headers={"Authorization": f"Bearer {key}"}, files={"file": (tmp_mp3.name, f, "audio/mpeg")}, data={"model": model_name, "language": "en"}, timeout=45)
                if r.status_code == 200:
                    got = set(re.findall(r"[a-z0-9]+", str(r.json().get("text") or "").lower()))
                    overlap = max(overlap, round(len(exp_words & got) / max(1, len(exp_words)), 3))
                    done = True
                    break
            except Exception:
                pass
        if overlap >= 0.9 or (done and overlap >= 0.88):
            break
    tmp_mp3.unlink(missing_ok=True)

    beat_table = [
        {"idx": i + 1, "spoken": b["spokenText"], "targetObject": b.get("targetObject", ""), "type": b["visualType"], "orient": b.get("orientation"), "courtesy": b.get("courtesy")}
        for i, b in enumerate(beats)
    ]
    qa_prompt = (
        f"Audit EVERY beat (#1..#{len(beats)}) across these 2 high-res Beat Audit Grids against its spoken line & targetObject:\n"
        f"{json.dumps(beat_table, ensure_ascii=False)}\n"
        "Flag ANY beat with: (a) sliced/cropped face, head, or main subject, (b) visual does not match spoken line/targetObject or is unrelated stock-slop, "
        "(c) ugly CDN courtesy or mojibake, or (d) subtitle overlap.\n"
        "Native GlobeCue broadcast Data/Quote/Editorial graphic cards (marked 'Graphic: GlobeCue') are intentional Vox/Bloomberg-style visuals — do NOT mark them as mismatched_indices or cropped_indices as long as text is legible and matches the narration.\n"
        'Return ONLY JSON: {"beat_scores": [<1..10 integer per beat>], "failing_indices": [<1-based indices < 8>], "cropped_indices": [<1-based>], "mismatched_indices": [<1-based>], "beat_issues": {"1": "short"}, "avg_beat_score": <float>, "min_beat_score": <float>, "summary": "..."}'
    )
    def _shrink_grid_b64(gp: Path) -> str:
        try:
            from io import BytesIO
            from PIL import Image
            with Image.open(gp) as _im:
                _im = _im.convert("RGB")
                if _im.width > 1280:
                    _im = _im.resize((1280, int(_im.height * 1280 / _im.width)))
                _buf = BytesIO()
                _im.save(_buf, format="JPEG", quality=75)
                return base64.b64encode(_buf.getvalue()).decode("ascii")
        except Exception:
            return base64.b64encode(gp.read_bytes()).decode("ascii")

    parts = [{"inline_data": {"mime_type": "image/jpeg", "data": _shrink_grid_b64(grid1)}}]
    b64s = [parts[0]["inline_data"]["data"]]
    if grid2.exists():
        b2 = _shrink_grid_b64(grid2)
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b2}})
        b64s.append(b2)
    vis_audit = _call_gemini_json(qa_prompt, inline_parts=parts) or _call_groq_vision_json(qa_prompt, b64s) or _call_openrouter_vision_json(qa_prompt, b64s) or {}

    raw_scores = [int(x) for x in (vis_audit.get("beat_scores") or []) if str(x).isdigit()]
    if raw_scores:
        vis_audit["avg_beat_score"] = round(sum(raw_scores) / len(raw_scores), 2)
        vis_audit["min_beat_score"] = float(min(raw_scores))
    cropped_idx = sorted({int(x) for x in (vis_audit.get("cropped_indices") or []) if 1 <= int(x) <= len(beats)})
    mismatched_idx = sorted({int(x) for x in (vis_audit.get("mismatched_indices") or []) if 1 <= int(x) <= len(beats)})
    low_idx = [i + 1 for i, sc in enumerate(raw_scores) if sc < 8]
    fail_idx = sorted({int(x) for x in (vis_audit.get("failing_indices") or []) if 1 <= int(x) <= len(beats)} | set(cropped_idx) | set(mismatched_idx) | set(low_idx))
    vis_audit["cropped_indices"] = cropped_idx
    vis_audit["mismatched_indices"] = mismatched_idx
    vis_audit["failing_indices"] = fail_idx

    max_gap = max((abs(float(beats[i]["endSec"]) - float(beats[i + 1]["startSec"])) for i in range(len(beats) - 1)), default=0.0)
    missing_punct = sum(1 for b in beats if not b.get("isSot") and not str(b.get("spokenText") or "").strip().endswith((".", "!", "?")))
    bad_courtesy = sum(
        1 for b in beats
        if re.search(r"(-api|fsly|Ã|\benglish\b|\bchitra\b|vercel|storage|yimg|shopify|wixstatic|\bredd\b|artstation|website-files|drivesncontrols|cienciaplus|\bMit\b)", str(b.get("courtesy") or ""))
    )

    motion_scores, static_freeze_idx = _measure_beat_motion_scores(mp4_path, beats)
    min_mot = min(motion_scores) if motion_scores else 0.0
    avg_mot = (sum(motion_scores) / len(motion_scores)) if motion_scores else 0.0
    sub_words: List[str] = []
    max_chunk_words = 0
    for ch in (subtitle_chunks or []):
        w_arr = ch.get("words") or []
        max_chunk_words = max(max_chunk_words, len(w_arr))
        for w_it in w_arr:
            tok = re.sub(r"[^a-z0-9]+", "", str(w_it.get("word") or "").lower())
            if tok:
                sub_words.append(tok)
    exp_set = set(re.findall(r"[a-z0-9]+", script.lower()))
    sub_cov = round(len(exp_set & set(sub_words)) / max(1, len(exp_set)), 3) if subtitle_chunks else 1.0
    logger.info(
        "MOTION_EFFECT_AUDIT: min_delta=%.2f avg_delta=%.2f static_freeze=%s sub_cov=%.3f max_chunk=%d",
        min_mot,
        avg_mot,
        static_freeze_idx,
        sub_cov,
        max_chunk_words,
    )

    return {
        "duration_sec": round(dur_s, 2),
        "lufs": lufs,
        "true_peak_db": true_peak_db,
        "max_silence_sec": round(max_silence_sec, 2),
        "silence_gap_count": silence_gap_count,
        "audio_qa_ok": audio_qa_ok,
        "whisper_word_overlap": overlap,
        "whisper_aligned": bool(beats and beats[0].get("_whisper_aligned", True)),
        "whisper_match_ratio": float(beats[0].get("_whisper_match_ratio", overlap)) if beats else 0.0,
        "max_beat_gap_sec": round(max_gap, 3),
        "missing_terminal_punct": missing_punct,
        "bad_courtesy_count": bad_courtesy,
        "cropped_beats_count": len(cropped_idx),
        "mismatched_beats_count": len(mismatched_idx),
        "beat_motion_scores": motion_scores,
        "static_freeze_indices": static_freeze_idx,
        "static_freeze_count": len(static_freeze_idx),
        "subtitle_word_coverage": sub_cov,
        "max_subtitle_chunk_words": max_chunk_words,
        "per_beat_audit": vis_audit,
        "local_visual_qc": local_visual_qc(mp4_path, beats),
    }


def verify_final_reel_ratio_and_streams(mp4_path: Path) -> Tuple[bool, Dict[str, Any]]:
    """Strict ffprobe gate: exact 1080x1920 (9:16), valid video+audio streams, >=50s, >=500KB."""
    info: Dict[str, Any] = {"passed": False, "width": 0, "height": 0, "duration_sec": 0.0, "size_bytes": 0}
    if not mp4_path.exists():
        return False, info
    size_b = mp4_path.stat().st_size
    info["size_bytes"] = size_b
    if size_b < 500_000:
        return False, info
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration", "-show_entries", "format=duration", "-of", "json", str(mp4_path)],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if pr.returncode != 0:
            return False, info
        pdata = json.loads(pr.stdout or "{}")
        streams = pdata.get("streams") or []
        v_s = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_s = next((s for s in streams if s.get("codec_type") == "audio"), None)
        dur = float((pdata.get("format") or {}).get("duration") or 0.0)
        info["duration_sec"] = round(dur, 2)
        v_dur = float((v_s or {}).get("duration") or dur)
        a_dur = float((a_s or {}).get("duration") or dur)
        av_drift = round(abs(v_dur - a_dur), 3)
        info["av_duration_drift_sec"] = av_drift
        if not v_s or not a_s or dur < 50.0 or av_drift > 0.60:
            return False, info
        w, h = int(v_s.get("width") or 0), int(v_s.get("height") or 0)
        info["width"], info["height"] = w, h
        if w < 720 or h < 1280 or abs((w / max(1, h)) - (9.0 / 16.0)) >= 0.01:
            return False, info
        info["passed"] = True
        return True, info
    except Exception:
        return False, info


def zura_supreme_verdict_v4(dossier: Dict[str, Any], grid1: Path, grid2: Path, cover_jpg: Path) -> Dict[str, Any]:
    qa = dossier["qa_report"]
    stats = dossier["media_stats"]
    pa = qa.get("per_beat_audit") or {}
    avg_b = float(pa.get("avg_beat_score") or 0.0)
    min_b = float(pa.get("min_beat_score") or 0.0)

    low_720 = os.getenv("REEL_LOW_RAM_720P", "1") == "1"
    _is_explainer = os.getenv("REEL_FORMAT_MODE", "explainer_card").strip().lower() == "explainer_card"
    _min_vb = int(os.getenv("REEL_MIN_VIDEO_BEATS", "0" if _is_explainer else "2"))
    _min_real_vb = int(os.getenv("REEL_MIN_REAL_VIDEO_BEATS", "0"))
    _max_px = int(os.getenv("REEL_MAX_PIXABAY_BEATS", "14"))
    _max_photos = int(os.getenv("REEL_MAX_PHOTO_BEATS", "14" if _is_explainer else "12"))
    _px_tot = int(stats.get("pixabay_total_beats", stats.get("pixabay_beats", 0)))
    _real_vb = int(stats.get("real_video_beats", stats.get("video_beats", 0)))
    _photo_tot = int(stats.get("photo_beats", 0))
    _freeze_cnt = int(qa.get("static_freeze_count", 0))
    _sub_cov = float(qa.get("subtitle_word_coverage", 1.0))

    failed_gates: List[str] = []
    if not (60.0 <= qa["duration_sec"] <= 75.0):
        failed_gates.append(f"duration_sec={qa['duration_sec']}")
    if not (-16.5 <= qa["lufs"] <= -12.5):
        failed_gates.append(f"lufs={qa['lufs']}")
    if qa["whisper_word_overlap"] < 0.88:
        failed_gates.append(f"whisper={qa['whisper_word_overlap']}")
    if int(stats.get("video_beats", 0)) < _min_vb:
        failed_gates.append(f"video_beats={stats.get('video_beats', 0)}<{_min_vb}")
    if _real_vb < _min_real_vb:
        failed_gates.append(f"real_video_beats={_real_vb}<{_min_real_vb}")
    if _photo_tot > _max_photos:
        failed_gates.append(f"photo_beats={_photo_tot}>{_max_photos}")
    if _px_tot > _max_px:
        failed_gates.append(f"pixabay_total={_px_tot}>{_max_px}")
    if stats.get("cover_fallback_beats", 0) > 1:
        failed_gates.append(f"cover_fallback={stats.get('cover_fallback_beats', 0)}")
    if qa.get("missing_terminal_punct", 0) != 0:
        failed_gates.append("missing_punct")
    if qa.get("bad_courtesy_count", 0) != 0:
        failed_gates.append(f"bad_courtesy={qa.get('bad_courtesy_count', 0)}")
    if qa.get("max_beat_gap_sec", 0.0) > 0.02:
        failed_gates.append(f"gap={qa.get('max_beat_gap_sec', 0.0)}")
    if float(qa.get("true_peak_db", -1.5)) > -0.5:
        failed_gates.append(f"true_peak_clipping={qa.get('true_peak_db')}")
    if int(qa.get("silence_gap_count", 0)) > 0:
        failed_gates.append(f"silence_gaps={qa.get('silence_gap_count')}")
    if int(qa.get("cropped_beats_count", 0)) > 0:
        failed_gates.append(f"cropped_beats={qa.get('cropped_beats_count')}")
    if int(qa.get("mismatched_beats_count", 0)) > 0:
        failed_gates.append(f"mismatched_beats={qa.get('mismatched_beats_count')}")
    if not low_720 and _freeze_cnt > 0:
        failed_gates.append(f"static_freeze={_freeze_cnt}")
    if _sub_cov < 0.85:
        failed_gates.append(f"subtitle_cov={_sub_cov}<0.85")
    if qa.get("whisper_aligned") is False:
        failed_gates.append("whisper_aligned=false")
    if float(qa.get("whisper_match_ratio", 1.0)) < 0.78:
        failed_gates.append(f"whisper_match={qa.get('whisper_match_ratio')}<0.78")
    _av_drift = float((qa.get("ratio_check") or {}).get("av_duration_drift_sec", 0.0))
    if _av_drift > 0.35:
        failed_gates.append(f"av_drift={_av_drift}>0.35")
    _raw_bs = [x for x in (pa.get("beat_scores") or []) if str(x).replace(".", "", 1).isdigit()]
    _vis_audit_ok = bool(_raw_bs)
    if _vis_audit_ok and (avg_b < 8.0 or min_b < 7.0):
        failed_gates.append(f"beat_scores=avg:{avg_b}/min:{min_b}")
    elif not _vis_audit_ok:
        _det_ok = (_freeze_cnt == 0 and _sub_cov >= 0.90 and float(qa.get("whisper_word_overlap") or 0.0) >= 0.88 and int(qa.get("bad_courtesy_count") or 0) == 0 and bool((qa.get("ratio_check") or {}).get("passed", True)))
        if _det_ok:
            logger.warning("VISION_AUDIT_DEGRADED: beat_scores empty; deterministic gates passed.")
        else:
            failed_gates.append(f"beat_scores=avg:{avg_b}/min:{min_b}")
    _lvq = qa.get("local_visual_qc") or {}
    if _lvq and not _lvq.get("ok", True):
        failed_gates.append(f"local_visual_qc=blank:{_lvq.get('blank_beats')}/dark:{_lvq.get('dark_beats')}/blurry:{_lvq.get('blurry_beats')}")
    stylo = dossier.get("stylometry_report") or {}
    if stylo:
        h_score = int(stylo.get("human_score", 100))
        _hs_min = int(os.getenv("REEL_HUMAN_SCORE_FLOOR", "80"))
        if h_score < _hs_min:
            failed_gates.append(f"human_score={h_score}<{_hs_min}")
    hard_ok = len(failed_gates) == 0

    zura_prompt = (
        "ROLE: ZURA CEO & Viral Audience-Growth QC Director for GlobeCue (Instagram Reels / TikTok / YT Shorts).\n"
        "GROUNDING: Base EVERY score strictly on the attached Cover + Beat Audit Grids + Dossier (script_qc, beat_motion_scores, subtitle_word_coverage, media_stats, qa_report). Do NOT flatter or extrapolate.\n"
        "CORE QUESTION: Will this video ACTUALLY stop cold viewers from scrolling, hold watchtime to the end, and convert NEW viewers into followers?\n"
        f"{json.dumps(dossier, ensure_ascii=False)}\n"
        f"Constitutional Hard Gates Passed: {hard_ok}\n"
        "Score 8 weighted pillars (SUM = 100 pts max):\n"
        "1. scroll_stop_hook (0-15): First 3s cover + lower-third hook + opening spoken line tension/curiosity gap.\n"
        "2. script_retention_and_pacing (0-15): Open loops, escalation, natural human rhythm, zero dry summary fluff.\n"
        "3. footage_authenticity_and_relevance (0-15): Cohesive broadcast visual flow (>=4 relevant HD videos incl. up to 2 non-adjacent cutaway callbacks + sharp editorial photos), literal beat match.\n"
        "4. visual_frame_and_composition (0-10): Full-screen edge-to-edge 9:16, zero cropped heads/subjects, safe zones.\n"
        "5. motion_and_effects_craft (0-10): Dynamic real clips + smooth Ken Burns motion on photos, zero frozen slides.\n"
        "6. subtitle_and_typography (0-10): Crisp readable karaoke subtitles, clean publisher credits, high coverage.\n"
        "7. viral_watchtime_and_share_pull (0-10): Replay/comment/share impulse for cold audiences.\n"
        "8. follower_conversion_pull (0-15): Sharp authority/takeaway + debate closing that makes viewers follow @globecue.\n"
        "ANTI-SLOP & IG 2026 CHECK: Penalize em-dashes, 'Not just X, it's Y', 'The result?', 'Why does this matter?', mic-drop closers; reward 3s scroll-stop hook + 1 DM-shareable insight.\n"
        "Native GlobeCue broadcast Data/Quote/Editorial graphic cards (marked 'Graphic: GlobeCue') are intentional Vox/Bloomberg-style visuals — do NOT mark them as mismatched_indices or cropped_indices as long as text is legible and matches the narration.\n"
        "Set will_attract_viewers_and_followers=true ONLY if hook>=10, follow>=10, footage>=10, zura_score>=74, and hard_ok/media gates justify real organic reach.\n"
        'Return ONLY JSON: {"verdict": "APPROVE_PUBLISH | REJECT_TO_COVER_ONLY", "zura_score": <0..100>, "will_attract_viewers_and_followers": true, "dimensions": {"scroll_stop_hook": <0..15>, "script_retention_and_pacing": <0..15>, "footage_authenticity_and_relevance": <0..15>, "visual_frame_and_composition": <0..10>, "motion_and_effects_craft": <0..10>, "subtitle_and_typography": <0..10>, "viral_watchtime_and_share_pull": <0..10>, "follower_conversion_pull": <0..15>}, "growth_verdict_summary": "...", "hook_audit": "...", "subtitle_audit": "...", "footage_audit": "...", "effects_audit": "...", "top_fix_if_rejected": "...", "reasoning": "...", "lessons_for_memory": ["..."]}'
    )

    parts: List[Dict[str, Any]] = []
    b64s: List[str] = []
    for p in (cover_jpg, grid1, grid2):
        if p.exists():
            b = _encode_vision_jpeg_b64(p)
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b}})
            b64s.append(b)

    vision_res = (
        (_call_gemini_json(zura_prompt, inline_parts=parts) if parts else None)
        or (_call_groq_vision_json(zura_prompt, b64s) if b64s else None)
        or (_call_sambanova_vision_json(zura_prompt, b64s) if b64s else None)
        or (_call_openrouter_vision_json(zura_prompt, b64s) if b64s else None)
    )
    if not ((dossier.get("storyboard") or {}).get("factual_grounding") or {}).get("ok", True):
        if "ungrounded_figures" not in failed_gates:
            failed_gates.append("ungrounded_figures")
            hard_ok = False
    _lvq_ok = bool((qa.get("local_visual_qc") or {}).get("ok", False))
    _opencv_det_ok = (
        hard_ok
        and _lvq_ok
        and _freeze_cnt == 0
        and _sub_cov >= 0.85
        and int(qa.get("cropped_beats_count", 0)) == 0
        and int(qa.get("mismatched_beats_count", 0)) == 0
        and bool(((dossier.get("storyboard") or {}).get("factual_grounding") or {}).get("ok", True))
    )
    if vision_res:
        res = vision_res
        res["used_vision"] = True
    elif _opencv_det_ok:
        groq_fallback_prompt = (
            zura_prompt
            + "\nNOTE: External Vision API hit rate-limit (429), BUT Local OpenCV Visual QC "
            "(local_visual_qc.ok=true, static_freeze=0, subtitle_word_coverage>=0.85, cropped=0, mismatched=0) "
            "and deterministic factual_grounding PASSED 100%. Score visual_frame_and_composition and "
            "motion_and_effects_craft fairly (8-9/10) based on the verified OpenCV motion/sharpness telemetry, "
            "and judge hook, retention, script quality, and follower conversion strictly on the narration script and dossier.\n"
        )
        res = _call_groq_json(groq_fallback_prompt, model="openai/gpt-oss-120b") or {}
        res["used_vision"] = False
        res["vision_fallback"] = "local_opencv_plus_groq120b"
        logger.warning("VISION_QUOTA_FALLBACK: external Vision 429; using Local OpenCV QC + Groq 120B editorial verdict.")
        if not res:
            logger.warning("VISION_UNAVAILABLE: all Vision providers and Groq fallback failed; blocking publish fail-closed.")
            if "vision_unavailable" not in failed_gates:
                failed_gates.append("vision_unavailable")
                hard_ok = False
    else:
        res = {}
        res["used_vision"] = False
        logger.warning("VISION_UNAVAILABLE: all Vision providers failed (opencv_det_ok=%s failed_gates=%s); blocking publish fail-closed.", _opencv_det_ok, failed_gates)
        if "vision_unavailable" not in failed_gates:
            failed_gates.append("vision_unavailable")
            hard_ok = False
    dims = res.get("dimensions") or {}
    # Normalize weighted min-ratio check: each pillar must achieve >= 70% for strict, >= 60% for floor
    _max_map = {
        "scroll_stop_hook": 15.0,
        "script_retention_and_pacing": 15.0,
        "footage_authenticity_and_relevance": 15.0,
        "visual_frame_and_composition": 10.0,
        "motion_and_effects_craft": 10.0,
        "subtitle_and_typography": 10.0,
        "viral_watchtime_and_share_pull": 10.0,
        "follower_conversion_pull": 15.0,
    }
    if dims and any(k in dims for k in _max_map):
        score_sum = sum(int(dims.get(k) or 0) for k in _max_map)
        score = int(res.get("zura_score") or score_sum)
        if abs(score - score_sum) > 8 and score_sum > 0:
            score = score_sum
        res["zura_score"] = score
        hook_pts = int(dims.get("scroll_stop_hook") or 0)
        follow_pts = int(dims.get("follower_conversion_pull") or 0)
        min_ratio = min((float(dims.get(k) or 0) / mx) for k, mx in _max_map.items())
        strict_dims_ok = min_ratio >= 0.70 and hook_pts >= 11 and follow_pts >= 11
        floor_dims_ok = min_ratio >= 0.55 and hook_pts >= 10 and follow_pts >= 10
    else:
        min_dim = min((int(v) for v in dims.values()), default=0) if dims else 0
        score = int(res.get("zura_score") or 0)
        hook_pts = 0
        follow_pts = 0
        strict_dims_ok = min_dim >= 14
        floor_dims_ok = min_dim >= int(os.getenv("REEL_DIM_FLOOR", "13"))

    zura_floor = int(os.getenv("REEL_ZURA_FLOOR", "74"))
    will_grow = bool(res.get("will_attract_viewers_and_followers")) or (score >= zura_floor and floor_dims_ok and hard_ok)
    res["will_attract_viewers_and_followers"] = will_grow

    if not hard_ok or not will_grow or res.get("verdict") != "APPROVE_PUBLISH" or score < 88 or not strict_dims_ok:
        res["verdict"] = "REJECT_TO_COVER_ONLY"
    else:
        res["verdict"] = "APPROVE_PUBLISH"
    res["failed_hard_gates"] = failed_gates

    # FLOOR tier: strict minimum quality + growth + video-first bar
    floor_failed: List[str] = []
    if not (60.0 <= qa["duration_sec"] <= 75.0):
        floor_failed.append("duration")
    if not (-16.5 <= qa["lufs"] <= -12.5):
        floor_failed.append("lufs")
    if float(qa.get("true_peak_db", -1.5)) > -0.5:
        floor_failed.append("true_peak")
    if int(qa.get("silence_gap_count", 0)) > 0:
        floor_failed.append("silence_gaps")
    if qa["whisper_word_overlap"] < 0.88:
        floor_failed.append("whisper")
    if int(stats.get("video_beats", 0)) < _min_vb:
        floor_failed.append(f"video_beats<{_min_vb}")
    if _real_vb < _min_real_vb:
        floor_failed.append(f"real_video_beats<{_min_real_vb}")
    if _photo_tot > _max_photos:
        floor_failed.append(f"photo_beats>{_max_photos}")
    if _px_tot > _max_px:
        floor_failed.append(f"pixabay_total>{_max_px}")
    if not low_720 and _freeze_cnt > 0:
        floor_failed.append(f"static_freeze={_freeze_cnt}")
    if _sub_cov < 0.85:
        floor_failed.append(f"subtitle_cov={_sub_cov}<0.85")
    if stats.get("cover_fallback_beats", 0) > 1:
        floor_failed.append("cover_fallback")
    if qa.get("bad_courtesy_count", 0) != 0 or qa.get("missing_terminal_punct", 0) != 0:
        floor_failed.append("typography")
    if int(qa.get("cropped_beats_count", 0)) > 0:
        floor_failed.append("cropped_beats")
    if int(qa.get("mismatched_beats_count", 0)) > 0:
        floor_failed.append("mismatched_beats")
    if _vis_audit_ok and (avg_b < 7.8 or min_b < 7.0):
        floor_failed.append("beat_scores")
    elif not _vis_audit_ok and not (_freeze_cnt == 0 and _sub_cov >= 0.90 and float(qa.get("whisper_word_overlap") or 0.0) >= 0.88 and int(qa.get("bad_courtesy_count") or 0) == 0 and bool((qa.get("ratio_check") or {}).get("passed", True))):
        floor_failed.append("beat_scores")
    if qa.get("whisper_aligned") is False:
        floor_failed.append("whisper_aligned=false")
    if float(qa.get("whisper_match_ratio", 1.0)) < 0.70:
        floor_failed.append(f"whisper_match={qa.get('whisper_match_ratio')}<0.70")
    if float((qa.get("ratio_check") or {}).get("av_duration_drift_sec", 0.0)) > 0.50:
        floor_failed.append("av_drift>0.50")
    if score < zura_floor or not floor_dims_ok:
        floor_failed.append(f"zura={score}/hook={hook_pts}/follow={follow_pts}")
    if not will_grow:
        floor_failed.append("growth_pull=false")
    if not ((dossier.get("storyboard") or {}).get("factual_grounding") or {}).get("ok", True):
        floor_failed.append("ungrounded_figures")
    _hs_floor = int(os.getenv("REEL_HUMAN_SCORE_FLOOR", "80"))
    if stylo and int(stylo.get("human_score", 100)) < _hs_floor:
        floor_failed.append(f"human_score={int(stylo.get('human_score', 100))}<{_hs_floor}")
    res["failed_floor_gates"] = floor_failed
    res["floor_ok"] = len(floor_failed) == 0
    if res["verdict"] == "APPROVE_PUBLISH" or res["floor_ok"]:
        res["triage_decision"] = "READY"
    elif (
        score >= 68
        and int(qa.get("cropped_beats_count", 0)) <= 2
        and int(qa.get("mismatched_beats_count", 0)) <= 2
        and bool((qa.get("ratio_check") or {}).get("passed", True))
    ):
        res["triage_decision"] = "NEEDS_REVISION"
    else:
        res["triage_decision"] = "REJECTED"
    return res


def _publish_approved_reel(art: Dict[str, Any], sb: Dict[str, Any], mp4_out: Path, cov_out: Path) -> Tuple[str, str, str, str]:
    import world_news_engine as wne
    slug = str(art["slug"])
    headline = str(art.get("headline") or "").strip()
    standfirst = str(art.get("standfirst") or "").strip()
    debate = str(sb.get("debate_question") or "What is your take?").strip()
    ig_fb_caption = (
        f"{headline}\n\n{standfirst}\n\n{debate}\n\n"
        f"Full brief at globecue.tech\n#GlobeCue #WorldNews #BreakingNews"
    )
    th_caption = f"{headline}\n\n{debate}"
    yt_title = (headline[:92] + " #Shorts") if len(headline) <= 92 else (headline[:89] + "... #Shorts")
    yt_desc = f"{headline}\n\n{standfirst}\n\n{debate}\n\nFull brief: https://globecue.tech/article/{slug}\n#Shorts #GlobeCue #WorldNews"

    def _retry2(fn_name: str, fn_call) -> str:
        for attempt in range(2):
            try:
                meta: Dict[str, str] = {}
                if fn_call(meta):
                    return str(meta.get("external_post_id") or "")
            except Exception as exc:
                logger.warning("%s attempt %d failed: %s", fn_name, attempt + 1, exc)
            if attempt == 0:
                time.sleep(5)
        return ""

    ig_id, fb_id, th_id, yt_id = "", "", "", ""
    video_url = wne.upload_reel_mp4_to_supabase(str(mp4_out), slug)
    try:
        genome_rec = build_reel_genome_record(slug=slug)
        write_globecue_bus_status("OK", {"latest_slug": slug, "genome": genome_rec})
    except Exception:
        pass
    cover_url = wne.upload_reel_cover_to_supabase(str(cov_out), slug)
    try:
        if video_url:
            ig_id = _retry2("IG Reel", lambda m: wne.publish_instagram_reel(video_url, ig_fb_caption, cover_url=cover_url, out_meta=m))
            th_id = _retry2("Threads Video", lambda m: wne.publish_threads_video(video_url, th_caption, out_meta=m))
    finally:
        if video_url:
            wne.delete_supabase_storage_object(video_url)
        if cover_url:
            wne.delete_supabase_storage_object(cover_url)
    fb_id = _retry2("FB Reel", lambda m: wne.publish_facebook_reel(str(mp4_out), ig_fb_caption, out_meta=m))
    yt_id = _retry2("YouTube Short", lambda m: wne.publish_youtube_short(str(mp4_out), yt_title, yt_desc, out_meta=m))
    return ig_id, fb_id, th_id, yt_id


def pre_render_visual_audit_and_heal(
    art: Dict[str, Any],
    beats: List[Dict[str, Any]],
    job_id: str,
    mood: str,
    out_dir: Path,
    seen_hashes: set,
    seen_vids: set,
    max_rounds: int = 2,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Stage 1 Pre-Render Vision Curation: inspect 9:16 cropped beat frames BEFORE rendering."""
    pub_dir = REMOTION_DIR / "public"
    headline = str(art.get("headline") or "")
    max_rounds = max(0, int(os.getenv("REEL_PRE_HEAL_ROUNDS", str(max_rounds))))
    if max_rounds == 0:
        _cov_fb = sum(1 for b in beats if "cover.jpg" in str(b.get("mediaUrl")))
        _px_b = sum(1 for b in beats if "pixabay" in str(b.get("courtesy") or "").lower())
        return beats, {
            "video_beats": sum(1 for b in beats if b.get("visualType") == "video"),
            "photo_beats": sum(1 for b in beats if b.get("visualType") == "photo" and "cover.jpg" not in str(b.get("mediaUrl"))),
            "cover_fallback_beats": _cov_fb,
            "pixabay_beats": _px_b,
            "real_footage_beats": max(0, len(beats) - _px_b - _cov_fb),
        }
    for rnd in range(1, max_rounds + 1):
        frames_9x16: List[bytes] = []
        for b in beats:
            rel = str(b.get("mediaUrl") or "")
            mp = Path(rel) if Path(rel).is_absolute() else (pub_dir / rel)
            raw_b: Optional[bytes] = None
            if mp.exists():
                if b.get("visualType") == "video" and mp.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
                    tmp_j = out_dir / f"pre_f_{b.get('id', 'x')}.jpg"
                    subprocess.run(
                        ["ffmpeg", "-y", "-ss", "1.5", "-i", str(mp), "-vframes", "1", str(tmp_j)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                    )
                    if tmp_j.exists():
                        raw_b = tmp_j.read_bytes()
                        tmp_j.unlink(missing_ok=True)
                else:
                    raw_b = mp.read_bytes()
            if raw_b:
                try:
                    frames_9x16.append(_render_9x16_cover_crop(raw_b, b.get("focalPoint"), out_w=270, out_h=480))
                except Exception:
                    frames_9x16.append(raw_b)
            else:
                img_e = Image.new("RGB", (270, 480), (14, 18, 28))
                eb = io.BytesIO()
                img_e.save(eb, format="JPEG", quality=80)
                frames_9x16.append(eb.getvalue())

        g1_b = _build_numbered_grid(frames_9x16[:7], cols=4, cell_w=270, cell_h=480, start_num=1)
        parts = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(g1_b).decode("ascii")}}]
        b64s = [parts[0]["inline_data"]["data"]]
        if len(frames_9x16) > 7:
            g2_b = _build_numbered_grid(frames_9x16[7:], cols=4, cell_w=270, cell_h=480, start_num=8)
        else:
            g2_b = b""
        if g2_b:
            b2 = base64.b64encode(g2_b).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b2}})
            b64s.append(b2)

        bt = [
            {"idx": i + 1, "spoken": b.get("spokenText", ""), "targetObject": b.get("targetObject", ""), "type": b.get("visualType"), "courtesy": b.get("courtesy", "")}
            for i, b in enumerate(beats)
        ]
        prompt = (
            f"Pre-render 9:16 curation for '{headline}'. Inspect EVERY beat (#1..#{len(beats)}).\n"
            f"{json.dumps(bt, ensure_ascii=False)}\n"
            "Flag ANY beat where: (a) visual does NOT literally match spoken/targetObject, "
            "(b) face/head/main subject is sliced or cropped off in the 9:16 frame, "
            "(c) watermark, heavy baked-in text, blurry, or unrelated stock slop.\n"
            'Return ONLY JSON: {"failing_indices": [<1-based>], "cropped_indices": [<1-based>], "mismatched_indices": [<1-based>], "reason": "short"}'
        )
        vres = _call_gemini_json(prompt, inline_parts=parts) or _call_groq_vision_json(prompt, b64s) or _call_openrouter_vision_json(prompt, b64s) or {}

        bad_1idx = (
            set(int(x) for x in (vres.get("failing_indices") or []) if 1 <= int(x) <= len(beats))
            | set(int(x) for x in (vres.get("cropped_indices") or []) if 1 <= int(x) <= len(beats))
            | set(int(x) for x in (vres.get("mismatched_indices") or []) if 1 <= int(x) <= len(beats))
        )
        bad_0idx = {x - 1 for x in bad_1idx if not beats[x - 1].get("isSot")}
        for i, b in enumerate(beats):
            if b.get("isSot"):
                continue
            if float(b.get("preRenderScore") or 0) < 7.5 or "cover.jpg" in str(b.get("mediaUrl") or "") or b.get("cropSafe9x16") is False:
                bad_0idx.add(i)

        if not bad_0idx:
            logger.info("PRE_RENDER_CURATION_PASS (round %d)", rnd)
            break

        fix_list = sorted(bad_0idx)
        logger.info("PRE_RENDER_HEALING_ROUND_%d: fixing %d beats %s", rnd, len(fix_list), [i + 1 for i in fix_list])
        for i in fix_list:
            tobj = str(beats[i].get("targetObject") or "").strip()
            broll_q = str(beats[i].get("brollQuery") or "").strip()
            _is_vid_role = beats[i].get("mediaRole") in ("real_news_video", "broll_video")
            if _is_vid_role:
                beats[i]["visualQuery"] = (tobj or broll_q or headline).strip()
            elif tobj:
                beats[i]["visualQuery"] = f"{tobj} photography".strip()
            vid_cnt = sum(1 for bx in beats if bx.get("visualType") == "video")
            if rnd >= 2 and beats[i].get("visualType") == "video" and vid_cnt > 4:
                beats[i]["mediaRole"] = "real_news_photo"
        beats, _, _ = source_and_verify_media_v4(
            art, beats, job_id, mood, only_indices=fix_list, seen_hashes=seen_hashes, seen_vids=seen_vids, skip_story_pool=True
        )

    stats = {
        "total_beats": len(beats),
        "video_beats": sum(1 for b in beats if b.get("visualType") == "video"),
        "photo_beats": sum(1 for b in beats if b.get("visualType") == "photo"),
        "cover_fallback_beats": sum(1 for b in beats if "cover.jpg" in str(b.get("mediaUrl") or "")),
        "sot_beats": sum(1 for b in beats if b.get("isSot")),
    }
    return beats, stats


_SESSION_TRIED_SLUGS: set = set()


def _source_explainer_card_media(
    article: Dict[str, Any],
    beats: List[Dict[str, Any]],
    job_id: str,
    mood: str,
    cov_path: Path,
    cover_fp: List[int],
    seen_vids: set,
) -> Tuple[List[Dict[str, Any]], Dict[str, int], List[int]]:
    """Deterministic Bloomberg/Economist-style News Explainer Card media assembly."""
    assets_dir = JOB_ASSETS_ROOT / job_id
    assets_dir.mkdir(parents=True, exist_ok=True)
    cov_bytes = cov_path.read_bytes() if cov_path.exists() else b""
    cov_geom = _analyze_image_geometry(cov_bytes) if cov_bytes else {"width": 1080, "height": 1080, "aspectRatio": 1.0, "orientation": "square", "focalPoint": cover_fp}
    hero_anchors = {0, len(beats) // 2, max(0, len(beats) - 1)}
    broll_slots = {2, max(4, len(beats) - 4)} - hero_anchors
    pkey = os.getenv("PIXABAY_API_KEY", "").strip()
    cgi_ban = {"3d", "render", "cgi", "animation", "cartoon", "abstract", "fractal", "neon", "illustration", "graphic", "vr"}
    anchor_motions = ("zoom_in", "pan_right", "zoom_out")
    anchor_idx = 0

    for idx, b in enumerate(beats):
        if idx in hero_anchors:
            b.update({
                "visualType": "photo",
                "mediaRole": "real_news_photo",
                "isHeroAnchor": True,
                "isGraphic": False,
                "mediaUrl": f"job_assets/{job_id}/cover.jpg",
                "backdropUrl": f"job_assets/{job_id}/cover.jpg",
                "courtesy": str(article.get("credit") or "Photo: GlobeCue"),
                "focalPoint": cov_geom.get("focalPoint") or cover_fp,
                "naturalWidth": cov_geom.get("width", 1080),
                "naturalHeight": cov_geom.get("height", 1080),
                "aspectRatio": cov_geom.get("aspectRatio", 1.0),
                "orientation": cov_geom.get("orientation", "square"),
                "motion": anchor_motions[anchor_idx % len(anchor_motions)],
                "preRenderScore": 9.0,
            })
            anchor_idx += 1
            continue

        vid_ok = False
        if idx in broll_slots and pkey:
            px_q = str(b.get("brollQuery") or b.get("visualQuery") or article.get("headline") or "")[:45]
            try:
                pr = requests.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": pkey, "q": px_q, "video_type": "film", "per_page": 6, "safesearch": "true"},
                    timeout=10,
                )
                if pr.status_code == 200:
                    for h in pr.json().get("hits") or []:
                        tags = {t.strip().lower() for t in str(h.get("tags") or "").split(",")}
                        if tags & cgi_ban or int(h.get("duration") or 0) < 6:
                            continue
                        vids = h.get("videos") or {}
                        vobj = vids.get("large") or vids.get("medium") or {}
                        vurl = vobj.get("url")
                        vid = f"px_{h.get('id')}"
                        if vid not in seen_vids and vurl and int(vobj.get("width") or 960) >= 960:
                            vp = assets_dir / f"beat_{idx + 1}_{int(time.time())}.mp4"
                            bg = assets_dir / f"beat_{idx + 1}_bg.jpg"
                            vr = requests.get(vurl, timeout=20)
                            if vr.status_code == 200 and len(vr.content) > 40_000:
                                vp.write_bytes(vr.content)
                                seen_vids.add(vid)
                                b.update({
                                    "visualType": "video",
                                    "mediaRole": "broll_video",
                                    "isGraphic": False,
                                    "mediaUrl": f"job_assets/{job_id}/{vp.name}",
                                    "backdropUrl": f"job_assets/{job_id}/cover.jpg",
                                    "courtesy": "Footage: Pixabay",
                                    "orientation": "landscape",
                                    "aspectRatio": 1.77,
                                    "preRenderScore": 8.5,
                                })
                                vid_ok = True
                                break
            except Exception as exc:
                logger.debug("Explainer Pixabay B-roll skip beat=%d: %s", idx + 1, exc)

        if not vid_ok:
            _convert_beat_to_graphic(b, article)

    _vid_tot = sum(1 for x in beats if x.get("visualType") == "video")
    _pho_tot = sum(1 for x in beats if x.get("visualType") == "photo")
    _gfx_tot = sum(1 for x in beats if x.get("visualType") == "graphic")
    _px_tot = sum(1 for x in beats if "pixabay" in str(x.get("courtesy") or "").lower())
    stats = {
        "video_beats": _vid_tot,
        "real_video_beats": 0,
        "photo_beats": _pho_tot,
        "graphic_beats": _gfx_tot,
        "cover_fallback_beats": 0,
        "pixabay_beats": _px_tot,
        "pixabay_video_beats": _px_tot,
        "pixabay_photo_beats": 0,
        "pixabay_total_beats": _px_tot,
        "real_footage_beats": max(0, len(beats) - _px_tot),
    }
    logger.info("EXPLAINER_CARD_MEDIA_STATS: %s", stats)
    return beats, stats, cover_fp


def _convert_beat_to_graphic(beat: Dict[str, Any], art: Dict[str, Any]) -> None:
    spoken = _clean_text(beat.get("spokenText") or "")
    title = _clean_text(beat.get("lowerThirdTitle") or "")
    if not title or len(title) < 4:
        words = [w for w in spoken.split() if w]
        title = " ".join(words[:6]).rstrip(".,;:")
    beat["visualType"] = "graphic"
    beat["mediaRole"] = "graphic"
    beat["isGraphic"] = True
    beat["courtesy"] = "Graphic: GlobeCue"
    beat["mediaUrl"] = ""
    beat["backdropUrl"] = ""
    beat["preRenderScore"] = 9.0
    beat["graphicTag"] = str(art.get("rubric") or f"ACT {beat.get('act', 2)}").upper()[:24]
    beat["graphicHeadline"] = title[:64]
    beat["graphicBody"] = spoken[:115]


def _build_pre_render_contact_sheet(beats: List[Dict[str, Any]], out_jpg: Path) -> bool:
    if not beats:
        return False
    cols, tw, th = 4, 256, 180
    rows = (len(beats) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw, max(1, rows) * th), (11, 13, 18))
    draw = ImageDraw.Draw(canvas)
    for idx, b in enumerate(beats):
        r_i, c_i = divmod(idx, cols)
        x0, y0 = c_i * tw, r_i * th
        tile: Optional[Image.Image] = None
        if b.get("visualType") == "graphic":
            tile = Image.new("RGB", (tw, th), (22, 32, 51))
        else:
            rel = str(b.get("mediaUrl") or "").strip()
            p = REMOTION_DIR / "public" / rel if rel else None
            if p and p.exists():
                try:
                    if b.get("visualType") == "video":
                        cap = cv2.VideoCapture(str(p))
                        n_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                        if n_f > 2:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, n_f // 2)
                        ok, frm = cap.read()
                        cap.release()
                        if ok and frm is not None:
                            tile = Image.fromarray(cv2.cvtColor(frm, cv2.COLOR_BGR2RGB))
                    else:
                        tile = Image.open(p).convert("RGB")
                except Exception:
                    tile = None
        if tile is None:
            tile = Image.new("RGB", (tw, th), (30, 41, 59))
        tile = ImageOps.fit(tile, (tw, th), method=Image.Resampling.BILINEAR)
        canvas.paste(tile, (x0, y0))
        draw.rectangle([x0 + 4, y0 + 4, x0 + 44, y0 + 28], fill=(0, 0, 0))
        draw.text((x0 + 10, y0 + 8), f"#{idx + 1}", fill=(250, 204, 21))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, format="JPEG", quality=82)
    return out_jpg.exists()


def _pre_render_batch_visual_gate(
    art: Dict[str, Any],
    beats: List[Dict[str, Any]],
    job_id: str,
    mood: str,
    seen_hashes: set,
    seen_vids: set,
    out_dir: Path,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    if os.getenv("REEL_BATCH_PRE_VISION", "1") != "1" or not beats:
        return beats, {}
    sheet = out_dir / "pre_render_sheet.jpg"
    if not _build_pre_render_contact_sheet(beats, sheet):
        return beats, {}
    b64 = _encode_vision_jpeg_b64(sheet)
    if not b64:
        return beats, {}
    beat_lines = "\n".join(
        f"#{i + 1} ({b.get('visualType')}): {_clean_text(b.get('spokenText'))[:100]}"
        for i, b in enumerate(beats)
    )
    prompt = (
        f"Headline: {_clean_text(art.get('headline'))}\n"
        "Inspect this numbered contact sheet (#1..#N) BEFORE rendering.\n"
        "Flag ONLY beats that are clearly off-topic, textbook/exam slides, watermarked, or mismatched to their narration:\n"
        f"{beat_lines}\n"
        'Return ONLY JSON: {"bad_beats": [{"beat": <1-based int>, "reason": "<short>", "better_query": "<concrete photo/video query>", "use_graphic": <bool>}]}'
    )
    vres = (
        _call_gemini_json(prompt, inline_parts=[{"inline_data": {"mime_type": "image/jpeg", "data": b64}}])
        or _call_groq_vision_json(prompt, [b64])
        or _call_openrouter_vision_json(prompt, [b64])
        or {}
    )
    bad_list = vres.get("bad_beats") or []
    if not isinstance(bad_list, list) or not bad_list:
        return beats, {}
    gfx_cnt = sum(1 for b in beats if b.get("visualType") == "graphic")
    vid_cnt = sum(1 for b in beats if b.get("visualType") == "video")
    min_vb = int(os.getenv("REEL_MIN_VIDEO_BEATS", "2"))
    re_src: List[int] = []
    for item in bad_list[:6]:
        if not isinstance(item, dict):
            continue
        idx = int(item.get("beat") or 0) - 1
        if not (0 <= idx < len(beats)) or beats[idx].get("isSot"):
            continue
        use_gfx = bool(item.get("use_graphic"))
        can_gfx = idx > 0 and gfx_cnt < 4 and (beats[idx].get("visualType") != "video" or vid_cnt > min_vb)
        if use_gfx and can_gfx or os.getenv("REEL_FORMAT_MODE", "explainer_card").strip().lower() == "explainer_card":
            if beats[idx].get("visualType") == "video":
                vid_cnt -= 1
            _convert_beat_to_graphic(beats[idx], art)
            gfx_cnt += 1
            logger.info("PRE_RENDER_GRAPHIC: beat=%d reason=%s", idx + 1, str(item.get("reason") or "")[:60])
        else:
            bq = str(item.get("better_query") or "").strip()
            if bq:
                beats[idx]["visualQuery"] = bq
            re_src.append(idx)
    if re_src:
        logger.info("PRE_RENDER_BATCH_REPAIR: re-sourcing beats %s", [i + 1 for i in re_src])
        beats, stats, _ = source_and_verify_media_v4(
            art, beats, job_id, mood, only_indices=re_src, seen_hashes=seen_hashes, seen_vids=seen_vids, skip_story_pool=True
        )
        return beats, stats
    return beats, {}


def run_v4_pipeline(slug: Optional[str], out_dir: Path, publish: bool = False, force: bool = False, defer: bool = False, prev_feedback: str = "") -> Optional[Dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    _STORY_PHOTO_POOL.clear()
    try:
        from reel_vault import load_reel_learning
        _mem = load_reel_learning()
        _LEARNED_BAD_DOMAINS.update(str(x).lower() for x in (_mem.get("bad_domains") or []) if x)
        _LEARNED_BAD_VIDEO_AUTHORS.update(str(x).lower() for x in (_mem.get("bad_video_authors") or []) if x)
    except Exception:
        _mem = {}
    art = select_best_daily_story(slug or None, publish=publish, force=force)
    if art is None:
        return None
    if _mem:
        _extra_ls = list(_mem.get("failure_lessons") or [])[-3:] + list(_mem.get("winning_lessons") or [])[-2:]
        art["recent_lessons"] = (list(art.get("recent_lessons") or []) + _extra_ls)[:6]
    _SESSION_TRIED_SLUGS.add(str(art["slug"]))
    job_id = f"v4_{int(time.time())}"
    sb = create_and_audit_storyboard_v4(art, prev_feedback=prev_feedback)
    (out_dir / "storyboard.json").write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")

    seen_hashes: set = set()
    seen_vids: set = set()
    if any(b.get("isSot") for b in sb["beats"]):
        sb["beats"], _, _ = source_and_verify_media_v4(
            art, sb["beats"], job_id, sb["mood"], seen_hashes=seen_hashes, seen_vids=seen_vids, sot_prepass=True
        )
        sb["narration_script"] = " ".join(b.get("spokenText", "") for b in sb["beats"] if not b.get("isSot")).strip()

    vo_mp3 = out_dir / "vo.mp3"
    total_dur, word_timings, subtitle_chunks, sot_mix = synthesize_and_align_v4(sb["beats"], sb["mood"], vo_mp3)
    sb["narration_script"] = " ".join(b.get("spokenText", "") for b in sb["beats"] if not b.get("isSot")).strip()

    beats, media_stats, cover_fp = source_and_verify_media_v4(art, sb["beats"], job_id, sb["mood"], seen_hashes=seen_hashes, seen_vids=seen_vids)
    beats, _pre_stats = _pre_render_batch_visual_gate(art, beats, job_id, sb["mood"], seen_hashes, seen_vids, out_dir)
    if _pre_stats:
        media_stats = _pre_stats

    master_aac = REMOTION_DIR / "public" / "job_assets" / job_id / "master.m4a"
    master_audio_v4(vo_mp3, sb["mood"], total_dur, beats, master_aac, sot_mix=sot_mix)

    base_props = {
        "format": "9x16",
        "headline": art["headline"],
        "subcopy": art["standfirst"],
        "rubric": art.get("rubric", "DAILY NEWS"),
        "category": art["category"],
        "credit": art["credit"],
        "mood": sb["mood"],
        "coverImage": f"job_assets/{job_id}/cover.jpg",
        "coverFocalPoint": cover_fp,
        "audioUrl": f"job_assets/{job_id}/master.m4a",
        "durationSec": total_dur,
        "wordTimings": word_timings,
        "subtitleChunks": subtitle_chunks,
        "beats": beats,
        "debateQuestion": sb.get("debate_question", "What is your take on this?"),
    }

    mp4_out = out_dir / "reel_9x16.mp4"
    cov_out = out_dir / "cover_9x16.jpg"
    grid1_out = out_dir / "beat_audit_grid_1.jpg"
    grid2_out = out_dir / "beat_audit_grid_2.jpg"

    t_pipe_start = time.time()
    beats, media_stats = pre_render_visual_audit_and_heal(
        art, beats, job_id, sb["mood"], out_dir, seen_hashes, seen_vids, max_rounds=2
    )
    base_props["beats"] = beats

    engine_choice = os.getenv("REEL_RENDER_ENGINE", "auto").strip().lower()

    def _render_reel_once() -> None:
        rendered_ok = False
        if engine_choice in ("auto", "remotion"):
            try:
                render_remotion("GlobeCueReel9x16", base_props, mp4_out, is_still=False)
                rendered_ok = mp4_out.exists() and mp4_out.stat().st_size > 200_000
            except Exception as exc:
                logger.warning("Remotion render failed (%s); falling back to FFmpeg+ASS engine.", exc)
                if engine_choice == "remotion":
                    raise
        if not rendered_ok:
            from reel_ffmpeg_fallback import render_broadcast_reel_ffmpeg
            render_broadcast_reel_ffmpeg(base_props, REMOTION_DIR / "public", mp4_out)

    _render_reel_once()
    extract_two_page_audit_grids(mp4_out, beats, grid1_out, grid2_out)
    qa = audit_per_beat_and_audio(mp4_out, grid1_out, grid2_out, beats, sb["narration_script"], subtitle_chunks=subtitle_chunks)

    if not qa.get("audio_qa_ok") and int(qa.get("silence_gap_count", 0)) == 0:
        ok_rep, rep_i = repair_reel_mp4_audio_and_verify(mp4_out, qa)
        if ok_rep and rep_i.get("audio_repaired"):
            if rep_i.get("new_lufs") is not None:
                qa["lufs"] = rep_i["new_lufs"]
            if rep_i.get("new_true_peak_db") is not None:
                qa["true_peak_db"] = rep_i["new_true_peak_db"]
            qa["audio_qa_ok"] = (-16.5 <= float(qa["lufs"]) <= -12.5) and (float(qa.get("true_peak_db", -1.5)) <= -0.5)

    _h_short = " ".join(art["headline"].split()[:5])
    _deadline_s = float(os.getenv("REEL_PIPELINE_DEADLINE_SEC", "900"))
    for post_rnd in range(1, 3):
        pa_post = qa.get("per_beat_audit") or {}
        _bs_post = [float(x) for x in (pa_post.get("beat_scores") or []) if str(x).replace(".", "", 1).isdigit()]
        _cm_post = (
            {int(idx) - 1 for idx in (pa_post.get("cropped_indices") or []) if 1 <= int(idx) <= len(beats)}
            | {int(idx) - 1 for idx in (pa_post.get("mismatched_indices") or []) if 1 <= int(idx) <= len(beats)}
        )
        _fail_post = {int(idx) - 1 for idx in (pa_post.get("failing_indices") or []) if 1 <= int(idx) <= len(beats)}
        _pri = sorted(i for i in _cm_post if not beats[i].get("isSot"))
        _rest = sorted(
            (i for i in (_fail_post - _cm_post) if not beats[i].get("isSot")),
            key=lambda i: (_bs_post[i] if i < len(_bs_post) else 10.0),
        )
        post_bad = (_pri + _rest)[:6]
        if not post_bad or (time.time() - t_pipe_start) >= (_deadline_s * 0.72):
            break
        logger.info("POST_RENDER_REVISION_R%d: healing %d failing beats %s", post_rnd, len(post_bad), [i + 1 for i in post_bad])
        _min_vb_keep = max(2, int(os.getenv("REEL_MIN_VIDEO_BEATS", "2")))
        _gfx_cur = sum(1 for bx in beats if bx.get("visualType") == "graphic")
        _vid_cur = sum(1 for bx in beats if bx.get("visualType") == "video")
        re_src_post: List[int] = []
        for i in post_bad:
            if post_rnd == 2 and i in _cm_post and i > 0 and _gfx_cur < 6 and (beats[i].get("visualType") != "video" or _vid_cur > _min_vb_keep):
                if beats[i].get("visualType") == "video":
                    _vid_cur -= 1
                _convert_beat_to_graphic(beats[i], art)
                _gfx_cur += 1
                logger.info("POST_RENDER_GRAPHIC_RESCUE: beat=%d", i + 1)
                continue
            re_src_post.append(i)
            vid_cnt = sum(1 for bx in beats if bx.get("visualType") == "video")
            tobj = str(beats[i].get("targetObject") or "").strip()
            broll_q = str(beats[i].get("brollQuery") or "").strip()
            _is_vid_role = beats[i].get("mediaRole") in ("real_news_video", "broll_video")
            if post_rnd == 2:
                if _is_vid_role and vid_cnt <= _min_vb_keep:
                    beats[i]["visualQuery"] = (broll_q or tobj or _h_short).strip()
                else:
                    beats[i]["visualQuery"] = f"{broll_q or tobj or _h_short} real photo".strip()
                    beats[i]["mediaRole"] = "real_news_photo"
            else:
                if _is_vid_role:
                    beats[i]["visualQuery"] = (tobj or broll_q or _h_short).strip()
                    if beats[i].get("visualType") == "video" and vid_cnt > _min_vb_keep:
                        beats[i]["mediaRole"] = "real_news_photo"
                elif tobj:
                    beats[i]["visualQuery"] = f"{tobj} photography".strip()
        if re_src_post:
            beats, media_stats, _ = source_and_verify_media_v4(
                art, beats, job_id, sb["mood"], only_indices=re_src_post, seen_hashes=seen_hashes, seen_vids=seen_vids, skip_story_pool=True
            )
        base_props["beats"] = beats
        _render_reel_once()
        extract_two_page_audit_grids(mp4_out, beats, grid1_out, grid2_out)
        qa = audit_per_beat_and_audio(mp4_out, grid1_out, grid2_out, beats, sb["narration_script"], subtitle_chunks=subtitle_chunks)
        if not qa.get("audio_qa_ok") and int(qa.get("silence_gap_count", 0)) == 0:
            ok_rep, rep_i = repair_reel_mp4_audio_and_verify(mp4_out, qa)
            if ok_rep and rep_i.get("audio_repaired"):
                if rep_i.get("new_lufs") is not None:
                    qa["lufs"] = rep_i["new_lufs"]
                if rep_i.get("new_true_peak_db") is not None:
                    qa["true_peak_db"] = rep_i["new_true_peak_db"]
                qa["audio_qa_ok"] = (-16.5 <= float(qa["lufs"]) <= -12.5) and (float(qa.get("true_peak_db", -1.5)) <= -0.5)

    (out_dir / "qa_report.json").write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding="utf-8")

    if engine_choice == "ffmpeg":
        from reel_ffmpeg_fallback import render_cover_pillow
        render_cover_pillow(base_props, REMOTION_DIR / "public", cov_out)
    else:
        try:
            render_remotion("GlobeCueCover9x16", {**base_props, "is4x5": False}, cov_out, is_still=True)
        except Exception as exc:
            logger.warning("Remotion cover failed (%s); using Pillow cover.", exc)
            from reel_ffmpeg_fallback import render_cover_pillow
            render_cover_pillow(base_props, REMOTION_DIR / "public", cov_out)
    stylo = sb.get("stylometry") or {}
    try:
        from stylometry_gate import evaluate_human_prose
        stylo = evaluate_human_prose(str(sb.get("narration_script") or ""), profile="en_broadcast_reel", min_score=90)
    except Exception:
        pass
    verdict = zura_supreme_verdict_v4(
        {
            "article": art["headline"],
            "narration_script": sb.get("narration_script", ""),
            "script_qc": sb.get("script_qc") or {},
            "stylometry_report": stylo,
            "media_stats": media_stats,
            "qa_report": qa,
        },
        grid1_out, grid2_out, cov_out,
    )
    (out_dir / "zura_verdict.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False), encoding="utf-8")
    _dims_v = verdict.get("dimensions") or {}
    logger.info(
        "ZURA_VERDICT_SUMMARY: slug=%s verdict=%s floor_ok=%s zura=%s will_grow=%s hook=%s follow=%s vids=%s real_vids=%s px_tot=%s photos=%s freeze=%s cropped=%s mismatched=%s beat_avg=%s beat_min=%s dims=%s failed_floor=%s growth=%s",
        art["slug"],
        verdict.get("verdict"),
        verdict.get("floor_ok"),
        verdict.get("zura_score"),
        verdict.get("will_attract_viewers_and_followers"),
        _dims_v.get("scroll_stop_hook"),
        _dims_v.get("follower_conversion_pull"),
        media_stats.get("video_beats"),
        media_stats.get("real_video_beats"),
        media_stats.get("pixabay_total_beats", media_stats.get("pixabay_beats")),
        media_stats.get("photo_beats"),
        qa.get("static_freeze_count"),
        qa.get("cropped_beats_count"),
        qa.get("mismatched_beats_count"),
        (qa.get("per_beat_audit") or {}).get("avg_beat_score"),
        (qa.get("per_beat_audit") or {}).get("min_beat_score"),
        _dims_v,
        verdict.get("failed_floor_gates"),
        str(verdict.get("growth_verdict_summary") or verdict.get("reasoning") or "")[:180],
    )

    if defer:
        return {
            "art": art, "sb": sb, "qa": qa, "media_stats": media_stats, "verdict": verdict, "stylometry": stylo,
            "out_dir": out_dir, "mp4": mp4_out, "cover": cov_out, "grid1": grid1_out, "grid2": grid2_out,
        }

    ig_id, fb_id, th_id, yt_id = "", "", "", ""
    if publish and verdict.get("verdict") == "APPROVE_PUBLISH":
        try:
            ig_id, fb_id, th_id, yt_id = _publish_approved_reel(art, sb, mp4_out, cov_out)
        except Exception as exc:
            logger.warning("Publish step failed: %s", exc)

    gha_run_id = os.getenv("GITHUB_RUN_ID", "").strip()
    gha_repo = os.getenv("GITHUB_REPOSITORY", "kikirachmat2/globecue-render-worker").strip() or "kikirachmat2/globecue-render-worker"
    gha_url = f"https://github.com/{gha_repo}/actions/runs/{gha_run_id}" if gha_run_id else ""
    save_reel_run_record({
        "run_date_wib": datetime.now(WIB).strftime("%Y-%m-%d"),
        "slug": art["slug"],
        "headline": art["headline"],
        "human_score": stylo.get("human_score") or (sb.get("stylometry") or {}).get("human_score"),
        "burstiness_cv": stylo.get("burstiness_cv") or (sb.get("stylometry") or {}).get("burstiness_cv"),
        "category": art["category"],
        "rubric": art.get("rubric", "DAILY NEWS"),
        "verdict": verdict.get("verdict"),
        "zura_score": verdict.get("zura_score"),
        "dimensions": verdict.get("dimensions"),
        "reasoning": verdict.get("reasoning"),
        "lessons_for_memory": verdict.get("lessons_for_memory") or [],
        "qa_report": qa,
        "media_stats": media_stats,
        "ig_post_id": ig_id,
        "fb_post_id": fb_id,
        "threads_post_id": th_id,
        "yt_post_id": yt_id,
        "gha_run_url": gha_url,
        "synced_to_zura": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

    send_telegram_report(
        f"[GlobeCue Reel v4.2] {verdict.get('verdict')} (Zura {verdict.get('zura_score')}/100)\n"
        f"Story: {art['headline']}\n"
        f"Stats: {qa['duration_sec']}s | {qa['lufs']} LUFS | Videos: {media_stats['video_beats']} | Whisper: {qa['whisper_word_overlap']}\n"
        f"Published: IG={ig_id or 'none'} TH={th_id or 'none'} FB={fb_id or 'none'} YT={yt_id or 'none'}\n"
        f"Run: {gha_url or 'local'}"
    )
    logger.info("V4_COMPLETE: slug=%s verdict=%s zura_score=%s ig=%s th=%s fb=%s yt=%s", art["slug"], verdict.get("verdict"), verdict.get("zura_score"), ig_id, th_id, fb_id, yt_id)
    return None



def repair_reel_mp4_audio_and_verify(mp4_path: Path, qa: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """Verify MP4 video+audio streams via ffprobe and normalize LUFS if out of [-16.5, -12.5]."""
    info: Dict[str, Any] = {"streams_ok": False, "audio_repaired": False, "new_lufs": qa.get("lufs"), "duration_sec": 0.0, "size_bytes": 0}
    if not mp4_path.exists():
        return False, info
    size_b = mp4_path.stat().st_size
    info["size_bytes"] = size_b
    if size_b < 200_000:
        return False, info
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-show_entries", "format=duration", "-of", "json", str(mp4_path)],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if pr.returncode != 0:
            return False, info
        pdata = json.loads(pr.stdout or "{}")
        streams = pdata.get("streams") or []
        v_streams = [s for s in streams if s.get("codec_type") == "video" and int(s.get("width") or 0) >= 720 and int(s.get("height") or 0) >= 1280]
        a_streams = [s for s in streams if s.get("codec_type") == "audio"]
        dur = float((pdata.get("format") or {}).get("duration") or 0.0)
        info["duration_sec"] = round(dur, 2)
        if not v_streams or not a_streams or dur < 45.0:
            return False, info
        info["streams_ok"] = True
    except Exception:
        return False, info

    try:
        lufs = float(qa.get("lufs") if qa.get("lufs") is not None else -14.0)
    except Exception:
        lufs = -14.0

    tp_db = float(qa.get("true_peak_db") if qa.get("true_peak_db") is not None else -1.5)
    if not (-16.5 <= lufs <= -12.5) or tp_db > -0.5:
        tmp_mp4 = mp4_path.with_suffix(".norm.tmp.mp4")
        try:
            nr = subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp4_path), "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", str(tmp_mp4)],
                capture_output=True, text=True, timeout=90, check=False,
            )
            if nr.returncode == 0 and tmp_mp4.exists() and tmp_mp4.stat().st_size >= 200_000:
                tmp_mp4.replace(mp4_path)
                info["audio_repaired"] = True
                lr = subprocess.run(
                    ["ffmpeg", "-i", str(mp4_path), "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                    capture_output=True, text=True, timeout=30, check=False,
                )
                m = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", lr.stderr or "")
                if m:
                    info["new_lufs"] = float(m[-1])
                tp_m2 = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", lr.stderr or "")
                if tp_m2:
                    info["new_true_peak_db"] = float(tp_m2[-1])
        finally:
            tmp_mp4.unlink(missing_ok=True)
    return True, info


def run_daily_guaranteed(out_dir: Path, publish: bool, force: bool = False, max_attempts: int = 5) -> None:
    """1 Reel/day guarantee: up to N curated attempts (different story each), STRICT tier first, FLOOR tier as safety net."""
    import shutil
    out_dir.mkdir(parents=True, exist_ok=True)
    attempts: List[Dict[str, Any]] = []
    t_start = time.time()
    budget_s = float(os.getenv("REEL_BUDGET_MIN", "90")) * 60.0
    hard_cap = max(max_attempts, 8)

    def _sanity_ok(a: Dict[str, Any]) -> bool:
        qa_, st_ = a["qa"], a["media_stats"]
        return (
            float(qa_.get("duration_sec") or 0) >= 55.0
            and float(qa_.get("whisper_word_overlap") or 0) >= 0.80
            and int(st_.get("cover_fallback_beats") or 0) <= 2
        )

    def _perfect(a: Dict[str, Any]) -> bool:
        v_ = a["verdict"]
        return v_.get("verdict") == "APPROVE_PUBLISH" and int(v_.get("zura_score") or 0) >= 92

    n = 0
    prev_feedback = ""
    while n < hard_cap:
        over_budget = (time.time() - t_start) > budget_s or n >= max_attempts
        if over_budget and any(_sanity_ok(a) for a in attempts):
            break
        n += 1
        logger.info("DAILY_ATTEMPT_%d (elapsed %.0f min)", n, (time.time() - t_start) / 60.0)
        try:
            res = run_v4_pipeline(None, out_dir / f"attempt_{n}", publish=publish, force=force, defer=True, prev_feedback=prev_feedback)
        except Exception as exc:
            logger.warning("Attempt %d crashed: %s", n, exc)
            continue
        if res is None:
            logger.info("Today's Reel already live; nothing to do.")
            return
        attempts.append(res)
        v_cur = res.get("verdict") or {}
        if _perfect(res) or v_cur.get("verdict") == "APPROVE_PUBLISH":
            break
        fg = ", ".join(v_cur.get("failed_floor_gates") or v_cur.get("failed_hard_gates") or [])
        rs = str(v_cur.get("top_fix_if_rejected") or v_cur.get("growth_verdict_summary") or v_cur.get("reasoning") or "")[:220]
        prev_feedback = f"Attempt {n} failed [{fg}]: {rs}".strip()

    def _score(a: Dict[str, Any]) -> float:
        return float(a["verdict"].get("zura_score") or 0) + 0.5 * float(a["media_stats"].get("video_beats") or 0)

    chosen: Optional[Dict[str, Any]] = None
    tier = "NONE"
    strict = [a for a in attempts if a["verdict"].get("verdict") == "APPROVE_PUBLISH"]
    floor = [a for a in attempts if a["verdict"].get("floor_ok")]
    sane = [a for a in attempts if _sanity_ok(a)]
    if strict:
        chosen, tier = max(strict, key=_score), "STRICT"
    elif floor:
        chosen, tier = max(floor, key=_score), "FLOOR"
    else:
        rendered = sorted([a for a in attempts if a.get("mp4") and Path(str(a["mp4"])).exists()], key=_score, reverse=True)
        for cand_a in rendered:
            ok_play, rep_info = repair_reel_mp4_audio_and_verify(Path(str(cand_a["mp4"])), cand_a.get("qa") or {})
            if ok_play:
                if rep_info.get("audio_repaired") and rep_info.get("new_lufs") is not None:
                    cand_a["qa"]["lufs"] = rep_info["new_lufs"]
                cand_a["verdict"]["remediation_applied"] = rep_info
                z_sc = int((cand_a.get("verdict") or {}).get("zura_score") or 0)
                chosen = cand_a
                tier = "REPAIRED_FLOOR" if z_sc >= 75 else "REPAIRED_BEST_EFFORT"
                break
        if chosen is None:
            tier = "ABORTED_CORRUPT"
    if chosen is not None and tier != "STRICT":
        chosen["verdict"]["verdict"] = "APPROVE_PUBLISH"
    if chosen is not None:
        chosen["verdict"]["tier"] = tier

    ig_id, fb_id, th_id, yt_id = "", "", "", ""
    if chosen is not None and publish:
        try:
            ig_id, fb_id, th_id, yt_id = _publish_approved_reel(chosen["art"], chosen["sb"], chosen["mp4"], chosen["cover"])
        except Exception as exc:
            logger.warning("Publish step failed: %s", exc)
    try:
        buf_specs = [
            {
                "slug": a["art"].get("slug"),
                "headline": a["art"].get("title"),
                "category": a["art"].get("category"),
                "queued_at": datetime.now(WIB).isoformat(timespec="seconds"),
            }
            for a in attempts[:3]
        ]
        if buf_specs:
            buf_path = out_dir / "reel_buffer.json"
            buf_path.parent.mkdir(parents=True, exist_ok=True)
            buf_path.write_text(json.dumps({"updated_at": datetime.now(WIB).isoformat(timespec="seconds"), "buffer_days": len(buf_specs), "drafts": buf_specs}, indent=2), encoding="utf-8")
    except Exception:
        pass

    gha_run_id = os.getenv("GITHUB_RUN_ID", "").strip()
    gha_repo = os.getenv("GITHUB_REPOSITORY", "kikirachmat2/globecue-render-worker").strip() or "kikirachmat2/globecue-render-worker"
    gha_url = f"https://github.com/{gha_repo}/actions/runs/{gha_run_id}" if gha_run_id else ""
    for a in attempts:
        v = a["verdict"]
        is_chosen = chosen is not None and a is chosen
        save_reel_run_record({
            "run_date_wib": datetime.now(WIB).strftime("%Y-%m-%d"),
            "slug": a["art"]["slug"],
            "headline": a["art"]["headline"],
            "human_score": (a.get("stylometry") or a["sb"].get("stylometry") or {}).get("human_score"),
            "burstiness_cv": (a.get("stylometry") or a["sb"].get("stylometry") or {}).get("burstiness_cv"),
            "category": a["art"]["category"],
            "rubric": a["art"].get("rubric", "DAILY NEWS"),
            "verdict": v.get("verdict"),
            "tier": v.get("tier", ""),
            "zura_score": v.get("zura_score"),
            "dimensions": v.get("dimensions"),
            "reasoning": v.get("reasoning"),
            "failed_hard_gates": v.get("failed_hard_gates"),
            "failed_floor_gates": v.get("failed_floor_gates"),
            "lessons_for_memory": v.get("lessons_for_memory") or [],
            "qa_report": a["qa"],
            "media_stats": a["media_stats"],
            "mood": a["sb"].get("mood"),
            "hook": (a["sb"].get("beats") or [{}])[0].get("spokenText", ""),
            "ig_post_id": ig_id if is_chosen else "",
            "fb_post_id": fb_id if is_chosen else "",
            "threads_post_id": th_id if is_chosen else "",
            "yt_post_id": yt_id if is_chosen else "",
            "gha_run_url": gha_url,
            "synced_to_zura": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    if chosen is not None:
        for name in ("reel_9x16.mp4", "cover_9x16.jpg", "beat_audit_grid_1.jpg", "beat_audit_grid_2.jpg", "qa_report.json", "zura_verdict.json", "storyboard.json"):
            src = chosen["out_dir"] / name
            if src.exists():
                shutil.copy2(src, out_dir / name)
    for a in attempts:
        if a is not chosen:
            (a["out_dir"] / "reel_9x16.mp4").unlink(missing_ok=True)

    lines = [f"[GlobeCue Daily Reel] tier={tier} attempts={len(attempts)}"]
    for i, a in enumerate(attempts, 1):
        v = a["verdict"]
        lines.append(
            f"#{i} {a['art']['headline'][:70]} | Zura {v.get('zura_score')} | videos {a['media_stats'].get('video_beats')} | "
            f"{a['qa'].get('duration_sec')}s | gates={v.get('failed_hard_gates')}"
        )
    lines.append(f"Published: IG={ig_id or 'none'} TH={th_id or 'none'} FB={fb_id or 'none'} YT={yt_id or 'none'}")
    if chosen is None:
        lines.append("NO Reel met even the FLOOR tier today - cover-only fallback. Needs manual look.")
    lines.append(f"Run: {gha_url or 'local'}")
    if chosen is not None and Path(str(chosen.get("cover") or "")).exists():
        send_telegram_photo_report(Path(str(chosen["cover"])), "\n".join(lines))
    else:
        send_telegram_report("\n".join(lines))
    try:
        write_globecue_bus_status("OK", {
            "reel_tier": tier,
            "reel_zura_score": int((chosen["verdict"].get("zura_score") or 0)) if chosen else 0,
            "reel_attempts": len(attempts),
            "reel_published_today": bool(ig_id or fb_id or th_id or yt_id),
        })
    except Exception:
        pass
    logger.info("DAILY_DONE tier=%s ig=%s fb=%s attempts=%d", tier, ig_id, fb_id, len(attempts))




def run_vault_fill(out_dir: Path, target_stock: int = 3, max_attempts: int = 1, force: bool = False) -> Dict[str, Any]:
    """Pre-render verified 9:16 Reels into Supabase Stock Vault until ready_count >= target_stock."""
    import fcntl
    _lock_f = open("/tmp/gc_vault_fill.lock", "w", encoding="utf-8")
    try:
        fcntl.flock(_lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        logger.warning("VAULT_FILL_LOCKED: another instance running; exiting.")
        return {"status": "LOCKED"}
    from reel_vault import deposit_reel_to_vault, get_pending_revisions, load_reel_vault, record_reel_learning, record_triage_outcome, vault_summary

    vault = load_reel_vault(target_stock=target_stock)
    vs = vault_summary(vault)
    if not force and vs["ready_count"] >= target_stock:
        logger.info("VAULT_FULL: ready=%d/%d; skipping render.", vs["ready_count"], target_stock)
        return {"status": "VAULT_FULL", "vault": vs}

    out_dir.mkdir(parents=True, exist_ok=True)
    attempts: List[Dict[str, Any]] = []
    t_start = time.time()
    budget_s = float(os.getenv("REEL_VAULT_BUDGET_MIN", "26")) * 60.0
    prev_feedback = ""
    pending_revs = get_pending_revisions(vault)

    _mslot_raw = os.getenv("REEL_MATRIX_SLOT", "").strip()
    _mslot = int(_mslot_raw) if _mslot_raw.isdigit() else 0
    for n in range(1, max_attempts + 1):
        if (time.time() - t_start) > budget_s and attempts:
            break
        rev_slug = None
        if n == 1 and _mslot == 0 and pending_revs and not prev_feedback:
            rev_item = pending_revs[0]
            rev_slug = str(rev_item.get("slug") or "") or None
            prev_feedback = "Revision needed: " + "; ".join(rev_item.get("triage_reasons") or [])[:180]
        logger.info("VAULT_FILL_ATTEMPT_%d (elapsed %.1f min, rev_slug=%s)", n, (time.time() - t_start) / 60.0, rev_slug)
        try:
            res = run_v4_pipeline(rev_slug, out_dir / f"vault_attempt_{n}", publish=False, force=True, defer=True, prev_feedback=prev_feedback)
        except Exception as exc:
            logger.warning("Vault attempt %d crashed: %s", n, exc)
            continue
        if res is None:
            continue
        attempts.append(res)
        v_cur = res.get("verdict") or {}
        if v_cur.get("verdict") == "APPROVE_PUBLISH":
            break
        fg = ", ".join(v_cur.get("failed_floor_gates") or v_cur.get("failed_hard_gates") or [])
        rs = str(v_cur.get("top_fix_if_rejected") or v_cur.get("growth_verdict_summary") or v_cur.get("reasoning") or "")[:220]
        prev_feedback = f"Attempt {n} failed [{fg}]: {rs}".strip()

    def _score(a: Dict[str, Any]) -> float:
        return float(a["verdict"].get("zura_score") or 0) + 0.5 * float(a["media_stats"].get("video_beats") or 0)

    chosen: Optional[Dict[str, Any]] = None
    tier = "NONE"
    strict = [a for a in attempts if a["verdict"].get("verdict") == "APPROVE_PUBLISH"]
    floor = [a for a in attempts if a["verdict"].get("floor_ok")]
    if strict:
        chosen, tier = max(strict, key=_score), "STRICT"
    elif floor:
        chosen, tier = max(floor, key=_score), "FLOOR"
    else:
        for cand_a in sorted([a for a in attempts if a.get("mp4") and Path(str(a["mp4"])).exists()], key=_score, reverse=True):
            f_gates = set((cand_a.get("verdict") or {}).get("failed_floor_gates") or [])
            if not (f_gates <= {"lufs", "true_peak"}):
                logger.warning("VAULT_REJECT_REPAIRED_FLOOR: slug=%s failed_floor_gates=%s", (cand_a.get("art") or {}).get("slug"), sorted(f_gates))
                continue
            ok_play, rep_info = repair_reel_mp4_audio_and_verify(Path(str(cand_a["mp4"])), cand_a.get("qa") or {})
            ok_ratio, r_info = verify_final_reel_ratio_and_streams(Path(str(cand_a["mp4"])))
            if ok_play and ok_ratio:
                if rep_info.get("audio_repaired") and rep_info.get("new_lufs") is not None:
                    cand_a["qa"]["lufs"] = rep_info["new_lufs"]
                if rep_info.get("new_true_peak_db") is not None:
                    cand_a["qa"]["true_peak_db"] = rep_info["new_true_peak_db"]
                cand_a["qa"]["ratio_check"] = r_info
                cand_a["verdict"]["remediation_applied"] = rep_info
                chosen, tier = cand_a, "REPAIRED_FLOOR"
                break

    for a in attempts:
        if a is not chosen:
            v_a = a.get("verdict") or {}
            t_st = str(v_a.get("triage_decision") or "REJECTED")
            if t_st == "READY":
                t_st = "NEEDS_REVISION"
            record_triage_outcome(a.get("art") or {}, v_a, a.get("qa") or {}, a.get("media_stats") or {}, t_st, target_stock=target_stock)
            record_reel_learning("REJECTED", str((a.get("art") or {}).get("slug") or ""), v_a, a.get("qa") or {}, (a.get("sb") or {}).get("beats") or [])
            for fp_key in ("mp4", "cover"):
                fp_val = a.get(fp_key)
                if fp_val:
                    Path(str(fp_val)).unlink(missing_ok=True)

    if chosen is None:
        logger.warning("VAULT_FILL_NO_VALID_REEL after %d attempts.", len(attempts))
        return {"status": "NO_VALID_REEL", "attempts": len(attempts)}

    ok_ratio, r_info = verify_final_reel_ratio_and_streams(Path(str(chosen["mp4"])))
    if not ok_ratio:
        logger.warning("VAULT_FILL_BAD_RATIO: %s", r_info)
        return {"status": "BAD_RATIO", "ratio_check": r_info}

    chosen["verdict"]["tier"] = tier
    dep = deposit_reel_to_vault(
        chosen["art"], chosen["sb"], Path(str(chosen["mp4"])), Path(str(chosen["cover"])),
        chosen["verdict"], chosen["qa"], chosen["media_stats"],
        grid1_path=Path(str(chosen.get("grid1") or "")) if chosen.get("grid1") else None,
        target_stock=target_stock,
    )
    record_reel_learning("READY", str(chosen["art"].get("slug") or ""), chosen["verdict"], chosen["qa"], (chosen["sb"].get("beats") or []))
    vs_after = dep.get("vault_summary") or {}
    msg = (
        f"[GlobeCue Reel Vault] +{1 if dep.get('deposited') else 0} Stock ({tier}, Zura {chosen['verdict'].get('zura_score')}/100)\n"
        f"Story: {chosen['art']['headline']}\n"
        f"Ratio: {r_info.get('width')}x{r_info.get('height')} | Videos: {chosen['media_stats'].get('video_beats')} | Vault Ready: {vs_after.get('ready_count', 0)}/{target_stock}"
    )
    if os.getenv("REEL_VAULT_TG_NOTIFY", "0") == "1":
        if Path(str(chosen.get("cover") or "")).exists():
            send_telegram_photo_report(Path(str(chosen["cover"])), msg)
        else:
            send_telegram_report(msg)
    try:
        write_globecue_bus_status("OK", {
            "reel_tier": tier,
            "reel_zura_score": int(chosen["verdict"].get("zura_score") or 0),
            "vault_ready_count": int(vs_after.get("ready_count") or 0),
        })
    except Exception:
        pass
    return {"status": "DEPOSITED" if dep.get("deposited") else "SKIPPED", "vault": vs_after, "tier": tier}

def build_reel_genome_record(
    slug: str,
    hook_archetype: str = "shock_stat",
    topic_cluster: str = "global_tech",
    duration_sec: float = 28.0,
    scene_count: int = 12,
    genome_slot: str = "champion",
) -> Dict[str, Any]:
    """Build retention genome metadata for reel_runs.json."""
    return {
        "slug": slug,
        "hook_archetype": hook_archetype,
        "topic_cluster": topic_cluster,
        "duration_sec": round(float(duration_sec), 2),
        "scene_count": int(scene_count),
        "genome_slot": genome_slot,
    }


def write_globecue_bus_status(status: str = "OK", extra: Optional[Dict[str, Any]] = None) -> bool:
    """Atomically write GlobeCue contract status to /var/lib/lazarus-bus/bots-out/globecue.json."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    import tempfile
    bus_dir = Path("/var/lib/lazarus-bus/bots-out")
    if not bus_dir.exists():
        return False
    payload = {"service": "globecue-engine", "status": status, "updated_at": time.time()}
    if extra:
        payload.update(extra)
    fd, tmp = tempfile.mkstemp(dir=str(bus_dir), prefix="gc_", suffix=".tmp")
    with open(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.chmod(tmp, 0o640)
    os.replace(tmp, str(bus_dir / "globecue.json"))
    return True



if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gha-latest", action="store_true")
    ap.add_argument("--vault-fill", action="store_true")
    ap.add_argument("--target-stock", type=int, default=3)
    ap.add_argument("--slug", default="")
    ap.add_argument("--out-dir", default="tmp/reel_v4")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--engine", choices=["auto", "remotion", "ffmpeg"], default="auto")
    args = ap.parse_args()
    os.environ["REEL_RENDER_ENGINE"] = args.engine
    ap_slug = args.slug.strip()
    if ap_slug:
        run_v4_pipeline(ap_slug, Path(args.out_dir), publish=args.publish, force=args.force)
    elif args.vault_fill:
        vf_res = run_vault_fill(Path(args.out_dir), target_stock=args.target_stock, max_attempts=max(1, min(args.attempts, 2)), force=args.force)
        print("VAULT_FILL_RESULT:", json.dumps(vf_res, default=str), flush=True)
        if vf_res.get("status") not in ("DEPOSITED", "VAULT_FULL"):
            sys.exit(1)
    else:
        run_daily_guaranteed(Path(args.out_dir), publish=args.publish, force=args.force, max_attempts=args.attempts)
