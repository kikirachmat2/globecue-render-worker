"""Pure FFmpeg + Pillow + ASS Karaoke Renderer for GlobeCue Broadcast Reel v6.2.

Universal Safe-Zone (IG Reels + TikTok + YT Shorts) + 3B-Final Editorial Chrome:
- Dual opacity fade (top 0..380, bottom 1050..1920 matte #09090B)
- Top header at y=292 (clears YT 288px, IG 269px, TikTok 240px)
- 0-3.2s Lower-Third Visual Hook (100% clear face window)
- Act 3 Stat Callout + fast subtle slow-pan motion on photo beats
- Gold/Rubric-Accent ASS Karaoke subtitles at MarginV=610 (y~1245)
- Clean bottom-right credit at right=220, bottom=565 (clears right rail & bottom bar)
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

import reel_template_spec as spec

logger = logging.getLogger("ReelFFmpegFallback")

OBS_BG = (9, 9, 11)
WHITE = (255, 255, 255)
GOLD = (250, 204, 21)

RUBRIC_COLORS = {
    "DAILY NEWS": (250, 204, 21),
    "DID U KNOW?": (34, 211, 238),
    "EXPLAIN LIKE I\x27M 5": (52, 211, 153),
    "MYTH OR FACT?": (251, 113, 133),
    "VERDICT: MYTH": (244, 63, 94),
    "VERDICT: FACT": (52, 211, 153),
    "WEEKLY RECAP": (250, 204, 21),
}


def _resolve_accent(rubric: Optional[str]) -> Tuple[int, int, int]:
    key = (rubric or "DAILY NEWS").strip().upper().replace("\u2019", chr(39))
    if key.startswith("ELI5"):
        return RUBRIC_COLORS["EXPLAIN LIKE I" + chr(39) + "M 5"]
    for prefix, col in RUBRIC_COLORS.items():
        if key.startswith(prefix):
            return col
    return GOLD


def _rgb_to_ass_bgr(rgb: Tuple[int, int, int]) -> str:
    return f"&H00{rgb[2]:02X}{rgb[1]:02X}{rgb[0]:02X}"


def _load_font(size: int, mono: bool = False, extrabold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/local/share/fonts/globecue/JetBrainsMono-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        ]
        if mono
        else (
            [
                "/usr/local/share/fonts/globecue/PlusJakartaSans-ExtraBold.ttf",
                "/usr/local/share/fonts/globecue/PlusJakartaSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            ]
            if extrabold
            else [
                "/usr/local/share/fonts/globecue/PlusJakartaSans-Bold.ttf",
                "/usr/local/share/fonts/globecue/PlusJakartaSans-Medium.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            ]
        )
    )
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_px(draw: ImageDraw.ImageDraw, text: str, font, max_px: int) -> List[str]:
    words = " ".join((text or "").strip().split()).split()
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_px:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _grad_hline(d: ImageDraw.ImageDraw, x1: int, x2: int, y: int, acc: Tuple[int, int, int], end: Tuple[int, int, int] = (52, 52, 60), span: int = 200) -> None:
    for x in range(x1, x2):
        t = min(1.0, (x - x1) / float(span))
        d.point((x, y), fill=tuple(int(acc[k] * (1.0 - t) + end[k] * t) for k in range(3)))


def _grad_vrail(d: ImageDraw.ImageDraw, x: int, y1: int, y2: int, acc: Tuple[int, int, int], end: Tuple[int, int, int] = (39, 39, 42)) -> None:
    for y in range(y1, y2):
        t = (y - y1) / max(1, (y2 - y1))
        col = tuple(int(acc[k] * (1.0 - t) + end[k] * t) for k in range(3))
        d.line([(x, y), (x + 2, y)], fill=col)


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs -= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass_karaoke(subtitle_chunks: List[Dict[str, Any]], out_ass: Path, rubric: str = "DAILY NEWS") -> Path:
    """Generate frame-accurate ASS Karaoke subtitle file in Universal Safe Zone."""
    acc_ass = _rgb_to_ass_bgr(_resolve_accent(rubric))
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {spec.WIDTH}\n"
        f"PlayResY: {spec.HEIGHT}\n"
        "WrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,Plus Jakarta Sans,56,{acc_ass},&H00FFFFFF,&H0009090B,&H99000000,"
        f"-1,0,0,0,100,100,0,0,1,4,2,2,90,220,{spec.SUBTITLE_BOTTOM},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines: List[str] = [header]
    for ch in subtitle_chunks or []:
        words = ch.get("words") or []
        if not words:
            continue
        st = float(words[0].get("startSec") or 0.0)
        en = max(st + 0.12, float(words[-1].get("endSec") or st + 0.4))
        k_parts: List[str] = []
        for w in words:
            ws = float(w.get("startSec") or st)
            we = max(ws + 0.04, float(w.get("endSec") or ws + 0.2))
            dur_cs = max(4, int(round((we - ws) * 100)))
            txt = str(w.get("word") or "").replace("{", "").replace("}", "").strip()
            if txt:
                k_parts.append(f"{{\\k{dur_cs}}}{txt}")
        if k_parts:
            joined_k = " ".join(k_parts)
            lines.append(f"Dialogue: 0,{_fmt_ass_time(st)},{_fmt_ass_time(en)},Default,,0,0,0,,{joined_k}\n")
    out_ass.write_text("".join(lines), encoding="utf-8")
    return out_ass


def _render_header_overlay(props: Dict[str, Any], out_png: Path) -> Path:
    """Render v6.2 3B-Final dual opacity fade + Universal Safe-Zone top header (y=292)."""
    acc = _resolve_accent(props.get("rubric"))
    img = Image.new("RGBA", (spec.WIDTH, spec.HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for y in range(0, 380):
        alpha = int(220 * ((1.0 - y / 380.0) ** 1.3))
        draw.line([(0, y), (spec.WIDTH, y)], fill=(*OBS_BG, alpha))
    for y in range(1050, spec.HEIGHT):
        t = (y - 1050) / float(spec.HEIGHT - 1050)
        alpha = int(245 * (t ** 1.3))
        draw.line([(0, y), (spec.WIDTH, y)], fill=(*OBS_BG, alpha))

    rubric = str(props.get("rubric") or "DAILY NEWS").strip().upper()[:20]
    y_top = spec.HEADER_TOP
    draw.text((64, y_top), rubric, font=_load_font(22), fill=(*acc, 255))

    f_brand = _load_font(26, extrabold=True)
    gb = draw.textbbox((0, 0), "GLOBECUE.", font=f_brand)
    gx = spec.WIDTH - 64 - (gb[2] - gb[0])
    draw.text((gx, y_top - 4), "GLOBECUE", font=f_brand, fill=(255, 255, 255, 255))
    wb = draw.textbbox((gx, y_top - 4), "GLOBECUE", font=f_brand)
    draw.ellipse([wb[2] + 2, wb[3] - 9, wb[2] + 10, wb[3] - 1], fill=(*acc, 255))
    draw.line([(64, y_top + 42), (spec.WIDTH - 64, y_top + 42)], fill=(70, 70, 82, 220), width=1)

    img.save(out_png, "PNG")
    return out_png


def _render_hook_overlay(props: Dict[str, Any], out_png: Path) -> Path:
    """Render 0-3.2s Lower-Third Visual Hook in Universal Safe Zone (x=64..860, y=975..1175)."""
    acc = _resolve_accent(props.get("rubric"))
    img = Image.new("RGBA", (spec.WIDTH, spec.HEIGHT), (0, 0, 0, 0))
    headline = str(props.get("headline") or "").strip()
    if headline:
        d = ImageDraw.Draw(img)
        f_h = _load_font(46, extrabold=True)
        h_lines = _wrap_px(d, headline, f_h, 770)[:2]
        y_start = 985
        for i, ln in enumerate(h_lines):
            d.text((90, y_start + i * 54 + 2), ln, font=f_h, fill=(0, 0, 0, 180))
            d.text((88, y_start + i * 54), ln, font=f_h, fill=(255, 255, 255, 255))
        y_end = y_start + max(1, len(h_lines)) * 54 - 6
        for y in range(y_start + 4, y_end):
            t = (y - (y_start + 4)) / max(1, y_end - (y_start + 4))
            col = (int(acc[0] * (1 - t) + 39 * t), int(acc[1] * (1 - t) + 39 * t), int(acc[2] * (1 - t) + 42 * t), 255)
            d.line([(64, y), (66, y)], fill=col)
    img.save(out_png, "PNG")
    return out_png


def _render_credit_overlay(
    courtesy: str,
    out_png: Path,
    stat_text: str = "",
    stat_label: str = "",
    rubric: str = "DAILY NEWS",
) -> Path:
    """Render minimal Universal Safe-Zone bottom-right credit + optional Act 3 Stat Callout."""
    img = Image.new("RGBA", (spec.WIDTH, spec.HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    acc = _resolve_accent(rubric)

    txt = str(courtesy or "").strip()
    if txt:
        fc = _load_font(19)
        bb = d.textbbox((0, 0), txt[:44], font=fc)
        x = spec.WIDTH - spec.SOURCE_CREDIT_RIGHT - (bb[2] - bb[0])
        y = spec.HEIGHT - spec.SOURCE_CREDIT_BOTTOM
        d.text((x + 1, y + 1), txt[:44], font=fc, fill=(0, 0, 0, 210))
        d.text((x, y), txt[:44], font=fc, fill=(203, 213, 225, 235))

    if stat_text:
        has_lbl = bool(str(stat_label or "").strip())
        box_h = 165 if has_lbl else 145
        d.rounded_rectangle([64, 1020, 620, 1020 + box_h], radius=6, fill=(*OBS_BG, 215))
        for y in range(1038, 1020 + box_h - 17):
            t = (y - 1038) / max(1.0, float(box_h - 55))
            col = (int(acc[0] * (1 - t) + 39 * t), int(acc[1] * (1 - t) + 39 * t), int(acc[2] * (1 - t) + 42 * t), 255)
            d.line([(82, y), (84, y)], fill=col)
        d.text((104, 1034), stat_text[:18], font=_load_font(54, extrabold=True), fill=(*acc, 255))
        if has_lbl:
            d.text((106, 1102), str(stat_label).strip()[:32].upper(), font=_load_font(20, mono=True), fill=(226, 232, 240, 245))

    img.save(out_png, "PNG")
    return out_png


def render_cover_pillow(props: Dict[str, Any], public_dir: Path, out_jpg: Path) -> Path:
    """Render 1080x1920 3B-Final JPEG cover (100% safe inside IG 3:4 profile grid crop)."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    acc = _resolve_accent(props.get("rubric"))
    cov_rel = str(props.get("coverImage") or "")
    cov_p = Path(cov_rel) if Path(cov_rel).is_absolute() else (public_dir / cov_rel)
    if cov_p.exists():
        with Image.open(cov_p) as im:
            fp = props.get("coverFocalPoint") or [50, 30]
            fx = max(0.0, min(1.0, float(fp[0]) / 100.0))
            fy = max(0.0, min(1.0, float(fp[1]) / 100.0))
            im_e = ImageEnhance.Sharpness(ImageEnhance.Contrast(im.convert("RGB")).enhance(1.07)).enhance(1.08)
            canvas = ImageOps.fit(im_e, (spec.WIDTH, spec.HEIGHT), method=Image.Resampling.LANCZOS, centering=(fx, fy)).convert("RGBA")
    else:
        canvas = Image.new("RGBA", (spec.WIDTH, spec.HEIGHT), (*OBS_BG, 255))

    ov = Image.new("RGBA", (spec.WIDTH, spec.HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(380):
        od.line([(0, y), (spec.WIDTH, y)], fill=(*OBS_BG, int(220 * ((1.0 - y / 380.0) ** 1.3))))
    for y in range(760, spec.HEIGHT):
        alpha = 250 if y >= 1180 else int(250 * (((y - 760) / 420.0) ** 1.3))
        od.line([(0, y), (spec.WIDTH, y)], fill=(*OBS_BG, alpha))

    merged = Image.alpha_composite(canvas, ov).convert("RGB")
    d = ImageDraw.Draw(merged)

    y_top = spec.HEADER_TOP
    rubric = str(props.get("rubric") or "DAILY NEWS").strip().upper()[:20]
    d.text((64, y_top), rubric, font=_load_font(22), fill=acc)
    f_brand = _load_font(26, extrabold=True)
    gb = d.textbbox((0, 0), "GLOBECUE.", font=f_brand)
    gx = spec.WIDTH - 64 - (gb[2] - gb[0])
    d.text((gx, y_top - 4), "GLOBECUE", font=f_brand, fill=WHITE)
    wb = d.textbbox((gx, y_top - 4), "GLOBECUE", font=f_brand)
    d.ellipse([wb[2] + 2, wb[3] - 9, wb[2] + 10, wb[3] - 1], fill=acc)
    d.line([(64, y_top + 42), (spec.WIDTH - 64, y_top + 42)], fill=(70, 70, 82), width=1)

    _grad_hline(d, 64, spec.WIDTH - 64, 1060, acc, span=220)
    headline = str(props.get("headline") or "GlobeCue Brief").strip()
    f_h = _load_font(56, extrabold=True)
    step = 64
    for sz, st in ((56, 64), (50, 58), (44, 52)):
        f_h = _load_font(sz, extrabold=True)
        step = st
        hl = _wrap_px(d, headline, f_h, spec.WIDTH - 152)
        if len(hl) <= 3:
            break
    hl = hl[:3]
    for i, ln in enumerate(hl):
        d.text((88, 1088 + i * step), ln, font=f_h, fill=WHITE)

    rail_end = 1088 + max(1, len(hl)) * step - 6
    _grad_vrail(d, 64, 1092, rail_end, acc)

    _grad_hline(d, 64, spec.WIDTH - 64, 1565, acc, span=190)
    d.text((64, 1586), "globecue.tech", font=_load_font(19), fill=acc)

    merged.save(out_jpg, format="JPEG", quality=92)
    return out_jpg


def _has_ffmpeg_ass_filter() -> bool:
    try:
        r = subprocess.run(["ffmpeg", "-filters"], capture_output=True, text=True, timeout=5)
        return (" ass " in r.stdout) or (" subtitles " in r.stdout)
    except Exception:
        return False


def render_broadcast_reel_ffmpeg(
    props: Dict[str, Any],
    public_dir: Path,
    out_mp4: Path,
    preset: str = "ultrafast",
    fps: int = 24,
) -> Path:
    """Render 1080x1920 full-screen broadcast Reel v7.0 (low-RAM, pre-composited Pillow overlays + ultrafast 1-thread FFmpeg)."""
    preset = os.getenv("REEL_FFMPEG_PRESET", "ultrafast").strip() or "ultrafast"
    low_720 = os.getenv("REEL_LOW_RAM_720P", "1") == "1"
    if low_720:
        fps = 16
    out_w, out_h = (720, 1280) if low_720 else (spec.WIDTH, spec.HEIGHT)
    pan_w, pan_h = (756, 1344) if low_720 else (1134, 2016)
    ff_threads = "1" if low_720 else "0"
    fit_resample = Image.Resampling.BILINEAR if low_720 else Image.Resampling.LANCZOS
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    beats: List[Dict[str, Any]] = props.get("beats") or []
    if not beats:
        raise ValueError("No beats provided to render_broadcast_reel_ffmpeg")

    rubric = str(props.get("rubric") or "DAILY NEWS")
    with tempfile.TemporaryDirectory(prefix="gc_ff_") as td:
        tmp = Path(td)
        ass_path = build_ass_karaoke(props.get("subtitleChunks") or [], tmp / "subs.ass", rubric=rubric)
        hdr_png = _render_header_overlay(props, tmp / "header.png")
        hook_png = _render_hook_overlay(props, tmp / "hook.png")

        with Image.open(hdr_png) as _h_im:
            hdr_rgba = _h_im.convert("RGBA")
        with Image.open(hook_png) as _hk_im:
            hook_rgba = _hk_im.convert("RGBA")

        seg_paths: List[Path] = []
        prev_act: Optional[int] = None
        for idx, b in enumerate(beats):
            start_sec = float(b.get("startSec") or 0.0)
            start_f = round(start_sec * fps)
            end_f = round(float(b.get("endSec") or 0.0) * fps)
            n_frames = max(int(fps * 0.5), end_f - start_f)
            dur = n_frames / float(fps)
            cur_act = int(b.get("act") or 1)
            is_act_change = prev_act is not None and cur_act != prev_act
            prev_act = cur_act

            rel = str(b.get("mediaUrl") or props.get("coverImage") or "")
            media_p = Path(rel) if Path(rel).is_absolute() else (public_dir / rel)
            if not media_p.exists():
                raise FileNotFoundError(f"Missing beat media: {media_p}")

            seg_mp4 = tmp / f"seg_{idx:02d}.mp4"
            is_vid = b.get("visualType") == "video" and media_p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")

            fp = b.get("focalPoint") or [50, 35]
            fx_frac = max(0.0, min(1.0, float(fp[0]) / 100.0))
            fy_frac = max(0.0, min(1.0, float(fp[1]) / 100.0))
            if b.get("hasFace"):
                fy_frac = min(fy_frac, 0.22)

            # Pre-composite header + hook (if t < 3.2s) + credit/stat ONCE in Pillow (<50ms)
            ov_im = hdr_rgba.copy()
            if idx == 0 and start_sec < 3.2:
                ov_im = Image.alpha_composite(ov_im, hook_rgba)
            courtesy = str(b.get("courtesy") or "").strip()
            stat_txt = str(b.get("overlayStat") or "").strip()
            stat_lbl = str(b.get("overlayStatLabel") or "").strip()
            if courtesy or stat_txt:
                cred_png = _render_credit_overlay(courtesy, tmp / f"cred_{idx:02d}.png", stat_text=stat_txt, stat_label=stat_lbl, rubric=rubric)
                with Image.open(cred_png) as _c_im:
                    ov_im = Image.alpha_composite(ov_im, _c_im.convert("RGBA"))
            if low_720:
                ov_im = ov_im.resize((out_w, out_h), Image.Resampling.BILINEAR)

            if is_vid:
                ov_png = tmp / f"ov_{idx:02d}.png"
                ov_im.save(ov_png, format="PNG")
                in_args = ["-stream_loop", "-1", "-i", str(media_p)]
                grade_f = "" if low_720 else ",eq=contrast=1.05:saturation=1.08:brightness=0.01"
                fade_f = ",fade=t=in:st=0:d=0.14" if (not low_720 and is_act_change) else ""
                vf = (
                    f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                    f"crop={out_w}:{out_h}:(iw-{out_w})*{fx_frac:.4f}:(ih-{out_h})*{fy_frac:.4f},"
                    f"fps={fps}{grade_f}{fade_f},format=yuv420p"
                )
                fc_seg = f"[0:v]{vf}[base];[base][1:v]overlay=0:0,format=yuv420p[v]"
                cmd_seg = [
                    "ffmpeg", "-y", *in_args, "-i", str(ov_png), "-frames:v", str(n_frames), "-r", str(fps),
                    "-filter_complex", fc_seg, "-map", "[v]", "-an",
                    "-c:v", "libx264", "-preset", preset, "-crf", "24", "-threads", ff_threads,
                    str(seg_mp4),
                ]
            elif low_720:
                comp_jpg = tmp / f"comp_{idx:02d}.jpg"
                with Image.open(media_p) as _pim:
                    _pim_fit = ImageOps.fit(_pim.convert("RGB"), (out_w, out_h), method=fit_resample, centering=(fx_frac, fy_frac)).convert("RGBA")
                Image.alpha_composite(_pim_fit, ov_im).convert("RGB").save(comp_jpg, format="JPEG", quality=90)
                cmd_seg = [
                    "ffmpeg", "-y", "-loop", "1", "-i", str(comp_jpg), "-frames:v", str(n_frames), "-r", str(fps),
                    "-vf", "format=yuv420p", "-an",
                    "-c:v", "libx264", "-preset", preset, "-crf", "24", "-threads", ff_threads,
                    str(seg_mp4),
                ]
            else:
                # Full 1080p mandatory Ken Burns motion + broadcast grade on photo beats
                ov_png = tmp / f"ov_{idx:02d}.png"
                ov_im.save(ov_png, format="PNG")
                kb_jpg = tmp / f"photo_ov_{idx:02d}.jpg"
                os_w, os_h = int(round(out_w * 1.12)), int(round(out_h * 1.12))
                with Image.open(media_p) as _pim:
                    _base_im = ImageOps.fit(_pim.convert("RGB"), (os_w, os_h), method=Image.Resampling.LANCZOS, centering=(fx_frac, fy_frac))
                    _base_im = ImageEnhance.Sharpness(ImageEnhance.Contrast(_base_im).enhance(1.06)).enhance(1.08)
                    _base_im.save(kb_jpg, format="JPEG", quality=92)
                mot = str(b.get("motion") or ("zoom_in", "zoom_out", "pan_left", "pan_right")[idx % 4])
                n_den = max(1, n_frames - 1)
                if mot == "zoom_out":
                    zp = f"zoompan=z='1.09-0.09*(on/{n_den})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n_frames}:s={out_w}x{out_h}:fps={fps}"
                elif mot == "pan_left":
                    zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*(1-on/{n_den})':y='ih/2-(ih/zoom/2)':d={n_frames}:s={out_w}x{out_h}:fps={fps}"
                elif mot == "pan_right":
                    zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*(on/{n_den})':y='ih/2-(ih/zoom/2)':d={n_frames}:s={out_w}x{out_h}:fps={fps}"
                else:
                    zp = f"zoompan=z='1.0+0.09*(on/{n_den})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n_frames}:s={out_w}x{out_h}:fps={fps}"
                fade_f = ",fade=t=in:st=0:d=0.14" if is_act_change else ""
                fc_seg = f"[0:v]{zp}{fade_f},format=yuv420p[base];[base][1:v]overlay=0:0,format=yuv420p[v]"
                cmd_seg = [
                    "ffmpeg", "-y", "-i", str(kb_jpg), "-i", str(ov_png), "-frames:v", str(n_frames), "-r", str(fps),
                    "-filter_complex", fc_seg, "-map", "[v]", "-an",
                    "-c:v", "libx264", "-preset", preset, "-crf", "24", "-threads", ff_threads,
                    str(seg_mp4),
                ]
            subprocess.run(cmd_seg, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=True)
            seg_paths.append(seg_mp4)

        total_dur = float(props.get("durationSec") or 0.0)
        beats_end = float(beats[-1].get("endSec") or 0.0)
        if total_dur - beats_end > 0.25:
            outro_dur = total_dur - beats_end
            outro_frames = max(int(fps * 0.5), round(outro_dur * fps))
            outro_jpg = tmp / "outro_card.jpg"
            cov_rel = str(props.get("coverImage") or "")
            cov_p = Path(cov_rel) if Path(cov_rel).is_absolute() else (public_dir / cov_rel)
            if cov_rel and cov_p.is_file():
                with Image.open(cov_p) as _cim:
                    o_base = ImageOps.fit(_cim.convert("RGB"), (out_w, out_h), method=Image.Resampling.BILINEAR)
                o_base = ImageEnhance.Brightness(o_base).enhance(0.28).convert("RGBA")
            else:
                o_base = Image.new("RGBA", (out_w, out_h), (*OBS_BG, 255))
            hdr_scaled = hdr_rgba.resize((out_w, out_h), Image.Resampling.BILINEAR)
            o_im = Image.alpha_composite(o_base, hdr_scaled).convert("RGB")
            od = ImageDraw.Draw(o_im)
            acc = _resolve_accent(rubric)
            q_txt = str(props.get("debateQuestion") or "What is your take?").strip()
            f_q = _load_font(34 if low_720 else 48, extrabold=True)
            q_lines = _wrap_px(od, q_txt, f_q, int(out_w * 0.80))[:4]
            y_q = int(out_h * 0.42)
            _grad_hline(od, int(out_w * 0.1), int(out_w * 0.9), y_q - 24, acc, span=140)
            for qi, qln in enumerate(q_lines):
                bb = od.textbbox((0, 0), qln, font=f_q)
                qx = (out_w - (bb[2] - bb[0])) // 2
                od.text((qx, y_q + qi * (42 if low_720 else 58)), qln, font=f_q, fill=WHITE)
            f_cta = _load_font(20 if low_720 else 28, extrabold=True)
            cta_txt = "YOUR TAKE? COMMENT BELOW"
            cb_bb = od.textbbox((0, 0), cta_txt, font=f_cta)
            od.text(((out_w - (cb_bb[2] - cb_bb[0])) // 2, int(out_h * 0.61)), cta_txt, font=f_cta, fill=WHITE)
            f_site = _load_font(16 if low_720 else 22, mono=True)
            site_txt = "Follow @globecue • Full brief & data at globecue.tech"
            sb_bb = od.textbbox((0, 0), site_txt, font=f_site)
            od.text(((out_w - (sb_bb[2] - sb_bb[0])) // 2, int(out_h * 0.66)), site_txt, font=f_site, fill=acc)
            o_im.save(outro_jpg, format="JPEG", quality=90)
            outro_mp4 = tmp / "seg_outro.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-i", str(outro_jpg),
                    "-frames:v", str(outro_frames), "-r", str(fps),
                    "-vf", f"scale={out_w}:{out_h},fps={fps},format=yuv420p", "-an",
                    "-c:v", "libx264", "-preset", preset, "-crf", "24", "-threads", ff_threads,
                    str(outro_mp4),
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=True,
            )
            seg_paths.append(outro_mp4)

        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("".join(f"file \x27{sp}\x27\n" for sp in seg_paths), encoding="utf-8")
        joined_mp4 = tmp / "joined.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(joined_mp4)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True,
        )

        audio_rel = str(props.get("audioUrl") or "")
        audio_p = Path(audio_rel) if Path(audio_rel).is_absolute() else (public_dir / audio_rel)
        use_ass = _has_ffmpeg_ass_filter()
        if not use_ass:
            raise RuntimeError("ffmpeg_missing_libass_subtitles_required")
        cmd = ["ffmpeg", "-y", "-i", str(joined_mp4)]
        if audio_rel and audio_p.is_file():
            cmd.extend(["-i", str(audio_p)])
        cmd.extend(["-vf", f"ass=\x27{ass_path}\x27"])
        if audio_rel and audio_p.is_file():
            a_codec = ["-c:a", "copy"] if audio_p.suffix.lower() in (".m4a", ".aac") else ["-c:a", "aac", "-b:a", "192k"]
            cmd.extend(["-map", "0:v", "-map", "1:a", *a_codec, "-shortest"])
        else:
            cmd.extend(["-an"])
        cmd.extend(["-c:v", "libx264", "-preset", preset, "-crf", "24", "-threads", ff_threads, "-pix_fmt", "yuv420p", str(out_mp4)])
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600, check=True)

    logger.info("FFMPEG_FALLBACK_RENDER_OK: %s", out_mp4)
    return out_mp4
