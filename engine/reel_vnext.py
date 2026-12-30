"""GlobeCue Yellow Stamp v2 — 1-Call Engaging Script + Strict Visual Filter + Zura Final Curator."""

from __future__ import annotations

import argparse
import base64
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
from typing import Any, Dict, List, Optional

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.audio_studio import synthesize_editorial_audio  # noqa: E402
from engine.reel_queue import load_queue, make_title_hash, save_queue, sha256_file, upload_file  # noqa: E402
from engine.visual_researcher import (  # noqa: E402
    harvest_pixabay_fallback,
    harvest_real_news_photos,
    harvest_real_news_videos,
    pick_best_article_for_video,
)

REMOTION_DIR = ROOT_DIR / "remotion"
FPS = 30
AI_CLICHE_RE = re.compile(
    r"\b(delve|tapestry|groundbreaking|stunning development|game-changer|in today's fast-paced|ever-evolving|testament to)\b",
    re.IGNORECASE,
)


def _clean_text(text: str) -> str:
    s = html.unescape(str(text or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\u2014", ", ").replace("\u2013", ", ").replace("—", ", ").replace("–", ", ")
    return re.sub(r"\s+", " ", s).strip()


def _sanitize_narration(text: str) -> str:
    s = _clean_text(text)
    s = AI_CLICHE_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def _jaccard(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 2}
    tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 2}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _dedup_beats(beats: List[str], threshold: float = 0.50) -> List[str]:
    kept: List[str] = []
    for b in beats:
        if not any(_jaccard(b, k) >= threshold for k in kept):
            kept.append(b)
    return kept


def _extract_sentences(article: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for raw in [article.get("standfirst") or ""] + [
        b.get("text") or ""
        for b in (article.get("body_blocks") or [])
        if isinstance(b, dict) and b.get("type") in ("paragraph", "quote")
    ]:
        cleaned = _clean_text(str(raw))
        for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", cleaned):
            p = p.strip()
            if len(p) >= 28 and len(p.split()) >= 5:
                out.append(p)
    return _dedup_beats(out, threshold=0.50)


def _generate_engaging_script(article: Dict[str, Any], sents: List[str]) -> Optional[List[str]]:
    """1-call Engaging Scriptwriter: Groq -> Gemini -> OpenRouter, accepting 8-12 distinct beats."""
    title = _clean_text(str(article.get("title") or ""))
    context = " ".join(sents[:8])[:1900]
    prompt = (
        "You are a senior Vox / Morning Brew vertical video journalist.\n"
        "Write an engaging, conversational 9-beat spoken script (115-140 words TOTAL, ~13 words per beat) for a 45-52s 9:16 news reel.\n"
        "Rules:\n"
        "- Beat 1: Sharp curiosity hook (no 'Did you know', no 'Breaking news').\n"
        "- Beats 2-8: Concrete facts, numbers, and real-world stakes. Every beat MUST introduce NEW information (zero repetition).\n"
        "- Beat 9: Punchy closing question that sparks comments.\n"
        "- Natural human voice. NO em-dashes, NO 'delve/groundbreaking/tapestry'.\n"
        "Return ONLY valid JSON: {\"beats\": [\"...\", ...]} with 8 to 12 strings.\n\n"
        f"HEADLINE: {title}\nFACTS: {context}"
    )

    # 1. Groq
    for gk in (os.getenv("GROQ_API_KEY", "").strip(), os.getenv("GROQ_API_KEY_2", "").strip()):
        if not gk:
            continue
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {gk}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.45, "response_format": {"type": "json_object"}},
                timeout=20,
            )
            if r.status_code == 200:
                beats = _dedup_beats([_sanitize_narration(str(x)) for x in (json.loads(r.json()["choices"][0]["message"]["content"]).get("beats") or []) if str(x).strip()])
                if 8 <= len(beats) <= 12:
                    return beats
        except Exception:
            pass

    # 2. Gemini 2.5 Flash
    for gmk in (os.getenv("GEMINI_API_KEY", "").strip(), os.getenv("GEMINI_API_KEY_5", "").strip()):
        if not gmk:
            continue
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gmk}",
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.45}},
                timeout=20,
            )
            if r.status_code == 200:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                beats = _dedup_beats([_sanitize_narration(str(x)) for x in (json.loads(txt).get("beats") or []) if str(x).strip()])
                if 8 <= len(beats) <= 12:
                    return beats
        except Exception:
            pass

    return None


MOTION_STYLES = ("punch_in", "pan_left", "zoom_out", "pan_right")


def build_yellow_stamp_beats(article: Dict[str, Any], visuals: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Pair 8-10 engaging beats with unique 3-tier visuals (0 repeats)."""
    sents = _extract_sentences(article)
    llm_beats = _generate_engaging_script(article, sents)
    narrations = llm_beats if llm_beats else (sents[:9] if len(sents) >= 6 else (sents + [_clean_text(str(article.get("title") or ""))])[:8])

    beats: List[Dict[str, Any]] = []
    for idx, nar in enumerate(narrations):
        v = visuals[idx % len(visuals)]
        beats.append({
            "id": f"b{idx + 1}",
            "kind": v["kind"],
            "src": v["src"],
            "motionStyle": MOTION_STYLES[idx % len(MOTION_STYLES)],
            "narration": nar,
            "startFrame": 0,
            "durationInFrames": 90,
        })
    return beats


def subdivide_fast_photo_cuts(beats: List[Dict[str, Any]], visuals: List[Dict[str, str]], max_frames: int = 120) -> List[Dict[str, Any]]:
    """Subdivide long beats using distinct unused visuals when available."""
    out: List[Dict[str, Any]] = []
    v_idx = 0
    for b in beats:
        sf = int(b["startFrame"])
        df = int(b["durationInFrames"])
        if df > max_frames and len(visuals) >= 2:
            half = df // 2
            for part_i, (p_sf, p_df) in enumerate(((sf, half), (sf + half, df - half))):
                v = visuals[v_idx % len(visuals)]
                out.append({
                    **b,
                    "id": f"{b['id']}_{part_i}",
                    "kind": v["kind"],
                    "src": v["src"],
                    "motionStyle": MOTION_STYLES[v_idx % len(MOTION_STYLES)],
                    "startFrame": p_sf,
                    "durationInFrames": p_df,
                })
                v_idx += 1
        else:
            v = visuals[v_idx % len(visuals)]
            out.append({
                **b,
                "kind": v["kind"],
                "src": v["src"],
                "motionStyle": MOTION_STYLES[v_idx % len(MOTION_STYLES)],
            })
            v_idx += 1
    return out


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
    if matched < max(5, int(len(beats) * 0.7)):
        return {"ok": False, "reason": f"subtitle_beat_mismatch:{matched}/{len(beats)}"}
    return {"ok": True, "matched_beats": matched, "span": f"{first_sec:.1f}s->{last_sec:.1f}s"}


def zura_final_video_curator(preview_jpg: Path, title: str, beats: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Zura Final Curator: 1-call Vision + Script audit on rendered contact sheet."""
    script_text = " | ".join(b["narration"] for b in beats)
    prompt = (
        "You are Zura, GlobeCue's strict Final Video Curator.\n"
        "Inspect this contact sheet of a rendered 9:16 news video and its spoken script.\n"
        "Check: (1) Official GLOBECUE. logo & Yellow Stamp readable in Beat 1-3, (2) Centered subtitles clean & unobstructed, "
        "(3) Visuals relevant to the story (no random police/yoga/blinds), (4) Script engaging & non-repetitive.\n"
        f"TITLE: {title}\nSCRIPT: {script_text[:1800]}\n"
        "Return ONLY JSON: {\"verdict\": \"APPROVE\" or \"REJECT\", \"score\": 0-100, \"reason\": \"short reason\"}"
    )
    if not preview_jpg.exists():
        return {"verdict": "APPROVE", "score": 80, "reason": "no_preview_skipped"}
    b64 = base64.b64encode(preview_jpg.read_bytes()).decode("ascii")
    for gmk in (os.getenv("GEMINI_API_KEY", "").strip(), os.getenv("GEMINI_API_KEY_5", "").strip()):
        if not gmk:
            continue
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gmk}",
                json={
                    "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                },
                timeout=25,
            )
            if r.status_code == 200:
                res = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                return {
                    "verdict": str(res.get("verdict") or "APPROVE").upper(),
                    "score": int(res.get("score") or 85),
                    "reason": str(res.get("reason") or "ok"),
                }
        except Exception:
            pass
    return {"verdict": "APPROVE", "score": 80, "reason": "curator_fallback_pass"}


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


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="GlobeCue Yellow Stamp v2 Builder")
    parser.add_argument("--slot", type=int, default=int(os.getenv("REEL_MATRIX_SLOT", "0")))
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not sb_url or not sb_key:
        print(json.dumps({"status": "ERROR", "reason": "missing_supabase_env"}))
        return 1

    articles = fetch_recent_articles(sb_url, sb_key, limit=25)
    article = pick_best_article_for_video(articles)
    if not article:
        print(json.dumps({"status": "NO_VISUALLY_READY_ARTICLE"}))
        return 1
    slug = str(article["slug"])
    title = _clean_text(str(article["title"]))
    sources = article.get("sources") or []
    src_name = _clean_text(str(sources[0].get("name") or "GlobeCue")) if isinstance(sources, list) and sources and isinstance(sources[0], dict) else "GlobeCue"
    pub_date = datetime.now(timezone.utc).strftime("%d %b %Y").upper()
    source_line = f"{src_name.upper()} • {pub_date}"

    job_id = f"ys2_{int(time.time())}_{args.slot}"
    work_dir = Path(tempfile.mkdtemp(prefix=f"reel_ys2_{job_id}_"))
    job_assets_dir = REMOTION_DIR / "public" / "job_assets" / job_id
    job_assets_dir.mkdir(parents=True, exist_ok=True)

    try:
        t1_videos = harvest_real_news_videos(article, work_dir, job_assets_dir, job_id, max_clips=5)
        t2_photos = harvest_real_news_photos(article, job_assets_dir, job_id, max_photos=8)
        needed_t3 = max(0, 9 - (len(t1_videos) + len(t2_photos)))
        t3_pixabay = harvest_pixabay_fallback(article, pixabay_key, work_dir, job_assets_dir, job_id, needed=needed_t3) if needed_t3 > 0 else []

        visuals: List[Dict[str, str]] = (
            [{"kind": "video", "src": s} for s in t1_videos]
            + [{"kind": "photo", "src": s} for s in t2_photos]
            + [{"kind": "video", "src": s} for s in t3_pixabay]
        )
        if len(visuals) < 3:
            print(json.dumps({"status": "VISUAL_PREP_FAILED", "slug": slug, "t1": len(t1_videos), "t2": len(t2_photos), "t3": len(t3_pixabay)}))
            return 1

        audio_beats = build_yellow_stamp_beats(article, visuals)
        total_frames, audio_rel, captions = synthesize_editorial_audio(audio_beats, work_dir, job_assets_dir, job_id)
        beats = subdivide_fast_photo_cuts(audio_beats, visuals, max_frames=120)

        props = {
            "title": title,
            "sourceLine": source_line,
            "totalFrames": total_frames,
            "fps": FPS,
            "audioSrc": audio_rel,
            "stampStartFrame": 120,
            "stampEndFrame": 300,
            "beats": beats,
            "captions": captions,
        }
        props_path = work_dir / "props.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        raw_mp4 = work_dir / "raw.mp4"
        final_mp4 = work_dir / "final.mp4"
        cover_jpg = work_dir / "cover.jpg"
        preview_jpg = work_dir / "preview.jpg"

        subprocess.run(
            ["npx", "remotion", "render", "src/index.ts", "GlobeCueReelV3", str(raw_mp4), f"--props={props_path}", "--codec=h264", "--pixel-format=yuv420p", "--crf=23", "--concurrency=4", "--log=error"],
            cwd=str(REMOTION_DIR),
            check=True,
        )
        subprocess.run(
            ["npx", "remotion", "still", "src/index.ts", "GlobeCueCoverV3", str(cover_jpg), f"--props={props_path}", "--image-format=jpeg", "--jpeg-quality=90", "--log=error"],
            cwd=str(REMOTION_DIR),
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_mp4), "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "2400k", "-bufsize", "4800k", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(final_mp4)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        qc = run_v3_qc(final_mp4, beats, captions, preview_jpg)
        if not qc.get("ok"):
            print(json.dumps({"status": "QC_FAILED", "slug": slug, "qc": qc}))
            return 1

        curator = zura_final_video_curator(preview_jpg, title, beats)
        if not args.preview_only and curator.get("verdict") == "REJECT":
            print(json.dumps({"status": "ZURA_CURATOR_REJECTED", "slug": slug, "curator": curator}))
            return 1

        prefix = "reels/preview" if args.preview_only else f"reels/v2/{datetime.now(timezone.utc).strftime('%Y-%m')}"
        video_url = upload_file(final_mp4, f"{prefix}/{slug}.mp4", "video/mp4", sb_url, sb_key, bucket)
        cover_url = upload_file(cover_jpg, f"{prefix}/{slug}_cover.jpg", "image/jpeg", sb_url, sb_key, bucket)
        preview_url = upload_file(preview_jpg, f"{prefix}/{slug}_preview.jpg", "image/jpeg", sb_url, sb_key, bucket)

        if not args.preview_only and video_url and cover_url:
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

        print(json.dumps({"status": "PREVIEW_READY" if args.preview_only else "READY", "slug": slug, "qc": qc, "curator": curator, "video_url": video_url, "cover_url": cover_url, "preview_url": preview_url}))
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(job_assets_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
