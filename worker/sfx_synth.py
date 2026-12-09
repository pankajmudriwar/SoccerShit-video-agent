"""
Pure-Python Studio BGM Loop & Tactile Micro-SFX Synthesizer (`worker/sfx_synth.py`).
Generates 3 curated minimal-tech instrumental loops in `assets/bgm/` and
5 crisp tactile WAV micro-SFX (`tick`, `whoosh`, `marker`, `shatter`, `page_flip`)
in `assets/sfx/` with zero external audio dependencies.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path
from typing import Dict, List

SR = 48000


def _write_stereo_wav(path: Path, left: List[float], right: List[float]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(left), len(right))
    buf = bytearray(n * 4)
    for i in range(n):
        l_val = max(-0.98, min(0.98, left[i]))
        r_val = max(-0.98, min(0.98, right[i]))
        struct.pack_into("<hh", buf, i * 4, int(l_val * 32767), int(r_val * 32767))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(bytes(buf))
    return path


def _synth_loop(path: Path, bpm: float, root_hz: float, chord_ratios: List[List[float]], style: str) -> Path:
    """Synthesize a seamless 4-bar minimal-tech rhythmic loop at 48kHz stereo."""
    beat_sec = 60.0 / bpm
    beats_total = 16  # 4 bars of 4/4
    dur = beats_total * beat_sec
    n_samples = int(round(dur * SR))
    left = [0.0] * n_samples
    right = [0.0] * n_samples
    rng = random.Random(int(bpm * 100) + int(root_hz))

    # 1. Warm sub-bass pulse + chord pad across 4 bars
    bar_samples = n_samples // 4
    two_pi = 2.0 * math.pi
    for bar_idx in range(4):
        ratios = chord_ratios[bar_idx % len(chord_ratios)]
        b_start = bar_idx * bar_samples
        b_end = n_samples if bar_idx == 3 else (bar_idx + 1) * bar_samples
        for i in range(b_start, b_end):
            t = i / SR
            local_t = (i - b_start) / SR
            bar_dur = (b_end - b_start) / SR
            pad_env = math.sin(math.pi * min(1.0, local_t / max(0.01, bar_dur))) ** 0.5
            # Warm pad
            pad = 0.0
            for ri, ratio in enumerate(ratios):
                freq = root_hz * 2.0 * ratio
                detune = 1.0 + (0.002 if ri % 2 == 0 else -0.002)
                pad += math.sin(two_pi * freq * detune * t) * (0.085 / len(ratios))
            # Sub-bass 8th-note groove
            eighth_pos = (t % (beat_sec * 0.5)) / (beat_sec * 0.5)
            sub_env = math.exp(-5.5 * eighth_pos) * 0.22
            sub = math.sin(two_pi * root_hz * ratios[0] * t) * sub_env

            val_l = pad * pad_env + sub
            val_r = pad * pad_env * 0.96 + sub
            left[i] += val_l
            right[i] += val_r

    # 2. Crisp muted percussive pulse (kick/rim/pluck)
    step_sec = beat_sec * 0.25  # 16th-note grid (64 steps)
    for step in range(64):
        s_idx = int(round(step * step_sec * SR))
        # Soft muted kick on beats 0, 4, 8, 12...
        if step % 4 == 0:
            k_len = min(int(0.11 * SR), n_samples - s_idx)
            for j in range(k_len):
                tj = j / SR
                f_sweep = 115.0 * math.exp(-32.0 * tj) + 48.0
                env = math.exp(-26.0 * tj) * 0.34
                s = math.sin(two_pi * f_sweep * tj) * env
                left[s_idx + j] += s
                right[s_idx + j] += s
        # Soft rim/hat tick on off-beats
        if step % 4 == 2 or (style == "focus" and step % 2 == 1):
            h_len = min(int(0.032 * SR), n_samples - s_idx)
            amp = 0.11 if step % 4 == 2 else 0.045
            for j in range(h_len):
                tj = j / SR
                env = math.exp(-110.0 * tj) * amp
                noise = (rng.random() * 2.0 - 1.0)
                tone = math.sin(two_pi * 1950.0 * tj) * 0.35
                s = (noise * 0.65 + tone) * env
                left[s_idx + j] += s * (0.9 if step % 2 == 0 else 1.0)
                right[s_idx + j] += s * (1.0 if step % 2 == 0 else 0.9)
        # Subtle melodic pluck on syncopated 16ths
        if step in (0, 3, 6, 10, 12, 16, 19, 22, 26, 28, 32, 35, 38, 42, 44, 48, 51, 54, 58, 60):
            bar_idx = min(3, step // 16)
            ratios = chord_ratios[bar_idx]
            note_f = root_hz * 4.0 * ratios[step % len(ratios)]
            p_len = min(int(0.18 * SR), n_samples - s_idx)
            pan = 0.38 if (step % 2 == 0) else 0.62
            for j in range(p_len):
                tj = j / SR
                env = math.exp(-18.0 * tj) * 0.14
                s = (math.sin(two_pi * note_f * tj) + 0.25 * math.sin(two_pi * note_f * 2.0 * tj)) * env
                left[s_idx + j] += s * (1.0 - pan * 0.4)
                right[s_idx + j] += s * (0.6 + pan * 0.4)

    # Tiny 12ms boundary cross-smooth so looping is click-free
    fade_n = int(0.012 * SR)
    for j in range(fade_n):
        w = j / fade_n
        left[j] *= w
        right[j] *= w
        left[n_samples - 1 - j] *= w
        right[n_samples - 1 - j] *= w

    return _write_stereo_wav(path, left, right)


def ensure_bgm_loops(bgm_dir: Path) -> List[Path]:
    """Ensure 3 curated minimal-tech BGM loops exist in `bgm_dir`."""
    specs = [
        ("minimal_tech_pulse_104bpm.wav", 104.0, 55.0, [[1.0, 1.2, 1.5], [0.89, 1.12, 1.33], [0.80, 1.0, 1.2], [0.94, 1.19, 1.41]], "pulse"),
        ("obsidian_lofi_96bpm.wav", 96.0, 49.0, [[1.0, 1.19, 1.5], [1.12, 1.33, 1.68], [0.89, 1.06, 1.33], [0.75, 0.94, 1.12]], "lofi"),
        ("studio_focus_112bpm.wav", 112.0, 61.74, [[1.0, 1.25, 1.5], [0.89, 1.12, 1.33], [0.75, 0.94, 1.12], [0.84, 1.0, 1.25]], "focus"),
    ]
    out: List[Path] = []
    for fname, bpm, root_hz, chords, style in specs:
        p = bgm_dir / fname
        if not p.exists() or p.stat().st_size < 10_000:
            _synth_loop(p, bpm, root_hz, chords, style)
        out.append(p)
    return out


def ensure_sfx_pack(sfx_dir: Path) -> Dict[str, Path]:
    """Ensure all 5 tactile micro-SFX WAVs exist in `sfx_dir`."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    two_pi = 2.0 * math.pi
    rng = random.Random(2026)

    # 1. tick.wav (~35ms soft muted mechanical UI pop)
    tick_p = sfx_dir / "tick.wav"
    if not tick_p.exists() or tick_p.stat().st_size < 500:
        n = int(0.036 * SR)
        l_ch, r_ch = [], []
        for i in range(n):
            t = i / SR
            env = math.exp(-135.0 * t) * min(1.0, t / 0.002)
            s = (math.sin(two_pi * 1380.0 * t) * 0.55 + math.sin(two_pi * 640.0 * t) * 0.45) * env * 0.55
            l_ch.append(s)
            r_ch.append(s)
        _write_stereo_wav(tick_p, l_ch, r_ch)

    # 2. whoosh.wav (~220ms soft filtered air transition sweep)
    whoosh_p = sfx_dir / "whoosh.wav"
    if not whoosh_p.exists() or whoosh_p.stat().st_size < 1000:
        n = int(0.22 * SR)
        l_ch, r_ch = [], []
        lp_l, lp_r = 0.0, 0.0
        for i in range(n):
            t = i / SR
            env = math.sin(math.pi * (i / n)) ** 1.3
            alpha = 0.06 + 0.16 * math.sin(math.pi * (i / n))
            nl = rng.random() * 2.0 - 1.0
            nr = rng.random() * 2.0 - 1.0
            lp_l = lp_l + alpha * (nl - lp_l)
            lp_r = lp_r + alpha * (nr - lp_r)
            l_ch.append(lp_l * env * 0.65)
            r_ch.append(lp_r * env * 0.65)
        _write_stereo_wav(whoosh_p, l_ch, r_ch)

    # 3. marker.wav (~260ms soft felt highlighter stroke sweep)
    marker_p = sfx_dir / "marker.wav"
    if not marker_p.exists() or marker_p.stat().st_size < 1000:
        n = int(0.26 * SR)
        l_ch, r_ch = [], []
        prev = 0.0
        for i in range(n):
            t = i / SR
            env = (min(1.0, t / 0.025) * math.exp(-5.5 * max(0.0, t - 0.025))) * (1.0 - (i / n) * 0.2)
            noise = rng.random() * 2.0 - 1.0
            hp = noise - prev * 0.82
            prev = noise
            rub = math.sin(two_pi * (520.0 + 380.0 * (i / n)) * t) * 0.25
            s = (hp * 0.38 + rub) * env * 0.55
            l_ch.append(s * (1.0 - 0.15 * (i / n)))
            r_ch.append(s * (0.85 + 0.15 * (i / n)))
        _write_stereo_wav(marker_p, l_ch, r_ch)

    # 4. shatter.wav (~480ms layered crisp glass crack + sparkle decay)
    shatter_p = sfx_dir / "shatter.wav"
    if not shatter_p.exists() or shatter_p.stat().st_size < 1000:
        n = int(0.48 * SR)
        l_ch, r_ch = [], []
        pings = [(0.0, 2680.0), (0.03, 3540.0), (0.07, 4210.0), (0.12, 3120.0)]
        for i in range(n):
            t = i / SR
            burst = (rng.random() * 2.0 - 1.0) * math.exp(-18.0 * t) * 0.65
            spark = 0.0
            for pt, pf in pings:
                if t >= pt:
                    spark += math.sin(two_pi * pf * (t - pt)) * math.exp(-11.0 * (t - pt)) * 0.24
            s = (burst + spark) * 0.72
            l_ch.append(s)
            r_ch.append(s * 0.95)
        _write_stereo_wav(shatter_p, l_ch, r_ch)

    # 5. page_flip.wav (~240ms crisp paper turn / card flip)
    flip_p = sfx_dir / "page_flip.wav"
    if not flip_p.exists() or flip_p.stat().st_size < 1000:
        n = int(0.24 * SR)
        l_ch, r_ch = [], []
        lp = 0.0
        for i in range(n):
            t = i / SR
            env = math.sin(math.pi * (i / n)) ** 0.85 * math.exp(-6.0 * t)
            snap = math.sin(two_pi * 420.0 * t) * math.exp(-42.0 * t) * 0.45
            nl = rng.random() * 2.0 - 1.0
            lp = lp + 0.22 * (nl - lp)
            s = (lp * 0.7 + snap) * env * 0.75
            l_ch.append(s * (1.0 - 0.2 * (i / n)))
            r_ch.append(s * (0.8 + 0.2 * (i / n)))
        _write_stereo_wav(flip_p, l_ch, r_ch)

    return {
        "tick": tick_p,
        "whoosh": whoosh_p,
        "marker": marker_p,
        "shatter": shatter_p,
        "page_flip": flip_p,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    bgm = ensure_bgm_loops(root / "assets" / "bgm")
    sfx = ensure_sfx_pack(root / "assets" / "sfx")
    print("BGM:", [p.name for p in bgm])
    print("SFX:", {k: p.name for k, p in sfx.items()})
