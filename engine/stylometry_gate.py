"""Shared Pure-Stdlib Anti-AI-Slop & Stylometry Curation Gate (EN + ID).

Zero external Python dependencies (<5 MB RAM, <5 ms). Optionally invokes the
Rust `sloppy` CLI when installed for English prose. Mirrored byte-identically
between `Personal AI/core/stylometry_gate.py` and `GlobeCue/engine/stylometry_gate.py`.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

_EN_SLOP_PATTERNS = [
    r"\bdelve(?:s|d|ing)?\b",
    r"\bpivotal\b",
    r"\bcrucial(?:ly)?\b",
    r"\btapestry\b",
    r"\btestament\b",
    r"\bunderscor(?:e|es|ed|ing)\b",
    r"\bamidst\b",
    r"\blandscape\b",
    r"\bmultifaceted\b",
    r"\bnuanced\b",
    r"\brealm\b",
    r"\bgame[- ]changer\b",
    r"\bunprecedented\b",
    r"\bstark reminder\b",
    r"\bthis trend shows how\b",
    r"\bhighlights this trend\b",
    r"\bthe research examines how\b",
    r"\bmarks a significant\b",
    r"\bserves as a\b",
    r"\bever[- ]evolving\b",
    r"\bbuckle up\b",
    r"\bhere'?s what you need to know\b",
    r"\bin today'?s fast[- ]paced\b",
    r"\bsave this for later and send it to a friend\b",
    r"\bwhat is your take on this\b",
    r"\bgold rush\b",
    r"\bseismic shift\b",
    r"(?:^|\.\s+)(?:moreover|furthermore|additionally|notably|ultimately),",
]

_EN_ANTITHESIS_PATTERNS = [
    r"\bnot just [^.,;]{3,60},?\s+(?:but|it'?s)\b",
    r"\bnot only [^.,;]{3,60},?\s+but also\b",
]

_ID_SLOP_PATTERNS = [
    r"\bnamun\b",
    r"\bkendati\b",
    r"\bsejatinya\b",
    r"\boleh karena itu\b",
    r"\bdalam rangka\b",
    r"\bdi era (?:ai|digital)\b",
    r"\byang sering dilupakan\b",
    r"\bbukan cuma [^.,]{3,60},?\s+tapi\b",
    r"\b(?:dulu|sekarang):\s*",
    r"\bada yang senasib\b",
    r"\bada yang (?:udah|juga|pernah)[^.?]{0,40}\?",
    r"\bmenurut kalian\b",
    r"\bsetuju gak\b",
    r"\bgimana menurut\b",
    r"\bpilih:\s*a\)",
]

_ID_SYCOPHANCY_OPENER_RE = re.compile(r"^\s*(?:setuju|betul|benar banget|poin bagus|menarik banget)[,!\s]", re.I)
_AI_PUNCT_RE = re.compile(r"[—–‑;…]")


def _find_sloppy_bin() -> Optional[str]:
    found = shutil.which("sloppy")
    if found:
        return found
    for d in (os.path.expanduser("~/.local/bin"), "/usr/local/bin", "/usr/bin"):
        p = os.path.join(d, "sloppy")
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def _run_sloppy_rust(text: str) -> List[str]:
    exe = _find_sloppy_bin()
    if not exe or not text.strip():
        return []
    try:
        proc = subprocess.run([exe], input=text[:8000], capture_output=True, text=True, timeout=3)
        hits = []
        for ln in (proc.stdout or "").splitlines():
            s = ln.strip()
            if s and not s.startswith(("Score", "score", "---", "===")):
                hits.append(s[:100])
        return hits[:8]
    except Exception:
        return []


def clean_prose_punctuation(text: str) -> str:
    """Deterministically scrubs AI punctuation without breaking hyphens or grammar."""
    s = str(text or "")
    s = re.sub(r"([A-Za-z0-9])–([A-Za-z0-9])", r"\1-\2", s)
    s = s.replace("—", ", ").replace("–", ", ").replace("‑", "-").replace("…", "...")
    s = re.sub(r";\s*([a-z])", lambda m: ". " + m.group(1).upper(), s)
    s = s.replace(";", ".")
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _sentence_burstiness(text: str) -> tuple[float, int]:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if len(s.split()) >= 2]
    if len(sents) < 3:
        return 0.35, len(sents)
    lens = [len(s.split()) for s in sents]
    mean = sum(lens) / len(lens)
    if mean <= 0:
        return 0.0, len(sents)
    var = sum((x - mean) ** 2 for x in lens) / len(lens)
    return round(math.sqrt(var) / mean, 3), len(sents)


def _mattr(words: List[str], window: int = 25) -> float:
    if not words:
        return 1.0
    if len(words) <= window:
        return round(len(set(words)) / len(words), 3)
    ratios = [len(set(words[i : i + window])) / window for i in range(len(words) - window + 1)]
    return round(sum(ratios) / len(ratios), 3)


def evaluate_human_prose(
    text: str,
    profile: str = "en_newsroom",
    recent_texts: Optional[List[str]] = None,
    min_score: Optional[int] = None,
) -> Dict[str, Any]:
    raw = (text or "").strip()
    words = re.findall(r"[A-Za-z0-9']+", raw.lower())
    cv, sent_count = _sentence_burstiness(raw)
    mattr = _mattr(words)
    is_en = profile.startswith("en_")

    slop_pats = _EN_SLOP_PATTERNS if is_en else _ID_SLOP_PATTERNS
    slop_hits: List[str] = []
    for pat in slop_pats:
        m = re.search(pat, raw, re.I)
        if m:
            slop_hits.append(m.group(0).strip())

    antithesis_hits: List[str] = []
    if is_en:
        for pat in _EN_ANTITHESIS_PATTERNS:
            m = re.search(pat, raw, re.I)
            if m:
                antithesis_hits.append(m.group(0).strip())

    punct_hits = list(dict.fromkeys(_AI_PUNCT_RE.findall(raw)))
    if not is_en and "*" in raw:
        punct_hits.append("*")

    sloppy_rust_hits = _run_sloppy_rust(raw) if is_en else []

    defects: List[str] = []
    score = 100

    if slop_hits:
        score -= min(45, 18 * len(slop_hits))
        defects.append(f"slop_cliches:{','.join(slop_hits[:3])}")
    if antithesis_hits:
        score -= 15 * len(antithesis_hits)
        defects.append("ai_antithesis_symmetry")
    if punct_hits:
        score -= min(25, 10 * len(punct_hits))
        defects.append(f"ai_punctuation:{''.join(punct_hits)}")
    _cv_min = 0.16 if profile == "en_broadcast_reel" else 0.25
    if profile in ("en_newsroom", "en_broadcast_reel") and sent_count >= 4 and cv < _cv_min:
        score -= 18
        defects.append(f"low_burstiness_cv:{cv}")
    if profile == "en_newsroom" and len(words) >= 120 and mattr < 0.58:
        score -= 12
        defects.append(f"low_lexical_diversity:{mattr}")
    if profile == "id_tech_builder" and "?" in raw:
        score -= 25
        defects.append("forbidden_question_mark")
    if profile in ("id_social_reply", "en_social_reply") and _ID_SYCOPHANCY_OPENER_RE.search(raw):
        score -= 30
        defects.append("sycophantic_opener")

    if recent_texts and len(words) >= 2:
        opener = " ".join(words[:2])
        for rt in recent_texts[:20]:
            rw = re.findall(r"[A-Za-z0-9']+", (rt or "").lower())
            if len(rw) >= 2 and " ".join(rw[:2]) == opener:
                score -= 15
                defects.append(f"repeated_opener:{opener}")
                break

    score = max(0, min(100, score))
    threshold = (
        int(min_score)
        if min_score is not None
        else (90 if profile in ("en_broadcast_reel", "id_tech_builder") else 80)
    )
    passed = score >= threshold and not slop_hits and not (profile == "id_tech_builder" and "?" in raw)
    rewrite_instructions = (
        f"Fix these AI-tell defects: {'; '.join(defects)}. "
        "Vary sentence lengths naturally (mix crisp 5-8 word lines with 14-20 word lines) and use concrete human phrasing."
        if defects else ""
    )
    return {
        "passed": passed,
        "human_score": score,
        "threshold": threshold,
        "burstiness_cv": cv,
        "mattr": mattr,
        "slop_hits": slop_hits,
        "antithesis_hits": antithesis_hits,
        "punctuation_hits": punct_hits,
        "sloppy_rust_hits": sloppy_rust_hits,
        "defects": defects,
        "rewrite_instructions": rewrite_instructions,
    }
