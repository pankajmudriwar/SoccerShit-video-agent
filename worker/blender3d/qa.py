"""Automated QA gate and contact-sheet generator for rendered Blender 3D MP4s."""

from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageStat

from worker.blender3d.compositor import resolve_font


def probe_video_streams(mp4_path: Path) -> Dict[str, Any]:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,nb_frames,sample_rate,channels",
            "-show_entries",
            "format=duration,size",
            "-of",
            "json",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {mp4_path}: {res.stderr[-300:]}")
    data = json.loads(res.stdout)
    streams = data.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}
    fps_val = 0.0
    if v_stream and v_stream.get("r_frame_rate"):
        num, _, den = str(v_stream["r_frame_rate"]).partition("/")
        fps_val = float(num) / max(1.0, float(den or 1.0))
    return {
        "duration_sec": round(float(fmt.get("duration", 0.0)), 3),
        "size_bytes": int(fmt.get("size", 0)),
        "video": {
            "codec": v_stream.get("codec_name") if v_stream else None,
            "width": int(v_stream.get("width", 0)) if v_stream else 0,
            "height": int(v_stream.get("height", 0)) if v_stream else 0,
            "pix_fmt": v_stream.get("pix_fmt") if v_stream else None,
            "fps": round(fps_val, 3),
        },
        "audio": {
            "present": a_stream is not None,
            "codec": a_stream.get("codec_name") if a_stream else None,
            "sample_rate": int(a_stream.get("sample_rate", 0)) if a_stream else 0,
            "channels": int(a_stream.get("channels", 0)) if a_stream else 0,
        },
    }


def measure_audio_loudness(mp4_path: Path) -> Dict[str, float]:
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=45,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr or "", re.DOTALL)
    if not m:
        return {"lufs": -99.0, "true_peak_db": -99.0}
    data = json.loads(m.group(0))
    return {
        "lufs": round(float(data.get("input_i", -99.0)), 2),
        "true_peak_db": round(float(data.get("input_tp", -99.0)), 2),
    }


def _extract_frame(mp4_path: Path, t_sec: float, dest: Path) -> Image.Image:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{max(0.0, t_sec):.3f}",
            "-i",
            str(mp4_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(dest),
        ],
        check=True,
        capture_output=True,
        timeout=20,
    )
    return Image.open(dest).convert("RGB")


def generate_contact_sheet(
    mp4_path: Path,
    duration_sec: float,
    out_png: Path,
    cols: int = 4,
    rows: int = 3,
    shot_labels: Optional[List[Tuple[float, float, str]]] = None,
) -> Path:
    """Create a labeled contact sheet image spanning the entire rendered MP4."""
    count = cols * rows
    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    font = resolve_font(22, bold=True, latin=True)

    with tempfile.TemporaryDirectory(prefix="b3d_cs_") as td:
        tmp = Path(td)
        imgs: List[Tuple[float, Image.Image]] = []
        for i in range(count):
            t = duration_sec * (i + 0.5) / float(count)
            t = min(max(0.05, t), max(0.05, duration_sec - 0.08))
            im = _extract_frame(mp4_path, t, tmp / f"f_{i}.png")
            imgs.append((t, im))

        fw, fh = imgs[0][1].size
        thumb_w = 360
        thumb_h = max(120, int(round(thumb_w * fh / float(fw))))
        pad = 12
        sheet = Image.new("RGB", (cols * thumb_w + (cols + 1) * pad, rows * thumb_h + (rows + 1) * pad), (18, 22, 28))
        draw = ImageDraw.Draw(sheet)

        for idx, (t, im) in enumerate(imgs):
            r = idx // cols
            c = idx % cols
            x0 = pad + c * (thumb_w + pad)
            y0 = pad + r * (thumb_h + pad)
            thumb = im.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (x0, y0))
            label = f"{t:05.2f}s"
            if shot_labels:
                for s0, s1, name in shot_labels:
                    if s0 <= t <= s1:
                        label = f"{t:04.1f}s · {name}"
                        break
            tb = draw.textbbox((0, 0), label, font=font)
            draw.rounded_rectangle((x0 + 8, y0 + 8, x0 + (tb[2] - tb[0]) + 24, y0 + (tb[3] - tb[1]) + 20), radius=8, fill=(12, 16, 22))
            draw.text((x0 + 16, y0 + 12), label, font=font, fill=(248, 250, 252))

        sheet.save(out_png)
    return out_png


def run_qa_gate(
    mp4_path: Path,
    manifest: Dict[str, Any],
    expected_width: int,
    expected_height: int,
    expected_fps: int,
    expected_duration_range: Tuple[float, float] = (3.0, 90.0),
    report_path: Optional[Path] = None,
    contact_sheet_path: Optional[Path] = None,
    bgm_wav_path: Optional[Path] = None,
    max_size_mb: float = 45.0,
) -> Dict[str, Any]:
    """Run automated visual, audio, motion, framing, size, BGM RMS, and clearance QA checks."""
    mp4_path = Path(mp4_path).resolve()
    checks: Dict[str, Dict[str, Any]] = {}

    # 1. Stream & container check (+ file size budget)
    probe = probe_video_streams(mp4_path)
    dur = probe["duration_sec"]
    size_mb = round(probe["size_bytes"] / (1024.0 * 1024.0), 2)
    v = probe["video"]
    a = probe["audio"]
    stream_ok = (
        v["codec"] == "h264"
        and v["pix_fmt"] == "yuv420p"
        and v["width"] == expected_width
        and v["height"] == expected_height
        and abs(v["fps"] - expected_fps) <= 0.25
        and expected_duration_range[0] <= dur <= expected_duration_range[1]
        and size_mb <= max_size_mb
        and a["present"]
    )
    checks["container_streams"] = {"passed": stream_ok, "detail": {**probe, "size_mb": size_mb, "max_size_mb": max_size_mb}}

    # 2. Audio loudness check (true peak <= -1.0 dBFS) + BGM RMS > -45 dBFS
    loud = measure_audio_loudness(mp4_path)
    bgm_rms_dbfs: Optional[float] = None
    bgm_ok = True
    if bgm_wav_path is not None and Path(bgm_wav_path).is_file():
        from worker.blender3d.compositor import measure_wav_rms_dbfs

        bgm_rms_dbfs = measure_wav_rms_dbfs(Path(bgm_wav_path))
        bgm_ok = bgm_rms_dbfs > -45.0
    audio_ok = (-18.5 <= loud["lufs"] <= -10.5) and (loud["true_peak_db"] <= -1.0) and bgm_ok
    checks["audio_loudness"] = {
        "passed": audio_ok,
        "detail": {**loud, "bgm_rms_dbfs": bgm_rms_dbfs, "true_peak_limit_db": -1.0},
    }

    # 3. Frame integrity & motion variance check
    frame_stds: List[float] = []
    motion_diffs: List[float] = []
    with tempfile.TemporaryDirectory(prefix="b3d_qa_") as td:
        tmp = Path(td)
        sample_times = [dur * f for f in (0.08, 0.28, 0.48, 0.68, 0.88)]
        prev_im: Optional[Image.Image] = None
        for idx, t in enumerate(sample_times):
            im = _extract_frame(mp4_path, t, tmp / f"s_{idx}.png")
            stat = ImageStat.Stat(im)
            std_avg = sum(stat.stddev) / 3.0
            frame_stds.append(round(std_avg, 2))
            if prev_im is not None:
                diff = ImageChops.difference(im, prev_im)
                d_stat = ImageStat.Stat(diff)
                motion_diffs.append(round(sum(d_stat.mean) / 3.0, 2))
            prev_im = im

        # Also check intra-shot motion (two frames 0.6s apart inside mechanical motion or mid video)
        t_mid = max(0.2, min(dur - 0.8, dur * 0.60))
        im_a = _extract_frame(mp4_path, t_mid, tmp / "m_a.png")
        im_b = _extract_frame(mp4_path, t_mid + 0.6, tmp / "m_b.png")
        intra_diff = round(sum(ImageStat.Stat(ImageChops.difference(im_a, im_b)).mean) / 3.0, 2)

    visual_ok = all(s >= 10.0 for s in frame_stds)
    motion_ok = (max(motion_diffs, default=0.0) >= 2.0) and (intra_diff >= 0.45)
    checks["frame_integrity"] = {"passed": visual_ok, "detail": {"stddev_samples": frame_stds}}
    checks["motion_variance"] = {
        "passed": motion_ok,
        "detail": {"inter_sample_diffs": motion_diffs, "intra_shot_diff_0p6s": intra_diff},
    }

    # 4. Analytical pawl-to-ratchet clearance (zero clipping) check
    shot_clearances = {
        s["shot_id"]: float(s.get("min_clearance", 0.0)) for s in (manifest.get("shots") or [])
    }
    clip_ok = all(c >= 0.0005 for c in shot_clearances.values()) if shot_clearances else True
    checks["mechanical_clearance"] = {"passed": clip_ok, "detail": shot_clearances}

    # 5. Contact sheet generation for visual / Vision Critique QA
    cs_out = None
    if contact_sheet_path is not None:
        shot_labels = [
            (float(s["start_sec"]), float(s["start_sec"]) + float(s["duration_sec"]), s["shot_id"])
            for s in (manifest.get("shots") or [])
        ]
        cs_out = str(generate_contact_sheet(mp4_path, dur, contact_sheet_path, shot_labels=shot_labels))

    tick_ts = manifest.get("tick_timestamps_sec")
    if tick_ts is None:
        tick_ts = [float(e["time_sec"]) for e in (manifest.get("sfx_events") or []) if e.get("sfx") == "ratchet_click"]

    overall = all(c["passed"] for c in checks.values())
    report = {
        "overall_passed": overall,
        "mp4_path": str(mp4_path),
        "contact_sheet_path": cs_out,
        "checks": checks,
        "summary": {
            "duration_sec": dur,
            "resolution": f"{v['width']}x{v['height']}",
            "fps": v["fps"],
            "size_mb": size_mb,
            "lufs": loud["lufs"],
            "true_peak_db": loud["true_peak_db"],
            "bgm_rms_dbfs": bgm_rms_dbfs,
            "engine": (manifest.get("render") or {}).get("engine"),
            "preset": (manifest.get("render") or {}).get("preset"),
            "render_elapsed_sec": manifest.get("elapsed_sec"),
            "avg_sec_per_frame": manifest.get("avg_sec_per_frame"),
            "blender_version": manifest.get("blender_version"),
            "sfx_count": len(manifest.get("sfx_events") or []),
            "ratchet_click_count": len(tick_ts),
        },
    }
    if report_path is not None:
        report_path = Path(report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
