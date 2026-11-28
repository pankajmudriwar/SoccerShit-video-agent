"""
Render Pipeline (`worker/render_pipeline.py`):
Compiles storyboard.json -> HyperFrames HTML, runs automated Playwright visual QA
with 1 Gemini auto-repair pass on any failure, renders 1080x1920 30fps MP4,
extracts preview thumbnail, and uploads both artifacts to Supabase Storage `job-exports`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

from compile_hyperframes import compile_composition
from config import ROOT_DIR, SKILL_DIR, get_fast_model, update_job_status
from director_agent import call_gemini_structured
from storyboard_schema import ViralStoryboard

import sys
if str(SKILL_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
from visual_qa import run_visual_qa  # noqa: E402


def _repair_storyboard_with_gemini(
    client: Any,
    storyboard: ViralStoryboard,
    qa_report: Dict[str, Any],
) -> ViralStoryboard:
    """Single targeted Gemini pass to shorten overflowing labels or fix QA layout failures."""
    model = get_fast_model()
    system_prompt = (
        "You are fixing specific Playwright DOM layout QA failures inside a ViralStoryboard JSON. "
        "Keep the exact scene sequence, archetypes, and keywords intact, ONLY shortening or "
        "adjusting offending text/badge strings or titles reported in the failures list."
    )
    user_prompt = (
        f"CURRENT STORYBOARD JSON:\n{storyboard.model_dump_json(indent=2)}\n\n"
        f"QA FAILURES TO FIX:\n{json.dumps(qa_report.get('failures', []), indent=2)}\n\n"
        "Return the repaired valid ViralStoryboard JSON."
    )
    return call_gemini_structured(client, model, system_prompt, user_prompt, ViralStoryboard)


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


def compile_qa_and_render(
    sb: Any,
    genai_client: Any,
    job_id: str,
    storyboard: ViralStoryboard,
    timestamps_path: Path,
    audio_path: Path,
    watermark: str,
    work_dir: Path,
) -> Dict[str, Any]:
    hf_dir = _prepare_isolated_hf_project(work_dir, audio_path)
    sb_path = work_dir / "storyboard.json"
    html_path = hf_dir / "index.html"
    qa_dir = work_dir / "qa_frames"

    sb_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")

    # 1. Deterministic compilation
    compile_composition(
        storyboard_path=sb_path,
        timestamps_path=timestamps_path,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override=watermark,
        audio_probe_path=audio_path,
    )

    # 2. Automated Playwright Visual QA (+ 1 Gemini auto-repair attempt if needed)
    update_job_status(sb, job_id, status="qa_check", progress_percent=60, step_log="Running Playwright visual QA audit...")
    qa_report = run_visual_qa(html_path=html_path, out_dir=qa_dir)
    if not qa_report.get("ok"):
        update_job_status(
            sb, job_id,
            status="qa_check",
            progress_percent=64,
            step_log=f"Auto-repairing {len(qa_report.get('failures', []))} QA layout issue(s) with Gemini...",
        )
        storyboard = _repair_storyboard_with_gemini(genai_client, storyboard, qa_report)
        sb_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
        compile_composition(
            storyboard_path=sb_path,
            timestamps_path=timestamps_path,
            audio_src="assets/voiceover_en_clean.mp3",
            out_html_path=html_path,
            watermark_override=watermark,
            audio_probe_path=audio_path,
        )
        qa_report = run_visual_qa(html_path=html_path, out_dir=qa_dir)
        if not qa_report.get("ok"):
            raise RuntimeError(f"Visual QA failed after repair pass: {json.dumps(qa_report['failures'][:5])}")

    # Persist final verified storyboard to Supabase
    update_job_status(
        sb,
        job_id,
        status="rendering",
        progress_percent=70,
        step_log="Rendering 1080x1920 30fps Full HD video via HyperFrames...",
        extra={"storyboard_json": storyboard.model_dump()},
    )

    # 3. HyperFrames Full HD MP4 Render
    out_mp4 = work_dir / f"{job_id}.mp4"
    npx_bin = "npx.cmd" if os.name == "nt" else "npx"
    render_cmd = [
        npx_bin, "--yes", "hyperframes@0.9.75", "render",
        "--quality", "delivery",
        "-o", str(out_mp4.resolve()),
    ]
    res = subprocess.run(render_cmd, cwd=str(hf_dir), capture_output=True, text=True)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"HyperFrames render failed:\n{res.stderr[-1000:]}\n{res.stdout[-500:]}")

    # 4. Extract crisp preview thumbnail frame (~4.2s payoff)
    thumb_png = work_dir / f"{job_id}_thumb.png"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "4.2", "-i", str(out_mp4), "-vframes", "1", str(thumb_png)],
        capture_output=True, text=True,
    )
    if not thumb_png.exists():
        qa_shots = sorted(qa_dir.glob("*.png"))
        if qa_shots:
            shutil.copy2(qa_shots[0], thumb_png)

    # 5. Upload MP4 & Thumbnail to Supabase Storage `job-exports`
    update_job_status(sb, job_id, progress_percent=84, step_log="Uploading rendered MP4 & thumbnail to Supabase Storage...")
    video_storage_path = f"{job_id}/video.mp4"
    thumb_storage_path = f"{job_id}/thumb.png"

    with open(out_mp4, "rb") as vf:
        sb.storage.from_("job-exports").upload(
            path=video_storage_path,
            file=vf.read(),
            file_options={"content-type": "video/mp4", "upsert": "true"},
        )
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

    return {
        "local_mp4": out_mp4,
        "local_thumb": thumb_png,
        "video_storage_path": video_storage_path,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
        "qa_report": qa_report,
    }
