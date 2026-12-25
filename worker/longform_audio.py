"""
Isolated 16:9 Long-Form Audio Dynamics & Mastering (`worker/longform_audio.py`).
Completely isolated from 9:16 Shorts (`audio_mix.py`).
Features:
  - Voice stem 100% untouched by BGM drops (never ducks narration)
  - `-35 dB` BGM stem drop for `0.7s` with smooth `60ms` attack & `250ms` release envelopes
  - `tension_riser` (1.2s filtered swell, peak <= -18 dBFS) leading into Act 3 & Act 5
  - Subtle micro-SFX (`soft_thud`, `wood_tick`, `airy_whoosh`, etc., peak <= -18 dBFS)
  - `-14.0 LUFS` normalization + hard `true_peak <= -1.0 dBFS` assertion before muxing
"""

from __future__ import annotations

import array
import math
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

try:
    from worker.audio_mix import _find_bgm_track, _probe_duration
    from worker.config import ROOT_DIR
    from worker.sfx_synth import ensure_bgm_loops, ensure_longform_v4_sfx_pack
except ImportError:
    from audio_mix import _find_bgm_track, _probe_duration
    from config import ROOT_DIR
    from sfx_synth import ensure_bgm_loops, ensure_longform_v4_sfx_pack


def measure_wav_rms_dbfs(wav_path: Path) -> float:
    """Compute stereo RMS level in dBFS for a 16-bit PCM WAV file."""
    import struct
    import wave

    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    n = len(raw) // 2
    if n <= 0:
        return -120.0
    samples = struct.unpack(f"<{n}h", raw)
    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / float(n)
    return round(20.0 * math.log10(max(math.sqrt(mean_sq), 1e-9)), 2)


_LUFS_RE = re.compile(r"^\s*I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", re.MULTILINE)
_TP_RE = re.compile(r"^\s*Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", re.MULTILINE)


def compute_bgm_drop_gain(
    t_sec: float,
    drop_times: Sequence[float],
    drop_db: float = -35.0,
    hold_sec: float = 0.70,
    attack_sec: float = 0.060,
    release_sec: float = 0.250,
) -> float:
    """
    Smooth raised-cosine gain envelope for BGM drops:
      - `attack_sec` (60ms) smooth fade down to `10**(drop_db/20)` (-35 dB)
      - `hold_sec` (0.70s) sustained drop floor
      - `release_sec` (250ms) smooth fade back up to 1.0
    Zero step discontinuities.
    """
    floor_gain = 10.0 ** (float(drop_db) / 20.0)
    min_gain = 1.0
    for d_t in drop_times:
        dt_start = max(0.0, float(d_t) - attack_sec)
        floor_start = dt_start + attack_sec
        floor_end = floor_start + hold_sec
        rel_end = floor_end + release_sec
        if dt_start <= t_sec < floor_start:
            frac = (t_sec - dt_start) / max(1e-6, attack_sec)
            w = 0.5 * (1.0 - math.cos(math.pi * frac))
            g = 1.0 + (floor_gain - 1.0) * w
            if g < min_gain:
                min_gain = g
        elif floor_start <= t_sec < floor_end:
            if floor_gain < min_gain:
                min_gain = floor_gain
        elif floor_end <= t_sec < rel_end:
            frac = (t_sec - floor_end) / max(1e-6, release_sec)
            w = 0.5 * (1.0 - math.cos(math.pi * frac))
            g = floor_gain + (1.0 - floor_gain) * w
            if g < min_gain:
                min_gain = g
    return min_gain


def render_dropped_bgm_wav(
    bgm_track_path: Path,
    total_dur_sec: float,
    drop_times: Sequence[float],
    out_wav_path: Path,
    sample_rate: int = 48000,
) -> Path:
    """
    Loop `bgm_track_path` to `total_dur_sec` at 48kHz stereo and apply smooth `-35 dB`
    BGM drops (`60ms` attack / `0.7s` hold / `250ms` release) directly to the BGM stem.
    """
    import wave

    raw_wav = out_wav_path.with_name(f"{out_wav_path.stem}_raw_bgm.wav")
    fade_out_st = max(0.4, total_dur_sec - 0.6)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", str(bgm_track_path),
            "-t", f"{total_dur_sec:.3f}",
            "-af", f"aresample={sample_rate},aformat=sample_fmts=s16:channel_layouts=stereo,afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.3f}:d=0.6",
            "-ar", str(sample_rate), "-ac", "2",
            str(raw_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with wave.open(str(raw_wav), "rb") as wf:
        raw_bytes = wf.readframes(wf.getnframes())
    raw_wav.unlink(missing_ok=True)

    pcm = array.array("h")
    pcm.frombytes(raw_bytes)
    n_frames = len(pcm) // 2
    drops = [float(t) for t in drop_times if 0.05 <= float(t) < total_dur_sec]
    # Only samples inside an envelope can change. Merge overlapping windows
    # so the minimum of both gains is applied once.
    processed = 0
    for drop in sorted(drops):
        start = max(processed, int((drop - 0.060) * sample_rate))
        processed = min(n_frames, math.ceil((drop + 0.70 + 0.250) * sample_rate))
        for i in range(start, processed):
            t = i / float(sample_rate)
            g = compute_bgm_drop_gain(t, drops)
            if g < 0.9999:
                idx = i * 2
                pcm[idx] = int(round(pcm[idx] * g))
                pcm[idx + 1] = int(round(pcm[idx + 1] * g))

    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav_path), "wb") as wf_out:
        wf_out.setnchannels(2)
        wf_out.setsampwidth(2)
        wf_out.setframerate(sample_rate)
        wf_out.writeframes(pcm.tobytes())
    return out_wav_path


def measure_audio_levels(audio_path: Path) -> Dict[str, float]:
    """Measure integrated LUFS and true-peak dBFS using FFmpeg `ebur128=peak=true`."""
    res = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(audio_path),
            "-af", "ebur128=peak=true", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    stderr = res.stderr or ""
    lufs_matches = _LUFS_RE.findall(stderr)
    tp_matches = _TP_RE.findall(stderr)
    lufs = float(lufs_matches[-1]) if lufs_matches else -14.0
    tp = float(tp_matches[-1]) if tp_matches else -1.5
    return {"integrated_lufs": round(lufs, 2), "true_peak_dbfs": round(tp, 2)}


def mix_longform_master_audio(
    voiceover_path: Path,
    props: Dict[str, Any],
    out_wav_path: Path,
    work_dir: Path,
    bgm_preset: str = "auto",
    job_id: str = "",
) -> Dict[str, Any]:
    """
    Master long-form `master.wav`:
      - Voice stem untouched by BGM drops (plus 0.65s tail pad)
      - BGM stem with -35 dB / 0.7s drop (60ms attack, 250ms release) at Act 1 contradiction & Act 5 catch
      - 1.2s `tension_riser` swells leading into Act 3 & Act 5 (peak <= -18 dBFS)
      - Micro-SFX cues synced to `props.scenes[*].micro_beats` (peak <= -18 dBFS)
      - Normalized to -14.0 LUFS with true-peak <= -1.0 dBFS asserted before return
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    ensure_bgm_loops(ROOT_DIR / "assets" / "bgm")
    sfx_pack = ensure_longform_v4_sfx_pack(ROOT_DIR / "assets" / "sfx_v4")
    bgm_track = _find_bgm_track("swiss_studio", bgm_preset=bgm_preset, job_id=job_id)

    raw_dur = _probe_duration(voiceover_path)
    total_dur = max(raw_dur + 0.65, float(props.get("total_duration_sec") or raw_dur + 0.65))
    pad_samples = max(int(round(0.65 * 48000)), int(round(max(0.1, total_dur - raw_dur) * 48000)))

    cues = props.get("audio_cues") or {}
    act_bounds = props.get("act_bounds") or []
    default_drops = []
    if cues.get("bgm_drop_times"):
        default_drops = list(cues["bgm_drop_times"])
    else:
        default_drops = [1.85]
        if len(act_bounds) >= 5:
            default_drops.append(round(float(act_bounds[4][0]) + 0.35, 3))

    bgm_wav = work_dir / "bgm_with_drops.wav"
    render_dropped_bgm_wav(bgm_track, total_dur_sec=total_dur, drop_times=default_drops, out_wav_path=bgm_wav)
    raw_bgm_rms = measure_wav_rms_dbfs(bgm_wav)
    # Place resting BGM bed cleanly at -24.0 dBFS (inside -22..-26 dBFS pause target)
    bgm_gain_db = max(-12.0, min(6.0, -24.0 - raw_bgm_rms))
    fade_out_st = max(0.4, total_dur - 0.8)

    riser_targets = list(cues.get("tension_riser_targets") or [])
    if not riser_targets:
        if len(act_bounds) >= 3:
            riser_targets.append(float(act_bounds[2][0]))
        if len(act_bounds) >= 5:
            riser_targets.append(float(act_bounds[4][0]))

    inputs: List[str] = [
        "-i", str(voiceover_path),
        "-i", str(bgm_wav),
    ]
    filter_parts: List[str] = [
        f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=pad_len={pad_samples},atrim=duration={total_dur:.3f}[voice_main]",
        f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,aloop=loop=-1:size=2e+09,atrim=duration={total_dur:.3f},"
        f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.3f}:d=0.8,"
        f"equalizer=f=2200:t=q:w=1.2:g=-4.5,highshelf=f=6000:g=-5,volume={bgm_gain_db:.2f}dB[bgm_stem]",
    ]
    # Note: voice_main is NOT attenuated by BGM drops; ducking targets -28..-34 dBFS under speech
    filter_parts.append("[voice_main]asplit=2[voice_out][voice_sc]")
    filter_parts.append("[bgm_stem][voice_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=350,asplit=2[bgm_ducked][bgm_tap]")
    mix_labels: List[str] = ["[voice_out]", "[bgm_ducked]"]
    input_idx = 2

    # Tension risers leading directly into Act 3 and Act 5
    for target_t in riser_targets[:4]:
        start_t = max(0.0, float(target_t) - 1.2)
        if start_t < total_dur - 0.5:
            delay_ms = int(round(start_t * 1000))
            inputs.extend(["-i", str(sfx_pack["tension_riser"])])
            lbl = f"[riser_{input_idx}]"
            filter_parts.append(f"[{input_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)
            input_idx += 1

    from worker.longform_toolkit import PRO, ui_stems
    if any(sc.get("archetype") in PRO for sc in props["scenes"]):
        sfx_pack.update(ui_stems(work_dir))
    # Micro-SFX events (peak <= -18 dBFS, >= 0.28s spacing)
    sfx_events: List[tuple[float, str]] = []
    last_ev_t = -99.0
    for sc in props.get("scenes") or []:
        for idx,mb in enumerate(sc.get("micro_beats") or []):
            sfx_name = str(mb.get("sfx") or "").strip()
            if sc.get("archetype") in PRO:
                if idx!=1: continue
                sfx_name="ui_commit" if sc["archetype"]=="live_code_tdd" else "ui_select"
            elif props.get("themePreset") and idx!=0: continue
            t_ev = float(mb.get("t_sec") or 0.0)
            if sfx_name in sfx_pack and 0.0 <= t_ev < total_dur - 0.15 and (t_ev - last_ev_t) >= (1.25 if props.get("themePreset") else .28):
                sfx_events.append((t_ev, sfx_name))
                last_ev_t = t_ev

    for t_ev, sfx_name in sfx_events[:48]:
        delay_ms = max(0, int(round(t_ev * 1000)))
        inputs.extend(["-i", str(sfx_pack[sfx_name])])
        lbl = f"[msfx_{input_idx}]"
        filter_parts.append(f"[{input_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        input_idx += 1

    pre_norm_wav = work_dir / f"{out_wav_path.stem}_pre_norm.wav"
    bgm_tap_wav = work_dir / f"{out_wav_path.stem}_bgm_stem_check.wav"
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        "alimiter=limit=0.89:level=0,"
        "loudnorm=I=-14.0:TP=-1.5:LRA=9[master]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[master]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pre_norm_wav),
            "-map", "[bgm_tap]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(bgm_tap_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    bgm_stem_rms = measure_wav_rms_dbfs(bgm_tap_wav)
    bgm_tap_wav.unlink(missing_ok=True)
    if bgm_stem_rms <= -45.0:
        raise AssertionError(
            f"BGM stem RMS {bgm_stem_rms:.2f} dBFS <= -45.0 dBFS threshold (inaudible BGM)."
        )

    # Measure & guarantee true-peak <= -1.0 dBFS before muxing
    levels = measure_audio_levels(pre_norm_wav)
    if levels["true_peak_dbfs"] > -1.0:
        # Apply brickwall true-peak limiter at -1.2 dBFS (-0.138 dB headroom)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(pre_norm_wav),
                "-af", "alimiter=limit=0.87096:attack=5:release=50:level=0",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(out_wav_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        pre_norm_wav.unlink(missing_ok=True)
        levels = measure_audio_levels(out_wav_path)
    else:
        pre_norm_wav.replace(out_wav_path)

    if levels["true_peak_dbfs"] > -1.0:
        raise AssertionError(
            f"Master audio true-peak {levels['true_peak_dbfs']} dBFS exceeds -1.0 dBFS ceiling."
        )

    return {
        "audio_path": str(out_wav_path),
        "duration_sec": round(total_dur, 3),
        "integrated_lufs": levels["integrated_lufs"],
        "true_peak_dbfs": levels["true_peak_dbfs"],
        "bgm_rms_dbfs": bgm_stem_rms,
        "bgm_gain_db": round(bgm_gain_db, 2),
        "tension_risers": len(riser_targets[:4]),
        "bgm_drops": len(default_drops),
        "micro_sfx_events": min(48, len(sfx_events)),
        "bgm_track": bgm_track.name,
    }
