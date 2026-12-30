"""Unit tests for GlobeCue Real News Photos + Fast-Cut Yellow Stamp."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_vnext import build_yellow_stamp_beats, subdivide_fast_photo_cuts, verify_global_subtitle_sync
from engine.visual_researcher import collect_article_photo_urls, research_article_visuals


def _sample_article():
    return {
        "slug": "china-ai-data-centers-debt",
        "title": "Traditional Chinese companies load up on debt for AI data centers",
        "standfirst": "Industrial firms across China are borrowing billions to build AI computing hubs.",
        "category": "tech",
        "hero_image_url": "https://example.com/hero.webp",
        "body_blocks": [
            {"type": "inline_image", "url": "https://example.com/inline.jpg"},
            {"type": "paragraph", "text": "Steel and textile manufacturers are pivoting toward server farms to capture AI demand."},
        ],
        "sources": [{"name": "Reuters", "url": "https://reuters.com"}],
    }


def test_collect_real_news_photos_blocks_stock_domains():
    art = _sample_article()
    with patch("engine.visual_researcher._serper_image_search", return_value=["https://reuters.com/p1.jpg", "https://shutterstock.com/bad.jpg"]):
        urls = collect_article_photo_urls(art, "serper-key")
    assert "https://example.com/hero.webp" in urls
    assert "https://reuters.com/p1.jpg" in urls
    assert all("shutterstock" not in u for u in urls)


def test_visual_researcher_skips_dry_articles():
    dry = {"slug": "dry", "title": "Dry", "hero_image_url": "", "category": "world"}
    assert research_article_visuals([dry], "key", min_photos=6) is None


def test_fast_cut_subdivision_and_subtitle_sync():
    art = _sample_article()
    photos = [f"p{i}.jpg" for i in range(12)]
    with patch("engine.reel_vnext._generate_engaging_script", return_value=[f"Beat {i} unique fact about China AI debt." for i in range(9)]):
        beats = build_yellow_stamp_beats(art, photos)
    assert len(beats) == 9
    captions = []
    cursor = 0
    for b in beats:
        b["startFrame"] = cursor
        b["durationInFrames"] = 140
        words = [{"word": w, "startFrame": cursor + 10, "endFrame": cursor + 120} for w in b["narration"].split()[:4]]
        captions.append({"words": words, "startFrame": cursor + 5, "endFrame": cursor + 135})
        cursor += 140
    fast_beats = subdivide_fast_photo_cuts(beats, photos, max_frames=105)
    assert len(fast_beats) == 18
    res = verify_global_subtitle_sync(captions, beats, duration_sec=cursor / 30.0)
    assert res["ok"] is True
