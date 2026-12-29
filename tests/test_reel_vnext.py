"""Unit tests for GlobeCue Editorial v3."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_vnext import build_editorial_beats, verify_global_subtitle_sync
from engine.visual_researcher import detect_geo_location, research_article_visuals


def _sample_article():
    return {
        "slug": "china-ai-data-centers-debt",
        "title": "Traditional Chinese companies load up on debt for AI data centers",
        "standfirst": "Industrial firms across China are borrowing billions to build AI computing hubs.",
        "category": "tech",
        "hero_image_url": "https://example.com/hero.webp",
        "body_blocks": [
            {"type": "paragraph", "text": "Steel and textile manufacturers are pivoting toward server farms to capture AI demand."},
            {"type": "paragraph", "text": "Analysts warn that rapid debt expansion could pressure balance sheets if utilization lags."},
        ],
        "sources": [{"name": "Reuters", "url": "https://reuters.com"}],
    }


def test_detect_geo_location():
    geo = detect_geo_location("Traditional Chinese companies load up on debt", "")
    assert geo is not None
    assert geo[2] == "China"


def test_visual_researcher_skips_dry_articles():
    dry = {"slug": "dry", "title": "Dry", "hero_image_url": "", "category": "world"}
    with patch("engine.visual_researcher.search_pixabay_videos", return_value=[]):
        assert research_article_visuals([dry], "key", min_clips=4) is None


def test_build_editorial_beats_and_global_subtitle_sync():
    art = _sample_article()
    with patch("engine.reel_vnext._generate_10_beat_script_llm", return_value=None):
        beats = build_editorial_beats(art, ["c0.mp4", "c1.mp4", "c2.mp4", "c3.mp4"], "hero.jpg")
    assert len(beats) == 10
    assert beats[0]["visualType"] == "newspaper_hook"
    assert beats[3]["visualType"] == "map_zoom"

    # Simulate global-timeline captions across all 10 beats
    captions = []
    cursor = 0
    for b in beats:
        b["startFrame"] = cursor
        b["durationInFrames"] = 120
        words = [{"word": w, "startFrame": cursor + 10, "endFrame": cursor + 100} for w in b["narration"].split()[:4]]
        captions.append({"words": words, "startFrame": cursor + 5, "endFrame": cursor + 115, "theme": b["theme"]})
        cursor += 120
    res = verify_global_subtitle_sync(captions, beats, duration_sec=cursor / 30.0)
    assert res["ok"] is True
    assert res["matched_beats"] == 10
