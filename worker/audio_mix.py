"""
Studio Micro-SFX & Subtle Ambient Audio Layer (`worker/audio_mix.py`).
Synthesizes zero-copyright FFmpeg `lavfi` micro-SFX (hook thump, scene whoosh, stat pop),
optionally ducks a subtle local music bed (`assets/bgm/` or warm synthetic pad) under
the voiceover via `sidechaincompress`, and masters cleanly to -14 LUFS for Shorts speakers.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from worker.sfx_synth import BGM_PRESET_FILES, ensure_bgm_loops, ensure_sfx_pack, measure_wav_rms_dbfs

ROOT_DIR = Path(__file__).resolve().parent.parent


def _synthesize_micro_sfx(sfx_dir: Path) -> dict[str, Path]:
    """Generate crisp, subtle SFX WAVs into `sfx_dir` using FFmpeg lavfi filters."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    hook_thump = sfx_dir / "hook_thump.wav"
    whoosh_soft = sfx_dir / "whoosh_soft.wav"
    stat_pop = sfx_dir / "stat_pop.wav"
    ui_click = sfx_dir / "ui_click.wav"
    glass_shatter = sfx_dir / "glass_shatter.wav"

    # 1. Warm sub-bass hook thump (0.32s, -12 dB)
    if not hook_thump.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "sine=frequency=62:duration=0.32:sample_rate=48000",
                "-af", "afade=t=in:st=0:d=0.015,afade=t=out:st=0.06:d=0.26,lowpass=f=130,volume=-12dB,pan=stereo|c0=c0|c1=c0",
                str(hook_thump),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 2. Snappy pink-noise transition whoosh (0.22s, -14 dB)
    if not whoosh_soft.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "anoisesrc=color=pink:duration=0.22:sample_rate=48000",
                "-af", "highpass=f=280,lowpass=f=2400,afade=t=in:st=0:d=0.06,afade=t=out:st=0.09:d=0.13,volume=-14dB,pan=stereo|c0=c0|c1=c0",
                str(whoosh_soft),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 3. Snappy percussive stat pop (0.09s, -12 dB)
    if not stat_pop.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "sine=frequency=520:duration=0.09:sample_rate=48000",
                "-af", "afade=t=in:st=0:d=0.008,afade=t=out:st=0.015:d=0.075,lowpass=f=1050,volume=-12dB,pan=stereo|c0=c0|c1=c0",
                str(stat_pop),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 4. Tactile Apple/wooden Swiss UI click (0.045s, -16 dB)
    if not ui_click.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "sine=frequency=1420:duration=0.045:sample_rate=48000",
                "-af", "afade=t=in:st=0:d=0.003,afade=t=out:st=0.008:d=0.037,highpass=f=600,lowpass=f=3200,volume=-16dB,pan=stereo|c0=c0|c1=c0",
                str(ui_click),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 5. Layered glass-shatter burst + bright metallic ping cascade (0.42s, -11 dB)
    if not glass_shatter.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "anoisesrc=color=white:duration=0.42:sample_rate=48000",
                "-f", "lavfi", "-i", "sine=frequency=2680:duration=0.42:sample_rate=48000",
                "-f", "lavfi", "-i", "sine=frequency=3540:duration=0.35:sample_rate=48000",
                "-filter_complex",
                "[0:a]highpass=f=2200,afade=t=in:st=0:d=0.004,afade=t=out:st=0.05:d=0.37,volume=0.8[n];"
                "[1:a]afade=t=in:st=0.01:d=0.004,afade=t=out:st=0.06:d=0.34,volume=0.4[p1];"
                "[2:a]adelay=55|55,afade=t=in:st=0:d=0.004,afade=t=out:st=0.04:d=0.30,volume=0.35[p2];"
                "[n][p1][p2]amix=inputs=3:duration=first:normalize=0,volume=-11dB,pan=stereo|c0=c0|c1=c0[out]",
                "-map", "[out]",
                str(glass_shatter),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    return {
        "hook_thump": hook_thump,
        "whoosh_soft": whoosh_soft,
        "stat_pop": stat_pop,
        "ui_click": ui_click,
        "glass_shatter": glass_shatter,
    }


_BGM_EXTS = (".mp3", ".wav", ".m4a", ".ogg")


def list_available_bgm_presets(bgm_dir_override: Optional[Path] = None) -> List[str]:
    """Return built-in preset keys plus any custom audio filenames dropped in assets/bgm/."""
    bgm_dir = bgm_dir_override or (ROOT_DIR / "assets" / "bgm")
    ensure_bgm_loops(bgm_dir)
    presets = list(BGM_PRESET_FILES.keys())
    builtin_files = set(BGM_PRESET_FILES.values())
    if bgm_dir.exists():
        for p in sorted(bgm_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in _BGM_EXTS and p.name not in builtin_files:
                presets.append(p.name)
    return presets


def _find_bgm_track(
    theme_id: str,
    bgm_preset: str = "auto",
    job_id: str = "",
    bgm_dir_override: Optional[Path] = None,
) -> Path:
    """Resolve BGM track from `bgm_preset` or custom `assets/bgm/` drop-ins, rotating cleanly on 'auto'."""
    bgm_dir = bgm_dir_override or (ROOT_DIR / "assets" / "bgm")
    tracks = ensure_bgm_loops(bgm_dir)
    all_tracks = (
        sorted([p for p in bgm_dir.iterdir() if p.is_file() and p.suffix.lower() in _BGM_EXTS])
        if bgm_dir.exists()
        else []
    )
    if not all_tracks:
        all_tracks = tracks

    req = (bgm_preset or "auto").strip()
    if req and req.lower() != "auto":
        target_fname = BGM_PRESET_FILES.get(req.lower(), req)
        for p in all_tracks:
            if p.name.lower() == target_fname.lower() or p.stem.lower() == req.lower():
                return p

    # Auto mode: rotate cleanly across presets (or custom tracks if present)
    builtin_files = set(BGM_PRESET_FILES.values())
    custom_tracks = [p for p in all_tracks if p.name not in builtin_files and p.stem not in ("minimal_tech_pulse_104bpm", "obsidian_lofi_96bpm", "studio_focus_112bpm")]
    pool = custom_tracks if custom_tracks else tracks
    if job_id:
        import hashlib
        idx = int(hashlib.sha256(job_id.encode()).hexdigest()[:8], 16) % len(pool)
        return pool[idx]
    for t in pool:
        if theme_id.lower() in t.stem.lower():
            return t
    if "swiss" in theme_id.lower():
        return pool[1 % len(pool)]  # minimal_marimba default for swiss_studio
    return pool[0]


def _probe_duration(audio_path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if res.returncode == 0 and res.stdout.strip():
        return max(1.0, float(res.stdout.strip()))
    return 45.0


TAIL_PAD_SEC = 0.60


def mix_studio_audio(
    voiceover_mp3: Path,
    cut_times: List[float],
    pop_times: List[float],
    work_dir: Path,
    theme_id: str = "warm_documentary",
    out_path: Optional[Path] = None,
    render_style: str = "cinematic_flux",
    click_times: Optional[List[float]] = None,
    shatter_times: Optional[List[float]] = None,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    target_duration_sec: Optional[float] = None,
    bgm_preset: str = "auto",
    job_id: str = "",
) -> Path:
    """
    Mix studio voiceover + typed micro-SFX (`tick`, `whoosh`, `marker`, `shatter`, `page_flip`)
    + curated minimal-tech BGM loop (-20dB under speech, -14dB in pauses/outro with gentle 1.2s fade-out),
    mastered to -14 LUFS with +0.60s tail padding.
    """
    target_out = out_path or (work_dir / "voiceover_master.mp3")
    sfx_dir = work_dir / "sfx"
    legacy_sfx = _synthesize_micro_sfx(sfx_dir)
    typed_sfx = ensure_sfx_pack(ROOT_DIR / "assets" / "sfx")
    raw_dur = _probe_duration(voiceover_mp3)
    total_dur = round(max(raw_dur + TAIL_PAD_SEC, float(target_duration_sec or 0.0)), 2)
    is_swiss = (render_style == "swiss_studio" or theme_id == "swiss_studio")

    # Deduplicate & cap event counts so filter graph stays clean & fast
    clean_cuts = sorted({round(t, 2) for t in cut_times if 0.5 < t < total_dur - 0.3})[:24]
    clean_pops = sorted({round(t, 2) for t in pop_times if 0.6 < t < total_dur - 0.25})[:24]
    clean_clicks = sorted({round(t, 2) for t in (click_times or []) if 0.1 < t < total_dur - 0.1})[:28]
    clean_shatters = sorted({round(t, 2) for t in (shatter_times or []) if 0.2 < t < total_dur - 0.25})[:6]

    inputs = ["-i", str(voiceover_mp3)]
    pad_samples = max(int(round(TAIL_PAD_SEC * 48000)), int(round((total_dur - raw_dur) * 48000)))
    filter_parts: List[str] = [
        f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=pad_len={pad_samples}[voice]"
    ]
    input_idx = 1

    # Mix warm copyright-free BGM loop across FULL duration with vocal-pocket EQ + dynamic RMS leveling
    bgm_track = _find_bgm_track(theme_id, bgm_preset=bgm_preset, job_id=job_id)
    bgm_trim_dur = round(total_dur + 1.0, 2)
    fade_out_st = max(0.5, total_dur - 0.5)
    raw_bgm_rms = measure_wav_rms_dbfs(bgm_track) if bgm_track.suffix.lower() == ".wav" else -22.5
    bgm_gain_db = max(-12.0, min(6.0, -24.0 - raw_bgm_rms))
    inputs.extend(["-stream_loop", "-1", "-i", str(bgm_track)])
    filter_parts.append(
        f"[{input_idx}:a]atrim=duration={bgm_trim_dur:.2f},aresample=48000,"
        f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.2f}:d=0.5,atrim=duration={total_dur:.2f},"
        f"equalizer=f=2200:t=q:w=1.2:g=-4.5,highshelf=f=6000:g=-5,volume={bgm_gain_db:.2f}dB[bgm_raw]"
    )
    filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
    filter_parts.append("[bgm_raw][voice_sc]sidechaincompress=threshold=0.025:ratio=4:attack=30:release=350,asplit=2[bgm_ducked][bgm_tap]")
    mix_labels: List[str] = ["[voice_main]", "[bgm_ducked]"]
    input_idx += 1

    # 1. Hook thumps at 0.00s and 0.35s
    for thump_t in (0.0, 0.35):
        delay_ms = int(round(thump_t * 1000))
        inputs.extend(["-i", str(legacy_sfx["hook_thump"])])
        lbl = f"[sfx_{input_idx}]"
        filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        input_idx += 1

    # 2. Typed sfx_events (tick, whoosh, marker, shatter, page_flip) + cut whooshes
    gain_map = {
        "tick": "-21dB",
        "marker": "-20dB",
        "page_flip": "-20dB",
        "whoosh": "-18dB",
        "shatter": "-18dB",
    }
    scheduled: Dict[tuple[str, float], str] = {}
    for ev in (sfx_events or []):
        ev_type = str(ev.get("type", "tick")).strip().lower()
        if ev_type not in typed_sfx:
            continue
        t_val = round(float(ev.get("t", 0.0)), 2)
        if 0.0 <= t_val < total_dur - 0.12:
            scheduled[(ev_type, t_val)] = ev_type

    for ct in clean_cuts:
        t_w = round(max(0.0, ct - 0.08), 2)
        scheduled.setdefault(("whoosh", t_w), "whoosh")

    if is_swiss:
        for clk_t in clean_clicks:
            scheduled.setdefault(("tick", clk_t), "tick")
        for sh_t in clean_shatters:
            scheduled.setdefault(("shatter", sh_t), "shatter")
    else:
        for pt in clean_pops:
            scheduled.setdefault(("tick", pt), "tick")

    ordered_events = sorted(scheduled.items(), key=lambda kv: kv[0][1])[:48]
    for (ev_type, ev_t), _ in ordered_events:
        delay_ms = max(0, int(round(ev_t * 1000)))
        gain_db = gain_map.get(ev_type, "-20dB")
        inputs.extend(["-i", str(typed_sfx[ev_type])])
        lbl = f"[sfx_{input_idx}]"
        filter_parts.append(f"[{input_idx}:a]lowpass=f=4800,volume={gain_db},adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        input_idx += 1

    n_mix = len(mix_labels)
    bgm_tap_wav = work_dir / f"{target_out.stem}_bgm_stem.wav"
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=first:normalize=0,"
        f"loudnorm=I=-14.0:TP=-2.0:LRA=9,"
        f"alimiter=limit=0.794:attack=5:release=50:level=0[master]"
    )

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[master]", "-ar", "48000", "-ac", "2", "-b:a", "128k", str(target_out),
        "-map", "[bgm_tap]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(bgm_tap_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not target_out.exists():
        raise RuntimeError(f"Audio mix failed:\n{res.stderr[-700:]}")

    bgm_rms_dbfs = measure_wav_rms_dbfs(bgm_tap_wav) if bgm_tap_wav.exists() else -120.0
    bgm_tap_wav.unlink(missing_ok=True)
    if bgm_rms_dbfs <= -45.0:
        raise AssertionError(
            f"Shorts BGM stem RMS {bgm_rms_dbfs:.2f} dBFS <= -45.0 dBFS threshold (inaudible BGM)."
        )

    print(
        f"[AudioMix] Mastered {target_out.name} (-14 LUFS, style={render_style}, bgm={bgm_track.name}, "
        f"bgm_rms={bgm_rms_dbfs:.2f} dBFS, gain={bgm_gain_db:+.2f} dB) with 2 hook thumps, {len(ordered_events)} typed SFX events."
    )
    return target_out
