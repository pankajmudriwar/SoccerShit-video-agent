"""
Render Pipeline (`worker/render_pipeline.py`):
Compiles storyboard -> HyperFrames HTML, runs automated Playwright + Vision Visual QA
with self-healing scene regeneration, renders 1080x1920 30fps MP4 (via HyperFrames CLI
or Playwright frame-capture renderer fallback with explicit theme webfont readiness),
optimizes for Shorts streaming (<42 MB safety net), extracts preview thumbnail,
and uploads both artifacts to Supabase Storage `job-exports`.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict

from worker.delivery import TARGET_BYTES, verify_export
from audio_mix import mix_studio_audio
from config import ROOT_DIR, get_channel_watermark, update_job_status
from compile_hyperframes import compile_composition
from visual_assets import generate_scene_images

# Ensure scripts/ is importable
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from visual_qa import (  # noqa: E402
    find_fallback_chromium,
    self_healing_qa_loop,
    wait_for_theme_fonts,
)

MAX_UPLOAD_MB = TARGET_BYTES / 1_000_000


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def _start_static_server(root_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _probe_video_duration_sec(mp4_path: Path, fallback_sec: float = 60.0) -> float:
    """Probe MP4 duration in seconds using ffprobe."""
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(mp4_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode == 0 and res.stdout.strip():
            return max(1.0, float(res.stdout.strip()))
    except Exception as exc:
        print(f"[RenderPipeline] ffprobe duration warning: {exc}")
    return max(1.0, float(fallback_sec))


def _encode_shorts_streaming_mp4(src_mp4: Path, dst_mp4: Path) -> None:
    """Re-encode video to balanced Shorts-grade H.264 streaming settings."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(src_mp4),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
        "-crf", "23", "-maxrate", "5M", "-bufsize", "10M",
        "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k",
        str(dst_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not dst_mp4.exists():
        raise RuntimeError(f"FFmpeg Shorts streaming encode failed:\n{res.stderr[-800:]}")


def enforce_mp4_size_limit(mp4_path: Path, max_mb: float = MAX_UPLOAD_MB) -> float:
    """
    Ensure rendered MP4 uses balanced Shorts streaming settings and stays strictly
    below Supabase Free-tier upload limits (< 42 MB). Returns verified file size in MB.
    """
    file_size_mb = os.path.getsize(mp4_path) / 1_000_000
    print(f"[RenderPipeline] Rendered MP4 size: {file_size_mb:.2f} MB ({mp4_path.name})")

    if file_size_mb > max_mb:
        duration_sec = _probe_video_duration_sec(mp4_path, fallback_sec=60.0)
        target_kbps = max(400, min(5000, int(((max_mb * 8000 * 0.95) / duration_sec) - 128)))
        print(
            f"[RenderPipeline] MP4 size {file_size_mb:.2f} MB exceeds {max_mb:.1f} MB safety limit "
            f"(duration={duration_sec:.2f}s). Running compression pass at target_kbps={target_kbps}k..."
        )
        compressed_mp4 = mp4_path.with_name(f"{mp4_path.stem}_compressed.mp4")
        cmd = [
            "ffmpeg", "-y",
            "-i", str(mp4_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast",
            "-crf", "26", "-maxrate", f"{target_kbps}k", "-bufsize", f"{target_kbps * 2}k",
            "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "128k",
            str(compressed_mp4),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not compressed_mp4.exists():
            raise RuntimeError(f"FFmpeg <42MB compression fallback failed:\n{res.stderr[-800:]}")
        shutil.move(str(compressed_mp4), str(mp4_path))
        file_size_mb = os.path.getsize(mp4_path) / 1_000_000
        print(f"[RenderPipeline] Compressed MP4 size verified: {file_size_mb:.2f} MB")

    verify_export(mp4_path)
    return file_size_mb


def _render_frames_with_playwright(
    html_path: Path,
    audio_path: Path,
    out_mp4: Path,
    fps: int = 30,
) -> None:
    """
    Playwright frame-capture renderer fallback when HyperFrames CLI is unavailable.
    Explicitly awaits `wait_for_theme_fonts` (document.fonts.ready + theme font check)
    after `page.goto(..., wait_until="networkidle")` BEFORE capturing frame 0.
    """
    from playwright.sync_api import sync_playwright

    html_path = html_path.resolve()
    frames_dir = html_path.parent / "_pw_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    server, port = _start_static_server(html_path.parent)
    url = f"http://127.0.0.1:{port}/{html_path.name}"

    try:
        with sync_playwright() as p:
            launch_kwargs: Dict[str, Any] = {"headless": True}
            try:
                browser = p.chromium.launch(**launch_kwargs)
            except Exception:
                fallback = find_fallback_chromium()
                if not fallback:
                    raise
                launch_kwargs["executable_path"] = fallback
                browser = p.chromium.launch(**launch_kwargs)

            page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page.goto(url, wait_until="networkidle")
            wait_for_theme_fonts(page, timeout_ms=5000)
            page.evaluate("""
                async () => {
                  const imgs = Array.from(document.querySelectorAll("img"));
                  await Promise.allSettled(imgs.map((img) => (typeof img.decode === "function" ? img.decode() : Promise.resolve())));
                }
            """)

            duration = float(
                page.evaluate('() => parseFloat(document.getElementById("root")?.getAttribute("data-duration") || "30")')
            )
            total_frames = max(1, int(round(duration * fps)))

            for frame_idx in range(total_frames):
                t = round(frame_idx / fps, 4)
                page.evaluate(
                    """
                    (t) => {
                      if (window.__timelines && window.__timelines["main"]) {
                        window.__timelines["main"].seek(t, false);
                      }
                    }
                    """,
                    t,
                )
                page.screenshot(path=str(frames_dir / f"frame_{frame_idx:05d}.png"))

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", str(frames_dir / "frame_%05d.png"),
        "-i", str(audio_path),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
        "-crf", "23", "-maxrate", "5M", "-bufsize", "10M",
        "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        str(out_mp4.resolve()),
    ]
    res = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
    shutil.rmtree(frames_dir, ignore_errors=True)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Playwright+FFmpeg render failed:\n{res.stderr[-800:]}")
    raw_mb = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"[RenderPipeline] Playwright+FFmpeg raw MP4 size: {raw_mb:.2f} MB")


def _prepare_isolated_hf_project(work_dir: Path, audio_path: Path) -> Path:
    hf_dir = work_dir / "hf_project"
    assets_dir = hf_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(audio_path, assets_dir / "voiceover_en_clean.mp3")

    template_hf = ROOT_DIR / "hyperframes_project"
    for fname in ("package.json", "hyperframes.json"):
        src = template_hf / fname
        if src.exists():
            shutil.copy2(src, hf_dir / fname)
    return hf_dir


def extract_cover_poster(mp4_path: Path, out_jpg: Path, timestamp_sec: float = 0.25) -> bool:
    """Extract a crisp 1080x1920 JPEG cover poster from the rendered MP4."""
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{max(0.0, timestamp_sec):.2f}",
            "-i",
            str(mp4_path),
            "-vframes",
            "1",
            "-vf",
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-q:v",
            "2",
            str(out_jpg),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    return res.returncode == 0 and out_jpg.exists() and out_jpg.stat().st_size > 10_000


def compile_qa_and_render(
    sb: Any,
    genai_client: Any,
    job_id: str,
    storyboard: Any,
    timestamps_path: Path,
    audio_path: Path,
    watermark: str,
    work_dir: Path,
    stage_timings: Optional[Dict[str, float]] = None,
    job_row: Optional[Dict[str, Any]] = None,
    *, resume_visuals: bool = False,
) -> Dict[str, Any]:
    import time as _time
    t_pipeline_start = _time.monotonic()
    timings: Dict[str, float] = dict(stage_timings or {})
    active_job: Dict[str, Any] = dict(job_row) if isinstance(job_row, dict) else {}
    if not active_job and sb is not None:
        try:
            active_job = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data or {}
        except Exception:
            active_job = {}
    active_job_meta = (
        (active_job.get("storyboard_json") or {}).get("meta")
        if isinstance(active_job.get("storyboard_json"), dict)
        else None
    ) or {}
    watermark = get_channel_watermark(watermark)
    hf_dir = _prepare_isolated_hf_project(work_dir, audio_path)
    sb_path = work_dir / "storyboard.json"
    html_path = hf_dir / "index.html"
    qa_dir = work_dir / "qa_frames"

    hook_selection = getattr(storyboard, "hook_selection", None)
    sb_dict = storyboard.model_dump() if hasattr(storyboard, "model_dump") else storyboard
    sb_dict["watermark"] = watermark
    sb_meta = sb_dict.setdefault("meta", {})
    sb_meta["format_mode"] = "short_9x16"
    if not hook_selection:
        hook_selection = sb_dict.get("hook_selection") or sb_meta.get("hook_selection") or active_job_meta.get("hook_selection")
    if hook_selection:
        sb_meta["hook_selection"] = hook_selection
        print(
            "[HookEngine] Shorts storyboard hook "
            f"{hook_selection.get('selected_hook_type') or 'unknown'} "
            f"candidates={len(hook_selection.get('candidates') or [])}"
        )
    for mk in ("bgm_preset", "voice_preset", "video_canvas"):
        if active_job_meta.get(mk) and not sb_meta.get(mk):
            sb_meta[mk] = active_job_meta[mk]
    shorts_motion_v2 = os.getenv("SHORTS_MOTION_V2", "true").strip().lower() in {"1", "true", "yes", "on"}
    sb_meta["shorts_motion_v2"] = shorts_motion_v2
    print(f"[RenderPipeline] SHORTS_MOTION_V2={'enabled' if shorts_motion_v2 else 'disabled (legacy)'}")
    from worker.fetchup_motion import direct,stage,inspect_frames
    previous_plan=sb_dict.get("motion_plan") or {}
    import time as motion_clock
    planned_at=motion_clock.monotonic()
    is_context_mode = sb_dict.get("visual_world") == "context_mode"
    if resume_visuals:
        from worker.fetchup_motion import history,repair_headings
        past=history(sb,job_id)
        if not previous_plan or previous_plan['video']!=job_id:
            raise ValueError("Mismatched visual checkpoint")
        repair_headings(sb_dict)
    else:
        sb_dict["motion_plan"],past=direct(sb,active_job,sb_dict.get("title",""),sb_dict["scenes"],int(previous_plan.get("attempt", -1))+1)
    timings["creative_plan_sec"]=round(motion_clock.monotonic()-planned_at,2)
    stage(sb_dict)
    sb_path.write_text(json.dumps(sb_dict, indent=2), encoding="utf-8")

    # 0a. Generate bespoke 9:16 editorial artwork (or Swiss web captures / slider art)
    theme_id = getattr(storyboard, "theme_id", sb_dict.get("theme_id", "obsidian_kinetic"))
    render_style = getattr(storyboard, "render_style", sb_dict.get("render_style", "swiss_studio" if theme_id == "swiss_studio" else "cinematic_flux"))
    scenes_list = sb_dict.get("scenes", [])
    update_job_status(
        sb, job_id,
        status="directing",
        progress_percent=56,
        step_log=f"Generating visual assets ({render_style})...",
    )
    t_harvest0 = _time.monotonic()
    asset_report = generate_scene_images(
        scenes=scenes_list,
        assets_dir=hf_dir / "assets",
        theme_id=theme_id,
        max_workers=3,
        script_context=" ".join(str(s.get("spoken_text", "")) for s in scenes_list),
    )
    timings["harvest_sec"] = round(_time.monotonic() - t_harvest0, 2)
    print(f"[RenderPipeline] Generated {asset_report['count']} scene images (avg {asset_report['avg_sec_per_image']}s/img, models={asset_report['models_used']}).")

    # 0b. Mix Voiceover + Procedural Micro-SFX + Ambient Bed (-14 LUFS)
    cut_times = [float(s.get("cut_sec") or s.get("end_sec") or 0.0) for s in scenes_list[:-1] if (s.get("cut_sec") or s.get("end_sec"))]
    pop_times = [float(s.get("cues", {}).get("c2") or s.get("pop_sec") or s.get("mid_sec") or 0.0) for s in scenes_list if (s.get("cues", {}).get("c2") or s.get("pop_sec") or s.get("mid_sec"))]
    click_times: list[float] = []
    shatter_times: list[float] = []
    sfx_events: list[dict] = []
    for s in scenes_list:
        click_times.extend(float(t) for t in (s.get("sfx_click_times") or []))
        shatter_times.extend(float(t) for t in (s.get("sfx_shatter_times") or []))
        sfx_events.extend(ev for ev in (s.get("sfx_events") or []) if isinstance(ev, dict))

    last_scene_end = max((float(s.get("cut_sec") or s.get("end_sec") or 0.0) for s in scenes_list), default=0.0)
    bgm_preset = str(
        active_job.get("bgm_preset")
        or active_job_meta.get("bgm_preset")
        or (sb_dict.get("meta") or {}).get("bgm_preset")
        or "auto"
    ).strip()
    resolved_voice = str(
        active_job.get("voice_preset")
        or active_job_meta.get("voice_preset")
        or sb_meta.get("voice_preset")
        or "fenrir_investigative"
    ).strip()
    print(f"[RenderPipeline] Resolved audio presets: voice_preset={resolved_voice}, bgm_preset={bgm_preset}")
    master_audio_path = audio_path if resume_visuals else mix_studio_audio(
        voiceover_mp3=audio_path,
        cut_times=cut_times,
        pop_times=pop_times,
        work_dir=work_dir,
        theme_id=theme_id,
        render_style=render_style,
        click_times=click_times,
        shatter_times=shatter_times,
        sfx_events=sfx_events,
        target_duration_sec=last_scene_end,
        bgm_preset=bgm_preset,
        job_id=job_id,
    )
    shutil.copy2(master_audio_path, hf_dir / "assets" / "voiceover_en_clean.mp3")

    from worker.animation_style import (
        build_short_props,
        inspect_cinematic,
        render_cinematic_short,
        resolve_animation_style,
    )
    animation_style = resolve_animation_style(active_job, active_job_meta)
    sb_meta["animation_style"] = animation_style
    if animation_style == "3d_cinematic":
        evidence = str(sb_dict.get("source_text") or active_job.get("raw_text") or sb_dict.get("title") or "")
        from worker.animation_style import load_recent_cinematic
        recent_3d = load_recent_cinematic(sb, job_id)
        short_props = build_short_props(
            sb_dict,
            evidence=evidence,
            seed_key=job_id,
            recent_types=recent_3d.get("scene_types") or [],
            recent_cameras=recent_3d.get("cameras") or [],
            recent_palettes=recent_3d.get("palettes") or [],
        )
        cinematic_report = inspect_cinematic(short_props)
        if not cinematic_report["pass"]:
            raise RuntimeError("3D cinematic pre-check failed: " + "; ".join(cinematic_report["issues"][:6]))
        sb_meta["cinematic_fingerprint"] = short_props.get("cinematic_fingerprint")
        sb_dict["meta"] = sb_meta
        sb_path.write_text(json.dumps(sb_dict, indent=2), encoding="utf-8")
        out_mp4 = work_dir / f"{job_id}.mp4"
        t_render0 = _time.monotonic()
        render_cinematic_short(short_props, Path(master_audio_path), out_mp4, work_dir)
        timings["render_sec"] = round(_time.monotonic() - t_render0, 2)
        from worker.fetchup_motion import history, inspect_frames
        past = history(sb, job_id, format_mode="short_9x16")
        if not inspect_frames(out_mp4, sb_dict, past):
            raise ValueError("3D cinematic Short failed the motion or diversity check.")
        from worker.qa_gate import run_pre_publish_qa
        qa_report = run_pre_publish_qa(
            mp4_path=out_mp4,
            master_audio_path=master_audio_path,
            assets_dir=hf_dir / "assets",
            tts_engine="",
            storyboard=sb_dict,
        )
        if not qa_report.get("passed"):
            raise RuntimeError("3D cinematic Short failed pre-publish QA: " + "; ".join((qa_report.get("failures") or qa_report.get("warnings") or [])[:4]))
        from worker.cinematic_qa import check_cinematic_frames
        cinematic_qa = check_cinematic_frames(out_mp4, short_props, vision=True)
        if not cinematic_qa.get("pass"):
            raise RuntimeError("3D cinematic Short failed depiction QA: " + "; ".join((cinematic_qa.get("issues") or [])[:4]))
        qa_report["cinematic_qa"] = cinematic_qa
        sb_meta["qa_report"] = qa_report
        sb_dict["meta"] = sb_meta
        # Continue through the existing upload path by marking visual QA as passed.
        qa_passed = True
        failures = []
        # Jump is not available; fall through is unsafe. Upload inline below.
        from worker.delivery import verify_export
        file_size_mb = enforce_mp4_size_limit(out_mp4, max_mb=MAX_UPLOAD_MB)
        video_storage_path = f"{job_id}/video.mp4"
        with open(out_mp4, "rb") as vf:
            sb.storage.from_("job-exports").upload(
                path=video_storage_path,
                file=vf.read(),
                file_options={"content-type": "video/mp4", "upsert": "true"},
            )
        video_public_url = sb.storage.from_("job-exports").get_public_url(video_storage_path)
        thumb_png = work_dir / f"{job_id}_thumb.png"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "0.4", "-i", str(out_mp4), "-vframes", "1", str(thumb_png)],
            capture_output=True,
            text=True,
        )
        thumb_public_url = None
        if thumb_png.exists():
            thumb_storage_path = f"{job_id}/thumb.png"
            with open(thumb_png, "rb") as tf:
                sb.storage.from_("job-exports").upload(
                    path=thumb_storage_path,
                    file=tf.read(),
                    file_options={"content-type": "image/png", "upsert": "true"},
                )
            thumb_public_url = sb.storage.from_("job-exports").get_public_url(thumb_storage_path)
        update_job_status(
            sb,
            job_id,
            status="awaiting_review",
            progress_percent=95,
            step_log="3D cinematic Short ready for review (QA Passed).",
            extra={
                "storyboard_json": sb_dict,
                "video_storage_path": video_storage_path,
                "video_public_url": video_public_url,
                "thumbnail_public_url": thumb_public_url,
            },
        )
        return {
            "ok": True,
            "video_storage_path": video_storage_path,
            "video_public_url": video_public_url,
            "thumbnail_public_url": thumb_public_url,
            "qa_report": qa_report,
            "upload_size_mb": file_size_mb,
            "sha256": verify_export(out_mp4),
        }

    from worker.llm_router import get_model_telemetry
    from worker.thumbnail_designer import generate_shorts_cover_with_meta

    poster_jpg = work_dir / f"{job_id}_poster.jpg"
    scenes_list_pre = sb_dict.get("scenes", [])
    res_items = (sb_dict.get("meta") or {}).get("resource_bundle", {}).get("items") or []
    first_item = res_items[0] if res_items else {}
    logo_dir = hf_dir / "assets" / "logos"
    cap_dir = hf_dir / "assets" / "captures"
    first_logo = next(iter(sorted(logo_dir.glob("*"))), None) if logo_dir.exists() else None
    cap_list = sorted(cap_dir.glob("*.jpg"))[:3] if cap_dir.exists() else []
    cover_source_text = str(sb_dict.get("source_text") or active_job.get("raw_text") or "")
    # Production Shorts default to context_mode. Still generate the three-candidate
    # thumbnail set so the upgraded cover engine is used on the live path.
    cover_meta = generate_shorts_cover_with_meta(
        out_jpg=poster_jpg,
        hook_title=sb_dict.get("title") or (scenes_list_pre[0].get("headline") if scenes_list_pre else "TECH BREAKDOWN"),
        badge_text=(scenes_list_pre[0].get("eyebrow") if scenes_list_pre else "AI TOOL PLAYBOOK") or "AI TOOL PLAYBOOK",
        brand_name=str(first_item.get("name") or ""),
        logo_path=first_logo,
        capture_paths=cap_list,
        github_stars=str(first_item.get("github_stars") or ""),
        visual_world=str(sb_dict.get("visual_world") or ""),
        script_text=" ".join(str(s.get("spoken_text", "")) for s in scenes_list_pre),
        source_text=cover_source_text,
    )
    has_poster = bool(cover_meta.get("ok")) and poster_jpg.exists()
    cover_src_rel: Optional[str] = None
    if has_poster:
        hf_cover_path = hf_dir / "assets" / "editorial_cover.jpg"
        shutil.copy2(poster_jpg, hf_cover_path)
        cover_src_rel = "assets/editorial_cover.jpg"

    # 1. Deterministic compilation
    compile_composition(
        storyboard_path=sb_path,
        timestamps_path=timestamps_path,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override=watermark,
        audio_probe_path=master_audio_path,
        cover_image_src=cover_src_rel,
    )

    # 2. Automated Visual QA with Self-Healing Loop (DOM check + Vision Critique)
    update_job_status(
        sb, job_id,
        status="qa_check",
        progress_percent=60,
        step_log="Running Playwright & Vision Visual QA audit with self-healing loop...",
    )
    qa_passed, qa_report = self_healing_qa_loop(
        html_path=html_path,
        storyboard_path=sb_path,
        timestamps_path=timestamps_path,
        audio_path=master_audio_path,
        watermark=watermark,
        max_retries=2,
        genai_client=genai_client,
    )
    opening_codes = {"blank_opening_frame", "partial_opening_frame", "static_opening", "caption_covers_headline", "misleading_opening_text"}
    opening_tries = 0
    while (not qa_passed) and opening_tries < 2 and any(
        (f.get("code") in opening_codes) for f in (qa_report.get("failures") or [])
    ):
        from worker.opening_hooks import repair_weak_opening
        sb_repair = json.loads(sb_path.read_text(encoding="utf-8"))
        repair_weak_opening(sb_repair, opening_tries)
        sb_path.write_text(json.dumps(sb_repair, indent=2), encoding="utf-8")
        compile_composition(
            storyboard_path=sb_path,
            timestamps_path=timestamps_path,
            audio_src="assets/voiceover_en_clean.mp3",
            out_html_path=html_path,
            watermark_override=watermark,
            audio_probe_path=master_audio_path,
            cover_image_src=cover_src_rel,
        )
        qa_passed, qa_report = self_healing_qa_loop(
            html_path=html_path,
            storyboard_path=sb_path,
            timestamps_path=timestamps_path,
            audio_path=master_audio_path,
            watermark=watermark,
            max_retries=1,
            genai_client=genai_client,
        )
        opening_tries += 1
        print(f"[RenderPipeline] Opening repair try {opening_tries}: passed={qa_passed}")
    # Keep the actual repaired storyboard and failures with the review copy.
    sb_dict = json.loads(sb_path.read_text(encoding="utf-8"))
    failures = qa_report.get("failures") or []
    scenes = sb_dict["scenes"]
    scene_sigs = [sc.get("visual_grammar", "custom") for sc in scenes]
    trans_pack = scenes[0].get("transition_type", "whip_slide") if scenes else "whip_slide"

    update_job_status(
        sb,
        job_id,
        status="rendering",
        progress_percent=70,
        step_log="Rendering 1080x1920 30fps Full HD video via HyperFrames...",
        extra={
            "storyboard_json": sb_dict,
            "theme_id": theme_id,
            "render_style": render_style,
            "transition_pack": trans_pack,
            "scene_signature": scene_sigs,
        },
    )

    # 3. HyperFrames Full HD MP4 Render (with Playwright frame-capture fallback)
    t_render0 = _time.monotonic()
    out_mp4 = work_dir / f"{job_id}.mp4"
    raw_hf_mp4 = work_dir / f"{job_id}_raw.mp4"
    npx_bin = "npx.cmd" if os.name == "nt" else "npx"
    render_cmd = [
        npx_bin, "--yes", "hyperframes@0.9.75", "render",
        "--quality", "delivery",
        "-o", str(raw_hf_mp4.resolve()),
    ]
    res = subprocess.run(render_cmd, cwd=str(hf_dir), capture_output=True, text=True)
    if res.returncode == 0 and raw_hf_mp4.exists():
        raw_mb = os.path.getsize(raw_hf_mp4) / (1024 * 1024)
        print(f"[RenderPipeline] HyperFrames raw delivery MP4 size: {raw_mb:.2f} MB; applying Shorts streaming pass...")
        t_mux0 = _time.monotonic()
        _encode_shorts_streaming_mp4(raw_hf_mp4, out_mp4)
        timings["mux_sec"] = round(_time.monotonic() - t_mux0, 2)
        raw_hf_mp4.unlink(missing_ok=True)
    else:
        print(
            f"[RenderPipeline] HyperFrames CLI exited {res.returncode} ({res.stderr[-250:]}); "
            "using Playwright frame-capture renderer fallback..."
        )
        _render_frames_with_playwright(html_path=html_path, audio_path=master_audio_path, out_mp4=out_mp4, fps=30)
        timings.setdefault("mux_sec", 0.0)
    timings["render_sec"] = round(_time.monotonic() - t_render0, 2)

    if not out_mp4.exists():
        raise RuntimeError(f"Rendered MP4 was not produced at {out_mp4}")

    # Enforce < 42 MB Supabase Free-tier upload safety net
    file_size_mb = enforce_mp4_size_limit(out_mp4, max_mb=MAX_UPLOAD_MB)

    if not inspect_frames(out_mp4,sb_dict,past):
        if resume_visuals:raise ValueError("Resume failed similarity review. Replan before delivery.")
        if sb_dict.get("visual_retry"):
            raise ValueError("Repeated visual frames after replanning. Change the topic brief.")
        sb_dict["visual_retry"]=True
        out_mp4.unlink(missing_ok=True)
        raw_hf_mp4.unlink(missing_ok=True)
        return compile_qa_and_render(sb,genai_client,job_id,sb_dict,timestamps_path,audio_path,watermark,work_dir,timings,active_job)
    # 3b. Automated Pre-Publish QA Gate (duration, LUFS, outro BGM, frame sanity)
    from worker.qa_gate import run_pre_publish_qa

    tts_engine_file = work_dir / "tts_engine.txt"
    tts_engine = tts_engine_file.read_text(encoding="utf-8").strip() if tts_engine_file.exists() else ""
    qa_report = run_pre_publish_qa(
        mp4_path=out_mp4,
        master_audio_path=master_audio_path,
        assets_dir=hf_dir / "assets",
        tts_engine=tts_engine,
        storyboard=sb_dict,
    )
    qa_report.update(visual_passed=qa_passed, visual_failures=failures[:12],
                     sha256=verify_export(out_mp4), size_bytes=out_mp4.stat().st_size)
    if not qa_passed:
        qa_report["passed"] = False
        qa_report["score"] = min(59, qa_report["score"])
        qa_report["warnings"].append(f"Unresolved visual QA failures: {len(failures)}")
    existing_meta = sb_dict.get("meta") if isinstance(sb_dict.get("meta"), dict) else {}
    sb_dict["meta"] = {
        **existing_meta,
        "tts_engine": tts_engine or "unknown",
        "qa_report": qa_report,
    }
    if sb_dict.get("visual_world"):
        sb_dict["meta"]["visual_world"] = sb_dict["visual_world"]
    if sb_dict.get("gen_motion_report"):
        sb_dict["meta"]["gen_motion_report"] = sb_dict["gen_motion_report"]
    if sb_dict.get("resource_bundle"):
        sb_dict["meta"]["resource_bundle"] = sb_dict["resource_bundle"]
    update_job_status(sb, job_id, extra={"storyboard_json": sb_dict})

    # 4. Extract crisp preview thumbnail + 1080x1920 JPEG cover poster (t = 0.25s)
    thumb_png = work_dir / f"{job_id}_thumb.png"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "4.2", "-i", str(out_mp4), "-vframes", "1", str(thumb_png)],
        capture_output=True, text=True,
    )
    if not thumb_png.exists():
        qa_shots = sorted(qa_dir.glob("*.png"))
        if qa_shots:
            shutil.copy2(qa_shots[0], thumb_png)

    if not has_poster:
        has_poster = extract_cover_poster(out_mp4, poster_jpg, timestamp_sec=0.25)

    # 5. Upload MP4, Thumbnail & Cover Poster to Supabase Storage `job-exports`
    update_job_status(
        sb,
        job_id,
        progress_percent=84,
        step_log=f"Uploading rendered MP4 ({file_size_mb:.1f} MB) & cover assets to Supabase Storage...",
    )
    video_storage_path = f"{job_id}/video.mp4"
    thumb_storage_path = f"{job_id}/thumb.png"
    poster_storage_path = f"{job_id}/poster.jpg"

    try:
        with open(out_mp4, "rb") as vf:
            sb.storage.from_("job-exports").upload(
                path=video_storage_path,
                file=vf.read(),
                file_options={"content-type": "video/mp4", "upsert": "true"},
            )
    except Exception as upload_exc:
        print(
            f"[RenderPipeline] ERROR uploading {video_storage_path} "
            f"(file_size={file_size_mb:.2f} MB) to Supabase Storage `job-exports`: {upload_exc}"
        )
        raise
    video_public_url = sb.storage.from_("job-exports").get_public_url(video_storage_path)

    thumb_public_url = None
    if thumb_png.exists():
        with open(thumb_png, "rb") as tf:
            sb.storage.from_("job-exports").upload(
                path=thumb_storage_path,
                file=tf.read(),
                file_options={"content-type": "image/png", "upsert": "true"},
            )
        thumb_public_url = sb.storage.from_("job-exports").get_public_url(thumb_storage_path)

    poster_public_url = None
    if has_poster:
        with open(poster_jpg, "rb") as pf:
            sb.storage.from_("job-exports").upload(
                path=poster_storage_path,
                file=pf.read(),
                file_options={"content-type": "image/jpeg", "upsert": "true"},
            )
        poster_public_url = sb.storage.from_("job-exports").get_public_url(poster_storage_path)

    cover_candidates_meta = [dict(c) for c in (cover_meta.get("candidates_meta") or []) if isinstance(c, dict)]
    for idx, c_meta in enumerate(cover_candidates_meta[:3], start=1):
        c_local = Path(str(c_meta.get("path") or ""))
        if not c_local.exists():
            continue
        c_storage = f"{job_id}/cover_cand_{idx}.jpg"
        try:
            with open(c_local, "rb") as cf:
                sb.storage.from_("job-exports").upload(
                    path=c_storage,
                    file=cf.read(),
                    file_options={"content-type": "image/jpeg", "upsert": "true"},
                )
            c_meta["storage_path"] = c_storage
        except Exception as cand_exc:
            print(f"[RenderPipeline] Note: Could not upload candidate preview {c_storage} ({type(cand_exc).__name__}).")

    timings["total_sec"] = round(
        float(timings.get("script_sec", 0.0))
        + float(timings.get("tts_sec", 0.0))
        + float(timings.get("alignment_direction_sec", 0))
        + (_time.monotonic() - t_pipeline_start),
        2,
    )
    sb_dict["meta"]["format_mode"] = "short_9x16"
    sb_dict["meta"]["timings"] = timings
    sb_dict["meta"]["cover_archetype"] = cover_meta.get("cover_archetype", "swiss_magazine_minimal")
    sb_dict["meta"]["cover_model"] = cover_meta.get("cover_model", "playwright_html")
    if cover_candidates_meta:
        sb_dict["meta"]["cover_candidates"] = cover_candidates_meta
        print(
            "[ThumbnailEngine] Shorts candidates="
            f"{len(cover_candidates_meta)} "
            f"winner={cover_meta.get('cover_archetype') or ''} "
            f"subject={cover_meta.get('subject_name') or 'none'} "
            f"source={cover_meta.get('asset_source') or 'illustration'}"
        )
    motion_plan = sb_dict.get("motion_plan") or {}
    sim_report = motion_plan.get("similarity_report") or {}
    if sim_report:
        print(
            "[VisualFingerprint] Shorts "
            f"max_similarity={sim_report.get('max_similarity')} "
            f"too_repetitive={sim_report.get('too_repetitive')} "
            f"violations={sim_report.get('violations') or []}"
        )
    if cover_meta.get("asset_license"):
        sb_dict["meta"]["cover_asset_license"] = cover_meta["asset_license"]
    if cover_meta.get("subject_name"):
        sb_dict["meta"]["cover_subject"] = cover_meta["subject_name"]
    if cover_meta.get("asset_source"):
        sb_dict["meta"]["cover_asset_source"] = cover_meta["asset_source"]
    if cover_meta.get("asset_credit"):
        sb_dict["meta"]["cover_asset_credit"] = cover_meta["asset_credit"]
    if hook_selection:
        sb_dict["meta"]["hook_selection"] = hook_selection
    sb_dict["meta"]["model_telemetry"] = get_model_telemetry()
    if sb_dict.get("opening_metaphor"):
        sb_dict["meta"]["opening_metaphor"] = sb_dict["opening_metaphor"]
    if poster_public_url:
        sb_dict["meta"]["poster_url"] = poster_public_url
    update_job_status(sb, job_id, extra={"storyboard_json": sb_dict})

    return {
        "local_mp4": out_mp4,
        "local_thumb": thumb_png if thumb_png.exists() else None,
        "local_cover": poster_jpg if has_poster else None,
        "file_size_mb": round(file_size_mb, 2),
        "video_storage_path": video_storage_path,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
        "qa_report": qa_report,
    }
