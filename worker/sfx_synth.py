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
SR_BGM = 44100

BGM_PRESET_FILES: Dict[str, str] = {
    "investigative_pulse": "investigative_pulse.wav",
    "minimal_marimba": "minimal_marimba.wav",
    "deep_focus_ambient": "deep_focus_ambient.wav",
    "momentum_pluck": "momentum_pluck.wav",
}


def _write_stereo_wav(path: Path, left: List[float], right: List[float], sample_rate: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(left), len(right))
    buf = bytearray(n * 4)
    for i in range(n):
        l_val = max(-0.95, min(0.95, left[i]))
        r_val = max(-0.95, min(0.95, right[i]))
        struct.pack_into("<hh", buf, i * 4, int(l_val * 32767), int(r_val * 32767))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))
    return path


def measure_wav_rms_dbfs(wav_path: Path) -> float:
    """Compute stereo RMS level in dBFS for a 16-bit PCM WAV file."""
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    n = len(raw) // 2
    if n <= 0:
        return -120.0
    samples = struct.unpack(f"<{n}h", raw)
    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / float(n)
    return round(20.0 * math.log10(max(math.sqrt(mean_sq), 1e-9)), 2)


def _lowpass_warmth_filter(samples: List[float], cutoff_hz: float, sample_rate: int) -> List[float]:
    """Gentle single-pole low-pass filter to remove harsh/metallic high-frequency artifacts."""
    if not samples:
        return samples
    dt = 1.0 / float(sample_rate)
    rc = 1.0 / (2.0 * math.pi * max(200.0, cutoff_hz))
    alpha = dt / (rc + dt)
    out = [0.0] * len(samples)
    y = samples[0]
    for i, x in enumerate(samples):
        y = y + alpha * (x - y)
        out[i] = y
    return out


def _synth_warm_bgm_preset(path: Path, preset_key: str) -> Path:
    """Synthesize a warm, low-fatigue 44.1kHz stereo procedural BGM loop with seamless crossfade."""
    specs = {
        "investigative_pulse": (102.0, 55.0, [[1.0, 1.189, 1.498, 1.782], [0.891, 1.059, 1.335, 1.587], [0.794, 0.944, 1.189, 1.414], [0.944, 1.122, 1.414, 1.682]], 4200.0),
        "minimal_marimba": (108.0, 65.41, [[1.0, 1.25, 1.5, 1.875], [0.891, 1.122, 1.335, 1.682], [0.749, 0.944, 1.122, 1.414], [0.841, 1.059, 1.25, 1.587]], 4400.0),
        "deep_focus_ambient": (92.0, 49.0, [[1.0, 1.25, 1.5, 1.875], [0.891, 1.122, 1.335, 1.682], [0.794, 1.0, 1.189, 1.498], [0.944, 1.189, 1.414, 1.782]], 3200.0),
        "momentum_pluck": (112.0, 61.74, [[1.0, 1.189, 1.498], [0.891, 1.059, 1.335], [0.749, 0.944, 1.122], [0.841, 1.0, 1.25]], 4500.0),
    }
    bpm, root_hz, chord_ratios, cutoff_hz = specs.get(preset_key, specs["minimal_marimba"])
    beat_sec = 60.0 / bpm
    beats_total = 16  # 4 bars of 4/4
    dur = beats_total * beat_sec
    n_samples = int(round(dur * SR_BGM))
    left = [0.0] * n_samples
    right = [0.0] * n_samples
    rng = random.Random(int(bpm * 100) + len(preset_key))
    two_pi = 2.0 * math.pi
    bar_samples = n_samples // 4

    # 1. Warm Rhodes / analog pad & sub-bass foundation
    for bar_idx in range(4):
        ratios = chord_ratios[bar_idx % len(chord_ratios)]
        b_start = bar_idx * bar_samples
        b_end = n_samples if bar_idx == 3 else (bar_idx + 1) * bar_samples
        for i in range(b_start, b_end):
            t = i / SR_BGM
            local_t = (i - b_start) / SR_BGM
            bar_dur = (b_end - b_start) / SR_BGM
            pad_env = math.sin(math.pi * min(1.0, local_t / max(0.01, bar_dur))) ** 0.55

            pad = 0.0
            for ri, ratio in enumerate(ratios):
                freq = root_hz * 2.0 * ratio
                detune = 1.0 + (0.0018 if ri % 2 == 0 else -0.0018)
                # Warm Rhodes/analog harmonic blend (fundamental + soft 2nd harmonic only)
                pad += (math.sin(two_pi * freq * detune * t) + 0.16 * math.sin(two_pi * freq * 2.0 * t)) * (0.11 / len(ratios))

            if preset_key == "investigative_pulse":
                # Muted sub-bass heartbeat (quarter-note pulse)
                q_pos = (t % beat_sec) / beat_sec
                sub_env = math.exp(-4.2 * q_pos) * 0.24
                sub = math.sin(two_pi * root_hz * ratios[0] * t) * sub_env
            elif preset_key == "deep_focus_ambient":
                # Slow evolving analog swell + gentle harmonic shimmer below 3.5kHz
                shimmer = math.sin(two_pi * root_hz * 4.0 * ratios[-1] * t) * (0.028 * (0.5 + 0.5 * math.sin(two_pi * 0.25 * t)))
                sub = math.sin(two_pi * root_hz * ratios[0] * t) * 0.18 + shimmer
            else:
                # Subtle anchored root bass
                half_pos = (t % (beat_sec * 2.0)) / (beat_sec * 2.0)
                sub = math.sin(two_pi * root_hz * ratios[0] * t) * (math.exp(-2.4 * half_pos) * 0.18)

            left[i] += pad * pad_env + sub
            right[i] += pad * pad_env * 0.96 + sub

    # 2. Preset-specific melodic & tactile rhythm
    step_sec = beat_sec * 0.25  # 64 16th-note steps
    for step in range(64):
        s_idx = int(round(step * step_sec * SR_BGM))
        bar_idx = min(3, step // 16)
        ratios = chord_ratios[bar_idx]

        # Soft felt kick / pulse on downbeats
        if preset_key in ("investigative_pulse", "momentum_pluck") and step % 4 == 0:
            k_len = min(int(0.12 * SR_BGM), n_samples - s_idx)
            for j in range(k_len):
                tj = j / SR_BGM
                f_sweep = 98.0 * math.exp(-28.0 * tj) + 46.0
                env = math.exp(-24.0 * tj) * (0.28 if preset_key == "investigative_pulse" else 0.24)
                s = math.sin(two_pi * f_sweep * tj) * env
                left[s_idx + j] += s
                right[s_idx + j] += s

        # Soft felt tick (investigative_pulse)
        if preset_key == "investigative_pulse" and step % 4 == 2:
            t_len = min(int(0.028 * SR_BGM), n_samples - s_idx)
            for j in range(t_len):
                tj = j / SR_BGM
                env = math.exp(-120.0 * tj) * 0.075
                s = (math.sin(two_pi * 920.0 * tj) * 0.6 + (rng.random() * 2.0 - 1.0) * 0.25) * env
                left[s_idx + j] += s * 0.92
                right[s_idx + j] += s

        # Soft wooden marimba/kalimba arpeggio (minimal_marimba)
        if preset_key == "minimal_marimba" and step % 2 == 0:
            note_f = root_hz * 4.0 * ratios[(step // 2) % len(ratios)]
            m_len = min(int(0.24 * SR_BGM), n_samples - s_idx)
            pan = 0.40 if ((step // 2) % 2 == 0) else 0.60
            for j in range(m_len):
                tj = j / SR_BGM
                env = min(1.0, tj / 0.004) * math.exp(-14.0 * tj) * 0.16
                # Wooden marimba overtone (fundamental + soft 4x overtone decaying very fast)
                s = (math.sin(two_pi * note_f * tj) + 0.14 * math.sin(two_pi * note_f * 4.0 * tj) * math.exp(-45.0 * tj)) * env
                left[s_idx + j] += s * (1.0 - pan * 0.35)
                right[s_idx + j] += s * (0.65 + pan * 0.35)

        # Muted acoustic/electric pluck rhythm (momentum_pluck)
        if preset_key == "momentum_pluck" and step in (0, 3, 6, 8, 10, 14, 16, 19, 22, 24, 26, 30, 32, 35, 38, 40, 42, 46, 48, 51, 54, 56, 58, 62):
            note_f = root_hz * 4.0 * ratios[step % len(ratios)]
            p_len = min(int(0.18 * SR_BGM), n_samples - s_idx)
            pan = 0.36 if (step % 2 == 0) else 0.64
            for j in range(p_len):
                tj = j / SR_BGM
                env = min(1.0, tj / 0.003) * math.exp(-17.0 * tj) * 0.15
                s = (math.sin(two_pi * note_f * tj) + 0.22 * math.sin(two_pi * note_f * 2.0 * tj) * math.exp(-30.0 * tj)) * env
                left[s_idx + j] += s * (1.0 - pan * 0.38)
                right[s_idx + j] += s * (0.62 + pan * 0.38)

    # 3. Gentle low-pass warmth filter + safe peak normalization (<= 0.88) + 25ms seamless loop crossfade
    left = _lowpass_warmth_filter(left, cutoff_hz, SR_BGM)
    right = _lowpass_warmth_filter(right, cutoff_hz, SR_BGM)
    peak = max(max((abs(x) for x in left), default=0.0), max((abs(x) for x in right), default=0.0))
    if peak > 0.88:
        scale = 0.88 / peak
        left = [x * scale for x in left]
        right = [x * scale for x in right]

    fade_n = int(0.025 * SR_BGM)
    for j in range(fade_n):
        w = j / fade_n
        left[j] *= w
        right[j] *= w
        left[n_samples - 1 - j] *= w
        right[n_samples - 1 - j] *= w

    return _write_stereo_wav(path, left, right, sample_rate=SR_BGM)


def ensure_bgm_loops(bgm_dir: Path) -> List[Path]:
    """Ensure 4 warm, copyright-free procedural BGM presets exist in `bgm_dir`."""
    out: List[Path] = []
    for preset_key, fname in BGM_PRESET_FILES.items():
        p = bgm_dir / fname
        if not p.exists() or p.stat().st_size < 10_000:
            _synth_warm_bgm_preset(p, preset_key)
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


def _cap_wav_peak_dbfs(samples: List[float], max_dbfs: float = -18.0) -> List[float]:
    """Scale sample buffer so peak strictly satisfies `<= max_dbfs` (e.g., -18 dBFS)."""
    max_amp = 10.0 ** (max_dbfs / 20.0) * 0.96  # slight headroom under -18.0 dBFS
    cur_peak = max((abs(x) for x in samples), default=0.0)
    if cur_peak > max_amp and cur_peak > 0.0:
        scale = max_amp / cur_peak
        return [x * scale for x in samples]
    return samples


def synthesize_tension_riser(out_path: Path, max_dbfs: float = -18.0) -> Path:
    """
    Synthesize a 1.2s filtered low-mid swell (`tension_riser.wav`) with peak strictly <= -18 dBFS.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = 1.2
    n = int(round(dur * SR))
    two_pi = 2.0 * math.pi
    rng = random.Random(7788)
    raw_l: List[float] = []
    raw_r: List[float] = []
    lp_l = 0.0
    lp_r = 0.0
    for i in range(n):
        t = i / SR
        p = min(1.0, t / dur)
        # Smooth rising swell that peaks near 1.08s and releases cleanly over final 120ms to avoid clicks
        attack = min(1.0, (p / 0.90) ** 2.2)
        release = 1.0 if p <= 0.90 else max(0.0, (1.0 - p) / 0.10)
        env = attack * release
        freq = 58.0 + 185.0 * (p ** 1.6)
        tonal = (math.sin(two_pi * freq * t) * 0.62 + math.sin(two_pi * freq * 2.0 * t) * 0.28)
        alpha = 0.02 + 0.14 * p
        lp_l = lp_l + alpha * ((rng.random() * 2.0 - 1.0) - lp_l)
        lp_r = lp_r + alpha * ((rng.random() * 2.0 - 1.0) - lp_r)
        raw_l.append((tonal + lp_l * 0.55) * env)
        raw_r.append((tonal + lp_r * 0.55) * env)

    raw_l = _lowpass_warmth_filter(raw_l, 2600.0, SR)
    raw_r = _lowpass_warmth_filter(raw_r, 2600.0, SR)
    joint_peak = max(max((abs(x) for x in raw_l), default=0.0), max((abs(x) for x in raw_r), default=0.0))
    max_amp = 10.0 ** (max_dbfs / 20.0) * 0.94
    scale = (max_amp / joint_peak) if joint_peak > 0 else 1.0
    raw_l = [x * scale for x in raw_l]
    raw_r = [x * scale for x in raw_r]
    return _write_stereo_wav(out_path, raw_l, raw_r, sample_rate=SR)


def _wav_peak_abs(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
        if not frames:
            return 0.0
        vals = struct.unpack(f"<{len(frames) // 2}h", frames)
        return max((abs(v) for v in vals), default=0) / 32767.0
    except Exception:
        return 1.0


def ensure_longform_v4_sfx_pack(sfx_dir: Path) -> Dict[str, Path]:
    """Generate 6 low-fatigue long-form micro-SFX WAVs (lowpass < 5kHz, peak strictly <= -18 dBFS)."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    two_pi = 2.0 * math.pi
    rng = random.Random(4096)
    max_amp_limit = 10.0 ** (-18.0 / 20.0)

    def _needs_build(p: Path, min_bytes: int) -> bool:
        return (not p.exists()) or p.stat().st_size < min_bytes or _wav_peak_abs(p) > max_amp_limit

    # 1. soft_thud.wav (~140ms warm low-mid impact, peak <= -18 dBFS)
    thud_p = sfx_dir / "soft_thud.wav"
    if _needs_build(thud_p, 500):
        n = int(0.14 * SR)
        samples = [
            math.sin(two_pi * (125.0 - 55.0 * (i / n)) * (i / SR)) * math.exp(-26.0 * (i / SR)) * min(1.0, (i / SR) / 0.004)
            for i in range(n)
        ]
        samples = _cap_wav_peak_dbfs(_lowpass_warmth_filter(samples, 4200.0, SR), -18.0)
        _write_stereo_wav(thud_p, samples, samples)

    # 2. wood_tick.wav (~42ms crisp subtle wooden click, peak <= -18 dBFS)
    wtick_p = sfx_dir / "wood_tick.wav"
    if _needs_build(wtick_p, 400):
        n = int(0.042 * SR)
        samples = [
            (math.sin(two_pi * 880.0 * (i / SR)) * 0.55 + math.sin(two_pi * 430.0 * (i / SR)) * 0.45)
            * math.exp(-115.0 * (i / SR)) * min(1.0, (i / SR) / 0.002)
            for i in range(n)
        ]
        samples = _cap_wav_peak_dbfs(_lowpass_warmth_filter(samples, 4400.0, SR), -18.0)
        _write_stereo_wav(wtick_p, samples, samples)

    # 3. airy_whoosh.wav (~240ms gentle filtered breath whoosh, peak <= -18 dBFS)
    awhoosh_p = sfx_dir / "airy_whoosh.wav"
    if _needs_build(awhoosh_p, 800):
        n = int(0.24 * SR)
        raw = [
            (rng.random() * 2.0 - 1.0) * (math.sin(math.pi * (i / n)) ** 1.4)
            for i in range(n)
        ]
        filtered = _cap_wav_peak_dbfs(_lowpass_warmth_filter(raw, 2800.0, SR), -18.0)
        _write_stereo_wav(awhoosh_p, filtered, filtered)

    # 4. soft_keys.wav (~160ms muffled key-tap cluster, peak <= -18 dBFS)
    keys_p = sfx_dir / "soft_keys.wav"
    if _needs_build(keys_p, 600):
        n = int(0.16 * SR)
        samples = [0.0] * n
        for tap_t in (0.0, 0.045, 0.095):
            idx0 = int(tap_t * SR)
            for j in range(int(0.03 * SR)):
                if idx0 + j < n:
                    tj = j / SR
                    samples[idx0 + j] += math.sin(two_pi * 720.0 * tj) * math.exp(-140.0 * tj) * 0.35
        samples = _cap_wav_peak_dbfs(_lowpass_warmth_filter(samples, 4000.0, SR), -18.0)
        _write_stereo_wav(keys_p, samples, samples)

    # 5. alert_chime.wav (~220ms quiet muted pulse, peak <= -18 dBFS)
    chime_p = sfx_dir / "alert_chime.wav"
    if _needs_build(chime_p, 800):
        n = int(0.22 * SR)
        samples = [
            (math.sin(two_pi * 660.0 * (i / SR)) * 0.6 + math.sin(two_pi * 990.0 * (i / SR)) * 0.3)
            * math.exp(-14.0 * (i / SR)) * min(1.0, (i / SR) / 0.006)
            for i in range(n)
        ]
        samples = _cap_wav_peak_dbfs(_lowpass_warmth_filter(samples, 4200.0, SR), -18.0)
        _write_stereo_wav(chime_p, samples, samples)

    # 6. tension_riser.wav (1.2s filtered swell, peak <= -18 dBFS)
    riser_p = sfx_dir / "tension_riser.wav"
    if _needs_build(riser_p, 2000):
        synthesize_tension_riser(riser_p, max_dbfs=-18.0)

    return {
        "soft_thud": thud_p,
        "wood_tick": wtick_p,
        "airy_whoosh": awhoosh_p,
        "soft_keys": keys_p,
        "alert_chime": chime_p,
        "tension_riser": riser_p,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    bgm = ensure_bgm_loops(root / "assets" / "bgm")
    sfx = ensure_sfx_pack(root / "assets" / "sfx")
    print("BGM:", [p.name for p in bgm])
    print("SFX:", {k: p.name for k, p in sfx.items()})
