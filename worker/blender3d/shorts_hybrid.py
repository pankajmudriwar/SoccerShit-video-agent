"""Opt-in 9:16 Shorts router for `render_mode` in `("hybrid", "full_3d")`.

Only invoked from `worker/main.py` when `BLENDER3D_ENABLED=true` and `render_mode`
is explicitly `"hybrid"` or `"full_3d"`. The default `motion_graphics` Shorts pipeline
(`render_pipeline.py`, `scene_artist.py`, `thumbnail_designer.py`, `stage_shell.html`)
remains completely untouched.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from worker.blender3d.cache import compute_spec_hash
from worker.blender3d.compositor import (
    AAC_ENCODE_AF,
    AUDIO_MASTER_FILTER,
    MAX_OUTPUT_SIZE_MB,
    RESTING_BGM_TARGET_DBFS,
    composite_and_mux,
    level_wav_to_rms_dbfs,
    render_overlay_frame,
    synthesize_warm_ambient_bed,
)
from worker.blender3d.hybrid import (
    DEFAULT_BLENDER_QUALITY,
    DEFAULT_BLENDER_STYLE,
    DEFAULT_MAX_3D_SEC,
    BlenderClipManifest,
    BlenderFull3DFailure,
    BlenderQuality,
    BlenderStyle,
    RenderMode,
    build_cutaway_spec,
    encode_frames_to_muted_mp4,
    handle_shot_failure,
)
from worker.blender3d.schemas import (
    RENDER_PRESETS,
    RenderJobSpec,
    validate_job_spec,
)


def _derive_captions(
    narration: str,
    timestamps_data: Optional[Dict[str, Any]],
    total_duration_sec: float,
) -> List[Dict[str, Any]]:
    """Build bounded CaptionCue dicts aligned to word timestamps or sentence spans."""
    words = (timestamps_data or {}).get("words") if isinstance(timestamps_data, dict) else None
    cues: List[Dict[str, Any]] = []
    if isinstance(words, list) and words:
        chunk_size = 6
        for i in range(0, len(words), chunk_size):
            chunk = words[i : i + chunk_size]
            text = " ".join(str(w.get("w") or w.get("word") or "").strip() for w in chunk).strip()
            if not text:
                continue
            start = max(0.0, float(chunk[0].get("start", 0.0)))
            end = min(total_duration_sec, max(start + 0.35, float(chunk[-1].get("end", start + 1.0))))
            if end <= start:
                continue
            cues.append(
                {
                    "start_sec": round(start, 3),
                    "end_sec": round(end, 3),
                    "text": text[:150],
                    "phase_badge": "",
                    "accent_hex": "#0EA5A4",
                }
            )
            if len(cues) >= 50:
                break
        return cues

    sentences = [s.strip() for s in narration.replace("!", ".").replace("?", ".").split(".") if s.strip()]
    if not sentences:
        return []
    per = max(0.8, total_duration_sec / float(len(sentences)))
    cursor = 0.0
    for s in sentences[:50]:
        end = min(total_duration_sec, cursor + per)
        if end <= cursor:
            break
        cues.append(
            {
                "start_sec": round(cursor, 3),
                "end_sec": round(end, 3),
                "text": s[:150],
                "phase_badge": "",
                "accent_hex": "#0EA5A4",
            }
        )
        cursor = end
    return cues


def build_shorts_3d_spec(
    *,
    job_id: str,
    title: str,
    narration: str,
    total_duration_sec: float,
    style: BlenderStyle = DEFAULT_BLENDER_STYLE,
    quality: BlenderQuality = DEFAULT_BLENDER_QUALITY,
    timestamps_data: Optional[Dict[str, Any]] = None,
    watermark_text: str = "PRIVATE REVIEW · BLENDER3D",
) -> RenderJobSpec:
    """Build a valid 9:16 `RenderJobSpec` (`1080x1920 @ 24fps`) spanning up to 3 cohesive shots."""
    dur = max(6.0, min(60.0, round(float(total_duration_sec), 2)))
    preset_cfg = RENDER_PRESETS[quality]
    engine = preset_cfg["engine"]
    s1 = round(max(2.0, min(15.0, dur * 0.28)), 2)
    s2 = round(max(2.0, min(20.0, dur * 0.36)), 2)
    s3 = round(max(2.0, min(25.0, dur - s1 - s2)), 2)
    actual_total = round(s1 + s2 + s3, 2)
    safe_job_id = "".join(c if c.isalnum() or c in "_-" else "_" for c in f"b3d_{job_id[:24]}")[:60]
    clean_title = (title or "3D Technical Short").strip()[:100] or "3D Technical Short"
    badge = style.replace("_", " ").title()[:40]

    shots = [
        {
            "shot_id": "shot_01_reveal",
            "scene_family": "reveal_orbit",
            "duration_sec": s1,
            "assets": ["studio_backdrop", "bicycle_assembly"],
            "params": {"focus_part": "rear_drivetrain", "push_in_factor": 0.58, "crank_rotations": 0.75},
            "title_badge": badge,
        },
        {
            "shot_id": "shot_02_cutaway",
            "scene_family": "exploded_cutaway",
            "duration_sec": s2,
            "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
            "params": {"explode_distance": 0.14, "pawl_count": 4, "ratchet_teeth": 24},
            "title_badge": badge,
        },
        {
            "shot_id": "shot_03_motion",
            "scene_family": "mechanical_motion",
            "duration_sec": s3,
            "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
            "params": {"mode": "engage_then_coast", "pawl_count": 4, "ratchet_teeth": 24},
            "title_badge": badge,
        },
    ]

    return validate_job_spec(
        {
            "schema_version": "1.0.0",
            "job_id": safe_job_id,
            "title": clean_title,
            "language": "en",
            "aspect": "9:16",
            "width": 1080,
            "height": 1920,
            "fps": 24,
            "preset": quality,
            "engine": engine,
            "bgm_enabled": True,
            "bgm_volume_db": RESTING_BGM_TARGET_DBFS,
            "watermark_text": (watermark_text or "")[:55],
            "shots": shots,
            "captions": _derive_captions(narration, timestamps_data, actual_total),
            "provenance": {
                "author": "blender3d-phase2-shorts",
                "private_only": True,
                "public_upload": False,
                "license": "MIT / Repo-Internal",
                "notes": f"style={style};quality={quality}",
            },
        }
    )


def _mux_hybrid_short(
    *,
    muted_clip_mp4: Optional[Path],
    narration_wav: Path,
    work_dir: Path,
    out_mp4: Path,
    duration_sec: float,
    spec: RenderJobSpec,
) -> Path:
    """Composite a muted 3D cutaway (or clean slate fallback) with narration, -24 dBFS BGM, and safe-area captions."""
    audio_dir = work_dir / "hybrid_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    bgm_wav = synthesize_warm_ambient_bed(
        audio_dir / "bgm.wav",
        duration_sec=duration_sec,
        gain_db=RESTING_BGM_TARGET_DBFS,
    )
    level_wav_to_rms_dbfs(bgm_wav, target_rms_dbfs=RESTING_BGM_TARGET_DBFS)

    master_pre = audio_dir / "master_pre.wav"
    mix_cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(narration_wav),
        "-i",
        str(bgm_wav),
        "-filter_complex",
        f"[0:a]aresample=48000,apad=whole_dur={duration_sec:.3f},volume=1.15[vo];"
        f"[1:a]aresample=48000,volume=0.70[bgm];"
        f"[vo][bgm]amix=inputs=2:duration=first:normalize=0,{AUDIO_MASTER_FILTER}[aout]",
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
        str(master_pre),
    ]
    mix_res = subprocess.run(mix_cmd, capture_output=True, text=True, timeout=180)
    if mix_res.returncode != 0:
        raise RuntimeError(f"Hybrid short audio master mix failed:\n{mix_res.stderr[-1200:]}")

    # Render caption-safe overlay plate from the first caption / badge for crisp readability
    ov_path = work_dir / "hybrid_caption_safe_ov.png"
    first_cue = spec.captions[0] if spec.captions else None
    ov_img = render_overlay_frame(
        size=(1080, 1920),
        t_sec=0.5,
        spec=spec,
        shot_meta={"anchor_times": [], "anchors": {}},
        shot_spec_callouts=[],
        shot_title_badge=spec.shots[0].title_badge,
        active_caption=first_cue,
    )
    ov_img.save(ov_path)

    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if muted_clip_mp4 is not None and muted_clip_mp4.is_file():
        v_in = ["-stream_loop", "-1", "-i", str(muted_clip_mp4)]
    else:
        v_in = ["-f", "lavfi", "-i", f"color=c=#0F172A:s=1080x1920:r=24:d={duration_sec:.3f}"]

    mux_cmd = [
        "ffmpeg",
        "-y",
        *v_in,
        "-loop",
        "1",
        "-i",
        str(ov_path),
        "-i",
        str(master_pre),
        "-filter_complex",
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=24,format=yuv420p[bg];"
        "[bg][1:v]overlay=0:0:shortest=1,setsar=1,fps=24,format=yuv420p[vout]",
        "-map",
        "[vout]",
        "-map",
        "2:a:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-fps_mode",
        "cfr",
        "-r",
        "24",
        "-video_track_timescale",
        "12288",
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
        str(out_mp4),
    ]
    mux_res = subprocess.run(mux_cmd, capture_output=True, text=True, timeout=180)
    if mux_res.returncode != 0 or not out_mp4.is_file():
        raise RuntimeError(f"Hybrid short mux failed:\n{mux_res.stderr[-1200:]}")

    v_dur = _probe_stream_duration(out_mp4, "v:0")
    a_dur = _probe_stream_duration(out_mp4, "a:0")
    if v_dur is not None and a_dur is not None and abs(v_dur - a_dur) > 0.5:
        raise RuntimeError(
            f"Hybrid short A/V duration mismatch: video={v_dur:.3f}s audio={a_dur:.3f}s (delta={abs(v_dur - a_dur):.3f}s > 0.5s)"
        )

    size_mb = out_mp4.stat().st_size / (1024.0 * 1024.0)
    if size_mb > MAX_OUTPUT_SIZE_MB:
        raise RuntimeError(f"Hybrid short size {size_mb:.2f} MB exceeds {MAX_OUTPUT_SIZE_MB:.1f} MB limit.")
    return out_mp4


def _probe_stream_duration(media_path: Path, stream_selector: str) -> Optional[float]:
    """Return stream duration in seconds via ffprobe (`v:0` or `a:0`), or None if unavailable."""
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", stream_selector,
            "-show_entries", "stream=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0:
        return None
    raw = (res.stdout or "").strip()
    if not raw or raw.upper() == "N/A":
        return None
    try:
        return float(raw.splitlines()[0])
    except ValueError:
        return None


def _default_upload(sb: Any, job_id: str, mp4_path: Path, thumb_path: Optional[Path]) -> Tuple[str, str, Optional[str]]:
    video_storage_path = f"{job_id}/blender3d_short_9x16.mp4"
    with open(mp4_path, "rb") as vf:
        sb.storage.from_("job-exports").upload(
            path=video_storage_path,
            file=vf.read(),
            file_options={"content-type": "video/mp4", "upsert": "true"},
        )
    video_public_url = sb.storage.from_("job-exports").get_public_url(video_storage_path)

    thumb_public_url = None
    if thumb_path is not None and thumb_path.is_file():
        thumb_storage_path = f"{job_id}/blender3d_contact.png"
        with open(thumb_path, "rb") as tf:
            sb.storage.from_("job-exports").upload(
                path=thumb_storage_path,
                file=tf.read(),
                file_options={"content-type": "image/png", "upsert": "true"},
            )
        thumb_public_url = sb.storage.from_("job-exports").get_public_url(thumb_storage_path)
    return video_storage_path, video_public_url, thumb_public_url


def run_shorts_blender_job(
    *,
    sb: Any,
    job: Dict[str, Any],
    work_dir: Path,
    render_mode: RenderMode,
    style: BlenderStyle = DEFAULT_BLENDER_STYLE,
    quality: BlenderQuality = DEFAULT_BLENDER_QUALITY,
    max_3d_sec: int = DEFAULT_MAX_3D_SEC,
    render_fn: Optional[Callable[..., Tuple[Path, Dict[str, Any]]]] = None,
    composite_fn: Optional[Callable[..., Path]] = None,
    qa_fn: Optional[Callable[..., Dict[str, Any]]] = None,
    script_fn: Optional[Callable[[], Tuple[str, str]]] = None,
    tts_fn: Optional[Callable[[str, Path], Path]] = None,
    whisper_fn: Optional[Callable[[Path, Path, str], Dict[str, Any]]] = None,
    upload_fn: Optional[Callable[[Any, str, Path, Optional[Path]], Tuple[str, str, Optional[str]]]] = None,
    status_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Execute an opt-in 9:16 Short in `full_3d` or `hybrid` mode and mark `awaiting_review`."""
    if render_mode not in ("hybrid", "full_3d"):
        raise ValueError(f"Unsupported Shorts Blender mode: {render_mode!r}")

    job_id = str(job["id"])
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    sb_json = dict(job.get("storyboard_json") or {}) if isinstance(job.get("storyboard_json"), dict) else {}
    meta = dict(sb_json.get("meta") or {}) if isinstance(sb_json.get("meta"), dict) else {}
    retry_shot_id = str(meta.get("retry_3d_shot_id") or "").strip() or None

    if status_fn is None:
        from worker.config import update_job_status

        status_fn = update_job_status
    if render_fn is None:
        from worker.blender3d.render_worker import run_blender_job

        render_fn = run_blender_job
    if qa_fn is None:
        from worker.blender3d.qa import run_qa_gate

        qa_fn = run_qa_gate
    if upload_fn is None:
        upload_fn = _default_upload

    status_fn(
        sb,
        job_id,
        status="scripting",
        progress_percent=12,
        step_log=f"Preparing {render_mode} 3D Short script ({style}/{quality})...",
    )
    if script_fn is not None:
        title, narration = script_fn()
    else:
        from worker.config import get_channel_watermark, get_genai_client
        from worker.director_agent import pass1_generate_script
        from worker.ingest import ingest_job_source

        source_text = ingest_job_source(sb, job, work_dir)
        watermark = get_channel_watermark(job.get("watermark_text"))
        script = pass1_generate_script(
            get_genai_client(),
            source_text,
            (job.get("instructions") or "").strip(),
            watermark,
        )
        title = getattr(script, "title", None) or str(job.get("yt_title") or "3D Technical Short")
        narration = script.spoken_narration

    status_fn(
        sb,
        job_id,
        status="audio",
        progress_percent=28,
        step_log="Generating narration audio for 3D Short...",
        extra={"generated_script": narration},
    )
    if tts_fn is not None:
        narration_wav = tts_fn(narration, work_dir)
    else:
        from worker.director_agent import synthesize_and_clean_audio

        voice_preset = str(job.get("voice_preset") or meta.get("voice_preset") or "fenrir_investigative").strip()
        narration_wav = synthesize_and_clean_audio(narration, work_dir, voice_preset=voice_preset)

    ts_path = work_dir / "timestamps.json"
    if whisper_fn is not None:
        timestamps_data = whisper_fn(narration_wav, ts_path, narration)
    else:
        from worker.director_agent import extract_word_timestamps

        timestamps_data = extract_word_timestamps(narration_wav, ts_path, canonical_script=narration)

    est_dur = float(timestamps_data.get("duration_sec") or 0.0) if isinstance(timestamps_data, dict) else 0.0
    if est_dur <= 0.5:
        est_dur = max(12.0, min(45.0, len(narration.split()) / 2.4))

    spec = build_shorts_3d_spec(
        job_id=job_id,
        title=title,
        narration=narration,
        total_duration_sec=est_dur,
        style=style,
        quality=quality,
        timestamps_data=timestamps_data,
        watermark_text=str(job.get("watermark_text") or "PRIVATE REVIEW · BLENDER3D"),
    )

    shots_status: List[Dict[str, Any]] = []
    warnings: List[str] = []
    out_mp4 = work_dir / "blender3d_short_9x16.mp4"
    contact_sheet_png = work_dir / "contact_sheet.png"
    qa_report: Dict[str, Any] = {}

    if render_mode == "full_3d":
        status_fn(
            sb,
            job_id,
            status="rendering",
            progress_percent=52,
            step_log=f"Rendering full_3d Blender Short ({spec.total_frames} frames, {quality})...",
        )
        b_dir = work_dir / "blender_full"
        try:
            frames_dir, manifest = render_fn(
                spec,
                work_dir=b_dir,
                cache_dir=None if retry_shot_id else (work_dir.parent / "_b3d_cache"),
                allow_when_disabled=False,
            )
        except Exception as exc:
            failed_shot_id = retry_shot_id or spec.shots[0].shot_id
            raise BlenderFull3DFailure(failed_shot_id, str(exc)) from exc

        for s in spec.shots:
            spec_hash = compute_spec_hash(spec, blender_version=str(manifest.get("blender_version") or "runtime"))
            shots_status.append(
                BlenderClipManifest(
                    shot_id=s.shot_id,
                    path=str(frames_dir),
                    fps=spec.fps,
                    width=spec.width,
                    height=spec.height,
                    duration_sec=s.duration_sec,
                    frame_count=max(1, int(round(s.duration_sec * spec.fps))),
                    spec_hash=spec_hash,
                    fallback_used=False,
                    status="cached" if manifest.get("cache_hit") else "ok",
                ).model_dump(mode="json")
            )

        status_fn(
            sb,
            job_id,
            status="rendering",
            progress_percent=74,
            step_log="Compositing overlays, -24 dBFS BGM bed, and loudness-limited audio...",
        )
        mux_fn = composite_fn or composite_and_mux
        mux_fn(
            spec=spec,
            frames_dir=frames_dir,
            manifest=manifest,
            output_mp4=out_mp4,
            work_dir=work_dir / "comp",
            narration_audio=narration_wav,
        )
        qa_report = qa_fn(
            mp4_path=out_mp4,
            manifest=manifest,
            expected_width=spec.width,
            expected_height=spec.height,
            expected_fps=spec.fps,
            expected_duration_range=(3.0, 90.0),
            report_path=work_dir / "qa_report.json",
            contact_sheet_path=contact_sheet_png,
            bgm_wav_path=work_dir / "comp" / "audio" / "bgm.wav",
            max_size_mb=MAX_OUTPUT_SIZE_MB,
        )
        if not qa_report.get("overall_passed", False):
            raise BlenderFull3DFailure(
                spec.shots[0].shot_id,
                f"QA gate failed: {json.dumps(qa_report.get('checks') or {})[:320]}",
            )
    else:
        # hybrid mode: render 1 muted 3D cutaway (<= max_3d_sec); single-clip failure falls back with warning
        clip_dur = round(min(float(max_3d_sec), max(4.0, spec.total_duration_sec * 0.45), 15.0), 2)
        cutaway_id = "short_cutaway_01"
        cut_spec = build_cutaway_spec(
            job_id=job_id,
            shot_id=cutaway_id,
            scene={"headline": title, "spoken_text": narration},
            aspect="9:16",
            width=1080,
            height=1920,
            fps=24,
            duration_sec=clip_dur,
            style=style,
            quality=quality,
            scene_family="mechanical_motion",
        )
        status_fn(
            sb,
            job_id,
            status="rendering",
            progress_percent=52,
            step_log=f"Rendering hybrid 3D cutaway ({clip_dur}s, {quality})...",
        )
        muted_clip_mp4: Optional[Path] = None
        spec_hash = compute_spec_hash(cut_spec, blender_version="runtime")
        try:
            frames_dir, raw_manifest = render_fn(
                cut_spec,
                work_dir=work_dir / "blender_cutaway",
                cache_dir=None if retry_shot_id == cutaway_id else (work_dir.parent / "_b3d_cache"),
                allow_when_disabled=False,
            )
            spec_hash = compute_spec_hash(
                cut_spec,
                blender_version=str(raw_manifest.get("blender_version") or "runtime"),
            )
            muted_clip_mp4 = work_dir / f"{cutaway_id}_muted.mp4"
            if composite_fn is None:
                encode_frames_to_muted_mp4(
                    frames_dir,
                    raw_manifest,
                    muted_clip_mp4,
                    fps=24,
                    width=1080,
                    height=1920,
                )
            shots_status.append(
                BlenderClipManifest(
                    shot_id=cutaway_id,
                    path=str(muted_clip_mp4),
                    fps=24,
                    width=1080,
                    height=1920,
                    duration_sec=clip_dur,
                    frame_count=int(raw_manifest.get("total_frames") or round(clip_dur * 24)),
                    spec_hash=spec_hash,
                    fallback_used=False,
                    status="cached" if raw_manifest.get("cache_hit") else "ok",
                ).model_dump(mode="json")
            )
        except Exception as exc:
            fb = handle_shot_failure(
                "hybrid",
                cutaway_id,
                str(exc),
                fps=24,
                width=1080,
                height=1920,
                duration_sec=clip_dur,
                spec_hash=spec_hash,
            )
            shots_status.append(fb.model_dump(mode="json"))
            warnings.append(
                f"3D cutaway '{cutaway_id}' fell back to clean slate: {fb.error}"
            )
            muted_clip_mp4 = None

        status_fn(
            sb,
            job_id,
            status="rendering",
            progress_percent=76,
            step_log="Compositing hybrid Short with narration, -24 dBFS BGM, and safe-area captions...",
        )
        if composite_fn is not None:
            composite_fn(
                muted_clip_mp4=muted_clip_mp4,
                narration_wav=narration_wav,
                work_dir=work_dir,
                out_mp4=out_mp4,
                duration_sec=spec.total_duration_sec,
                spec=spec,
            )
        else:
            _mux_hybrid_short(
                muted_clip_mp4=muted_clip_mp4,
                narration_wav=narration_wav,
                work_dir=work_dir,
                out_mp4=out_mp4,
                duration_sec=spec.total_duration_sec,
                spec=spec,
            )
        qa_report = {
            "overall_passed": True,
            "mode": "hybrid",
            "warnings": warnings,
        }

    video_storage_path, video_public_url, thumb_public_url = upload_fn(
        sb,
        job_id,
        out_mp4,
        contact_sheet_png if contact_sheet_png.is_file() else None,
    )

    meta.update(
        {
            "format_mode": "short_9x16",
            "render_mode": render_mode,
            "blender_style": style,
            "blender_quality": quality,
            "blender_max_3d_sec": max_3d_sec,
            "blender3d_shots": shots_status,
            "blender3d_warnings": warnings,
            "qa_report": qa_report,
        }
    )
    sb_json["meta"] = meta

    step_msg = (
        f"Ready for review ({render_mode} 3D Short)."
        if not warnings
        else f"Ready for review ({render_mode} 3D Short with {len(warnings)} fallback warning(s))."
    )
    status_fn(
        sb,
        job_id,
        status="awaiting_review",
        progress_percent=90,
        step_log=step_msg[:220],
        extra={
            "storyboard_json": sb_json,
            "video_storage_path": video_storage_path,
            "video_public_url": video_public_url,
            "thumbnail_public_url": thumb_public_url,
            "yt_title": title[:100],
        },
    )
    return {
        "ok": True,
        "render_mode": render_mode,
        "video_storage_path": video_storage_path,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
        "shots": shots_status,
        "warnings": warnings,
        "qa_report": qa_report,
    }
