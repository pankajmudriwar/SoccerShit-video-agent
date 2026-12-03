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
    """Generate 3 crisp, subtle SFX WAVs into `sfx_dir` using FFmpeg lavfi filters."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    hook_thump = sfx_dir / "hook_thump.wav"
    whoosh_soft = sfx_dir / "whoosh_soft.wav"
    stat_pop = sfx_dir / "stat_pop.wav"

    # 1. Warm sub-bass hook thump (0.32s, -14 dB)
    if not hook_thump.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "sine=frequency=62:duration=0.32:sample_rate=48000",
                "-af", "afade=t=in:st=0:d=0.015,afade=t=out:st=0.06:d=0.26,lowpass=f=130,volume=-14dB,pan=stereo|c0=c0|c1=c0",
                str(hook_thump),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 2. Filtered pink-noise transition whoosh (0.22s, -18 dB)
    if not whoosh_soft.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "anoisesrc=color=pink:duration=0.22:sample_rate=48000",
                "-af", "highpass=f=280,lowpass=f=2200,afade=t=in:st=0:d=0.07,afade=t=out:st=0.10:d=0.12,volume=-18dB,pan=stereo|c0=c0|c1=c0",
                str(whoosh_soft),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    # 3. Crisp muted percussive stat pop (0.09s, -16 dB)
    if not stat_pop.exists():
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", "sine=frequency=480:duration=0.09:sample_rate=48000",
                "-af", "afade=t=in:st=0:d=0.008,afade=t=out:st=0.015:d=0.075,lowpass=f=900,volume=-16dB,pan=stereo|c0=c0|c1=c0",
                str(stat_pop),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    return {
        "hook_thump": hook_thump,
        "whoosh_soft": whoosh_soft,
        "stat_pop": stat_pop,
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


def mix_studio_audio(
    voiceover_mp3: Path,
    cut_times: List[float],
    pop_times: List[float],
    work_dir: Path,
    theme_id: str = "warm_documentary",
    out_path: Optional[Path] = None,
) -> Path:
    """
    Mix studio voiceover + subtle micro-SFX (hook thump at 0.0s/0.35s, whoosh at scene cuts,
    stat pop at Beat 2 reveals) + optional ducked ambient bed, mastered to -14 LUFS.
    """
    target_out = out_path or (work_dir / "voiceover_master.mp3")
    sfx_dir = work_dir / "sfx"
    sfx = _synthesize_micro_sfx(sfx_dir)
    total_dur = _probe_duration(voiceover_mp3)

    # Deduplicate & cap event counts so filter graph stays clean & fast
    clean_cuts = sorted({round(t, 2) for t in cut_times if 0.5 < t < total_dur - 0.4})[:18]
    clean_pops = sorted({round(t, 2) for t in pop_times if 0.6 < t < total_dur - 0.3})[:18]

    inputs = ["-i", str(voiceover_mp3)]
    filter_parts: List[str] = ["[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[voice]"]
    mix_labels: List[str] = ["[voice]"]
    input_idx = 1

    # Add optional ambient music bed (from assets/bgm/ or subtle warm synthesized pad)
    bgm_track = _find_bgm_track(theme_id)
    if bgm_track:
        inputs.extend(["-stream_loop", "-1", "-i", str(bgm_track)])
        filter_parts.append(
            f"[{input_idx}:a]atrim=duration={total_dur:.2f},aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,volume=-23dB[bgm_raw]"
        )
        filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
        filter_parts.append("[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=250[bgm_ducked]")
        mix_labels = ["[voice_main]", "[bgm_ducked]"]
        input_idx += 1
    else:
        # Very subtle warm low-frequency documentary room pad (-32 dB)
        inputs.extend([
            "-f", "lavfi",
            "-i", f"sine=frequency=110:duration={total_dur:.2f}:sample_rate=48000",
        ])
        filter_parts.append(
            f"[{input_idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"lowpass=f=220,afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.5, total_dur - 0.8):.2f}:d=0.8,volume=-32dB[pad]"
        )
        mix_labels.append("[pad]")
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

    # 3. Stat / Beat 2 pops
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
        f"[AudioMix] Mastered {target_out.name} (-14 LUFS) with 2 hook thumps, "
        f"{len(clean_cuts)} cut whooshes, {len(clean_pops)} beat pops."
    )
    return target_out
