"""2D Devanagari callout overlay compositor, frame-accurate metallic SFX mixer, and FFmpeg muxer.

Uses Pillow with verified HarfBuzz/`raqm` text shaping and Noto Sans Devanagari so Hindi
conjuncts, halants, and matras render cleanly without broken glyphs.
"""

from __future__ import annotations

import math
import random
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from worker.blender3d.schemas import CalloutSpec, CaptionCue, RenderJobSpec

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
FONT_CANDIDATES_REG = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]
LATIN_FALLBACK_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
LATIN_FALLBACK_REG = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

SR = 48000
RESTING_BGM_TARGET_DBFS = -24.0
AUDIO_MASTER_FILTER = "loudnorm=I=-14.0:TP=-2.0:LRA=9,alimiter=limit=0.794:attack=5:release=50:level=0"
AAC_ENCODE_AF = "apad,alimiter=limit=0.84:attack=5:release=50:level=0"
MAX_OUTPUT_SIZE_MB = 45.0

try:
    from worker.sfx_synth import measure_wav_rms_dbfs as _shared_measure_wav_rms_dbfs
except Exception:
    _shared_measure_wav_rms_dbfs = None


def resolve_font(size: int, bold: bool = True, latin: bool = False) -> ImageFont.FreeTypeFont:
    if latin:
        candidates = LATIN_FALLBACK_BOLD if bold else LATIN_FALLBACK_REG
    else:
        candidates = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REG
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size, layout_engine=ImageFont.Layout.RAQM)
    return ImageFont.load_default()


def _hex_to_rgba(hex_str: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    h = hex_str.lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)
    if len(h) == 8:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
    return (217, 119, 6, alpha)


def _interpolate_anchor(
    shot_meta: Dict[str, Any],
    anchor_key: Optional[str],
    t_sec: float,
    fallback_xy: Tuple[float, float],
) -> Tuple[float, float]:
    if not anchor_key:
        return fallback_xy
    times: List[float] = shot_meta.get("anchor_times") or []
    pts: List[List[float]] = (shot_meta.get("anchors") or {}).get(anchor_key) or []
    if not times or not pts or len(times) != len(pts):
        return fallback_xy
    if t_sec <= times[0]:
        p = pts[0]
        return (p[0], p[1]) if (0.0 <= p[0] <= 1.0 and 0.0 <= p[1] <= 1.0) else fallback_xy
    if t_sec >= times[-1]:
        p = pts[-1]
        return (p[0], p[1]) if (0.0 <= p[0] <= 1.0 and 0.0 <= p[1] <= 1.0) else fallback_xy
    for i in range(len(times) - 1):
        t0, t1 = times[i], times[i + 1]
        if t0 <= t_sec <= t1:
            alpha = (t_sec - t0) / max(1e-5, t1 - t0)
            p0, p1 = pts[i], pts[i + 1]
            x = p0[0] + (p1[0] - p0[0]) * alpha
            y = p0[1] + (p1[1] - p0[1]) * alpha
            if -0.05 <= x <= 1.05 and -0.05 <= y <= 1.05:
                return (max(0.03, min(0.97, x)), max(0.06, min(0.92, y)))
            return fallback_xy
    return fallback_xy


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), cand, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _draw_rounded_pill(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    radius: int,
    fill: Tuple[int, int, int, int],
    outline: Optional[Tuple[int, int, int, int]] = None,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def render_overlay_frame(
    size: Tuple[int, int],
    t_sec: float,
    spec: RenderJobSpec,
    shot_meta: Dict[str, Any],
    shot_spec_callouts: List[CalloutSpec],
    shot_title_badge: str,
    active_caption: Optional[CaptionCue],
) -> Image.Image:
    """Render a full-resolution transparent RGBA overlay for one frame."""
    w, h = size
    scale = min(w / 1080.0, h / 1920.0) if w < h else min(w / 1920.0, h / 1080.0)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    f_badge = resolve_font(max(22, int(31 * scale)), bold=True)
    f_label = resolve_font(max(20, int(30 * scale)), bold=True)
    f_sub = resolve_font(max(16, int(21 * scale)), bold=False)
    f_cap = resolve_font(max(26, int(44 * scale)), bold=True)
    f_wm = resolve_font(max(14, int(19 * scale)), bold=True, latin=True)

    # 1. Top title / phase badge pill (subtle high-craft dark slate over warm studio)
    badge_text = (active_caption.phase_badge if active_caption and active_caption.phase_badge else shot_title_badge).strip()
    if badge_text:
        accent_rgba = _hex_to_rgba(active_caption.accent_hex if active_caption else "#0EA5A4", 255)
        tb = draw.textbbox((0, 0), badge_text, font=f_badge)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pad_x, pad_y = int(30 * scale), int(15 * scale)
        dot_gap = int(26 * scale)
        box_w = tw + pad_x * 2 + dot_gap
        box_h = th + pad_y * 2 + int(6 * scale)
        bx0 = (w - box_w) // 2
        by0 = int(h * 0.055)
        # Soft drop shadow
        _draw_rounded_pill(draw, (bx0 + 3, by0 + 5, bx0 + box_w + 3, by0 + box_h + 5), radius=box_h // 2, fill=(20, 24, 31, 65))
        _draw_rounded_pill(
            draw,
            (bx0, by0, bx0 + box_w, by0 + box_h),
            radius=box_h // 2,
            fill=(18, 24, 32, 228),
            outline=(accent_rgba[0], accent_rgba[1], accent_rgba[2], 190),
            width=max(2, int(2.5 * scale)),
        )
        dot_r = int(7 * scale)
        dot_cx = bx0 + pad_x + dot_r
        dot_cy = by0 + box_h // 2
        draw.ellipse((dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r), fill=accent_rgba)
        draw.text((bx0 + pad_x + dot_gap, by0 + pad_y - tb[1] + int(2 * scale)), badge_text, font=f_badge, fill=(248, 250, 252, 255))

    # 2. Pinned 3D-to-2D Devanagari mechanical callout pills with leader lines
    for co in shot_spec_callouts:
        if not (co.start_sec <= t_sec <= co.end_sec):
            continue
        fade_in = _ease_out_cubic((t_sec - co.start_sec) / 0.28)
        fade_out = _ease_out_cubic((co.end_sec - t_sec) / 0.22)
        alpha_f = min(fade_in, fade_out)
        if alpha_f <= 0.02:
            continue
        alpha = int(255 * alpha_f)
        accent = _hex_to_rgba(co.accent_hex, alpha)

        ax_n, ay_n = _interpolate_anchor(shot_meta, co.anchor_key, t_sec, co.fallback_xy)
        ax, ay = int(ax_n * w), int(ay_n * h)
        lx, ly = int(co.label_xy[0] * w), int(co.label_xy[1] * h)
        # Subtle upward slide-in
        ly += int((1.0 - fade_in) * 18 * scale)

        tb_main = draw.textbbox((0, 0), co.text, font=f_label)
        mw, mh = tb_main[2] - tb_main[0], tb_main[3] - tb_main[1]
        sw, sh = 0, 0
        tb_sub = None
        if co.subtext:
            tb_sub = draw.textbbox((0, 0), co.subtext, font=f_sub)
            sw, sh = tb_sub[2] - tb_sub[0], tb_sub[3] - tb_sub[1]

        pad_x, pad_y = int(22 * scale), int(12 * scale)
        inner_gap = int(5 * scale) if co.subtext else 0
        pill_w = max(mw, sw) + pad_x * 2 + int(10 * scale)
        pill_h = mh + sh + inner_gap + pad_y * 2 + int(4 * scale)

        px0 = max(int(w * 0.04), min(w - pill_w - int(w * 0.04), lx - pill_w // 2))
        py0 = max(int(h * 0.13), min(int(h * 0.72) - pill_h, ly - pill_h // 2))
        px1, py1 = px0 + pill_w, py0 + pill_h

        # Connect pill edge nearest the 3D anchor with a crisp elbow leader line
        cx, cy = (px0 + px1) // 2, (py0 + py1) // 2
        if ay > py1:
            start_pt = (cx, py1)
        elif ay < py0:
            start_pt = (cx, py0)
        elif ax > px1:
            start_pt = (px1, cy)
        else:
            start_pt = (px0, cy)

        # Halo + crisp leader line + target ring on 3D part
        draw.line([start_pt, (ax, ay)], fill=(255, 255, 255, int(190 * alpha_f)), width=max(4, int(6 * scale)))
        draw.line([start_pt, (ax, ay)], fill=accent, width=max(2, int(3.2 * scale)))
        r_outer = int(11 * scale)
        r_inner = int(5 * scale)
        draw.ellipse((ax - r_outer, ay - r_outer, ax + r_outer, ay + r_outer), outline=(255, 255, 255, alpha), width=max(2, int(3 * scale)))
        draw.ellipse((ax - r_inner, ay - r_inner, ax + r_inner, ay + r_inner), fill=accent)

        # Pill shadow + dark glass body + left accent bar
        _draw_rounded_pill(draw, (px0 + 2, py0 + 4, px1 + 2, py1 + 4), radius=int(16 * scale), fill=(15, 20, 28, int(65 * alpha_f)))
        _draw_rounded_pill(
            draw,
            (px0, py0, px1, py1),
            radius=int(16 * scale),
            fill=(18, 24, 32, int(232 * alpha_f)),
            outline=(accent[0], accent[1], accent[2], int(215 * alpha_f)),
            width=max(2, int(2.2 * scale)),
        )
        bar_w = int(6 * scale)
        draw.rounded_rectangle((px0 + int(6 * scale), py0 + int(10 * scale), px0 + int(6 * scale) + bar_w, py1 - int(10 * scale)), radius=3, fill=accent)
        tx = px0 + pad_x + int(8 * scale)
        ty = py0 + pad_y - tb_main[1]
        draw.text((tx, ty), co.text, font=f_label, fill=(255, 255, 255, alpha))
        if co.subtext and tb_sub is not None:
            draw.text((tx, py0 + pad_y + mh + inner_gap - tb_sub[1] + int(2 * scale)), co.subtext, font=f_sub, fill=(210, 222, 232, int(235 * alpha_f)))

    # 3. Synced bottom Hindi caption card
    if active_caption is not None:
        fade_in = _ease_out_cubic((t_sec - active_caption.start_sec) / 0.18)
        fade_out = _ease_out_cubic((active_caption.end_sec - t_sec) / 0.16)
        alpha_f = min(fade_in, fade_out)
        if alpha_f > 0.02:
            alpha = int(255 * alpha_f)
            accent = _hex_to_rgba(active_caption.accent_hex, alpha)
            max_txt_w = int(w * 0.80)
            lines = _wrap_text(draw, active_caption.text, f_cap, max_txt_w)
            line_h = int(58 * scale)
            total_h = len(lines) * line_h
            max_line_w = max((draw.textbbox((0, 0), ln, font=f_cap)[2] for ln in lines), default=120)
            pad_x, pad_y = int(34 * scale), int(22 * scale)
            cw = max_line_w + pad_x * 2
            ch = total_h + pad_y * 2
            cx0 = (w - cw) // 2
            cy0 = int(h * 0.805) - ch // 2 + int((1.0 - fade_in) * 14 * scale)
            cy0 = max(int(h * 0.68), min(int(h * 0.91) - ch, cy0))

            _draw_rounded_pill(draw, (cx0 + 3, cy0 + 6, cx0 + cw + 3, cy0 + ch + 6), radius=int(24 * scale), fill=(10, 14, 20, int(90 * alpha_f)))
            _draw_rounded_pill(
                draw,
                (cx0, cy0, cx0 + cw, cy0 + ch),
                radius=int(24 * scale),
                fill=(15, 20, 28, int(236 * alpha_f)),
                outline=(255, 255, 255, int(42 * alpha_f)),
                width=max(1, int(2 * scale)),
            )
            # Crisp bottom accent bar inside caption card
            bar_pad = int(42 * scale)
            draw.rounded_rectangle(
                (cx0 + bar_pad, cy0 + ch - int(8 * scale), cx0 + cw - bar_pad, cy0 + ch - int(3 * scale)),
                radius=3,
                fill=accent,
            )
            for idx, ln in enumerate(lines):
                lb = draw.textbbox((0, 0), ln, font=f_cap)
                lw = lb[2] - lb[0]
                lx = cx0 + (cw - lw) // 2
                ly = cy0 + pad_y + idx * line_h - int(2 * scale)
                draw.text((lx, ly), ln, font=f_cap, fill=(250, 252, 255, alpha))

    # 4. Subtle private-review watermark (Phase 1 safety, readable on light or dark studio backdrops)
    if spec.watermark_text:
        wb = draw.textbbox((0, 0), spec.watermark_text, font=f_wm)
        ww, wh = wb[2] - wb[0], wb[3] - wb[1]
        wx = w - ww - int(28 * scale)
        wy = h - wh - int(26 * scale)
        draw.text((wx + 1, wy + 1), spec.watermark_text, font=f_wm, fill=(10, 14, 20, 145))
        draw.text((wx, wy), spec.watermark_text, font=f_wm, fill=(220, 228, 238, 175))

    return overlay


def measure_wav_rms_dbfs(wav_path: Path) -> float:
    """Compute stereo RMS level in dBFS for a 16-bit PCM WAV file.

    Reuses `worker.sfx_synth.measure_wav_rms_dbfs` when available, with a pure-stdlib
    fallback so the module stays self-contained in minimal environments.
    """
    if _shared_measure_wav_rms_dbfs is not None:
        return float(_shared_measure_wav_rms_dbfs(wav_path))
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    n = len(raw) // 2
    if n <= 0:
        return -120.0
    samples = struct.unpack(f"<{n}h", raw)
    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / float(n)
    return round(20.0 * math.log10(max(math.sqrt(mean_sq), 1e-9)), 2)


def level_wav_to_rms_dbfs(
    wav_path: Path,
    target_rms_dbfs: float = RESTING_BGM_TARGET_DBFS,
    peak_ceiling: float = 0.95,
) -> float:
    """Scale a 16-bit PCM WAV file in place so its RMS sits at `target_rms_dbfs`."""
    cur_rms = measure_wav_rms_dbfs(wav_path)
    if cur_rms <= -100.0:
        return cur_rms
    gain_lin = 10.0 ** ((target_rms_dbfs - cur_rms) / 20.0)
    with wave.open(str(wav_path), "rb") as wf:
        params = wf.getparams()
        raw = wf.readframes(wf.getnframes())
    n = len(raw) // 2
    if n <= 0:
        return cur_rms
    samples = struct.unpack(f"<{n}h", raw)
    ceiling_i16 = int(round(max(0.1, min(0.99, peak_ceiling)) * 32767.0))
    scaled = [max(-ceiling_i16, min(ceiling_i16, int(round(s * gain_lin)))) for s in samples]
    with wave.open(str(wav_path), "wb") as wf:
        wf.setparams(params)
        wf.writeframes(struct.pack(f"<{n}h", *scaled))
    return measure_wav_rms_dbfs(wav_path)


def _write_stereo_wav(path: Path, left: List[float], right: List[float], sr: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(left), len(right))
    buf = bytearray(n * 4)
    for i in range(n):
        lv = max(-0.96, min(0.96, left[i]))
        rv = max(-0.96, min(0.96, right[i]))
        struct.pack_into("<hh", buf, i * 4, int(lv * 32767), int(rv * 32767))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))
    return path


def _add_ratchet_click(buf_l: List[float], buf_r: List[float], idx0: int, gain: float, pitch_jitter: float) -> None:
    """Synthesize a crisp metallic bicycle freewheel pawl snap click (~18ms)."""
    dur_n = int(SR * 0.022)
    rng = random.Random(idx0)
    f1 = 3650.0 * pitch_jitter
    f2 = 5920.0 * pitch_jitter
    f3 = 1880.0 * pitch_jitter
    for i in range(dur_n):
        pos = idx0 + i
        if pos >= len(buf_l):
            break
        t = i / float(SR)
        env = math.exp(-t * 210.0)
        transient = (rng.uniform(-1.0, 1.0) * math.exp(-t * 900.0)) * 0.45
        ring = (
            0.50 * math.sin(2.0 * math.pi * f1 * t)
            + 0.30 * math.sin(2.0 * math.pi * f2 * t)
            + 0.25 * math.sin(2.0 * math.pi * f3 * t)
        ) * env
        val = (transient + ring) * gain
        buf_l[pos] += val * 0.96
        buf_r[pos] += val * 1.0


def _add_clunk(buf_l: List[float], buf_r: List[float], idx0: int, gain: float) -> None:
    dur_n = int(SR * 0.14)
    for i in range(dur_n):
        pos = idx0 + i
        if pos >= len(buf_l):
            break
        t = i / float(SR)
        val = (
            0.65 * math.sin(2.0 * math.pi * (165.0 - 55.0 * t) * t) * math.exp(-t * 32.0)
            + 0.35 * math.sin(2.0 * math.pi * 620.0 * t) * math.exp(-t * 75.0)
        ) * gain
        buf_l[pos] += val
        buf_r[pos] += val


def _add_whoosh(buf_l: List[float], buf_r: List[float], idx0: int, gain: float) -> None:
    dur_n = int(SR * 0.28)
    rng = random.Random(idx0 + 7)
    y = 0.0
    for i in range(dur_n):
        pos = idx0 + i
        if pos >= len(buf_l):
            break
        u = i / float(dur_n)
        env = math.sin(math.pi * u) ** 1.6
        n = rng.uniform(-1.0, 1.0)
        # Simple sweeping lowpass noise
        alpha = 0.04 + 0.14 * math.sin(math.pi * u)
        y = y + alpha * (n - y)
        val = y * env * gain * 1.6
        buf_l[pos] += val * (1.0 - 0.15 * u)
        buf_r[pos] += val * (0.85 + 0.15 * u)


def _add_pop(buf_l: List[float], buf_r: List[float], idx0: int, gain: float) -> None:
    dur_n = int(SR * 0.085)
    for i in range(dur_n):
        pos = idx0 + i
        if pos >= len(buf_l):
            break
        t = i / float(SR)
        val = math.sin(2.0 * math.pi * (460.0 + 380.0 * t * 4.0) * t) * math.exp(-t * 55.0) * gain
        buf_l[pos] += val
        buf_r[pos] += val


def _add_thump(buf_l: List[float], buf_r: List[float], idx0: int, gain: float) -> None:
    dur_n = int(SR * 0.30)
    for i in range(dur_n):
        pos = idx0 + i
        if pos >= len(buf_l):
            break
        t = i / float(SR)
        val = math.sin(2.0 * math.pi * (88.0 - 34.0 * t) * t) * math.exp(-t * 14.0) * gain
        buf_l[pos] += val
        buf_r[pos] += val


def synthesize_sfx_track(
    out_wav: Path,
    duration_sec: float,
    sfx_events: List[Dict[str, Any]],
) -> Path:
    """Synthesize frame-accurate stereo SFX track from manifest events."""
    n = max(1, int(round(duration_sec * SR)))
    left = [0.0] * n
    right = [0.0] * n
    rng = random.Random(42)

    for ev in sfx_events:
        kind = str(ev.get("sfx", ""))
        t_sec = float(ev.get("time_sec", 0.0))
        if t_sec < 0.0 or t_sec >= duration_sec:
            continue
        gain_db = float(ev.get("gain_db", -12.0))
        gain = 10.0 ** (max(-36.0, min(0.0, gain_db)) / 20.0)
        idx0 = int(round(t_sec * SR))
        if kind == "ratchet_click":
            _add_ratchet_click(left, right, idx0, gain=gain * 0.95, pitch_jitter=rng.uniform(0.96, 1.04))
        elif kind == "engagement_clunk":
            _add_clunk(left, right, idx0, gain=gain * 0.85)
        elif kind == "whoosh_soft":
            _add_whoosh(left, right, idx0, gain=gain * 0.75)
        elif kind == "stat_pop":
            _add_pop(left, right, idx0, gain=gain * 0.55)
        elif kind == "hook_thump":
            _add_thump(left, right, idx0, gain=gain * 0.80)

    return _write_stereo_wav(out_wav, left, right, sr=SR)


def synthesize_warm_ambient_bed(out_wav: Path, duration_sec: float, gain_db: float = -21.0) -> Path:
    """Synthesize a calm, low-fatigue warm studio explainer pad bed (zero copyright)."""
    n = max(1, int(round(duration_sec * SR)))
    left = [0.0] * n
    right = [0.0] * n
    gain = 10.0 ** (gain_db / 20.0)
    # Warm minimal major-7th chord progression cycling every 6 seconds
    chords = [
        (130.81, 164.81, 196.00, 246.94),  # Cmaj7
        (110.00, 130.81, 164.81, 196.00),  # Am7
        (146.83, 174.61, 220.00, 261.63),  # Dm7
        (98.00, 146.83, 196.00, 246.94),   # G6
    ]
    chord_len = 6.0
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / float(SR)
        c_idx = int(t / chord_len) % len(chords)
        c_local = (t % chord_len) / chord_len
        env = math.sin(math.pi * max(0.0, min(1.0, c_local))) ** 0.45
        # Global fade in / out
        g_fade = min(1.0, t / 0.8) * min(1.0, (duration_sec - t) / 1.2)
        freqs = chords[c_idx]
        s_l = 0.0
        s_r = 0.0
        for fi, f in enumerate(freqs):
            det = 1.0 + (0.002 if fi % 2 == 0 else -0.002)
            w_l = math.sin(two_pi * f * t) + 0.14 * math.sin(two_pi * f * 2.0 * t)
            w_r = math.sin(two_pi * f * det * t) + 0.14 * math.sin(two_pi * f * 2.0 * t)
            s_l += w_l * (0.24 / len(freqs))
            s_r += w_r * (0.24 / len(freqs))
        # Subtle pulse rhythm on eighth notes (100 BPM)
        beat = (t * (100.0 / 60.0)) % 1.0
        pulse = 0.10 * math.exp(-5.0 * beat) * math.sin(two_pi * freqs[0] * 0.5 * t)
        amp = env * g_fade * gain * 2.2
        left[i] = (s_l + pulse) * amp
        right[i] = (s_r + pulse) * amp

    return _write_stereo_wav(out_wav, left, right, sr=SR)


def _find_active_caption(captions: List[CaptionCue], t_sec: float) -> Optional[CaptionCue]:
    for cue in captions:
        if cue.start_sec <= t_sec <= cue.end_sec:
            return cue
    return None


def _find_shot_for_frame(manifest_shots: List[Dict[str, Any]], global_idx_1: int) -> Tuple[int, Dict[str, Any]]:
    for idx, sm in enumerate(manifest_shots):
        if int(sm["start_frame"]) <= global_idx_1 <= int(sm["end_frame"]):
            return idx, sm
    return len(manifest_shots) - 1, manifest_shots[-1]


def composite_and_mux(
    spec: RenderJobSpec,
    frames_dir: Path,
    manifest: Dict[str, Any],
    output_mp4: Path,
    work_dir: Path,
    narration_audio: Optional[Path] = None,
    crf: int = 19,
) -> Path:
    """Composite crisp 1080p Devanagari overlays onto 3D frames, mix audio, and mux final MP4."""
    work_dir = Path(work_dir).resolve()
    comp_dir = work_dir / "composited"
    comp_dir.mkdir(parents=True, exist_ok=True)
    output_mp4 = Path(output_mp4).resolve()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    target_size = (spec.width, spec.height)
    frame_files: List[str] = manifest["frame_files"]
    manifest_shots: List[Dict[str, Any]] = manifest["shots"]
    duration_sec = float(manifest.get("total_duration_sec", spec.total_duration_sec))

    # Pre-denoise the 3D base plate cleanly via FFmpeg hqdn3d when upscaled from CPU low-sample Cycles
    denoised_dir = work_dir / "denoised_3d"
    denoised_dir.mkdir(parents=True, exist_ok=True)
    first_im = Image.open(frames_dir / frame_files[0])
    needs_denoise = first_im.size != target_size
    source_dir = frames_dir
    if needs_denoise:
        dn_cmd = [
            "ffmpeg",
            "-y",
            "-framerate",
            str(spec.fps),
            "-i",
            str(frames_dir / "frame_%05d.png"),
            "-vf",
            f"hqdn3d=2.6:2.2:6.5:5.5,scale={spec.width}:{spec.height}:flags=lanczos",
            "-start_number",
            "1",
            str(denoised_dir / "frame_%05d.png"),
        ]
        dn_res = subprocess.run(dn_cmd, capture_output=True, text=True, timeout=180)
        if dn_res.returncode == 0 and (denoised_dir / "frame_00001.png").is_file():
            source_dir = denoised_dir

    for i, rel in enumerate(frame_files):
        g_idx = i + 1
        t_sec = i / float(spec.fps)
        shot_idx, shot_meta = _find_shot_for_frame(manifest_shots, g_idx)
        shot_spec = spec.shots[min(shot_idx, len(spec.shots) - 1)]
        active_cap = _find_active_caption(spec.captions, t_sec)

        base = Image.open(source_dir / rel).convert("RGBA")
        if base.size != target_size:
            base = base.resize(target_size, Image.Resampling.LANCZOS)

        ov = render_overlay_frame(
            size=target_size,
            t_sec=t_sec,
            spec=spec,
            shot_meta=shot_meta,
            shot_spec_callouts=shot_spec.callouts,
            shot_title_badge=shot_spec.title_badge,
            active_caption=active_cap,
        )
        merged = Image.alpha_composite(base, ov).convert("RGB")
        merged.save(comp_dir / f"comp_{g_idx:05d}.png", compress_level=2)

    # Audio layers: SFX (always) + warm ambient bed leveled to -24.0 dBFS (optional) + voiceover narration (optional)
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    sfx_wav = synthesize_sfx_track(audio_dir / "sfx.wav", duration_sec, manifest.get("sfx_events") or [])
    a_inputs: List[str] = []
    audio_labels: List[str] = []
    fc_parts: List[str] = []
    next_idx = 0

    a_inputs.extend(["-i", str(sfx_wav)])
    fc_parts.append(f"[{next_idx}:a]aresample=48000,volume=1.0[sfx]")
    audio_labels.append("[sfx]")
    next_idx += 1

    if spec.bgm_enabled:
        bgm_wav = synthesize_warm_ambient_bed(
            audio_dir / "bgm.wav",
            duration_sec,
            gain_db=RESTING_BGM_TARGET_DBFS,
        )
        level_wav_to_rms_dbfs(bgm_wav, target_rms_dbfs=RESTING_BGM_TARGET_DBFS)
        a_inputs.extend(["-i", str(bgm_wav)])
        fc_parts.append(f"[{next_idx}:a]aresample=48000,volume=1.0[bgm]")
        audio_labels.append("[bgm]")
        next_idx += 1

    has_narration = narration_audio is not None and Path(narration_audio).is_file()
    if has_narration:
        a_inputs.extend(["-i", str(narration_audio)])
        fc_parts.append(f"[{next_idx}:a]aresample=48000,apad=whole_dur={duration_sec:.3f},volume=1.25[vo]")
        audio_labels.append("[vo]")
        next_idx += 1

    amix_in = "".join(audio_labels)
    if has_narration and spec.bgm_enabled:
        # Gentle duck during narration while keeping BGM stem audible above -45 dBFS
        fc_parts = [p.replace("volume=1.0[bgm]", "volume=0.70[bgm]") for p in fc_parts]
    fc_parts.append(
        f"{amix_in}amix=inputs={len(audio_labels)}:duration=first:normalize=0,"
        f"{AUDIO_MASTER_FILTER}[aout]"
    )

    master_pre_wav = audio_dir / "master_pre.wav"
    mix_cmd = [
        "ffmpeg",
        "-y",
        *a_inputs,
        "-filter_complex",
        ";".join(fc_parts),
        "-map",
        "[aout]",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        "-t",
        f"{duration_sec:.4f}",
        str(master_pre_wav),
    ]
    mix_res = subprocess.run(mix_cmd, capture_output=True, text=True, timeout=180)
    if mix_res.returncode != 0:
        raise RuntimeError(f"FFmpeg audio master mix failed:\n{mix_res.stderr[-1500:]}")

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(spec.fps),
        "-i",
        str(comp_dir / "comp_%05d.png"),
        "-i",
        str(master_pre_wav),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        str(crf),
        "-af",
        AAC_ENCODE_AF,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-t",
        f"{duration_sec:.4f}",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg mux failed:\n{res.stderr[-1500:]}")

    size_mb = output_mp4.stat().st_size / (1024.0 * 1024.0) if output_mp4.exists() else 0.0
    if size_mb > MAX_OUTPUT_SIZE_MB:
        raise RuntimeError(
            f"Rendered MP4 size {size_mb:.2f} MB exceeds {MAX_OUTPUT_SIZE_MB:.1f} MB upload limit."
        )
    return output_mp4
