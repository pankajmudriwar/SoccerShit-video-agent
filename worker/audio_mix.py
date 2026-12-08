"""
Studio Micro-SFX & Subtle Ambient Audio Layer (`worker/audio_mix.py`).
Synthesizes zero-copyright FFmpeg `lavfi` micro-SFX (hook thump, scene whoosh, stat pop),
optionally ducks a subtle local music bed (`assets/bgm/` or warm synthetic pad) under
the voiceover via `sidechaincompress`, and masters cleanly to -14 LUFS for Shorts speakers.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List, Optional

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


def _find_bgm_track(theme_id: str) -> Optional[Path]:
    """Look for optional royalty-free music bed in assets/bgm/ (ignoring heavy horror drones)."""
    bgm_dir = ROOT_DIR / "assets" / "bgm"
    if bgm_dir.exists():
        tracks = sorted([p for p in bgm_dir.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a")])
        if tracks:
            for t in tracks:
                if theme_id in t.stem.lower():
                    return t
            return tracks[0]
    return None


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
) -> Path:
    """
    Mix studio voiceover + micro-SFX (hook thumps, scene whooshes, stat pops, plus Swiss `ui_click` &
    `glass_shatter` SFX when `render_style == 'swiss_studio'`) + ambient pad, mastered to -14 LUFS.
    """
    target_out = out_path or (work_dir / "voiceover_master.mp3")
    sfx_dir = work_dir / "sfx"
    sfx = _synthesize_micro_sfx(sfx_dir)
    raw_dur = _probe_duration(voiceover_mp3)
    total_dur = round(raw_dur + TAIL_PAD_SEC, 2)
    is_swiss = (render_style == "swiss_studio" or theme_id == "swiss_studio")

    # Deduplicate & cap event counts so filter graph stays clean & fast
    clean_cuts = sorted({round(t, 2) for t in cut_times if 0.5 < t < total_dur - 0.3})[:24]
    clean_pops = sorted({round(t, 2) for t in pop_times if 0.6 < t < total_dur - 0.25})[:24]
    clean_clicks = sorted({round(t, 2) for t in (click_times or []) if 0.1 < t < total_dur - 0.1})[:28]
    clean_shatters = sorted({round(t, 2) for t in (shatter_times or []) if 0.2 < t < total_dur - 0.25})[:6]

    inputs = ["-i", str(voiceover_mp3)]
    filter_parts: List[str] = [
        f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=pad_dur={TAIL_PAD_SEC:.2f}[voice]"
    ]
    mix_labels: List[str] = ["[voice]"]
    input_idx = 1

    # Add optional ambient music bed (from assets/bgm/ or subtle warm/minimalist pad)
    bgm_track = _find_bgm_track(theme_id)
    if bgm_track:
        inputs.extend(["-stream_loop", "-1", "-i", str(bgm_track)])
        filter_parts.append(
            f"[{input_idx}:a]atrim=duration={total_dur:.2f},aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,volume=-21dB[bgm_raw]"
        )
        filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
        filter_parts.append("[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=240[bgm_ducked]")
        mix_labels = ["[voice_main]", "[bgm_ducked]"]
        input_idx += 1
    else:
        # Clean subtle minimal bed (-21 dB for swiss_studio rhythmic punch, -28 dB room pad for documentary) ducked under speech
        bed_freq = 130 if is_swiss else 110
        bed_vol = "-21dB" if is_swiss else "-28dB"
        inputs.extend([
            "-f", "lavfi",
            "-i", f"sine=frequency={bed_freq}:duration={total_dur:.2f}:sample_rate=48000",
        ])
        filter_parts.append(
            f"[{input_idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"lowpass=f=260,afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.5, total_dur - 0.6):.2f}:d=0.6,volume={bed_vol}[pad_raw]"
        )
        filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
        filter_parts.append("[pad_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=4:attack=20:release=220[pad_ducked]")
        mix_labels = ["[voice_main]", "[pad_ducked]"]
        input_idx += 1

    # 1. Hook thumps at 0.00s and 0.35s
    for thump_t in (0.0, 0.35):
        delay_ms = int(round(thump_t * 1000))
        inputs.extend(["-i", str(sfx["hook_thump"])])
        lbl = f"[sfx_{input_idx}]"
        filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        input_idx += 1

    # 2. Scene cut whooshes
    for ct in clean_cuts:
        delay_ms = max(0, int(round((ct - 0.08) * 1000)))
        inputs.extend(["-i", str(sfx["whoosh_soft"])])
        lbl = f"[sfx_{input_idx}]"
        filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        input_idx += 1

    # 3. Stat / Beat 2 pops (or Swiss UI clicks)
    if is_swiss:
        for clk_t in clean_clicks:
            delay_ms = max(0, int(round(clk_t * 1000)))
            inputs.extend(["-i", str(sfx["ui_click"])])
            lbl = f"[sfx_{input_idx}]"
            filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)
            input_idx += 1
        for sh_t in clean_shatters:
            delay_ms = max(0, int(round(sh_t * 1000)))
            inputs.extend(["-i", str(sfx["glass_shatter"])])
            lbl = f"[sfx_{input_idx}]"
            filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)
            input_idx += 1
    else:
        for pt in clean_pops:
            delay_ms = max(0, int(round(pt * 1000)))
            inputs.extend(["-i", str(sfx["stat_pop"])])
            lbl = f"[sfx_{input_idx}]"
            filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)
            input_idx += 1

    n_mix = len(mix_labels)
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=first:normalize=0,"
        f"loudnorm=I=-14:TP=-1.0:LRA=9[master]"
    )

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[master]",
        "-ar", "48000", "-ac", "2", "-b:a", "128k",
        str(target_out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not target_out.exists():
        raise RuntimeError(f"Audio mix failed:\n{res.stderr[-700:]}")

    print(
        f"[AudioMix] Mastered {target_out.name} (-14 LUFS, style={render_style}) with 2 hook thumps, "
        f"{len(clean_cuts)} cut whooshes, {len(clean_clicks) if is_swiss else len(clean_pops)} {'ui_clicks' if is_swiss else 'beat pops'}, "
        f"{len(clean_shatters)} glass shatters."
    )
    return target_out
