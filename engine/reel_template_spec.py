"""Canonical Broadcast Reel Template v5.0 for GlobeCue.

Single source of truth for both the primary Remotion renderer and the
FFmpeg + Pillow + ASS Karaoke fallback renderer.
"""

from __future__ import annotations

from typing import Dict, List

TEMPLATE_VERSION = "v6.3-broadcast-motion"

# Canvas & Output Law
WIDTH = 1080
HEIGHT = 1920
FPS = 30
CRF = 18
AUDIO_LUFS = -14.0
AUDIO_TP = -1.5

# Duration Law (STRICT >= 60s)
MIN_DURATION_SEC = 60.5
TARGET_VO_MIN_SEC = 60.5
TARGET_VO_MAX_SEC = 69.5
MAX_DURATION_SEC = 75.0
OUTRO_TAIL_SEC = 2.5
WORD_COUNT_MIN = 142
WORD_COUNT_MAX = 162
BEAT_COUNT_MIN = 14
BEAT_COUNT_MAX = 15

# 5-Act Broadcast Arc
ACTS: List[Dict[str, object]] = [
    {"act": 1, "name": "HOOK", "window_sec": (0.0, 6.0), "beats": 2, "goal": "Scroll-stopping cold open + shock stat/contrarian fact, real event footage"},
    {"act": 2, "name": "CONTEXT", "window_sec": (6.0, 20.0), "beats": 3, "goal": "What happened & who is involved (real news footage / portrait / optional SOT clip)"},
    {"act": 3, "name": "EVIDENCE_DATA", "window_sec": (20.0, 40.0), "beats": 4, "goal": "Core proof, real clips + 1-2 animated Stat Cards (overlayStat, never < 2.0s)"},
    {"act": 4, "name": "STAKES_IMPACT", "window_sec": (40.0, 56.0), "beats": 3, "goal": "Global/human escalation & real-world consequences"},
    {"act": 5, "name": "TAKEAWAY_DEBATE", "window_sec": (56.0, 69.5), "beats": 2, "goal": "Crisp verdict + polarizing comment-driving question + 2.5s Debate Outro"},
]

# Visual Quality & Framing Law
MIN_VIDEO_WIDTH = 640
MIN_VIDEO_HEIGHT = 360
PREFER_VIDEO_WIDTH = 1280
MIN_PHOTO_LONG_EDGE = 900
MIN_PHOTO_SHORT_EDGE = 540
MIN_PHOTO_SHARPNESS = 45.0
MIN_VIDEO_BEATS = 5
MAX_COVER_FALLBACK = 1

# Safe-zone coordinates matching Remotion
HEADER_TOP = 292
HOOK_CARD_TOP = 330
SUBTITLE_BOTTOM = 610
SUBTITLE_MAX_WIDTH = 720
CINEMA_STAGE_TOP = 390
CINEMA_STAGE_HEIGHT = 820

# Subtitle Sync Law
SUBTITLE_MAX_WORDS_PER_CHUNK = 3
WHISPER_OVERLAP_MIN = 0.88

# v5.1 Full-Screen & Overlay Rules
FULL_SCREEN_COVER = True
SHOW_TOP_PROGRESS_BAR = False
SOURCE_CREDIT_POSITION = "bottom_right"
SOURCE_CREDIT_RIGHT = 220
SOURCE_CREDIT_BOTTOM = 565
