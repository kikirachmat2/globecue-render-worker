"""GlobeCue Reels vNext — 100% Zero-LLM deterministic editorial video builder."""

from __future__ import annotations

import argparse
import asyncio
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
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.reel_queue import (
    delete_objects,
    load_queue,
    make_title_hash,
    save_queue,
    sha256_file,
    upload_file,
)

REMOTION_DIR = ROOT_DIR / "remotion"
FPS = 30
CATEGORY_WEIGHT = {"tech": 5, "economy": 4, "culture": 4, "sports": 3, "world": 2}
CATEGORY_HASHTAGS = {
    "tech": ["#GlobeCue", "#TechNews", "#AI", "#Innovation"],
    "economy": ["#GlobeCue", "#Economy", "#Markets", "#GlobalFinance"],
    "culture": ["#GlobeCue", "#Culture", "#DigitalCulture", "#WorldNews"],
    "sports": ["#GlobeCue", "#SportsNews", "#GlobalSports", "#WorldNews"],
    "world": ["#GlobeCue", "#WorldNews", "#GlobalAffairs", "#Geopolitics"],
}


def _clean_text(text: str) -> str:
    s = html.unescape(str(text or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\u2014", ", ").replace("\u2013", ", ").replace("—", ", ").replace("–", ", ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _strip_bait_opener(text: str) -> str:
    s = _clean_text(text)
    s = re.sub(r"^(Did you know that|Have you heard that|Here is why)\s+", "", s, flags=re.IGNORECASE)
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def _split_sentences(text: str) -> List[str]:
    cleaned = _strip_bait_opener(text)
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", cleaned)
    out: List[str] = []
    for p in parts:
        p = p.strip()
        if len(p) >= 28 and len(p.split()) >= 5 and p[-1] in ".!?":
            out.append(p)
    return out


def _jaccard(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 2}
    tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 2}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _is_similar(candidate: str, chosen: List[str], threshold: float = 0.58) -> bool:
    return any(_jaccard(candidate, c) >= threshold for c in chosen)


def normalize_key_figures(raw_kf: Any) -> Dict[str, str]:
    """Normalize key_figures, auto-swapping reversed label/value and discarding truncated entries."""
    out: Dict[str, str] = {}
    if not isinstance(raw_kf, list):
        return out
    for item in raw_kf:
        if not isinstance(item, dict):
            continue
        lbl = _clean_text(str(item.get("label") or ""))
        val = _clean_text(str(item.get("value") or ""))
        if not lbl or not val:
            continue
        if len(val) <= 24 and len(lbl) > len(val) + 10:
            tag, body = val.upper(), lbl
        else:
            tag, body = lbl.upper(), val
        if len(body) >= 32 and len(body.split()) >= 6 and body[-1] in ".!?":
            out[tag] = body
    return out


def extract_article_parts(article: Dict[str, Any]) -> Dict[str, Any]:
    """Extract clean, deduplicated sentences, quote, and optional inline image from Supabase article."""
    title = _clean_text(str(article.get("title") or ""))
    standfirst_sents = _split_sentences(str(article.get("standfirst") or ""))
    body_blocks = article.get("body_blocks") or []

    paragraphs: List[str] = []
    quote_text = ""
    inline_image: Optional[Dict[str, str]] = None

    if isinstance(body_blocks, list):
        for blk in body_blocks:
            if not isinstance(blk, dict):
                continue
            btype = str(blk.get("type") or "").lower()
            if btype == "paragraph":
                paragraphs.extend(_split_sentences(str(blk.get("text") or "")))
            elif btype == "quote" and not quote_text:
                q = _clean_text(str(blk.get("text") or ""))
                if len(q) >= 30 and len(q.split()) >= 6:
                    quote_text = q
            elif btype == "inline_image" and inline_image is None:
                u = str(blk.get("url") or "").strip()
                if u.startswith("https://"):
                    inline_image = {
                        "url": u,
                        "caption": _clean_text(str(blk.get("caption") or blk.get("alt") or "")),
                        "credit": _clean_text(str(blk.get("credit") or "")),
                    }

    kf = normalize_key_figures(article.get("key_figures"))
    all_sents = standfirst_sents + paragraphs
    return {
        "title": title,
        "standfirst_sents": standfirst_sents,
        "paragraphs": paragraphs,
        "all_sents": all_sents,
        "quote": quote_text,
        "inline_image": inline_image,
        "key_figures": kf,
    }


def _extract_stat_highlight(text: str) -> str:
    m = re.search(r"(\$?\d[\d,\.]*\s?(?:%|billion|million|trillion|thousand|GW|MW|km|years?|months?|days?)?)", text, re.IGNORECASE)
    if m and len(m.group(1).strip()) >= 2:
        return m.group(1).strip()[:18]
    return ""


def _shorten_display(text: str, max_chars: int = 115) -> str:
    s = _clean_text(text)
    if len(s) <= max_chars:
        return s
    cut = s[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "."


def build_reel_plan(article: Dict[str, Any]) -> Dict[str, Any]:
    """Build deterministic 6-scene editorial Reel plan (0 LLM calls)."""
    parts = extract_article_parts(article)
    title = parts["title"]
    kf = parts["key_figures"]
    pool = list(parts["all_sents"])
    chosen: List[str] = []

    def _pick(preferred: Optional[str] = None, fallback_idx: int = 0) -> str:
        if preferred and not _is_similar(preferred, chosen):
            chosen.append(preferred)
            return preferred
        for s in pool:
            if not _is_similar(s, chosen):
                chosen.append(s)
                return s
        if pool:
            return pool[min(fallback_idx, len(pool) - 1)]
        return title + "."

    hook_line = _pick(parts["standfirst_sents"][0] if parts["standfirst_sents"] else None, 0)
    news_line = _pick(kf.get("THE NEWS"), 1)
    detail_line = _pick(None, 2)
    quote_cand = parts["quote"]
    if quote_cand and not _is_similar(quote_cand, chosen, threshold=0.65):
        quote_line = quote_cand
        chosen.append(quote_cand)
        s4_type = "quote_card"
        s4_eyebrow = "IN FOCUS"
    else:
        quote_line = _pick(None, 3)
        s4_type = "editorial_card"
        s4_eyebrow = "KEY CONTEXT"

    impact_line = _pick(kf.get("WHY IT MATTERS"), 4)
    next_cand = kf.get("WHAT'S NEXT")
    outro_core = next_cand if (next_cand and not _is_similar(next_cand, chosen)) else _pick(None, 5)
    outro_narration = f"{outro_core} Read the full breakdown at globecue dot tech."

    inline_img = parts["inline_image"]
    s3_type = "inline_photo" if inline_img else "editorial_card"

    sources = article.get("sources") or []
    src_name = ""
    if isinstance(sources, list) and sources and isinstance(sources[0], dict):
        src_name = _clean_text(str(sources[0].get("name") or ""))

    category = str(article.get("category") or "world").lower().strip()
    if category not in CATEGORY_WEIGHT:
        category = "world"

    scenes = [
        {
            "id": "s1_hook",
            "visualType": "hero_photo",
            "eyebrow": category.upper(),
            "headline": title,
            "displayText": _shorten_display(hook_line, 110),
            "narration": f"{title}. {hook_line}",
            "credit": _clean_text(str(article.get("hero_credit") or "")),
        },
        {
            "id": "s2_news",
            "visualType": "data_card",
            "eyebrow": "THE NEWS",
            "headline": _extract_stat_highlight(news_line) or "KEY UPDATE",
            "displayText": _shorten_display(news_line, 120),
            "narration": news_line,
            "credit": "",
        },
        {
            "id": "s3_detail",
            "visualType": s3_type,
            "eyebrow": "KEY DETAIL",
            "headline": title if s3_type == "inline_photo" else "WHAT HAPPENED",
            "displayText": _shorten_display(detail_line, 120),
            "narration": detail_line,
            "credit": inline_img["credit"] if inline_img else "",
            "inlineUrl": inline_img["url"] if inline_img else "",
        },
        {
            "id": "s4_focus",
            "visualType": s4_type,
            "eyebrow": s4_eyebrow,
            "headline": "KEY TAKEAWAY" if s4_type == "editorial_card" else "",
            "displayText": _shorten_display(quote_line, 130),
            "narration": quote_line,
            "credit": src_name,
        },
        {
            "id": "s5_impact",
            "visualType": "impact_card",
            "eyebrow": "WHY IT MATTERS",
            "headline": "GLOBAL IMPACT",
            "displayText": _shorten_display(impact_line, 120),
            "narration": impact_line,
            "credit": "",
        },
        {
            "id": "s6_outro",
            "visualType": "outro_photo",
            "eyebrow": "WHAT'S NEXT",
            "headline": "globecue.tech",
            "displayText": _shorten_display(outro_core, 105),
            "narration": outro_narration,
            "credit": f"Source: {src_name}" if src_name else "globecue.tech",
        },
    ]

    tags = CATEGORY_HASHTAGS.get(category, CATEGORY_HASHTAGS["world"])
    slug = str(article.get("slug") or "").strip()
    article_url = f"https://globecue.tech/article/{slug}"
    captions = {
        "instagram": f"{title}\n\n{hook_line}\n\nFull breakdown at globecue.tech (link in bio).\n\n" + " ".join(tags),
        "facebook": f"{title}\n\n{hook_line}\n\nFull data & sources: {article_url}\n\n" + " ".join(tags),
        "threads": f"{title}\n\n{hook_line}\n\n{tags[0]}"[:480],
        "telegram": f"{title}\n\n{hook_line}",
    }

    return {
        "slug": slug,
        "title": title,
        "title_hash": make_title_hash(title),
        "category": category,
        "source_name": src_name or "GlobeCue",
        "article_url": article_url,
        "hero_image_url": str(article.get("hero_image_url") or "").strip(),
        "scenes": scenes,
        "captions": captions,
    }


def fetch_recent_articles(sb_url: str, sb_key: str, limit: int = 30) -> List[Dict[str, Any]]:
    url = sb_url.rstrip("/") + "/rest/v1/globecue_articles"
    resp = requests.get(
        url,
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"},
        params={
            "select": "id,slug,title,standfirst,category,regions,hero_image_url,hero_credit,key_figures,body_blocks,sources,published_at",
            "order": "published_at.desc",
            "limit": str(limit),
        },
        timeout=20,
    )
    if resp.status_code == 200 and isinstance(resp.json(), list):
        return resp.json()
    return []


def pick_candidate_article(
    articles: List[Dict[str, Any]],
    queue: Dict[str, Any],
    slot: int = 0,
    now_ts: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Select deterministic candidate article for slot, skipping queued/published/recent-failed."""
    ts = float(now_ts if now_ts is not None else time.time())
    blocked_slugs = set()
    blocked_hashes = set()
    for it in queue.get("items") or []:
        st = str(it.get("status") or "")
        sl = str(it.get("slug") or "").strip()
        th = str(it.get("title_hash") or "").strip()
        upd = float(it.get("updated_at") or it.get("created_at") or 0.0)
        if st in ("READY", "PUBLISHED") or (st == "FAILED" and (ts - upd) < 86400):
            if sl:
                blocked_slugs.add(sl)
            if th:
                blocked_hashes.add(th)

    ranked: List[Tuple[Tuple[int, int, int, int, str], Dict[str, Any]]] = []
    for art in articles:
        slug = str(art.get("slug") or "").strip()
        title = _clean_text(str(art.get("title") or ""))
        hero = str(art.get("hero_image_url") or "").strip()
        if not slug or not title or not hero.startswith("https://"):
            continue
        if slug in blocked_slugs or make_title_hash(title) in blocked_hashes:
            continue
        parts = extract_article_parts(art)
        if len(parts["all_sents"]) < 2:
            continue

        pub_str = str(art.get("published_at") or "")
        is_fresh = 0
        try:
            pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            if (ts - pub_dt.timestamp()) <= 72 * 3600:
                is_fresh = 1
        except ValueError:
            pass

        cat = str(art.get("category") or "world").lower().strip()
        score = (
            is_fresh,
            CATEGORY_WEIGHT.get(cat, 2),
            1 if parts["inline_image"] else 0,
            1 if parts["quote"] else 0,
            pub_str,
        )
        ranked.append((score, art))

    ranked.sort(key=lambda x: x[0], reverse=True)
    if slot < 0 or slot >= len(ranked):
        return None
    return ranked[slot][1]


def _download_image_rgb(url: str, dest_jpg: Path) -> Optional[Tuple[int, int]]:
    try:
        resp = requests.get(url, timeout=20, headers={"User-Agent": "GlobeCue-Reels-vNext/2.0"})
        if resp.status_code != 200 or len(resp.content) < 4096:
            return None
        tmp_raw = dest_jpg.with_suffix(".raw")
        tmp_raw.write_bytes(resp.content)
        with Image.open(tmp_raw) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            if w < 400 or h < 300:
                tmp_raw.unlink(missing_ok=True)
                return None
            if max(w, h) > 1920:
                rgb.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
                w, h = rgb.size
            rgb.save(dest_jpg, format="JPEG", quality=90, optimize=True)
        tmp_raw.unlink(missing_ok=True)
        return w, h
    except Exception:
        return None


def prepare_visual_assets(plan: Dict[str, Any], job_assets_dir: Path, job_id: str) -> None:
    """Download hero (required) and optional inline image into remotion/public/job_assets/{job_id}/."""
    job_assets_dir.mkdir(parents=True, exist_ok=True)
    hero_path = job_assets_dir / "hero.jpg"
    hero_dims = _download_image_rgb(plan["hero_image_url"], hero_path)
    if not hero_dims:
        raise RuntimeError(f"hero_image_download_failed: {plan['hero_image_url']}")
    hw, hh = hero_dims
    hero_rel = f"job_assets/{job_id}/hero.jpg"
    hero_ar = round(hw / max(1, hh), 3)

    inline_rel = ""
    inline_ar = 1.778
    for sc in plan["scenes"]:
        if sc["visualType"] == "inline_photo" and sc.get("inlineUrl"):
            in_path = job_assets_dir / "inline.jpg"
            dims = _download_image_rgb(sc["inlineUrl"], in_path)
            if dims:
                inline_rel = f"job_assets/{job_id}/inline.jpg"
                inline_ar = round(dims[0] / max(1, dims[1]), 3)
            else:
                sc["visualType"] = "editorial_card"
                sc["headline"] = "WHAT HAPPENED"

    for sc in plan["scenes"]:
        if sc["visualType"] in ("hero_photo", "outro_photo"):
            sc["imageSrc"] = hero_rel
            sc["aspectRatio"] = hero_ar
        elif sc["visualType"] == "inline_photo" and inline_rel:
            sc["imageSrc"] = inline_rel
            sc["aspectRatio"] = inline_ar
        else:
            sc["imageSrc"] = ""
            sc["aspectRatio"] = 1.0


def _tts_kokoro_available() -> Tuple[Optional[Path], Optional[Path]]:
    cache_dir = Path(os.getenv("KOKORO_CACHE_DIR", str(Path.home() / ".cache" / "kokoro")))
    model = cache_dir / "kokoro-v1.0.onnx"
    voices = cache_dir / "voices-v1.0.bin"
    if model.exists() and voices.exists():
        return model, voices
    return None, None


def _build_caption_chunks(text: str, start_frame: int, end_frame: int) -> List[Dict[str, Any]]:
    words = [w for w in text.strip().split() if w]
    if not words:
        return []
    span = max(12, end_frame - start_frame - 4)
    chunks: List[Dict[str, Any]] = []
    groups = [words[i : i + 3] for i in range(0, len(words), 3)]
    total_chars = sum(sum(len(w) for w in g) for g in groups) or 1
    cursor = start_frame + 2
    for idx, grp in enumerate(groups):
        weight = sum(len(w) for w in grp) / total_chars
        dur = max(8, int(round(span * weight)))
        c_end = end_frame - 2 if idx == len(groups) - 1 else min(end_frame - 2, cursor + dur)
        if c_end <= cursor:
            c_end = min(end_frame, cursor + 6)
        chunks.append({"text": " ".join(grp), "startFrame": cursor, "endFrame": c_end})
        cursor = c_end
    return chunks


def _probe_duration(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


def synthesize_scene_audio(
    scenes: List[Dict[str, Any]],
    work_dir: Path,
    job_assets_dir: Path,
    job_id: str,
) -> Tuple[int, str, List[Dict[str, Any]]]:
    """Synthesize per-scene TTS (Kokoro primary, Edge-TTS fallback), master audio, and compute exact frames."""
    model_path, voices_path = _tts_kokoro_available()
    kokoro = None
    if model_path and voices_path:
        try:
            from kokoro_onnx import Kokoro  # type: ignore

            kokoro = Kokoro(str(model_path), str(voices_path))
        except Exception:
            kokoro = None

    raw_clips: List[Path] = []
    scene_durs: List[float] = []

    for idx, sc in enumerate(scenes):
        wav_path = work_dir / f"scene_{idx}.wav"
        txt = sc["narration"]
        ok = False
        if kokoro is not None:
            try:
                import soundfile as sf  # type: ignore

                samples, sr = kokoro.create(txt, voice="am_michael", speed=1.06, lang="en-us")
                sf.write(str(wav_path), samples, sr)
                ok = wav_path.exists() and wav_path.stat().st_size > 1000
            except Exception:
                ok = False
        if not ok:
            mp3_tmp = work_dir / f"scene_{idx}.mp3"
            import edge_tts  # type: ignore

            async def _gen(t: str = txt, out: Path = mp3_tmp) -> None:
                comm = edge_tts.Communicate(t, "en-US-AndrewNeural", rate="+6%")
                await comm.save(str(out))

            asyncio.run(_gen())
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp3_tmp), "-ar", "48000", "-ac", "1", str(wav_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        dur = _probe_duration(wav_path)
        raw_clips.append(wav_path)
        scene_durs.append(dur)

    intro_pad = 0.25
    inter_pad = 0.20
    tail_pad = 0.35

    concat_list = work_dir / "concat.txt"
    sil_intro = work_dir / "sil_intro.wav"
    sil_inter = work_dir / "sil_inter.wav"
    sil_tail = work_dir / "sil_tail.wav"
    for p, d in ((sil_intro, intro_pad), (sil_inter, inter_pad), (sil_tail, tail_pad)):
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{d:.3f}", str(p)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    lines: List[str] = [f"file '{sil_intro}'"]
    cursor_sec = intro_pad
    captions: List[Dict[str, Any]] = []
    for idx, (sc, clip, dur) in enumerate(zip(scenes, raw_clips, scene_durs)):
        norm_clip = work_dir / f"scene_{idx}_48k.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(clip), "-ar", "48000", "-ac", "1", str(norm_clip)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        lines.append(f"file '{norm_clip}'")
        start_f = int(round(cursor_sec * FPS))
        end_f = int(round((cursor_sec + dur + (inter_pad if idx < len(scenes) - 1 else tail_pad)) * FPS))
        sc["startFrame"] = start_f
        sc["durationInFrames"] = max(24, end_f - start_f)
        captions.extend(_build_caption_chunks(sc["narration"], start_f, start_f + sc["durationInFrames"]))
        cursor_sec += dur
        if idx < len(scenes) - 1:
            lines.append(f"file '{sil_inter}'")
            cursor_sec += inter_pad
    lines.append(f"file '{sil_tail}'")
    cursor_sec += tail_pad

    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    merged_wav = work_dir / "merged.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(merged_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    narration_m4a = job_assets_dir / "narration.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(merged_wav),
            "-af",
            "highpass=f=75,acompressor=threshold=-18dB:ratio=3:attack=5:release=60,loudnorm=I=-14:TP=-1.2:LRA=9",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(narration_m4a),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    total_frames = sum(int(sc["durationInFrames"]) for sc in scenes)
    return total_frames, f"job_assets/{job_id}/narration.m4a", captions


def render_remotion(props_path: Path, raw_mp4: Path, cover_jpg: Path, final_mp4: Path) -> None:
    """Render 1080x1920 Reel + cover still via Remotion 4.0 (NO --gl=angle)."""
    subprocess.run(
        [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "GlobeCueReelV2",
            str(raw_mp4),
            f"--props={props_path}",
            "--codec=h264",
            "--pixel-format=yuv420p",
            "--crf=23",
            "--concurrency=2",
            "--log=error",
        ],
        cwd=str(REMOTION_DIR),
        check=True,
    )
    subprocess.run(
        [
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            "GlobeCueCoverV2",
            str(cover_jpg),
            f"--props={props_path}",
            "--image-format=jpeg",
            "--jpeg-quality=88",
            "--log=error",
        ],
        cwd=str(REMOTION_DIR),
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_mp4),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "24",
            "-maxrate",
            "2800k",
            "-bufsize",
            "5600k",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def run_deterministic_qc(
    final_mp4: Path,
    scenes: List[Dict[str, Any]],
    preview_jpg: Path,
) -> Dict[str, Any]:
    """Deterministic ffprobe + loudness + OpenCV per-scene QC (0 LLM calls)."""
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    if not final_mp4.exists():
        return {"ok": False, "reason": "mp4_missing"}
    size_bytes = final_mp4.stat().st_size
    if not (350_000 <= size_bytes <= 25_000_000):
        return {"ok": False, "reason": f"size_out_of_range:{size_bytes}"}

    probe_raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(final_mp4),
        ],
        text=True,
    )
    probe = json.loads(probe_raw)
    streams = probe.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream or not a_stream:
        return {"ok": False, "reason": "missing_video_or_audio_stream"}
    w = int(v_stream.get("width") or 0)
    h = int(v_stream.get("height") or 0)
    dur = float((probe.get("format") or {}).get("duration") or 0.0)
    if (w, h) != (1080, 1920):
        return {"ok": False, "reason": f"bad_dimensions:{w}x{h}"}
    if not (20.0 <= dur <= 70.0):
        return {"ok": False, "reason": f"bad_duration:{dur:.2f}"}

    for sc in scenes:
        for k in ("narration", "displayText"):
            val = str(sc.get(k) or "")
            if not val.strip() or "http://" in val or "\ufffd" in val:
                return {"ok": False, "reason": f"bad_scene_text:{sc.get('id')}:{k}"}

    cap = cv2.VideoCapture(str(final_mp4))
    if not cap.isOpened():
        return {"ok": False, "reason": "opencv_open_failed"}

    tiles: List[np.ndarray] = []
    scene_stats: List[Dict[str, Any]] = []
    try:
        for idx, sc in enumerate(scenes):
            sf = int(sc.get("startFrame") or 0)
            df = max(10, int(sc.get("durationInFrames") or 30))
            f25 = sf + max(2, int(df * 0.25))
            f75 = sf + max(4, int(df * 0.75))

            cap.set(cv2.CAP_PROP_POS_FRAMES, f25)
            ok1, img1 = cap.read()
            cap.set(cv2.CAP_PROP_POS_FRAMES, f75)
            ok2, img2 = cap.read()
            if not ok1 or not ok2 or img1 is None or img2 is None:
                return {"ok": False, "reason": f"frame_read_failed:{sc.get('id')}"}

            mean_v = float(np.mean(img1))
            std_v = float(np.std(img1))
            motion_delta = float(np.mean(cv2.absdiff(img1, img2)))
            if mean_v < 18.0:
                return {"ok": False, "reason": f"dark_frame:{sc.get('id')}:{mean_v:.1f}"}
            if std_v < 12.0:
                return {"ok": False, "reason": f"blank_frame:{sc.get('id')}:{std_v:.1f}"}
            if motion_delta < 0.45:
                return {"ok": False, "reason": f"static_freeze:{sc.get('id')}:{motion_delta:.2f}"}

            scene_stats.append({"id": sc["id"], "mean": round(mean_v, 1), "std": round(std_v, 1), "delta": round(motion_delta, 2)})
            tile = cv2.resize(img1, (360, 640))
            cv2.putText(tile, f"S{idx+1} {sc['visualType']}", (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (56, 189, 248), 2)
            tiles.append(tile)
    finally:
        cap.release()

    if len(tiles) >= 6:
        row1 = np.hstack(tiles[:3])
        row2 = np.hstack(tiles[3:6])
        sheet = np.vstack([row1, row2])
        cv2.imwrite(str(preview_jpg), sheet, [cv2.IMWRITE_JPEG_QUALITY, 86])

    return {
        "ok": True,
        "width": w,
        "height": h,
        "duration": round(dur, 2),
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "scenes": scene_stats,
    }


def _prune_old_media(queue: Dict[str, Any], sb_url: str, sb_key: str, bucket: str, now_ts: float) -> None:
    to_delete: List[str] = []
    kept: List[Dict[str, Any]] = []
    for it in queue.get("items") or []:
        st = str(it.get("status") or "")
        upd = float(it.get("updated_at") or it.get("created_at") or now_ts)
        if st == "PUBLISHED" and (now_ts - upd) > 12 * 3600 and not it.get("media_pruned"):
            for k in ("video_object_path", "preview_object_path"):
                if it.get(k):
                    to_delete.append(str(it[k]))
            it["media_pruned"] = True
        if st == "READY" and (now_ts - upd) > 72 * 3600:
            it["status"] = "EXPIRED"
        kept.append(it)
    if to_delete:
        delete_objects(to_delete, sb_url, sb_key, bucket)
    queue["items"] = kept


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="GlobeCue Reels vNext (Zero-LLM)")
    parser.add_argument("--slot", type=int, default=int(os.getenv("REEL_MATRIX_SLOT", "0")))
    parser.add_argument("--max-stock", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("GLOBECUE_STORAGE_BUCKET", "globecue-media").strip() or "globecue-media"
    if not sb_url or not sb_key:
        print(json.dumps({"status": "ERROR", "reason": "missing_supabase_env"}))
        return 1

    now_ts = time.time()
    queue = load_queue(sb_url, sb_key, bucket)
    _prune_old_media(queue, sb_url, sb_key, bucket, now_ts)

    ready_count = sum(1 for it in (queue.get("items") or []) if it.get("status") == "READY")
    if not args.force and ready_count >= args.max_stock:
        print(json.dumps({"status": "SKIPPED_STOCK_FULL", "ready_count": ready_count, "slot": args.slot}))
        return 0

    articles = fetch_recent_articles(sb_url, sb_key, limit=35)
    article = pick_candidate_article(articles, queue, slot=args.slot, now_ts=now_ts)
    if not article:
        print(json.dumps({"status": "NO_CANDIDATE", "slot": args.slot, "ready_count": ready_count}))
        return 0

    plan = build_reel_plan(article)
    if args.dry_run:
        print(json.dumps({"status": "DRY_RUN_OK", "slug": plan["slug"], "scenes": len(plan["scenes"])}))
        return 0

    job_id = f"v2_{int(now_ts)}_{args.slot}"
    work_dir = Path(tempfile.mkdtemp(prefix=f"reel_vnext_{job_id}_"))
    job_assets_dir = REMOTION_DIR / "public" / "job_assets" / job_id

    try:
        prepare_visual_assets(plan, job_assets_dir, job_id)
        total_frames, audio_rel, captions = synthesize_scene_audio(plan["scenes"], work_dir, job_assets_dir, job_id)

        props = {
            "title": plan["title"],
            "category": plan["category"],
            "sourceName": plan["source_name"],
            "totalFrames": total_frames,
            "fps": FPS,
            "audioSrc": audio_rel,
            "scenes": plan["scenes"],
            "captions": captions,
        }
        props_path = work_dir / "props.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        raw_mp4 = work_dir / "raw.mp4"
        final_mp4 = work_dir / "final.mp4"
        cover_jpg = work_dir / "cover.jpg"
        preview_jpg = work_dir / "preview.jpg"

        render_remotion(props_path, raw_mp4, cover_jpg, final_mp4)
        qc = run_deterministic_qc(final_mp4, plan["scenes"], preview_jpg)
        if not qc.get("ok"):
            print(json.dumps({"status": "QC_FAILED", "slug": plan["slug"], "qc": qc}))
            return 1

        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        mp4_obj = f"reels/v2/{ym}/{plan['slug']}.mp4"
        cov_obj = f"reels/v2/{ym}/{plan['slug']}_cover.jpg"
        prv_obj = f"reels/v2/{ym}/{plan['slug']}_preview.jpg"

        video_url = upload_file(final_mp4, mp4_obj, "video/mp4", sb_url, sb_key, bucket)
        cover_url = upload_file(cover_jpg, cov_obj, "image/jpeg", sb_url, sb_key, bucket)
        preview_url = upload_file(preview_jpg, prv_obj, "image/jpeg", sb_url, sb_key, bucket)
        if not video_url or not cover_url:
            print(json.dumps({"status": "UPLOAD_FAILED", "slug": plan["slug"]}))
            return 1

        item = {
            "slug": plan["slug"],
            "title": plan["title"],
            "title_hash": plan["title_hash"],
            "category": plan["category"],
            "source_name": plan["source_name"],
            "article_url": plan["article_url"],
            "status": "READY",
            "video_url": video_url,
            "cover_url": cover_url,
            "preview_url": preview_url or "",
            "video_object_path": mp4_obj,
            "cover_object_path": cov_obj,
            "preview_object_path": prv_obj,
            "media_sha256": sha256_file(final_mp4),
            "duration_sec": qc["duration"],
            "size_mb": qc["size_mb"],
            "captions": plan["captions"],
            "created_at": now_ts,
            "updated_at": time.time(),
        }
        queue["items"].append(item)
        saved = save_queue(queue, sb_url, sb_key, bucket, merge_remote=True)
        print(json.dumps({"status": "READY", "saved": saved, "slug": plan["slug"], "qc": qc, "video_url": video_url}))
        return 0 if saved else 1
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(job_assets_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
