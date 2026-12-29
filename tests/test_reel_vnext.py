"""Unit tests for GlobeCue Reels vNext (Zero-LLM)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_queue import merge_queue_items
from engine.reel_vnext import (
    build_reel_plan,
    normalize_key_figures,
    pick_candidate_article,
)


def _sample_article(slug: str = "test-story", swapped_kf: bool = False, with_inline: bool = True) -> dict:
    kf = (
        [
            {"label": "Sony updated its privacy policy to allow user data in AI model training.", "value": "THE NEWS"},
            {"label": "Players currently lack an explicit opt-out toggle in console settings.", "value": "WHY IT MATTERS"},
            {"label": "Regulators in Europe may review the new policy language next quarter.", "value": "WHAT'S NEXT"},
        ]
        if swapped_kf
        else [
            {"label": "THE NEWS", "value": "Sony updated its privacy policy to allow user data in AI model training."},
            {"label": "WHY IT MATTERS", "value": "Players currently lack an explicit opt-out toggle in console settings."},
            {"label": "WHAT'S NEXT", "value": "Regulators in Europe may review the new policy language next quarter."},
        ]
    )
    blocks = [
        {"type": "paragraph", "text": "Sony recently updated its privacy policy to include machine learning development across its platform. The revised terms apply to millions of active PlayStation accounts worldwide."},
        {"type": "quote", "text": "Clear user consent remains the central benchmark for digital platform trust."},
        {"type": "paragraph", "text": "Industry analysts expect other major console makers to clarify their own data rules later this year."},
        {"type": "paragraph", "text": "Consumer advocacy groups have already requested clearer opt-out controls for gamers."},
    ]
    if with_inline:
        blocks.insert(1, {"type": "inline_image", "url": "https://example.com/inline.jpg", "caption": "Console", "credit": "Photo: Wire"})
    return {
        "slug": slug,
        "title": "PlayStation updates privacy policy regarding AI training data",
        "standfirst": "Did you know that Sony updated its privacy policy to include AI model training across user accounts?",
        "category": "tech",
        "hero_image_url": "https://example.com/hero.webp",
        "hero_credit": "Photo: Dexerto / Wire",
        "key_figures": kf,
        "body_blocks": blocks,
        "sources": [{"name": "Dexerto", "url": "https://dexerto.com/example"}],
        "published_at": "2026-12-29T10:00:00+00:00",
    }


def test_normalize_key_figures_swapped_and_truncated():
    kf = normalize_key_figures([
        {"label": "Short truncated text", "value": "THE NEWS"},
        {"label": "Full complete sentence explaining why this policy shift matters globally.", "value": "WHY IT MATTERS"},
    ])
    assert "THE NEWS" not in kf
    assert kf["WHY IT MATTERS"].startswith("Full complete sentence")


def test_build_reel_plan_handles_swapped_kf_and_inline_photo():
    plan = build_reel_plan(_sample_article(swapped_kf=True, with_inline=True))
    assert len(plan["scenes"]) == 6
    assert plan["scenes"][0]["visualType"] == "hero_photo"
    assert plan["scenes"][2]["visualType"] == "inline_photo"
    assert plan["scenes"][3]["visualType"] == "quote_card"
    assert "Did you know" not in plan["scenes"][0]["narration"]
    assert "—" not in json.dumps(plan)


def test_build_reel_plan_falls_back_cleanly_without_inline_or_quote():
    art = _sample_article(swapped_kf=False, with_inline=False)
    art["body_blocks"] = [b for b in art["body_blocks"] if b["type"] != "quote"]
    plan = build_reel_plan(art)
    assert len(plan["scenes"]) == 6
    assert plan["scenes"][2]["visualType"] == "editorial_card"
    assert plan["scenes"][3]["visualType"] == "editorial_card"


def test_pick_candidate_article_skips_queued_and_separates_slots():
    a1 = _sample_article("slug-1")
    a2 = _sample_article("slug-2")
    a2["title"] = "Second distinct global economy story for slot one"
    a3 = _sample_article("slug-3")
    a3["title"] = "Third distinct world affairs story already ready"
    queue = {"items": [{"slug": "slug-3", "status": "READY", "updated_at": 9999999999.0}]}
    c0 = pick_candidate_article([a1, a2, a3], queue, slot=0)
    c1 = pick_candidate_article([a1, a2, a3], queue, slot=1)
    assert c0 is not None and c1 is not None
    assert c0["slug"] != c1["slug"]
    assert c0["slug"] != "slug-3" and c1["slug"] != "slug-3"


def test_merge_queue_items_prefers_published_over_ready():
    merged = merge_queue_items(
        [{"slug": "s1", "status": "READY", "updated_at": 200.0}],
        [{"slug": "s1", "status": "PUBLISHED", "updated_at": 100.0}],
    )
    assert len(merged) == 1
    assert merged[0]["status"] == "PUBLISHED"
