"""GlobeCue Yellow Stamp v2 — Semantic Vision Curation + Fail-Closed Zura Curator + Multi-Candidate Retry."""

from __future__ import annotations

import argparse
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

from engine.audio_studio import synthesize_editorial_audio  # noqa: E402
from engine.llm_client import call_text_json, call_vision_json  # noqa: E402
from engine.reel_queue import load_queue, make_title_hash, save_queue, sha256_file, upload_file  # noqa: E402
from engine.visual_researcher import curate_and_match_visuals, harvest_3tier_candidates  # noqa: E402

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
        b.get("text") or "" for b in (article.get("body_blocks") or []) if isinstance(b, dict) and b.get("type") in ("paragraph", "quote")
    ]:
        for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", _clean_text(str(raw))):
            p = p.strip()
            if len(p) >= 25 and len(p.split()) >= 5:
                out.append(p)
    return out


def generate_script_with_intents(article: Dict[str, Any]) -> Tuple[Optional[List[Dict[str, Any]]], str]:
    """1-Call Engaging Scriptwriter returning 8-9 non-repetitive beats + visual_intent."""
    title = _clean_text(str(article.get("title") or ""))
    sents = _extract_sentences(article)
    context = " ".join(sents[:8])[:1900]
    prompt = (
        "You are a senior Vox / Morning Brew vertical video journalist.\n"
        "Write an engaging 8-beat spoken script (105-125 words TOTAL, ~13-15 words per beat) for a 42-52s 9:16 news reel.\n"
        "Rules:\n"
        "- Beat 1: Sharp curiosity hook (no 'Did you know', no 'Breaking news').\n"
        "- Beats 2-7: Concrete facts, numbers, and stakes. Every beat MUST add NEW info (zero repetition).\n"
        "- Beat 8: Punchy closing question.\n"
        "- NO em-dashes, NO AI clichés.\n"
        "For each beat, also provide a 3-5 word concrete `visual_intent` describing what should be on screen.\n"
        "Return ONLY JSON: {\"beats\": [{\"narration\": \"...\", \"visual_intent\": \"...\"}, ...]}\n\n"
        f"HEADLINE: {title}\nFACTS: {context}"
    )
    res, tag = call_text_json(prompt, temperature=0.45)
    if not res or not isinstance(res.get("beats"), list):
        return None, tag

    cleaned: List[Dict[str, Any]] = []
    seen_nar: List[str] = []
    for idx, item in enumerate(res["beats"]):
        if not isinstance(item, dict):
            continue
        nar = AI_CLICHE_RE.sub("", _clean_text(str(item.get("narration") or ""))).strip()
        vis = _clean_text(str(item.get("visual_intent") or title))
        if not nar or any(_jaccard(nar, s) >= 0.50 for s in seen_nar):
            continue
        seen_nar.append(nar)
        cleaned.append({
            "id": f"b{len(cleaned) + 1}",
            "kind": "photo",
            "src": "",
            "motionStyle": MOTION_STYLES[idx % len(MOTION_STYLES)],
            "narration": nar,
            "visual_intent": vis,
            "startFrame": 0,
            "durationInFrames": 90,
        })
    if len(cleaned) < 6:
        return None, f"too_few_unique_beats:{len(cleaned)}"
    return cleaned[:9], tag


def verify_global_subtitle_sync(captions: List[Dict[str, Any]], beats: List[Dict[str, Any]], duration_sec: float) -> Dict[str, Any]:
    if not captions:
        return {"ok": False, "reason": "no_captions"}
    first_sec = captions[0]["startFrame"] / FPS
    last_sec = captions[-1]["endFrame"] / FPS
    if first_sec > 1.5 or last_sec < (duration_sec - 3.0):
        return {"ok": False, "reason": f"subtitle_span_bad:{first_sec:.1f}->{last_sec:.1f}/{duration_sec:.1f}"}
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


def zura_final_video_curator(preview_jpg: Path, title: str, beats: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Fail-Closed Zura Final Curator: audits rendered contact sheet + script via live Gemini Vision."""
    script_text = " | ".join(b["narration"] for b in beats)
    prompt = (
        "You are Zura, GlobeCue's strict Final Video Curator.\n"
        "Inspect this rendered 9:16 news video contact sheet and its spoken script.\n"
        "REJECT if ANY of these fail:\n"
        "1. Off-topic visuals, random anchors, chat/social/document/foreign-text screenshots.\n"
        "2. Faces or main objects awkwardly cut off on the edge.\n"
        "3. Official GLOBECUE. logo missing/unreadable or Yellow Stamp broken.\n"
        "4. Centered subtitles overlapping graphics or unreadable.\n"
        "5. Repetitive or robotic script.\n"
        f"TITLE: {title}\nSCRIPT: {script_text[:1800]}\n"
        "Return ONLY JSON: {\"verdict\": \"APPROVE\" or \"REJECT\", \"score\": 0-100, \"reason\": \"short reason\"}"
    )
    res, tag = call_vision_json(prompt, preview_jpg, temperature=0.1)
    if not res:
        return {"verdict": "REJECT", "score": 0, "reason": f"curator_api_error:{tag}", "provider": tag}
    verdict = str(res.get("verdict") or "REJECT").upper()
    score = int(res.get("score") or 0)
    if verdict == "APPROVE" and score < 76:
        verdict = "REJECT"
    return {"verdict": verdict, "score": score, "reason": str(res.get("reason") or ""), "provider": tag}


def run_v3_qc(final_mp4: Path, beats: List[Dict[str, Any]], captions: List[Dict[str, Any]], preview_jpg: Path) -> Dict[str, Any]:
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if not final_mp4.exists():
        return {"ok": False, "reason": "mp4_missing"}
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(final_mp4)], text=True))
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
            cv2.putText(tile, f"B{idx+1} {b['kind']}", (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (250, 204, 21), 2)
            tiles.append(tile)
    finally:
        cap.release()

    if len(tiles) >= 6:
        cols = 4 if len(tiles) <= 8 else 5
        while len(tiles) < cols * 2:
            tiles.append(tiles[-1].copy())
        cv2.imwrite(str(preview_jpg), np.vstack([np.hstack(tiles[:cols]), np.hstack(tiles[cols : cols * 2])]), [cv2.IMWRITE_JPEG_QUALITY, 88])

    return {"ok": True, "duration": round(dur, 2), "size_mb": round(final_mp4.stat().st_size / (1024 * 1024), 2), "subtitle_sync": sub_qc}


def fetch_recent_articles(sb_url: str, sb_key: str, limit: int = 25) -> List[Dict[str, Any]]:
    r = requests.get(
        sb_url.rstrip("/") + "/rest/v1/globecue_articles",
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
        params={"select": "id,slug,title,standfirst,category,hero_image_url,body_blocks,sources,published_at", "order": "published_at.desc", "limit": str(limit)},
        timeout=20,
    )
    return r.json() if r.status_code == 200 and isinstance(r.json(), list) else []


def _process_single_article(
    article: Dict[str, Any],
    slot: int,
    preview_only: bool,
    sb_url: str,
    sb_key: str,
    bucket: str,
    pixabay_key: str,
) -> Tuple[bool, Dict[str, Any]]:
    slug = str(article["slug"])
    title = _clean_text(str(article["title"]))
    sources = article.get("sources") or []
    src_name = _clean_text(str(sources[0].get("name") or "GlobeCue")) if isinstance(sources, list) and sources and isinstance(sources[0], dict) else "GlobeCue"
    source_line = f"{src_name.upper()} • {datetime.now(timezone.utc).strftime('%d %b %Y').upper()}"

    beats, script_tag = generate_script_with_intents(article)
    if not beats:
        return False, {"status": "SCRIPT_FAILED", "slug": slug, "reason": script_tag}

    job_id = f"ys2_{int(time.time())}_{slot}"
    work_dir = Path(tempfile.mkdtemp(prefix=f"reel_ys2_{job_id}_"))
    job_assets_dir = REMOTION_DIR / "public" / "job_assets" / job_id
    job_assets_dir.mkdir(parents=True, exist_ok=True)

    try:
        intents = [str(b.get("visual_intent") or "") for b in beats]
        candidates = harvest_3tier_candidates(article, intents, pixabay_key, work_dir, job_assets_dir, job_id)
        ok_vis, curated_beats, pre_tag = curate_and_match_visuals(candidates, beats, title, work_dir)
        if not ok_vis:
            return False, {"status": "PRE_CURATION_FAILED", "slug": slug, "reason": pre_tag}

        total_frames, audio_rel, captions = synthesize_editorial_audio(curated_beats, work_dir, job_assets_dir, job_id)
        props = {
            "title": title,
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

        raw_mp4 = work_dir / "raw.mp4"
        final_mp4 = work_dir / "final.mp4"
        cover_jpg = work_dir / "cover.jpg"
        preview_jpg = work_dir / "preview.jpg"

        subprocess.run(["npx", "remotion", "render", "src/index.ts", "GlobeCueReelV3", str(raw_mp4), f"--props={props_path}", "--codec=h264", "--pixel-format=yuv420p", "--crf=23", "--concurrency=4", "--log=error"], cwd=str(REMOTION_DIR), check=True)
        subprocess.run(["npx", "remotion", "still", "src/index.ts", "GlobeCueCoverV3", str(cover_jpg), f"--props={props_path}", "--image-format=jpeg", "--jpeg-quality=90", "--log=error"], cwd=str(REMOTION_DIR), check=True)
        subprocess.run(["ffmpeg", "-y", "-i", str(raw_mp4), "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "2400k", "-bufsize", "4800k", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(final_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        qc = run_v3_qc(final_mp4, curated_beats, captions, preview_jpg)
        if not qc.get("ok"):
            return False, {"status": "QC_FAILED", "slug": slug, "qc": qc}

        curator = zura_final_video_curator(preview_jpg, title, curated_beats)
        if curator.get("verdict") != "APPROVE":
            return False, {"status": "ZURA_CURATOR_REJECTED", "slug": slug, "curator": curator}

        prefix = "reels/preview" if preview_only else f"reels/v2/{datetime.now(timezone.utc).strftime('%Y-%m')}"
        video_url = upload_file(final_mp4, f"{prefix}/{slug}.mp4", "video/mp4", sb_url, sb_key, bucket)
        cover_url = upload_file(cover_jpg, f"{prefix}/{slug}_cover.jpg", "image/jpeg", sb_url, sb_key, bucket)
        preview_url = upload_file(preview_jpg, f"{prefix}/{slug}_preview.jpg", "image/jpeg", sb_url, sb_key, bucket)

        if not preview_only and video_url and cover_url:
            q = load_queue(sb_url, sb_key, bucket)
            q["items"].append({
                "slug": slug,
                "title": title,
                "title_hash": make_title_hash(title),
                "status": "READY",
                "video_url": video_url,
                "cover_url": cover_url,
                "preview_url": preview_url or "",
                "media_sha256": sha256_file(final_mp4),
                "duration_sec": qc["duration"],
                "size_mb": qc["size_mb"],
                "curator": curator,
                "created_at": time.time(),
                "updated_at": time.time(),
            })
            save_queue(q, sb_url, sb_key, bucket, merge_remote=True)

        return True, {
            "status": "PREVIEW_READY" if preview_only else "READY",
            "slug": slug,
            "script_provider": script_tag,
            "pre_curator": pre_tag,
            "curator": curator,
            "qc": qc,
            "video_url": video_url,
            "cover_url": cover_url,
            "preview_url": preview_url,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(job_assets_dir, ignore_errors=True)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="GlobeCue Yellow Stamp v2 Builder")
    parser.add_argument("--slot", type=int, default=int(os.getenv("REEL_MATRIX_SLOT", "0")))
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--max-candidates", type=int, default=4)
    args = parser.parse_args(argv)

    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not sb_url or not sb_key:
        print(json.dumps({"status": "ERROR", "reason": "missing_supabase_env"}))
        return 1

    queue = load_queue(sb_url, sb_key, bucket)
    blocked = {str(it.get("slug") or "") for it in (queue.get("items") or []) if it.get("status") in ("READY", "PUBLISHED")}
    articles = [a for a in fetch_recent_articles(sb_url, sb_key, limit=25) if str(a.get("slug") or "") not in blocked and str(a.get("hero_image_url") or "").startswith("https://")]

    errors: List[Dict[str, Any]] = []
    for idx, art in enumerate(articles[: max(1, args.max_candidates)], 1):
        ok, res = _process_single_article(art, args.slot, args.preview_only, sb_url, sb_key, bucket, pixabay_key)
        print(f"[CANDIDATE {idx}/{args.max_candidates}] slug={art.get('slug')} status={res.get('status')}", file=sys.stderr, flush=True)
        if ok:
            print(json.dumps(res, ensure_ascii=False))
            return 0
        errors.append(res)

    print(json.dumps({"status": "ALL_CANDIDATES_REJECTED", "attempts": errors}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    sys.exit(main())
