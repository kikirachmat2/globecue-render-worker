"""GlobeCue Yellow Stamp v2 — Footage-First + Storyboard-First Surgical Auto-Repair Pipeline."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.audio_studio import select_bgm_mood, synthesize_editorial_audio  # noqa: E402
from engine.llm_client import call_text_json, call_vision_json  # noqa: E402
from engine.reel_queue import delete_objects, load_queue, make_title_hash, save_queue, sha256_file, upload_file  # noqa: E402
from engine.visual_researcher import (  # noqa: E402
    catalog_clean_candidates,
    extract_clean_visual_queries,
    harvest_3tier_candidates,
    prescan_articles_by_footage,
)

REMOTION_DIR = ROOT_DIR / "remotion"
FPS = 30
MOTION_STYLES = ("punch_in", "pan_left", "zoom_out", "pan_right")
AI_CLICHE_RE = re.compile(
    r"\b(delve|tapestry|groundbreaking|stunning development|game-changer|in today's fast-paced|ever-evolving|testament to)\b",
    re.IGNORECASE,
)


def _clean_text(text: str) -> str:
    s = html.unescape(str(text or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\u2014", ", ").replace("\u2013", ", ").replace("—", ", ").replace("–", ", ")
    return re.sub(r"\s+", " ", s).strip()


def _jaccard(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 2}
    tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 2}
    return len(ta & tb) / len(ta | tb) if (ta and tb) else 0.0


def _extract_sentences(article: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for raw in [article.get("standfirst") or ""] + [
        b.get("text") or ""
        for b in (article.get("body_blocks") or [])
        if isinstance(b, dict) and b.get("type") in ("paragraph", "quote")
    ]:
        for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", _clean_text(str(raw))):
            p = p.strip()
            if len(p) >= 25 and len(p.split()) >= 5:
                out.append(p)
    return out


def _remotion_entry_and_assets_root() -> Tuple[str, Path]:
    if (REMOTION_DIR / "build" / "index.html").exists():
        return "build", REMOTION_DIR / "build" / "public"
    return "src/index.ts", REMOTION_DIR / "public"


def load_learning_profile(sb_url: str, sb_key: str, bucket: str) -> Dict[str, Any]:
    """Load closed-loop AGI learning profile (reels/v2/reel_learning.json) if available."""
    try:
        r = requests.get(
            f"{sb_url.rstrip('/')}/storage/v1/object/authenticated/{bucket}/reels/v2/reel_learning.json?t={int(time.time())}",
            headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}", "Cache-Control": "no-cache"},
            timeout=8,
        )
        if r.status_code == 200 and isinstance(r.json(), dict):
            return r.json()
    except (requests.RequestException, ValueError):
        pass
    return {}


HOOK_STYLE_GUIDES: Dict[str, str] = {
    "contrast_paradox": "Start with a sharp, counter-intuitive contrast in the first 5 words (e.g. 'Finland hid a wartime city under its gyms.').",
    "shock_number": "Lead immediately with a concrete, staggering dollar/scale number in the first 5 words (e.g. '$500 billion vanished in 48 hours as...').",
    "direct_threat": "Open with immediate stakes affecting the viewer's wallet, tech, or security in the first 5 words.",
    "insider_twist": "Open by exposing a hidden mechanism or quiet move insiders don't want noticed.",
}
CLOSING_STYLE_GUIDES: Dict[str, str] = {
    "debate_question": "End with a sharp, opinion-splitting international debate question (8-11 words, NEVER generic 'What do you think?').",
    "seamless_loop": "End with a tight cliffhanger/bridge sentence that flows grammatically right back into Beat 1's opening words.",
}


def choose_experiment_variant(learning_profile: Dict[str, Any], seed_str: str) -> Tuple[str, str]:
    """80/20 epsilon-greedy selector across 4 hook styles & 2 closing styles."""
    hooks = tuple(HOOK_STYLE_GUIDES.keys())
    closings = tuple(CLOSING_STYLE_GUIDES.keys())
    digest = hashlib.sha256(seed_str.encode("utf-8")).digest()
    r_pct = int.from_bytes(digest[:2], "big") % 100
    idx_h = int.from_bytes(digest[2:4], "big")
    idx_c = int.from_bytes(digest[4:6], "big")

    samples = int(learning_profile.get("sample_count") or 0)
    avoid_h = set(learning_profile.get("avoid_hook_styles") or [])
    elig_h = [h for h in hooks if h not in avoid_h] or list(hooks)

    if samples < 3:
        return elig_h[idx_h % len(elig_h)], closings[idx_c % len(closings)]

    rec_h = str(learning_profile.get("recommended_hook_style") or elig_h[0])
    rec_c = str(learning_profile.get("recommended_closing_style") or closings[0])
    if rec_h not in elig_h:
        rec_h = elig_h[0]
    if rec_c not in closings:
        rec_c = closings[0]

    if r_pct < 80:
        return rec_h, rec_c
    alt_h = [h for h in elig_h if h != rec_h] or elig_h
    alt_c = [c for c in closings if c != rec_c] or list(closings)
    return alt_h[idx_h % len(alt_h)], alt_c[idx_c % len(alt_c)]


def write_footage_matched_script(
    article: Dict[str, Any],
    clean_candidates: List[Dict[str, Any]],
    hook_style: str = "contrast_paradox",
    closing_style: str = "debate_question",
    winning_examples: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """1-Call Footage-Driven Scriptwriter: writes 8-9 snappy beats matched 1:1 to VERIFIED clean tiles + captions."""
    title = _clean_text(str(article.get("title") or ""))
    sents = _extract_sentences(article)
    facts_context = " ".join(sents[:10])[:2200]
    tile_lines = "\n".join(
        f"- tile_id={c['tile_id']} ({c['tier']}): {c.get('summary') or c['kind']}"
        for c in clean_candidates
    )
    hook_dir = HOOK_STYLE_GUIDES.get(hook_style, HOOK_STYLE_GUIDES["contrast_paradox"])
    close_dir = CLOSING_STYLE_GUIDES.get(closing_style, CLOSING_STYLE_GUIDES["debate_question"])
    win_block = ""
    if winning_examples:
        ex_lines = "; ".join(f"{w.get('slug')} (score={w.get('virality_score')})" for w in winning_examples[:2])
        win_block = f"\nRECENT AUDIENCE WINNERS (match this clarity & punch): {ex_lines}\n"

    prompt = (
        "You are a senior Vox / Morning Brew vertical video journalist writing for an INTERNATIONAL English audience (US, UK, Europe, global).\n"
        "Write EXACTLY 8-9 snappy beats (or 7 if fewer than 8 verified visuals exist), 90-115 words TOTAL (~9-13 words per beat), for a brisk 34-44s 9:16 news reel.\n"
        "CRITICAL HOOK & RETENTION RULES:\n"
        f"1. BEAT 1 (0-3.5s HOOK, strictly 8-11 words): {hook_dir} FORBIDDEN openers: 'Did you know', 'Breaking news', 'Today', 'Recently', 'According to', 'In a world'. MUST use a T1-VID (or T3-PIX) moving clip if available.\n"
        "2. BEAT 2 (3.5-10s): Immediate concrete context while Yellow Stamp appears at 4s-10s.\n"
        "3. BEATS 3-7 (10-32s): Fast active-voice escalation (~3.5-4.5s per visual cut). Beat 4 MUST deliver a retention twist or global stakes. Explain global relevance & convert local metrics/currencies to USD/global equivalents when helpful.\n"
        f"4. FINAL BEAT (Peak-End Rule): Place the 2nd strongest visual on the final beat. {close_dir}\n"
        "5. Ground EVERY fact, number, and name in PROVIDED FACTS (zero hallucination). Zero repetition, NO em-dashes, NO AI clichés.\n"
        "6. Match EACH beat to 1 UNIQUE `tile_id` from VERIFIED VISUALS below (prioritize T1-VID > T2-IMG > T3-PIX, NEVER reuse a tile_id).\n"
        "7. Also output `stamp_title` (6-9 words, max 52 chars), `topic_tag` (1-2 word Threads topic, e.g. 'Global Security'), `yt_tags` (6-8 SEO tags list), and platform-native `captions`:\n"
        "   - instagram: hook + question + 4 tight global hashtags\n"
        "   - facebook: 2 punchy lines + question + 3 hashtags\n"
        "   - threads: 1 sharp conversational take + debate question (ZERO hashtags)\n"
        "   - youtube: 2-3 SEO-rich sentences for Shorts discovery\n"
        "   - telegram: 1-2 crisp editorial takeaway lines (ZERO hashtags)\n"
        "Return ONLY JSON:\n"
        "{\"stamp_title\": \"...\", \"topic_tag\": \"...\", \"yt_tags\": [\"...\"], \"beats\": [{\"narration\": \"...\", \"tile_id\": 1}], "
        "\"captions\": {\"instagram\": \"...\", \"facebook\": \"...\", \"threads\": \"...\", \"youtube\": \"...\", \"telegram\": \"...\"}}\n"
        f"{win_block}\nHEADLINE: {title}\nFACTS: {facts_context}\n\nVERIFIED VISUALS:\n{tile_lines}"
    )
    res, tag = call_text_json(prompt, temperature=0.4)
    if not res or not isinstance(res.get("beats"), list):
        return None, tag

    by_tid = {int(c["tile_id"]): c for c in clean_candidates}
    used_tids: set = set()
    seen_nar: List[str] = []
    beats: List[Dict[str, Any]] = []

    for idx, item in enumerate(res["beats"]):
        if not isinstance(item, dict):
            continue
        nar = AI_CLICHE_RE.sub("", _clean_text(str(item.get("narration") or ""))).strip()
        if not nar or any(_jaccard(nar, s) >= 0.68 for s in seen_nar):
            continue
        tid = int(item.get("tile_id") or 0)
        cand = by_tid.get(tid) if tid not in used_tids else None
        if cand is None:
            cand = next((c for c in clean_candidates if int(c["tile_id"]) not in used_tids), None)
        if cand is None:
            break
        used_tids.add(int(cand["tile_id"]))
        seen_nar.append(nar)
        beats.append({
            "id": f"b{len(beats) + 1}",
            "kind": cand["kind"],
            "src": cand["src"],
            "backdropSrc": cand.get("backdropSrc", ""),
            "motionStyle": MOTION_STYLES[idx % len(MOTION_STYLES)],
            "framing": cand.get("framing", "full_bleed"),
            "focusX": float(cand.get("focusX") or 0.5),
            "narration": nar,
            "startFrame": 0,
            "durationInFrames": 90,
        })

    if len(beats) < 5:
        return None, f"too_few_unique_beats:{len(beats)}"

    # Deterministically enforce a moving video clip on Beat 1 (0-3.5s hook) if any clean video exists
    unused_pool = [c for c in clean_candidates if int(c["tile_id"]) not in used_tids]
    if beats[0]["kind"] != "video":
        vid_idx = next((i for i, b in enumerate(beats[1:], 1) if b["kind"] == "video"), None)
        if vid_idx is not None:
            for k in ("kind", "src", "backdropSrc", "framing", "focusX"):
                beats[0][k], beats[vid_idx][k] = beats[vid_idx][k], beats[0][k]
        else:
            uv_idx = next((i for i, c in enumerate(unused_pool) if c["kind"] == "video"), None)
            if uv_idx is not None:
                vc = unused_pool.pop(uv_idx)
                beats[0].update({
                    "kind": vc["kind"],
                    "src": vc["src"],
                    "backdropSrc": vc.get("backdropSrc", ""),
                    "framing": vc.get("framing", "full_bleed"),
                    "focusX": float(vc.get("focusX") or 0.5),
                })

    stamp_title = _clean_text(str(res.get("stamp_title") or title))[:64]
    captions = res.get("captions") if isinstance(res.get("captions"), dict) else {}
    topic_tag = _clean_text(str(res.get("topic_tag") or ""))[:40]
    yt_tags = [str(t).strip()[:30] for t in (res.get("yt_tags") or []) if str(t).strip()][:10]
    return {
        "stamp_title": stamp_title or title[:64],
        "topic_tag": topic_tag,
        "yt_tags": yt_tags,
        "hook_style": hook_style,
        "closing_style": closing_style,
        "beats": beats[:9],
        "unused_pool": unused_pool,
        "captions": captions,
        "facts_context": facts_context,
    }, tag


def verify_global_subtitle_sync(captions: List[Dict[str, Any]], beats: List[Dict[str, Any]], duration_sec: float) -> Dict[str, Any]:
    if not captions:
        return {"ok": False, "reason": "no_captions"}
    first_sec = captions[0]["startFrame"] / FPS
    last_sec = captions[-1]["endFrame"] / FPS
    if first_sec > 1.5 or last_sec < (duration_sec - 3.0):
        return {"ok": False, "reason": f"subtitle_span_bad:{first_sec:.1f}->{last_sec:.1f}/{duration_sec:.1f}"}
    for c in captions:
        for w in c.get("words") or []:
            wt = str(w.get("word") or "")
            if wt.endswith((",", ".", ";")):
                return {"ok": False, "reason": f"ugly_caption_punctuation:{wt}"}
    matched = 0
    for b in beats:
        mid_f = int(b["startFrame"] + b["durationInFrames"] * 0.5)
        phrase = next((c for c in captions if c["startFrame"] <= mid_f <= c["endFrame"]), None)
        if phrase:
            cw = {re.sub(r"[^a-z0-9]", "", w["word"].lower()) for w in phrase["words"]}
            bw = {re.sub(r"[^a-z0-9]", "", w.lower()) for w in b["narration"].split()}
            if cw & bw:
                matched += 1
    if matched < max(4, int(len(beats) * 0.7)):
        return {"ok": False, "reason": f"subtitle_beat_mismatch:{matched}/{len(beats)}"}
    return {"ok": True, "matched_beats": matched, "span": f"{first_sec:.1f}s->{last_sec:.1f}s"}


def zura_final_video_curator(
    preview_jpg: Path,
    title: str,
    beats: List[Dict[str, Any]],
    facts_context: str = "",
) -> Dict[str, Any]:
    """Fail-Closed Zura Final Curator: audits rendered contact sheet + script against article facts."""
    script_text = " | ".join(f"{b.get('id', f'b{i+1}')}: {b['narration']}" for i, b in enumerate(beats))
    facts_block = f"\nPROVIDED ARTICLE FACTS (ground truth): {facts_context[:1500]}" if facts_context else ""
    prompt = (
        "You are Zura, GlobeCue's strict Final Video Curator.\n"
        "Inspect this rendered 9:16 news video contact sheet (B1..B8) and its spoken script.\n"
        "Verify script facts strictly against PROVIDED ARTICLE FACTS below — do NOT reject accurate recent 2025-2026 facts based on older memory.\n"
        "OFFICIAL GLOBECUE GRAPHICS (intentional, DO NOT flag as third-party overlays):\n"
        "- Top-left white 'G GLOBECUE.' logo.\n"
        "- Official GlobeCue Yellow Stamp lower-third on B2 (4s-10s): solid yellow #FACC15 headline box + black sub-bar '▸ SOURCE • DATE' (only flag if it physically overlaps the centered subtitles below).\n"
        "- Centered white subtitles with yellow active word highlight below the middle.\n"
        "- Any dark blank tile labeled 'END' at the bottom-right of the grid is contact-sheet padding, NOT a repeated video beat.\n"
        "REJECT if ANY of these fail:\n"
        "1. Off-topic visuals, random TV anchors, chat/social/document/foreign-text screenshots, or stock watermarks.\n"
        "2. Faces or main objects awkwardly cut off on the edge.\n"
        "3. Official GLOBECUE. logo missing/unreadable or Yellow Stamp overlapping subtitles.\n"
        "4. Centered subtitles overlapping graphics or unreadable.\n"
        "5. Repetitive or robotic script.\n"
        f"TITLE: {title}\nSCRIPT: {script_text[:1800]}{facts_block}\n"
        "Return ONLY JSON: {\"verdict\": \"APPROVE\" or \"REJECT\", \"score\": 0-100, "
        "\"bad_beats\": [{\"beat_id\": \"b6\", \"issue\": \"face_cut_off|watermark|off_topic|text_overlay|layout_overlap|low_quality\", "
        "\"fix\": \"switch_cinematic_fit|replace_visual|adjust_focus_x\", \"focus_x\": 0.5}], \"reason\": \"short reason\"}"
    )
    res, tag = call_vision_json(prompt, preview_jpg, temperature=0.1)
    if not res:
        return {"verdict": "REJECT", "score": 0, "bad_beats": [], "reason": f"curator_api_error:{tag}", "provider": tag}
    verdict = str(res.get("verdict") or "REJECT").upper()
    score = int(res.get("score") or 0)
    bad_beats = res.get("bad_beats") if isinstance(res.get("bad_beats"), list) else []
    if verdict == "APPROVE" and (score < 76 or len(bad_beats) > 0):
        verdict = "REJECT"
    return {
        "verdict": verdict,
        "score": score,
        "bad_beats": bad_beats,
        "reason": str(res.get("reason") or ""),
        "provider": tag,
    }


def apply_surgical_repairs(
    beats: List[Dict[str, Any]],
    bad_beats: List[Dict[str, Any]],
    unused_pool: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], int]:
    """Surgically repair only flagged bad_beats using cinematic_fit, focus_x, or unused clean candidates."""
    repaired = [dict(b) for b in beats]
    by_id = {str(b.get("id") or ""): b for b in repaired}
    changes = 0

    for item in bad_beats:
        if not isinstance(item, dict):
            continue
        bid = str(item.get("beat_id") or "").strip().lower()
        target = by_id.get(bid)
        if target is None:
            continue
        issue = str(item.get("issue") or "").lower()
        fix = str(item.get("fix") or "").lower()

        if (fix == "switch_cinematic_fit" or issue == "face_cut_off") and target.get("framing") != "cinematic_fit":
            target["framing"] = "cinematic_fit"
            changes += 1
        elif fix == "adjust_focus_x" and item.get("focus_x") is not None:
            try:
                target["focusX"] = max(0.1, min(0.9, float(item["focus_x"])))
                changes += 1
            except (TypeError, ValueError):
                pass
        elif unused_pool:
            cand = unused_pool.pop(0)
            target["kind"] = cand["kind"]
            target["src"] = cand["src"]
            target["backdropSrc"] = cand.get("backdropSrc", "")
            target["framing"] = cand.get("framing", "full_bleed")
            target["focusX"] = float(cand.get("focusX") or 0.5)
            changes += 1

    return repaired, changes


def _render_storyboard_frames(
    entry: str,
    props_path: Path,
    beats: List[Dict[str, Any]],
    total_frames: int,
    frames_dir: Path,
    out_sheet_jpg: Path,
) -> bool:
    """Render 1 exact frame per beat via Remotion --sequence (~6s) and composite a 4x2 contact sheet."""
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if frames_dir.exists():
        shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    sample_frames: List[int] = []
    for idx, b in enumerate(beats):
        mid = int(b["startFrame"] + b["durationInFrames"] * 0.5)
        if idx == 1 and b["startFrame"] <= 275 and (b["startFrame"] + b["durationInFrames"]) >= 150:
            mid = max(150, min(275, mid))
        sample_frames.append(max(0, min(max(0, total_frames - 2), mid)))

    frames_csv = ",".join(str(f) for f in sample_frames)
    subprocess.run(
        [
            "npx", "remotion", "render", entry, "GlobeCueReelV3", str(frames_dir),
            f"--props={props_path}", f"--frames={frames_csv}", "--sequence",
            "--image-format=jpeg", "--jpeg-quality=85", "--concurrency=4", "--log=error",
        ],
        cwd=str(REMOTION_DIR),
        check=True,
    )

    rendered = sorted(
        list(frames_dir.glob("*.jpg")) + list(frames_dir.glob("*.jpeg")),
        key=lambda p: int(re.search(r"(\d+)", p.stem).group(1)) if re.search(r"(\d+)", p.stem) else 0,
    )
    if len(rendered) < len(beats):
        return False

    tiles: List[np.ndarray] = []
    for idx, (fp, b) in enumerate(zip(rendered, beats)):
        img = cv2.imread(str(fp))
        if img is None:
            return False
        tile = cv2.resize(img, (270, 480))
        cv2.putText(tile, f"B{idx + 1}", (215, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (250, 204, 21), 2)
        tiles.append(tile)

    cols = 4 if len(tiles) <= 8 else 5
    while len(tiles) < cols * 2:
        blank = np.full((480, 270, 3), (11, 13, 18), dtype=np.uint8)
        cv2.putText(blank, "END", (95, 245), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (90, 96, 110), 2)
        tiles.append(blank)
    sheet = np.vstack([np.hstack(tiles[:cols]), np.hstack(tiles[cols : cols * 2])])
    cv2.imwrite(str(out_sheet_jpg), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out_sheet_jpg.exists()


def run_v3_qc(final_mp4: Path, beats: List[Dict[str, Any]], captions: List[Dict[str, Any]], preview_jpg: Path) -> Dict[str, Any]:
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if not final_mp4.exists():
        return {"ok": False, "reason": "mp4_missing"}
    probe = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(final_mp4)],
            text=True,
        )
    )
    streams = probe.get("streams") or []
    v_s = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_s = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_s or not a_s:
        return {"ok": False, "reason": "missing_stream"}
    w, h = int(v_s.get("width") or 0), int(v_s.get("height") or 0)
    dur = float((probe.get("format") or {}).get("duration") or 0.0)
    if (w, h) != (1080, 1920) or not (28.0 <= dur <= 75.0):
        return {"ok": False, "reason": f"bad_dims_or_dur:{w}x{h}:{dur:.1f}"}

    sub_qc = verify_global_subtitle_sync(captions, beats, dur)
    if not sub_qc.get("ok"):
        return sub_qc

    cap = cv2.VideoCapture(str(final_mp4))
    tiles: List[np.ndarray] = []
    try:
        for idx, b in enumerate(beats):
            f50 = int(b["startFrame"] + b["durationInFrames"] * 0.5)
            cap.set(cv2.CAP_PROP_POS_FRAMES, f50)
            ok, img = cap.read()
            if not ok or img is None:
                return {"ok": False, "reason": f"frame_fail:{b['id']}"}
            if float(np.mean(img)) < 10.0 or float(np.std(img)) < 8.0:
                return {"ok": False, "reason": f"dark_or_blank:{b['id']}"}
            tile = cv2.resize(img, (270, 480))
            cv2.putText(tile, f"B{idx+1}", (215, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (250, 204, 21), 2)
            tiles.append(tile)
    finally:
        cap.release()

    if len(tiles) >= 5:
        cols = 4 if len(tiles) <= 8 else 5
        while len(tiles) < cols * 2:
            blank = np.full((480, 270, 3), (11, 13, 18), dtype=np.uint8)
            cv2.putText(blank, "END", (95, 245), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (90, 96, 110), 2)
            tiles.append(blank)
        cv2.imwrite(
            str(preview_jpg),
            np.vstack([np.hstack(tiles[:cols]), np.hstack(tiles[cols : cols * 2])]),
            [cv2.IMWRITE_JPEG_QUALITY, 88],
        )

    return {
        "ok": True,
        "duration": round(dur, 2),
        "size_mb": round(final_mp4.stat().st_size / (1024 * 1024), 2),
        "subtitle_sync": sub_qc,
    }


def fetch_recent_articles(sb_url: str, sb_key: str, limit: int = 25) -> List[Dict[str, Any]]:
    r = requests.get(
        sb_url.rstrip("/") + "/rest/v1/globecue_articles",
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
        params={
            "select": "id,slug,title,standfirst,category,hero_image_url,body_blocks,sources,published_at",
            "order": "published_at.desc",
            "limit": str(limit),
        },
        timeout=20,
    )
    return r.json() if r.status_code == 200 and isinstance(r.json(), list) else []


def _prune_old_published_media(queue: Dict[str, Any], sb_url: str, sb_key: str, bucket: str) -> None:
    now_ts = time.time()
    to_delete: List[str] = []
    marker = f"/storage/v1/object/public/{bucket}/"
    for it in queue.get("items") or []:
        if it.get("status") != "PUBLISHED" or it.get("media_pruned"):
            continue
        if (now_ts - float(it.get("updated_at") or it.get("created_at") or now_ts)) < 43200.0:
            continue
        for key in ("video_url", "cover_url", "preview_url"):
            u = str(it.get(key) or "")
            if marker in u:
                to_delete.append(u.split(marker, 1)[1])
        it["media_pruned"] = True
    if to_delete:
        delete_objects(to_delete, sb_url, sb_key, bucket)


def _process_single_article(
    article: Dict[str, Any],
    slot: int,
    preview_only: bool,
    sb_url: str,
    sb_key: str,
    bucket: str,
    pixabay_key: str,
    learning_profile: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Dict[str, Any]]:
    t0 = time.time()
    slug = str(article["slug"])
    title = _clean_text(str(article["title"]))
    sources = article.get("sources") or []
    src_name = (
        _clean_text(str(sources[0].get("name") or "GlobeCue"))
        if isinstance(sources, list) and sources and isinstance(sources[0], dict)
        else "GlobeCue"
    )
    source_line = f"{src_name.upper()} • {datetime.now(timezone.utc).strftime('%d %b %Y').upper()}"

    job_id = f"ys2_{int(time.time())}_{slot}"
    work_dir = Path(tempfile.mkdtemp(prefix=f"reel_ys2_{job_id}_"))
    entry, assets_root = _remotion_entry_and_assets_root()
    job_assets_dir = assets_root / "job_assets" / job_id
    job_assets_dir.mkdir(parents=True, exist_ok=True)

    try:
        candidates = harvest_3tier_candidates(
            article, extract_clean_visual_queries(article), pixabay_key, work_dir, job_assets_dir, job_id, prescan=article.get("_prescan")
        )
        clean_candidates, cat_tag = catalog_clean_candidates(candidates, title, work_dir)
        if not clean_candidates:
            return False, {"status": "PRE_CURATION_FAILED", "slug": slug, "reason": cat_tag}

        lp = learning_profile or {}
        hook_style, closing_style = choose_experiment_variant(lp, slug)
        script_pkg, script_tag = write_footage_matched_script(
            article,
            clean_candidates,
            hook_style=hook_style,
            closing_style=closing_style,
            winning_examples=lp.get("winning_examples") or [],
        )
        if not script_pkg:
            return False, {"status": "SCRIPT_FAILED", "slug": slug, "reason": script_tag}

        curated_beats = script_pkg["beats"]
        unused_pool = script_pkg["unused_pool"]
        facts_context = script_pkg["facts_context"]

        bgm_mood = select_bgm_mood(str(article.get("category") or ""), title)
        total_frames, audio_rel, captions = synthesize_editorial_audio(curated_beats, work_dir, job_assets_dir, job_id, mood=bgm_mood)
        props: Dict[str, Any] = {
            "title": title,
            "stampTitle": script_pkg["stamp_title"],
            "sourceLine": source_line,
            "totalFrames": total_frames,
            "fps": FPS,
            "audioSrc": audio_rel,
            "stampStartFrame": 120,
            "stampEndFrame": 300,
            "beats": curated_beats,
            "captions": captions,
        }
        props_path = work_dir / "props.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        storyboard_jpg = work_dir / "storyboard.jpg"
        frames_dir = work_dir / "sb_frames"
        if not _render_storyboard_frames(entry, props_path, curated_beats, total_frames, frames_dir, storyboard_jpg):
            return False, {"status": "STORYBOARD_FAILED", "slug": slug}

        curator = zura_final_video_curator(storyboard_jpg, title, curated_beats, facts_context=facts_context)
        repair_rounds = 0
        while curator.get("verdict") != "APPROVE" and repair_rounds < 2:
            bad_beats = curator.get("bad_beats") or []
            repaired_beats, n_chg = apply_surgical_repairs(curated_beats, bad_beats, unused_pool)
            if n_chg == 0:
                break
            repair_rounds += 1
            curated_beats = repaired_beats
            props["beats"] = curated_beats
            props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
            if not _render_storyboard_frames(entry, props_path, curated_beats, total_frames, frames_dir, storyboard_jpg):
                break
            curator = zura_final_video_curator(storyboard_jpg, title, curated_beats, facts_context=facts_context)

        if curator.get("verdict") != "APPROVE":
            return False, {"status": "ZURA_CURATOR_REJECTED", "slug": slug, "repair_rounds": repair_rounds, "curator": curator}

        raw_mp4 = work_dir / "raw.mp4"
        final_mp4 = work_dir / "final.mp4"
        cover_jpg = work_dir / "cover.jpg"
        preview_jpg = work_dir / "preview.jpg"

        subprocess.run(
            [
                "npx", "remotion", "render", entry, "GlobeCueReelV3", str(raw_mp4),
                f"--props={props_path}", "--codec=h264", "--x264-preset=veryfast",
                "--pixel-format=yuv420p", "--crf=25", "--audio-bitrate=128k",
                "--image-format=jpeg", "--jpeg-quality=84", "--concurrency=4", "--log=error",
            ],
            cwd=str(REMOTION_DIR), check=True,
        )
        subprocess.run(
            [
                "npx", "remotion", "still", entry, "GlobeCueCoverV3", str(cover_jpg),
                f"--props={props_path}", "--image-format=jpeg", "--jpeg-quality=90", "--log=error",
            ],
            cwd=str(REMOTION_DIR), check=True,
        )

        if raw_mp4.stat().st_size <= 9_500_000:
            subprocess.run(["ffmpeg", "-y", "-i", str(raw_mp4), "-c", "copy", "-movflags", "+faststart", str(final_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(raw_mp4), "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "2400k", "-bufsize", "4800k", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(final_mp4)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

        qc = run_v3_qc(final_mp4, curated_beats, captions, preview_jpg)
        if not qc.get("ok"):
            return False, {"status": "QC_FAILED", "slug": slug, "qc": qc}

        prefix = "reels/preview" if preview_only else f"reels/v2/{datetime.now(timezone.utc).strftime('%Y-%m')}"
        video_url = upload_file(final_mp4, f"{prefix}/{slug}.mp4", "video/mp4", sb_url, sb_key, bucket)
        cover_url = upload_file(cover_jpg, f"{prefix}/{slug}_cover.jpg", "image/jpeg", sb_url, sb_key, bucket)
        preview_url = upload_file(preview_jpg, f"{prefix}/{slug}_preview.jpg", "image/jpeg", sb_url, sb_key, bucket)

        if not preview_only and video_url and cover_url:
            q = load_queue(sb_url, sb_key, bucket)
            _prune_old_published_media(q, sb_url, sb_key, bucket)
            q["items"].append({
                "slug": slug,
                "title": title,
                "title_hash": make_title_hash(title),
                "status": "READY",
                "video_url": video_url,
                "cover_url": cover_url,
                "preview_url": preview_url or "",
                "article_url": f"https://globecue.tech/article/{slug}",
                "category": str(article.get("category") or "world"),
                "bgm_mood": bgm_mood,
                "hook_style": script_pkg.get("hook_style", "contrast_paradox"),
                "closing_style": script_pkg.get("closing_style", "debate_question"),
                "topic_tag": script_pkg.get("topic_tag", ""),
                "yt_tags": script_pkg.get("yt_tags", []),
                "captions": script_pkg["captions"],
                "media_sha256": sha256_file(final_mp4),
                "duration_sec": qc["duration"],
                "size_mb": qc["size_mb"],
                "curator": curator,
                "repair_rounds": repair_rounds,
                "created_at": time.time(),
                "updated_at": time.time(),
            })
            save_queue(q, sb_url, sb_key, bucket, merge_remote=True)

        return True, {
            "status": "PREVIEW_READY" if preview_only else "READY",
            "slug": slug,
            "elapsed_sec": round(time.time() - t0, 1),
            "repair_rounds": repair_rounds,
            "script_provider": script_tag,
            "pre_curator": cat_tag,
            "curator": curator,
            "qc": qc,
            "video_url": video_url,
            "cover_url": cover_url,
            "preview_url": preview_url,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(job_assets_dir, ignore_errors=True)


def _is_curated_ready(item: Dict[str, Any]) -> bool:
    if not isinstance(item, dict) or item.get("status") != "READY":
        return False
    cur = item.get("curator")
    if not isinstance(cur, dict):
        return False
    return str(cur.get("verdict") or "").upper() == "APPROVE" and int(cur.get("score") or 0) >= 76


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="GlobeCue Yellow Stamp v2 Builder")
    parser.add_argument("--slot", type=int, default=int(os.getenv("REEL_MATRIX_SLOT", "0")))
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--target-stock", type=int, default=3)
    parser.add_argument("--max-builds", type=int, default=0)
    parser.add_argument("--max-candidates", type=int, default=6)
    args = parser.parse_args(argv)

    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not sb_url or not sb_key:
        print(json.dumps({"status": "ERROR", "reason": "missing_supabase_env"}))
        return 1

    queue = load_queue(sb_url, sb_key, bucket)
    ready_count = sum(1 for it in (queue.get("items") or []) if _is_curated_ready(it))
    if not args.preview_only and not args.force and ready_count >= args.target_stock:
        print(json.dumps({"status": "STOCK_FULL", "ready_count": ready_count, "target_stock": args.target_stock}))
        return 0

    max_builds = args.max_builds if args.max_builds > 0 else (1 if args.preview_only else max(1, min(2, args.target_stock - ready_count)))
    blocked = {str(it.get("slug") or "") for it in (queue.get("items") or []) if it.get("status") == "PUBLISHED" or _is_curated_ready(it)}
    raw_articles = [
        a for a in fetch_recent_articles(sb_url, sb_key, limit=25)
        if str(a.get("slug") or "") not in blocked and str(a.get("hero_image_url") or "").startswith("https://")
    ]
    ranked_articles = prescan_articles_by_footage(raw_articles, max_scan=20)
    lp = load_learning_profile(sb_url, sb_key, bucket)
    top_cats = {str(c).lower() for c in (lp.get("top_categories") or [])} if int(lp.get("sample_count") or 0) >= 3 else set()
    avoid_cats = {str(c).lower() for c in (lp.get("avoid_categories") or [])} if int(lp.get("sample_count") or 0) >= 3 else set()
    if top_cats or avoid_cats:
        def _rank_key(a: Dict[str, Any]) -> int:
            base = int((a.get("_prescan") or {}).get("score") or 0)
            cat = str(a.get("category") or "").lower()
            if cat in top_cats:
                return base + 8
            if cat in avoid_cats:
                return base - 6
            return base
        ranked_articles.sort(key=_rank_key, reverse=True)

    built: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    for idx, art in enumerate(ranked_articles[: max(1, args.max_candidates)], 1):
        ps_score = (art.get("_prescan") or {}).get("score", 0)
        ok, res = _process_single_article(art, args.slot + idx - 1, args.preview_only, sb_url, sb_key, bucket, pixabay_key, learning_profile=lp)
        print(
            f"[CANDIDATE {idx}/{args.max_candidates}] prescan={ps_score} slug={art.get('slug')} status={res.get('status')}",
            file=sys.stderr, flush=True,
        )
        if ok:
            built.append(res)
            if len(built) >= max_builds:
                print(json.dumps(built[0] if len(built) == 1 else {"status": "BUILT", "count": len(built), "items": built}, ensure_ascii=False))
                return 0
        else:
            errors.append(res)

    if built:
        print(json.dumps(built[0] if len(built) == 1 else {"status": "BUILT", "count": len(built), "items": built}, ensure_ascii=False))
        return 0
    print(json.dumps({"status": "ALL_CANDIDATES_REJECTED", "attempts": errors}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    sys.exit(main())
