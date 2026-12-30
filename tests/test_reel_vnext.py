"""Unit tests for GlobeCue Semantic Vision Curation & Fail-Closed Zura Curator."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.reel_vnext import verify_global_subtitle_sync, zura_final_video_curator
from engine.visual_researcher import title_matches_article


def test_title_matches_article_blocks_competing_and_non_latin():
    art = "Meta AI chief made private remarks about job losses"
    assert title_matches_article("Meta AI chief faces backlash over job remarks", art) is True
    assert title_matches_article("Apple AI chief steps down amid reorganization", art) is False
    assert title_matches_article("Meta AI പ്രമുഖൻ പറഞ്ഞത്", art) is False
    assert title_matches_article("Our Pookie CM reaction shorts", art) is False


def test_zura_final_curator_is_fail_closed(tmp_path: Path):
    fake_img = tmp_path / "p.jpg"
    fake_img.write_bytes(b"jpg")
    with patch("engine.reel_vnext.call_vision_json", return_value=(None, "gemini:http_404")):
        res = zura_final_video_curator(fake_img, "Test", [{"narration": "Beat 1"}])
    assert res["verdict"] == "REJECT"
    assert res["score"] == 0


def test_zura_final_curator_rejects_below_82(tmp_path: Path):
    fake_img = tmp_path / "p.jpg"
    fake_img.write_bytes(b"jpg")
    with patch("engine.reel_vnext.call_vision_json", return_value=({"verdict": "APPROVE", "score": 78, "reason": "ok"}, "gemini:3.1")):
        res = zura_final_video_curator(fake_img, "Test", [{"narration": "Beat 1"}])
    assert res["verdict"] == "REJECT"


def test_verify_global_subtitle_sync_passes_when_aligned():
    beats = [{"id": f"b{i}", "narration": f"Unique fact number {i} about global markets.", "startFrame": i * 120, "durationInFrames": 120} for i in range(6)]
    captions = [
        {"words": [{"word": "Unique", "startFrame": i * 120 + 10, "endFrame": i * 120 + 110}], "startFrame": i * 120 + 5, "endFrame": i * 120 + 115}
        for i in range(6)
    ]
    res = verify_global_subtitle_sync(captions, beats, duration_sec=24.0)
    assert res["ok"] is True
