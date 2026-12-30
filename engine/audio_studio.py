"""Soundscape & Female Broadcast Voice Studio for GlobeCue Editorial v3."""

from __future__ import annotations

import asyncio
import math
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

FPS = 30
SR = 48000


def _normalize_for_tts(text: str) -> str:
    """Normalize numbers and hyphens so Edge-TTS speaks smoothly without comma pauses."""
    s = (text or "").replace("\u2014", ", ").replace("\u2013", ", ").replace("—", ", ").replace("–", ", ")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"(\d)-([A-Za-z])", r"\1 \2", s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_caption_word(word: str) -> str:
    """Strip ugly trailing/leading punctuation while preserving ?, !, $, %, apostrophes, and formatting >999."""
    w = (word or "").strip()
    w = w.strip(" \t\r\n,.;:\"'()[]{}\u2014\u2013—–")
    if not w or not re.search(r"[A-Za-z0-9]", w):
        return ""
    if re.fullmatch(r"\d{4,7}", w):
        n = int(w)
        if not (1900 <= n <= 2099):
            return f"{n:,}"
    return w


def _chunk_caption_words(
    word_events: List[Tuple[str, float, float]],
    cursor_sec: float,
    theme: str = "dark",
    max_words: int = 4,
    max_chars: int = 24,
) -> List[Dict[str, Any]]:
    """Group cleaned words into balanced 2-4 word phrases with zero 1-word orphans."""
    cleaned: List[Dict[str, Any]] = []
    for w_txt, w_st, w_en in word_events:
        cw = _clean_caption_word(w_txt)
        if not cw:
            continue
        wf0 = int(round((cursor_sec + w_st) * FPS))
        wf1 = max(wf0 + 2, int(round((cursor_sec + w_en) * FPS)))
        cleaned.append({"word": cw, "startFrame": wf0, "endFrame": wf1})

    if not cleaned:
        return []

    groups: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    cur_chars = 0
    for w_obj in cleaned:
        wlen = len(w_obj["word"])
        if cur and (len(cur) >= max_words or (cur_chars + 1 + wlen) > max_chars):
            groups.append(cur)
            cur = [w_obj]
            cur_chars = wlen
        else:
            cur.append(w_obj)
            cur_chars = (cur_chars + 1 + wlen) if len(cur) > 1 else wlen
    if cur:
        groups.append(cur)

    if len(groups) >= 2 and len(groups[-1]) == 1 and len(groups[-2]) >= 3:
        groups[-1].insert(0, groups[-2].pop())

    return [
        {
            "words": grp,
            "startFrame": grp[0]["startFrame"],
            "endFrame": grp[-1]["endFrame"] + 2,
            "theme": theme,
        }
        for grp in groups
    ]


def select_bgm_mood(category: str, title: str) -> str:
    """Select procedural BGM mood ('tense' | 'tech' | 'editorial') from article category/title."""
    txt = f"{category} {title}".lower()
    if re.search(r"\b(geopolitics|world|security|defense|nuclear|war|missile|cyber|hack|bunker|military|conflict|sanction)\b", txt):
        return "tense"
    if re.search(r"\b(tech|ai|science|space|chip|semiconductor|google|meta|openai|nvidia|apple|software|robot)\b", txt):
        return "tech"
    return "editorial"


def _generate_editorial_bgm(duration_sec: float, out_wav: Path, mood: str = "editorial") -> None:
    """Generate 100% original Content-ID-free procedural BGM matched to story mood."""
    import numpy as np  # type: ignore
    import soundfile as sf  # type: ignore

    n_samples = int(math.ceil(duration_sec * SR))
    if mood == "tense":
        bpm = 96.0
        chords = [
            (220.00, 261.63, 329.63, 392.00),  # Am7
            (174.61, 220.00, 261.63, 329.63),  # Fmaj7
            (146.83, 174.61, 220.00, 261.63),  # Dm7
            (164.81, 207.65, 246.94, 293.66),  # E7
        ]
        decay = 9.0
    elif mood == "tech":
        bpm = 108.0
        chords = [
            (261.63, 329.63, 392.00, 587.33),  # Cmaj9
            (164.81, 196.00, 246.94, 293.66),  # Em7
            (220.00, 261.63, 329.63, 493.88),  # Am9
            (196.00, 246.94, 293.66, 392.00),  # G6
        ]
        decay = 8.0
    else:
        bpm = 104.0
        chords = [
            (261.63, 329.63, 392.00, 493.88),  # Cmaj7
            (220.00, 261.63, 329.63, 392.00),  # Am7
            (174.61, 220.00, 261.63, 329.63),  # Fmaj7
            (196.00, 246.94, 293.66, 392.00),  # G6
        ]
        decay = 7.5
    beat_dur = 60.0 / bpm
    audio = np.zeros(n_samples, dtype=np.float64)
    step_dur = beat_dur / 2.0  # 8th-note pulse
    total_steps = int(duration_sec / step_dur) + 1
    for step in range(total_steps):
        s_start = int(step * step_dur * SR)
        s_len = min(int(0.42 * SR), n_samples - s_start)
        if s_len <= 0:
            break
        lt = np.arange(s_len, dtype=np.float64) / SR
        chord = chords[(step // 8) % len(chords)]
        note = chord[step % 4]
        env = np.exp(-lt * decay) * (1.0 - np.exp(-lt * 180.0))
        tone = 0.55 * np.sin(2 * np.pi * note * lt) + 0.25 * np.sin(4 * np.pi * note * lt)
        audio[s_start : s_start + s_len] += tone * env * 0.22
        if step % 4 == 0:
            bass_env = np.exp(-lt * 4.5) * (1.0 - np.exp(-lt * 120.0))
            audio[s_start : s_start + s_len] += np.sin(2 * np.pi * (chord[0] * 0.5) * lt) * bass_env * 0.25

    fade_n = min(int(1.2 * SR), n_samples // 4)
    if fade_n > 0:
        audio[:fade_n] *= np.linspace(0.0, 1.0, fade_n)
        audio[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)
    audio = np.clip(audio, -0.8, 0.8).astype(np.float32)
    sf.write(str(out_wav), audio, SR)


def _generate_sfx_bank(work_dir: Path) -> Dict[str, Path]:
    """Create 4 crisp procedural micro-SFX WAV files."""
    import numpy as np  # type: ignore
    import soundfile as sf  # type: ignore

    bank: Dict[str, Path] = {}

    def _save(name: str, arr: np.ndarray) -> None:
        p = work_dir / f"sfx_{name}.wav"
        sf.write(str(p), np.clip(arr, -0.9, 0.9).astype(np.float32), SR)
        bank[name] = p

    # 1. Sub hit (hook)
    t1 = np.arange(int(0.28 * SR), dtype=np.float64) / SR
    _save("sub_hit", np.sin(2 * np.pi * (95 - 50 * t1) * t1) * np.exp(-t1 * 12.0) * 0.55)

    # 2. Paper flick (cutouts / quotes)
    t2 = np.arange(int(0.11 * SR), dtype=np.float64) / SR
    rng = np.random.default_rng(42)
    noise2 = rng.normal(0, 1, len(t2))
    _save("paper_flick", noise2 * np.exp(-t2 * 38.0) * 0.32)

    # 3. Soft whoosh (B-roll / split transitions)
    t3 = np.arange(int(0.18 * SR), dtype=np.float64) / SR
    noise3 = rng.normal(0, 1, len(t3))
    env3 = np.sin(np.pi * t3 / 0.18) ** 2
    _save("soft_whoosh", noise3 * env3 * 0.22)

    # 4. Subtle tick (data / map)
    t4 = np.arange(int(0.06 * SR), dtype=np.float64) / SR
    _save("subtle_tick", np.sin(2 * np.pi * 1320 * t4) * np.exp(-t4 * 65.0) * 0.30)

    return bank


def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def _synth_edge_tts_with_words(text: str, out_mp3: Path) -> List[Tuple[str, float, float]]:
    import edge_tts  # type: ignore

    words: List[Tuple[str, float, float]] = []

    async def _run() -> None:
        comm = edge_tts.Communicate(text, "en-US-AvaMultilingualNeural", rate="+6%")
        with open(out_mp3, "wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    st = float(chunk["offset"]) / 10_000_000.0
                    du = float(chunk["duration"]) / 10_000_000.0
                    words.append((str(chunk["text"]), st, st + max(0.08, du)))

    asyncio.run(_run())
    return words


def _fallback_word_timings(text: str, dur_sec: float) -> List[Tuple[str, float, float]]:
    tokens = [w for w in text.strip().split() if w]
    if not tokens:
        return []
    weights = [max(2, len(w)) for w in tokens]
    total_w = sum(weights) or 1
    cur = 0.02
    usable = max(0.2, dur_sec - 0.04)
    out: List[Tuple[str, float, float]] = []
    for tok, wt in zip(tokens, weights):
        d = usable * (wt / total_w)
        out.append((tok, cur, cur + d))
        cur += d
    return out


def synthesize_editorial_audio(
    beats: List[Dict[str, Any]],
    work_dir: Path,
    job_assets_dir: Path,
    job_id: str,
    mood: str = "editorial",
) -> Tuple[int, str, List[Dict[str, Any]]]:
    """Synthesize female broadcast voice + procedural BGM + micro-SFX -> mastered audio_master.m4a."""
    sfx_bank = _generate_sfx_bank(work_dir)
    kokoro = None

    gap_sec = 0.06
    intro_pad = 0.10
    tail_pad = 0.12

    sil_gap = work_dir / "sil_gap.wav"
    sil_intro = work_dir / "sil_intro.wav"
    sil_tail = work_dir / "sil_tail.wav"
    for p, d in ((sil_gap, gap_sec), (sil_intro, intro_pad), (sil_tail, tail_pad)):
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", f"{d:.3f}", str(p)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    concat_lines: List[str] = [f"file '{sil_intro}'"]
    cursor_sec = intro_pad
    beat_sfx_events: List[Tuple[float, Path]] = []
    all_phrases: List[Dict[str, Any]] = []

    for idx, beat in enumerate(beats):
        txt = _normalize_for_tts(str(beat["narration"]).strip())
        wav_48k = work_dir / f"beat_{idx}_48k.wav"
        word_events: List[Tuple[str, float, float]] = []
        ok = False
        try:
            mp3_tmp = work_dir / f"beat_{idx}.mp3"
            word_events = _synth_edge_tts_with_words(txt, mp3_tmp)
            if mp3_tmp.exists() and mp3_tmp.stat().st_size > 800:
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(mp3_tmp), "-ar", str(SR), "-ac", "1", str(wav_48k)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                ok = True
        except Exception:
            ok = False

        if not ok:
            cache_dir = Path(os.getenv("KOKORO_CACHE_DIR", str(Path.home() / ".cache" / "kokoro")))
            m_p, v_p = cache_dir / "kokoro-v1.0.onnx", cache_dir / "voices-v1.0.bin"
            if kokoro is None and m_p.exists() and v_p.exists():
                from kokoro_onnx import Kokoro  # type: ignore

                kokoro = Kokoro(str(m_p), str(v_p))
            if kokoro is None:
                raise RuntimeError("both_edge_tts_and_kokoro_failed")
            raw_wav = work_dir / f"beat_{idx}_raw.wav"
            samples, sr = kokoro.create(txt, voice="af_heart", speed=1.08, lang="en-us")
            sf.write(str(raw_wav), samples, sr)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(raw_wav), "-ar", str(SR), "-ac", "1", str(wav_48k)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        dur = _probe_duration(wav_48k)
        if not word_events:
            word_events = _fallback_word_timings(txt, dur)

        start_f = int(round(cursor_sec * FPS))
        end_f = int(round((cursor_sec + dur + (gap_sec if idx < len(beats) - 1 else tail_pad)) * FPS))
        beat["startFrame"] = start_f
        beat["durationInFrames"] = max(24, end_f - start_f)

        all_phrases.extend(_chunk_caption_words(word_events, cursor_sec, theme=str(beat.get("theme", "dark"))))

        vtype = beat.get("visualType", "")
        if idx == 0:
            beat_sfx_events.append((cursor_sec, sfx_bank["sub_hit"]))
        elif vtype in ("paper_quote", "split_editorial"):
            beat_sfx_events.append((cursor_sec, sfx_bank["paper_flick"]))
        elif vtype in ("map_zoom", "data_overlay"):
            beat_sfx_events.append((cursor_sec, sfx_bank["subtle_tick"]))
        else:
            beat_sfx_events.append((cursor_sec, sfx_bank["soft_whoosh"]))

        concat_lines.append(f"file '{wav_48k}'")
        cursor_sec += dur
        if idx < len(beats) - 1:
            concat_lines.append(f"file '{sil_gap}'")
            cursor_sec += gap_sec

    concat_lines.append(f"file '{sil_tail}'")
    cursor_sec += tail_pad

    concat_txt = work_dir / "voice_concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    voice_wav = work_dir / "voice_all.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(voice_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    bgm_wav = work_dir / "bgm.wav"
    _generate_editorial_bgm(cursor_sec + 0.15, bgm_wav, mood=mood)

    # Mix voice + BGM (-23 dB) + micro-SFX (-16 dB) -> mastered AAC
    inputs = ["-i", str(voice_wav), "-i", str(bgm_wav)]
    filter_parts = [
        "[0:a]highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=60[v]",
        "[1:a]volume=0.075[b]",
    ]
    mix_labels = ["[v]", "[b]"]
    for s_idx, (ev_sec, sfx_path) in enumerate(beat_sfx_events):
        inputs.extend(["-i", str(sfx_path)])
        delay_ms = max(0, int(round(ev_sec * 1000)))
        lbl = f"[s{s_idx}]"
        filter_parts.append(f"[{s_idx + 2}:a]adelay={delay_ms}|{delay_ms},volume=0.16{lbl}")
        mix_labels.append(lbl)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.2:LRA=8[out]"
    )
    master_m4a = job_assets_dir / "audio_master.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[out]",
            "-ar",
            str(SR),
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(master_m4a),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    total_frames = sum(int(b["durationInFrames"]) for b in beats)
    return total_frames, f"job_assets/{job_id}/audio_master.m4a", all_phrases
