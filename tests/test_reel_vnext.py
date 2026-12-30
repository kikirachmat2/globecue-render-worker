"""Unit tests for GlobeCue Footage-First + Storyboard-First Surgical Pipeline."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_vnext import (
    apply_surgical_repairs,
    verify_global_subtitle_sync,
    write_footage_matched_script,
    zura_final_video_curator,
)
from engine.visual_researcher import (
    _is_blocked_url,
    _thumb_is_clean,
    extract_clean_visual_queries,
    prescan_articles_by_footage,
    title_matches_article,
)


def test_title_matches_article_blocks_competing_and_non_latin():
    art = "Meta AI chief made private remarks about job losses"
    assert title_matches_article("Meta AI chief faces backlash over job remarks", art) is True
    assert title_matches_article("Apple AI chief steps down amid reorganization", art) is False
    assert title_matches_article("Meta AI പ്രമുഖൻ പറഞ്ഞത്", art) is False
    assert title_matches_article("Our Pookie CM reaction shorts", art) is False
    assert title_matches_article("Public building color order in city", "Tamil Nadu orders color change for public building") is False


def test_extract_clean_visual_queries_avoids_raw_headline():
    art = {"title": "Hackers steal secret code from Google Gemini AI models", "category": "tech"}
    qs = extract_clean_visual_queries(art)
    assert len(qs) >= 2
    assert all(len(q.split()) <= 4 for q in qs)
    assert "Hackers steal secret code" not in qs[0]


def test_thumb_is_clean_rejects_near_black_frame(tmp_path: Path):
    from PIL import Image

    dark = tmp_path / "dark.jpg"
    Image.new("RGB", (640, 360), (5, 5, 5)).save(dark)
    assert _thumb_is_clean(dark) is False


def test_blocked_domains_rejects_adobe_ftcdn_and_png():
    assert _is_blocked_url("https://as2.ftcdn.net/v2/jpg/12345.jpg") is True
    assert _is_blocked_url("https://stock.adobe.com/images/server.jpg") is True
    assert _is_blocked_url("https://svgsilh.com/png-512/875164.png") is True
    assert _is_blocked_url("https://example.com/photo.png?w=800") is True
    assert _is_blocked_url("https://static.independent.co.uk/2026/01/16/19/Meta_Data_Center_51049.jpg") is False


def test_prescan_ranks_video_rich_article_first():
    arts = [
        {"slug": "no-vid", "title": "Quiet policy update today", "hero_image_url": "https://example.com/a.jpg"},
        {"slug": "has-vid", "title": "Meta AI data center expansion", "hero_image_url": "https://example.com/b.jpg"},
    ]

    def fake_dm(q, limit=6):
        if "Meta" in q:
            return [{"id": "x1", "title": "Meta AI data center tour"}]
        return []

    with (
        patch("engine.visual_researcher._search_dailymotion", side_effect=fake_dm),
        patch("engine.visual_researcher._quick_bing_photos", return_value=["https://example.com/p1.jpg"]),
    ):
        ranked = prescan_articles_by_footage(arts, max_scan=10)
    assert ranked[0]["slug"] == "has-vid"
    assert ranked[0]["_prescan"]["score"] > ranked[1]["_prescan"]["score"]


def test_zura_final_curator_is_fail_closed(tmp_path: Path):
    fake_img = tmp_path / "p.jpg"
    fake_img.write_bytes(b"jpg")
    with patch("engine.reel_vnext.call_vision_json", return_value=(None, "gemini:http_404")):
        res = zura_final_video_curator(fake_img, "Test", [{"narration": "Beat 1"}])
    assert res["verdict"] == "REJECT"
    assert res["score"] == 0


def test_zura_final_curator_rejects_below_76_or_bad_beats(tmp_path: Path):
    fake_img = tmp_path / "p.jpg"
    fake_img.write_bytes(b"jpg")
    with patch("engine.reel_vnext.call_vision_json", return_value=({"verdict": "APPROVE", "score": 70, "reason": "ok"}, "gemini:3.1")):
        res = zura_final_video_curator(fake_img, "Test", [{"narration": "Beat 1"}])
    assert res["verdict"] == "REJECT"

    with patch(
        "engine.reel_vnext.call_vision_json",
        return_value=({"verdict": "APPROVE", "score": 85, "bad_beats": [{"beat_id": "b2", "issue": "face_cut_off", "fix": "switch_cinematic_fit"}], "reason": "b2"}, "gemini:3.1"),
    ):
        res2 = zura_final_video_curator(fake_img, "Test", [{"narration": "Beat 1"}])
    assert res2["verdict"] == "REJECT"


def test_apply_surgical_repairs_switches_cinematic_fit_and_replaces_bad_beat():
    beats = [
        {"id": "b1", "kind": "video", "src": "a.mp4", "backdropSrc": "bg_a.jpg", "framing": "full_bleed", "focusX": 0.5},
        {"id": "b2", "kind": "photo", "src": "b.jpg", "backdropSrc": "bg_b.jpg", "framing": "full_bleed", "focusX": 0.5},
    ]
    bad = [
        {"beat_id": "b1", "issue": "face_cut_off", "fix": "switch_cinematic_fit"},
        {"beat_id": "b2", "issue": "watermark", "fix": "replace_visual"},
    ]
    unused = [{"kind": "photo", "src": "clean.jpg", "backdropSrc": "bg_clean.jpg", "framing": "full_bleed", "focusX": 0.4}]
    repaired, changes = apply_surgical_repairs(beats, bad, unused)
    assert changes == 2
    assert repaired[0]["framing"] == "cinematic_fit"
    assert repaired[1]["src"] == "clean.jpg"


def test_write_footage_matched_script_assigns_unique_tiles_and_unused_pool():
    art = {"title": "Test Story", "standfirst": "Facts about global tech growth in 2026."}
    clean = [
        {"tile_id": i, "tier": "T2-IMG", "kind": "photo", "src": f"img_{i}.jpg", "backdropSrc": f"bg_{i}.jpg", "summary": f"scene {i}"}
        for i in range(1, 9)
    ]
    fake_llm = {
        "stamp_title": "GLOBAL TECH SURGE",
        "beats": [
            {"narration": "Semiconductor fabs in Taiwan expanded capacity by forty percent.", "tile_id": 1},
            {"narration": "European regulators fined three cloud providers over data lock-in.", "tile_id": 2},
            {"narration": "Battery prices dropped sharply across major Asian supply chains.", "tile_id": 3},
            {"narration": "Open-weight models now power half of startup prototypes.", "tile_id": 4},
            {"narration": "Grid operators are rushing to build high-voltage interconnects.", "tile_id": 5},
            {"narration": "Could regional energy bottlenecks slow down the next wave?", "tile_id": 6},
        ],
        "captions": {"instagram": "IG", "facebook": "FB", "threads": "TH", "telegram": "TG"},
    }
    with patch("engine.reel_vnext.call_text_json", return_value=(fake_llm, "groq:gpt-oss-120b")):
        pkg, tag = write_footage_matched_script(art, clean)
    assert pkg is not None
    assert len(pkg["beats"]) == 6
    assert len(pkg["unused_pool"]) == 2
    assert len({b["src"] for b in pkg["beats"]}) == 6


def test_verify_global_subtitle_sync_passes_when_aligned():
    beats = [{"id": f"b{i}", "narration": f"Unique fact number {i} about global markets.", "startFrame": i * 120, "durationInFrames": 120} for i in range(6)]
    captions = [
        {"words": [{"word": "Unique", "startFrame": i * 120 + 10, "endFrame": i * 120 + 110}], "startFrame": i * 120 + 5, "endFrame": i * 120 + 115}
        for i in range(6)
    ]
    res = verify_global_subtitle_sync(captions, beats, duration_sec=24.0)
    assert res["ok"] is True


def test_verify_global_subtitle_sync_rejects_trailing_comma():
    beats = [{"id": f"b{i}", "narration": f"Unique fact number {i}.", "startFrame": i * 120, "durationInFrames": 120} for i in range(6)]
    captions = [
        {"words": [{"word": "Unique,", "startFrame": i * 120 + 10, "endFrame": i * 120 + 110}], "startFrame": i * 120 + 5, "endFrame": i * 120 + 115}
        for i in range(6)
    ]
    res = verify_global_subtitle_sync(captions, beats, duration_sec=24.0)
    assert res["ok"] is False
    assert "ugly_caption_punctuation" in res["reason"]


def test_normalize_for_tts_and_clean_caption_word():
    from engine.audio_studio import _clean_caption_word, _normalize_for_tts

    assert _normalize_for_tts("1,300-kilometer border") == "1300 kilometer border"
    assert _clean_caption_word("pool,") == "pool"
    assert _clean_caption_word("power?") == "power?"
    assert _clean_caption_word("1300") == "1,300"
    assert _clean_caption_word("2026") == "2026"


def test_chunk_caption_words_avoids_one_word_orphan():
    from engine.audio_studio import _chunk_caption_words

    words = [("One", 0.0, 0.2), ("two", 0.2, 0.4), ("three", 0.4, 0.6), ("four", 0.6, 0.8), ("five?", 0.8, 1.0)]
    phrases = _chunk_caption_words(words, cursor_sec=0.0)
    assert [len(p["words"]) for p in phrases] == [3, 2]


def test_select_bgm_mood_and_beat1_moving_video_enforcement():
    from engine.audio_studio import select_bgm_mood

    assert select_bgm_mood("world", "Nuclear bunkers in Finland") == "tense"
    assert select_bgm_mood("tech", "Google Gemini AI update") == "tech"
    assert select_bgm_mood("business", "Central bank rates") == "editorial"

    art = {"title": "Test Story", "standfirst": "Facts about global tech growth in 2026."}
    clean = [
        {"tile_id": 1, "tier": "T2-IMG", "kind": "photo", "src": "p1.jpg", "backdropSrc": "bg1.jpg", "summary": "photo 1"},
        {"tile_id": 2, "tier": "T1-VID", "kind": "video", "src": "v2.mp4", "backdropSrc": "bg2.jpg", "summary": "video 2"},
        {"tile_id": 3, "tier": "T2-IMG", "kind": "photo", "src": "p3.jpg", "backdropSrc": "bg3.jpg", "summary": "photo 3"},
        {"tile_id": 4, "tier": "T2-IMG", "kind": "photo", "src": "p4.jpg", "backdropSrc": "bg4.jpg", "summary": "photo 4"},
        {"tile_id": 5, "tier": "T2-IMG", "kind": "photo", "src": "p5.jpg", "backdropSrc": "bg5.jpg", "summary": "photo 5"},
    ]
    fake_llm = {
        "stamp_title": "TECH SHIFT",
        "topic_tag": "Tech News",
        "yt_tags": ["Tech", "Shorts"],
        "beats": [
            {"narration": "Semiconductor fabs in Taiwan expanded capacity by forty percent.", "tile_id": 1},
            {"narration": "European regulators fined three cloud providers over data lock-in.", "tile_id": 2},
            {"narration": "Battery prices dropped sharply across major Asian supply chains.", "tile_id": 3},
            {"narration": "Open-weight models now power half of startup prototypes.", "tile_id": 4},
            {"narration": "Could regional energy bottlenecks slow down the next wave?", "tile_id": 5},
        ],
    }
    with patch("engine.reel_vnext.call_text_json", return_value=(fake_llm, "groq:gpt-oss-120b")):
        pkg, _ = write_footage_matched_script(art, clean)
    assert pkg is not None
    assert pkg["beats"][0]["kind"] == "video"
    assert pkg["topic_tag"] == "Tech News"


def test_choose_experiment_variant_avoids_killed_and_explores():
    from engine.reel_vnext import choose_experiment_variant

    lp = {
        "sample_count": 5,
        "recommended_hook_style": "shock_number",
        "recommended_closing_style": "seamless_loop",
        "avoid_hook_styles": ["direct_threat"],
    }
    chosen = {choose_experiment_variant(lp, f"slug-{i}") for i in range(40)}
    assert ("shock_number", "seamless_loop") in chosen
    assert all(h != "direct_threat" for h, _ in chosen)
    assert len(chosen) >= 2
