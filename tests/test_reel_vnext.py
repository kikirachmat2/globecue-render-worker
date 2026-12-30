"""Unit tests for GlobeCue 3-Tier Visual Waterfall + Yellow Stamp."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_vnext import build_yellow_stamp_beats, subdivide_fast_photo_cuts, verify_global_subtitle_sync
from engine.visual_researcher import pick_best_article_for_video


def _sample_article(slug: str = "test-story"):
    return {
        "slug": slug,
        "title": "Traditional Chinese companies load up on debt for AI data centers",
        "standfirst": "Industrial firms across China are borrowing billions to build AI computing hubs.",
        "category": "tech",
        "hero_image_url": "https://example.com/hero.webp",
        "body_blocks": [{"type": "paragraph", "text": "Steel and textile manufacturers are pivoting toward server farms."}],
        "sources": [{"name": "Reuters", "url": "https://reuters.com"}],
    }


def test_pick_best_article_prefers_most_dailymotion_hits():
    a1 = _sample_article("no-vid")
    a2 = _sample_article("has-vid")
    with patch("engine.visual_researcher._search_dailymotion", side_effect=[[], [{"id": "x1"}, {"id": "x2"}, {"id": "x3"}, {"id": "x4"}]]):
        picked = pick_best_article_for_video([a1, a2])
    assert picked is not None and picked["slug"] == "has-vid"


def test_3tier_beats_and_subtitle_sync():
    art = _sample_article()
    visuals = [{"kind": "video", "src": f"t1_{i}.mp4"} for i in range(4)] + [{"kind": "photo", "src": f"t2_{i}.jpg"} for i in range(5)]
    with patch("engine.reel_vnext._generate_engaging_script", return_value=[f"Beat {i} unique fact about China AI debt." for i in range(9)]):
        beats = build_yellow_stamp_beats(art, visuals)
    assert len(beats) == 9
    assert beats[0]["kind"] == "video"
    captions = []
    cursor = 0
    for b in beats:
        b["startFrame"] = cursor
        b["durationInFrames"] = 130
        words = [{"word": w, "startFrame": cursor + 10, "endFrame": cursor + 110} for w in b["narration"].split()[:4]]
        captions.append({"words": words, "startFrame": cursor + 5, "endFrame": cursor + 125})
        cursor += 130
    fast = subdivide_fast_photo_cuts(beats, visuals, max_frames=120)
    assert len(fast) >= 9
    res = verify_global_subtitle_sync(captions, beats, duration_sec=cursor / 30.0)
    assert res["ok"] is True
