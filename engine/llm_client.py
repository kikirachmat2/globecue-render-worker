"""Live 2026 Multi-Key LLM & Vision Client for GlobeCue-Render-Worker."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

GROQ_MODELS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
GEMINI_VISION_MODELS = ("gemini-3.1-flash-lite", "gemini-flash-latest", "gemini-3-flash-preview")


def _collect_keys(prefix: str, count: int = 5) -> List[str]:
    out: List[str] = []
    for i in range(1, count + 1):
        k = os.getenv(prefix if i == 1 else f"{prefix}_{i}", "").strip()
        if k and k not in out:
            out.append(k)
    return out


def _extract_json(raw: str) -> Optional[Dict[str, Any]]:
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", raw or "", flags=re.IGNORECASE)
    cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except ValueError:
                return None
    return None


def call_text_json(prompt: str, temperature: float = 0.4) -> Tuple[Optional[Dict[str, Any]], str]:
    """Call live 2026 Groq -> Gemini text models returning (json_dict, provider_tag_or_err)."""
    last_err = "no_keys"
    for gk in _collect_keys("GROQ_API_KEY"):
        for mod in GROQ_MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {gk}", "Content-Type": "application/json"},
                    json={
                        "model": mod,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": temperature,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=22,
                )
                if r.status_code == 200:
                    txt = r.json()["choices"][0]["message"]["content"]
                    obj = _extract_json(txt)
                    if obj:
                        return obj, f"groq:{mod}"
                last_err = f"groq:{mod}:http_{r.status_code}"
            except Exception as exc:
                last_err = f"groq:{mod}:{exc}"

    for gmk in _collect_keys("GEMINI_API_KEY"):
        for mod in GEMINI_VISION_MODELS[:2]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent",
                    headers={"Content-Type": "application/json", "x-goog-api-key": gmk},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": temperature},
                    },
                    timeout=22,
                )
                if r.status_code == 200:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    obj = _extract_json(txt)
                    if obj:
                        return obj, f"gemini:{mod}"
                last_err = f"gemini:{mod}:http_{r.status_code}"
            except Exception as exc:
                last_err = f"gemini:{mod}:{exc}"

    return None, last_err


def call_vision_json(prompt: str, image_path: Path, temperature: float = 0.1) -> Tuple[Optional[Dict[str, Any]], str]:
    """Call live 2026 Gemini Vision models returning (json_dict, provider_tag_or_err)."""
    if not image_path.exists():
        return None, "image_missing"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    last_err = "no_gemini_keys"
    for gmk in _collect_keys("GEMINI_API_KEY"):
        for mod in GEMINI_VISION_MODELS:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent",
                    headers={"Content-Type": "application/json", "x-goog-api-key": gmk},
                    json={
                        "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": temperature},
                    },
                    timeout=28,
                )
                if r.status_code == 200:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    obj = _extract_json(txt)
                    if obj:
                        return obj, f"gemini:{mod}"
                last_err = f"gemini:{mod}:http_{r.status_code}"
            except Exception as exc:
                last_err = f"gemini:{mod}:{exc}"
    return None, last_err
