"""GlobeCue Editorial v3 — Visual-First Bright Magazine Reel Builder."""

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
from typing import Any, Dict, List, Optional

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.audio_studio import synthesize_editorial_audio  # noqa: E402
from engine.reel_queue import load_queue, make_title_hash, save_queue, sha256_file, upload_file  # noqa: E402
from engine.visual_researcher import (  # noqa: E402
    detect_geo_location,
    download_and_normalize_image,
    download_and_prepare_clip,
    research_article_visuals,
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
    return out


def _generate_10_beat_script_llm(article: Dict[str, Any], sents: List[str]) -> Optional[List[str]]:
    """1-call Creative Director (Groq primary) writing 10 punchy non-repetitive beats (120-145 words)."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip() or os.getenv("GROQ_API_KEY_2", "").strip()
    if not groq_key:
        return None
    title = _clean_text(str(article.get("title") or ""))
    context = " ".join(sents[:8])[:1800]
    prompt = (
        "You are a senior Vox / Morning Brew vertical video scriptwriter.\n"
        "Write an original 10-beat spoken script (120-140 words TOTAL, 12-15 words per beat) for a 45-52s 9:16 news reel.\n"
        "Rules:\n"
        "- Beat 1: Sharp pattern-interrupt hook (no 'Did you know', no 'Breaking news').\n"
        "- Beats 2-9: Concrete facts, numbers, and why it matters. Every beat MUST add NEW info (zero repetition).\n"
        "- Beat 10: Crisp closing takeaway or thought-provoking question.\n"
        "- Human journalist tone. NO em-dashes, NO 'delve/groundbreaking/tapestry'.\n"
        "Return ONLY valid JSON: {\"beats\": [\"...\", ...]} with exactly 10 strings.\n\n"
        f"HEADLINE: {title}\nFACTS: {context}"
    )
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.4,
                "response_format": {"type": "json_object"},
            },
            timeout=20,
        )
        if r.status_code == 200:
            data = json.loads(r.json()["choices"][0]["message"]["content"])
            beats = [_sanitize_narration(str(x)) for x in (data.get("beats") or []) if str(x).strip()]
            if len(beats) == 10:
                return beats
    except Exception:
        pass
    return None


def build_editorial_beats(article: Dict[str, Any], clip_rels: List[str], hero_rel: str) -> List[Dict[str, Any]]:
    """Pair 10 punchy beats with bright magazine visual stages (0% empty slides)."""
    sents = _extract_sentences(article)
    llm_beats = _generate_10_beat_script_llm(article, sents)
    if llm_beats:
        narrations = llm_beats
    else:
        narrations = (sents + [str(article.get("title") or "")] * 10)[:10]
        narrations = [_sanitize_narration(x) for x in narrations]

    title = _clean_text(str(article.get("title") or ""))
    cat = str(article.get("category") or "world").lower()
    sources = article.get("sources") or []
    src_name = _clean_text(str(sources[0].get("name") or "GlobeCue")) if isinstance(sources, list) and sources and isinstance(sources[0], dict) else "GlobeCue"
    geo = detect_geo_location(title, " ".join(sents[:4]))

    stat_match = re.search(r"(\$\d[\d,\.]*\s?(?:billion|million|trillion)?|\d+(?:\.\d+)?%|\d[\d,\.]*\s?(?:billion|million|miles|km|GW))", " ".join(narrations), re.IGNORECASE)
    stat_val = stat_match.group(1).strip() if stat_match else "AI POLICY"
    highlight_words = " ".join(title.split()[:3])

    def _clip(i: int) -> str:
        return clip_rels[i % len(clip_rels)]

    specs = [
        ("newspaper_hook", "dark", {"headline": title, "highlightPhrase": highlight_words, "kicker": cat.upper(), "sourceTag": f"Source: {src_name}", "imageSrc": hero_rel}),
        ("broll_full", "dark", {"videoSrc": _clip(0), "kicker": cat.upper()}),
        ("split_editorial", "dark", {"imageSrc": hero_rel, "videoSrc": _clip(1), "kicker": "THE CONTEXT"}),
        ("map_zoom" if geo else "broll_full", "light" if geo else "dark", {"lat": geo[0], "lon": geo[1], "placeLabel": geo[2]} if geo else {"videoSrc": _clip(2)}),
        ("broll_full", "dark", {"videoSrc": _clip(2)}),
        ("data_overlay", "dark", {"videoSrc": _clip(3), "statValue": stat_val, "statLabel": _clean_text(narrations[5])[:82].rsplit(" ", 1)[0] + ".", "kicker": "KEY FIGURE"}),
        ("broll_full", "dark", {"videoSrc": _clip(4 % len(clip_rels))}),
        ("paper_quote", "dark", {"videoSrc": _clip(1), "headline": narrations[7], "highlightPhrase": " ".join(narrations[7].split()[:3]), "kicker": "THE EVIDENCE", "sourceTag": src_name}),
        ("broll_full", "dark", {"videoSrc": _clip(5 % len(clip_rels))}),
        ("closing_broll", "dark", {"videoSrc": _clip(0), "kicker": "GLOBECUE.TECH"}),
    ]

    beats: List[Dict[str, Any]] = []
    for idx, (vtype, theme, extra) in enumerate(specs):
        beats.append(
            {
                "id": f"b{idx + 1}",
                "visualType": vtype,
                "theme": theme,
                "narration": narrations[idx],
                "startFrame": 0,
                "durationInFrames": 90,
                **extra,
            }
        )
    return beats


def verify_global_subtitle_sync(
    captions: List[Dict[str, Any]],
    beats: List[Dict[str, Any]],
    duration_sec: float,
) -> Dict[str, Any]:
    """Ensure subtitles advance across the entire global timeline and never stick on Beat 1."""
    if not captions:
        return {"ok": False, "reason": "no_captions"}
    first_sec = captions[0]["startFrame"] / FPS
    last_sec = captions[-1]["endFrame"] / FPS
    if first_sec > 1.5 or last_sec < (duration_sec - 3.0):
        return {"ok": False, "reason": f"subtitle_span_bad:{first_sec:.1f}->{last_sec:.1f}/{duration_sec:.1f}"}

    matched_beats = 0
    for b in beats:
        mid_f = int(b["startFrame"] + b["durationInFrames"] * 0.5)
        phrase = next((c for c in captions if c["startFrame"] <= mid_f <= c["endFrame"]), None)
        if phrase:
            c_words = {re.sub(r"[^a-z0-9]", "", w["word"].lower()) for w in phrase["words"]}
            b_words = {re.sub(r"[^a-z0-9]", "", w.lower()) for w in b["narration"].split()}
            if c_words & b_words:
                matched_beats += 1

    if matched_beats < max(6, int(len(beats) * 0.7)):
        return {"ok": False, "reason": f"subtitle_beat_mismatch:{matched_beats}/{len(beats)}"}
    return {"ok": True, "matched_beats": matched_beats, "span": f"{first_sec:.1f}s->{last_sec:.1f}s"}


def run_v3_qc(
    final_mp4: Path,
    beats: List[Dict[str, Any]],
    captions: List[Dict[str, Any]],
    preview_jpg: Path,
) -> Dict[str, Any]:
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
    if (w, h) != (1080, 1920):
        return {"ok": False, "reason": f"bad_dims:{w}x{h}"}
    if not (30.0 <= dur <= 65.0):
        return {"ok": False, "reason": f"bad_duration:{dur:.2f}"}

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
            if float(np.mean(img)) < 20.0 or float(np.std(img)) < 12.0:
                return {"ok": False, "reason": f"dark_or_blank:{b['id']}"}
            tile = cv2.resize(img, (270, 480))
            cv2.putText(tile, f"B{idx+1} {b['visualType'][:10]}", (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 224, 71), 2)
            tiles.append(tile)
    finally:
        cap.release()

    if len(tiles) >= 10:
        row1 = np.hstack(tiles[:5])
        row2 = np.hstack(tiles[5:10])
        cv2.imwrite(str(preview_jpg), np.vstack([row1, row2]), [cv2.IMWRITE_JPEG_QUALITY, 88])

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
    parser = argparse.ArgumentParser(description="GlobeCue Editorial v3 Builder")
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
    found = research_article_visuals(articles, pixabay_key, min_clips=4)
    if not found:
        print(json.dumps({"status": "NO_VISUALLY_READY_ARTICLE"}))
        return 1

    article = found["article"]
    slug = str(article["slug"])
    job_id = f"v3_{int(time.time())}_{args.slot}"
    work_dir = Path(tempfile.mkdtemp(prefix=f"reel_v3_{job_id}_"))
    job_assets_dir = REMOTION_DIR / "public" / "job_assets" / job_id
    job_assets_dir.mkdir(parents=True, exist_ok=True)

    try:
        hero_jpg = job_assets_dir / "hero.jpg"
        if not download_and_normalize_image(str(article["hero_image_url"]), hero_jpg):
            print(json.dumps({"status": "HERO_DOWNLOAD_FAILED", "slug": slug}))
            return 1
        hero_rel = f"job_assets/{job_id}/hero.jpg"

        clip_rels: List[str] = []
        for idx, c in enumerate(found["clips"][:5]):
            out_mp4 = job_assets_dir / f"clip_{idx}.mp4"
            if download_and_prepare_clip(c["url"], work_dir / f"raw_clip_{idx}.mp4", out_mp4):
                clip_rels.append(f"job_assets/{job_id}/clip_{idx}.mp4")
        if len(clip_rels) < 3:
            print(json.dumps({"status": "CLIP_PREP_FAILED", "slug": slug, "count": len(clip_rels)}))
            return 1

        beats = build_editorial_beats(article, clip_rels, hero_rel)
        total_frames, audio_rel, captions = synthesize_editorial_audio(beats, work_dir, job_assets_dir, job_id)

        props = {
            "title": _clean_text(str(article["title"])),
            "category": str(article.get("category") or "world").lower(),
            "sourceName": "GlobeCue",
            "totalFrames": total_frames,
            "fps": FPS,
            "audioSrc": audio_rel,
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
            ["npx", "remotion", "render", "src/index.ts", "GlobeCueReelV3", str(raw_mp4), f"--props={props_path}", "--codec=h264", "--pixel-format=yuv420p", "--crf=22", "--concurrency=2", "--log=error"],
            cwd=str(REMOTION_DIR),
            check=True,
        )
        subprocess.run(
            ["npx", "remotion", "still", "src/index.ts", "GlobeCueCoverV3", str(cover_jpg), f"--props={props_path}", "--image-format=jpeg", "--jpeg-quality=90", "--log=error"],
            cwd=str(REMOTION_DIR),
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_mp4), "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-maxrate", "3200k", "-bufsize", "6400k", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(final_mp4)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        qc = run_v3_qc(final_mp4, beats, captions, preview_jpg)
        if not qc.get("ok"):
            print(json.dumps({"status": "QC_FAILED", "slug": slug, "qc": qc}))
            return 1

        prefix = "reels/preview" if args.preview_only else f"reels/v2/{datetime.now(timezone.utc).strftime('%Y-%m')}"
        video_url = upload_file(final_mp4, f"{prefix}/{slug}.mp4", "video/mp4", sb_url, sb_key, bucket)
        cover_url = upload_file(cover_jpg, f"{prefix}/{slug}_cover.jpg", "image/jpeg", sb_url, sb_key, bucket)
        preview_url = upload_file(preview_jpg, f"{prefix}/{slug}_preview.jpg", "image/jpeg", sb_url, sb_key, bucket)

        if not args.preview_only and video_url and cover_url:
            q = load_queue(sb_url, sb_key, bucket)
            q["items"].append({
                "slug": slug,
                "title": props["title"],
                "title_hash": make_title_hash(props["title"]),
                "status": "READY",
                "video_url": video_url,
                "cover_url": cover_url,
                "preview_url": preview_url or "",
                "media_sha256": sha256_file(final_mp4),
                "duration_sec": qc["duration"],
                "size_mb": qc["size_mb"],
                "created_at": time.time(),
                "updated_at": time.time(),
            })
            save_queue(q, sb_url, sb_key, bucket, merge_remote=True)

        print(json.dumps({"status": "PREVIEW_READY" if args.preview_only else "READY", "slug": slug, "qc": qc, "video_url": video_url, "cover_url": cover_url, "preview_url": preview_url}))
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(job_assets_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
