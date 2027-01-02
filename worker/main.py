"""
Main Autonomous Cloud/Local Worker CLI (`worker/main.py`).
Supports:
  python worker/main.py --job-id <uuid>
  python worker/main.py --job-id <uuid> --action upload-only
  python worker/main.py --daemon
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
from typing import Dict, Optional

try:
    from worker.config import ROOT_DIR, get_supabase_admin, update_job_status
except ImportError:
    from config import ROOT_DIR, get_supabase_admin, update_job_status


def _github_run_url() -> str:
    srv = (os.environ.get("GITHUB_SERVER_URL") or "https://github.com").strip().rstrip("/")
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    run_id = (os.environ.get("GITHUB_RUN_ID") or "").strip()
    return f"{srv}/{repo}/actions/runs/{run_id}" if (repo and run_id) else ""


def save_github_run_id(sb, job_id: str) -> None:
    """Persist the active GitHub Actions runner ID onto video_jobs.github_run_id if available."""
    raw_run_id = (os.environ.get("GITHUB_RUN_ID") or "").strip()
    if not raw_run_id:
        return
    try:
        run_id = int(raw_run_id)
    except ValueError:
        return
    try:
        sb.table("video_jobs").update({"github_run_id": run_id}).eq("id", job_id).execute()
    except Exception as exc:
        err_str = str(exc)
        if "PGRST204" in err_str or "42703" in err_str or "github_run_id" in err_str:
            print(f"[Worker:{job_id[:8]}] Note: github_run_id column not yet in schema ({err_str[:120]}).")
        else:
            print(f"[Worker:{job_id[:8]}] WARNING: Could not save github_run_id: {err_str[:120]}")


def is_job_cancelled(sb, job_id: str) -> bool:
    """Return True if the job was cancelled by the user in Supabase (`status == 'cancelled'`)."""
    try:
        res = sb.table("video_jobs").select("status").eq("id", job_id).maybe_single().execute()
        status = ((res.data or {}).get("status") or "").strip().lower()
        return status == "cancelled"
    except Exception as exc:
        print(f"[Worker:{job_id[:8]}] WARNING: is_job_cancelled check failed ({str(exc)[:120]}).")
        return False


def build_fallback_youtube_metadata(
    script_text: str,
    instructions: str = "",
    topic_hint: str = "",
) -> dict:
    """Build clean deterministic fallback metadata when post-QA LLM metadata fails.

    Guarantees: 0 hashtags in title (<= 65 chars on word boundary), concise description,
    and 5 relevant tags derived from topic/script.
    """
    import re as _re

    _STOP = {
        "the", "and", "for", "that", "this", "with", "from", "your", "have", "what",
        "when", "where", "which", "will", "just", "into", "over", "about", "more",
        "some", "than", "them", "then", "they", "here", "there", "also", "only",
        "like", "make", "made", "been", "does", "done", "even", "most", "much",
        "very", "were", "what", "will", "would", "could", "should", "using", "used",
    }
    raw_head = (topic_hint or instructions or "").strip()
    if not raw_head:
        first_sent = _re.split(r"(?<=[.!?])\s+", (script_text or "").strip())[0]
        raw_head = first_sent
    no_hash = _re.sub(r"#\w+", "", raw_head)
    no_hash = _re.sub(r"\s+", " ", no_hash).strip(" -:|,.")
    if not no_hash:
        no_hash = "Developer Engineering Breakdown"
    if len(no_hash) > 65:
        cut = no_hash[:65].rsplit(" ", 1)[0].strip(" -:|,.")
        no_hash = cut if len(cut) >= 12 else no_hash[:65].strip()

    clean_script = _re.sub(r"\s+", " ", (script_text or "").strip())
    desc_body = clean_script[:260].rsplit(" ", 1)[0].strip() if len(clean_script) > 260 else clean_script
    if not desc_body:
        desc_body = no_hash
    description = f"{desc_body}\n\n#Shorts #programming #softwareengineering #devtools #ai"

    tokens = _re.findall(r"[A-Za-z][A-Za-z0-9_+-]{2,}", f"{no_hash} {instructions} {clean_script}")
    tags = []
    seen = set()
    for tok in tokens:
        low = tok.lower()
        if low in _STOP or low in seen:
            continue
        seen.add(low)
        tags.append(tok if any(c.isupper() for c in tok[1:]) or tok.isupper() else low)
        if len(tags) >= 5:
            break
    for default_tag in ("programming", "developer tools", "software engineering", "coding", "tech"):
        if len(tags) >= 5:
            break
        if default_tag.lower() not in seen:
            seen.add(default_tag.lower())
            tags.append(default_tag)

    return {
        "title": no_hash,
        "description": description,
        "tags": tags[:5],
        "pinned_comment": "Have you tried this workflow in production yet? What bottleneck did you hit?",
        "category_id": "28",
    }


def _reset_router_state_safe() -> None:
    try:
        from worker.llm_router import reset_router_state
    except ImportError:
        try:
            from llm_router import reset_router_state
        except ImportError:
            return
    try:
        reset_router_state()
    except Exception:
        pass


def _is_youtube_reauth_error(exc: BaseException) -> bool:
    if type(exc).__name__ == "YouTubeReauthError":
        return True
    try:
        from worker.youtube_uploader import YouTubeReauthError
        if isinstance(exc, YouTubeReauthError):
            return True
    except Exception:
        pass
    return False


def _redact_secret_values(text: str) -> str:
    out = str(text or "")
    for key in (
        "SUPABASE_SERVICE_ROLE_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "YOUTUBE_CLIENT_SECRET",
        "WP_APP_PASSWORD",
        "WP_USERNAME",
        "ELEVENLABS_API_KEY",
        "CLOUDFLARE_API_TOKEN",
        "GITHUB_PAT",
        "GITHUB_TOKEN",
    ):
        val = (os.environ.get(key) or "").strip()
        if len(val) >= 6 and val in out:
            out = out.replace(val, "[REDACTED]")
    return out


def process_render_job(job_id: str) -> None:
    _reset_router_state_safe()
    try:
        from worker.config import get_channel_watermark, get_genai_client
        from worker.director_agent import (
            extract_word_timestamps,
            pass1_generate_script,
            pass2_direct_storyboard,
            synthesize_and_clean_audio,
        )
        from worker.ingest import ingest_job_source
        from worker.render_pipeline import compile_qa_and_render
        from worker.youtube_strategist import generate_youtube_strategy
        from worker.youtube_uploader import upload_job_to_youtube
    except ImportError:
        from config import get_channel_watermark, get_genai_client
        from director_agent import (
            extract_word_timestamps,
            pass1_generate_script,
            pass2_direct_storyboard,
            synthesize_and_clean_audio,
        )
        from ingest import ingest_job_source
        from render_pipeline import compile_qa_and_render
        from youtube_strategist import generate_youtube_strategy
        from youtube_uploader import upload_job_to_youtube

    sb = get_supabase_admin()
    genai_client = get_genai_client()
    work_dir = ROOT_DIR / ".temp" / "jobs" / job_id
    stage = "init"
    should_cleanup = False

    try:
        stage = "fetch_job"
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")

        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before start; halting cleanly.")
            should_cleanup = True
            return

        job_meta_pre = ((job.get("storyboard_json") or {}).get("meta") if isinstance(job.get("storyboard_json"), dict) else None) or {}
        format_mode = str(job.get("format_mode") or job_meta_pre.get("format_mode") or "short_9x16").strip()
        if format_mode == "long_16x9":
            process_longform_render_job(job_id)
            should_cleanup = True
            return

        if os.getenv("BLENDER3D_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}:
            from worker.blender3d.hybrid import resolve_blender_mode
            _b3d_mode, _b3d_style, _b3d_quality, _b3d_max_sec = resolve_blender_mode(
                {
                    **job_meta_pre,
                    "format_mode": format_mode,
                    "render_mode": job.get("render_mode") or job_meta_pre.get("render_mode"),
                }
            )
            if _b3d_mode in ("hybrid", "full_3d"):
                stage = f"blender3d_{_b3d_mode}"
                from worker.blender3d.shorts_hybrid import run_shorts_blender_job
                run_shorts_blender_job(
                    sb=sb,
                    job=job,
                    work_dir=work_dir,
                    render_mode=_b3d_mode,
                    style=_b3d_style,
                    quality=_b3d_quality,
                    max_3d_sec=_b3d_max_sec,
                )
                should_cleanup = True
                return

        watermark = get_channel_watermark(job.get("watermark_text"))
        instructions = (job.get("instructions") or "").strip()
        render_style = (job.get("render_style") or os.getenv("JOB_RENDER_STYLE") or "auto").strip()

        # 1. Source Ingestion & Scripting
        import time as _time
        stage_timings: Dict[str, float] = {}
        t_s0 = _time.monotonic()
        stage = "ingest_script"
        update_job_status(
            sb, job_id,
            status="scripting",
            progress_percent=12,
            step_log="Ingesting source & writing high-retention script...",
            error_message=None,
        )
        source_text = ingest_job_source(sb, job, work_dir)
        from worker.companion import Companion
        companion = Companion(sb,job)
        source_text = companion.begin(source_text)
        ViralScriptOutput = None
        job_fingerprint = persist_stage_bundle = restore_latest_stage_bundle = None
        try:
            from worker.director_agent import ViralScriptOutput
            from worker.longform_recovery import (
                job_fingerprint,
                persist_stage_bundle,
                restore_latest_stage_bundle,
            )
        except Exception as resume_import_exc:
            print(f"[Worker:{job_id[:8]}] Checkpoint helpers unavailable ({type(resume_import_exc).__name__}).")
        work_dir.mkdir(parents=True, exist_ok=True)
        fingerprint = job_fingerprint(job) if job_fingerprint else ""
        if restore_latest_stage_bundle and fingerprint:
            restore_latest_stage_bundle(
                sb, job_id, work_dir, fingerprint, ("directing", "sync", "tts", "script")
            )
        script_path = work_dir / "script.json"
        script = None
        if script_path.is_file() and ViralScriptOutput is not None:
            try:
                payload = json.loads(script_path.read_text(encoding="utf-8"))
                hook_selection = payload.pop("hook_selection", None) if isinstance(payload, dict) else None
                script = ViralScriptOutput.model_validate(payload)
                if hook_selection:
                    script.hook_selection = hook_selection
                print(f"[Worker:{job_id[:8]}] Resumed script checkpoint; skipping regeneration.")
            except Exception as resume_exc:
                print(f"[Worker:{job_id[:8]}] Script checkpoint unusable ({type(resume_exc).__name__}); regenerating.")
                script = None
        if script is None:
            script = pass1_generate_script(genai_client, source_text, instructions, watermark)
            if hasattr(script, "model_dump"):
                payload = script.model_dump()
                payload["hook_selection"] = getattr(script, "hook_selection", None)
                script_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
                if persist_stage_bundle and fingerprint:
                    persist_stage_bundle(
                        sb, job_id, work_dir, fingerprint, "script",
                        artifacts={"script.json": str(script_path)},
                        include_patterns=("script.json", "checkpoint_manifest.json"),
                    )
        stage_timings["script_sec"] = round(_time.monotonic() - t_s0, 2)

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before TTS; halting cleanly.")
            should_cleanup = True
            return

        update_job_status(
            sb, job_id,
            status="audio",
            progress_percent=28,
            step_log="Generating studio voiceover...",
            extra={"generated_script": script.spoken_narration},
        )

        companion.prepare(script.spoken_narration)
        # 2. Voiceover + Clean Audio
        stage = "audio_tts"
        t_t0 = _time.monotonic()
        job_meta = ((job.get("storyboard_json") or {}).get("meta") if isinstance(job.get("storyboard_json"), dict) else None) or {}
        voice_preset = str(job.get("voice_preset") or job_meta.get("voice_preset") or "fenrir_investigative").strip()
        bgm_preset = str(job.get("bgm_preset") or job_meta.get("bgm_preset") or "auto").strip()
        print(f"[Worker:{job_id[:8]}] Resolved audio presets: voice_preset={voice_preset}, bgm_preset={bgm_preset}")
        clean_audio = work_dir / "voiceover_en_clean.mp3"
        if clean_audio.is_file() and clean_audio.stat().st_size > 0:
            print(f"[Worker:{job_id[:8]}] Resumed TTS checkpoint; skipping voiceover regeneration.")
        else:
            clean_audio = synthesize_and_clean_audio(
                script.spoken_narration,
                work_dir,
                narration_beats=getattr(script, "narration_beats", None),
                voice_preset=voice_preset,
            )
            if persist_stage_bundle and fingerprint:
                persist_stage_bundle(
                    sb, job_id, work_dir, fingerprint, "tts",
                    artifacts={"script.json": str(script_path), "voiceover_en_clean.mp3": str(clean_audio)},
                    include_patterns=("script.json", "voiceover_en_clean.mp3", "checkpoint_manifest.json"),
                )
        stage_timings["tts_sec"] = round(_time.monotonic() - t_t0, 2)

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before Whisper sync; halting cleanly.")
            should_cleanup = True
            return

        # 3. Word-Level Whisper Alignment + Ground-Truth Script Alignment
        t_direction = _time.monotonic()
        stage = "whisper_sync"
        update_job_status(sb, job_id, status="syncing", progress_percent=42, step_log="Running faster-whisper + ground-truth script alignment...")
        ts_path = work_dir / "timestamps.json"
        if ts_path.is_file() and ts_path.stat().st_size > 0:
            timestamps_data = json.loads(ts_path.read_text(encoding="utf-8"))
            print(f"[Worker:{job_id[:8]}] Resumed sync checkpoint; skipping Whisper regeneration.")
        else:
            timestamps_data = extract_word_timestamps(clean_audio, ts_path, canonical_script=script.spoken_narration)
            if persist_stage_bundle and fingerprint:
                persist_stage_bundle(
                    sb, job_id, work_dir, fingerprint, "sync",
                    artifacts={
                        "script.json": str(script_path),
                        "voiceover_en_clean.mp3": str(clean_audio),
                        "timestamps.json": str(ts_path),
                    },
                    include_patterns=("script.json", "voiceover_en_clean.mp3", "timestamps.json", "checkpoint_manifest.json"),
                )

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before storyboarding; halting cleanly.")
            should_cleanup = True
            return

        # 4. AI Visual Direction
        stage = "directing_storyboard"
        update_job_status(sb, job_id, status="directing", progress_percent=54, step_log=f"Directing storyboard (render_style={render_style}) locked to word timestamps...")
        storyboard_path = work_dir / "storyboard.json"
        storyboard = None
        if storyboard_path.is_file() and storyboard_path.stat().st_size > 0:
            try:
                raw_board = json.loads(storyboard_path.read_text(encoding="utf-8"))
                try:
                    from worker.scene_artist import BespokeStoryboard
                    storyboard = BespokeStoryboard.model_validate(raw_board)
                except Exception:
                    if isinstance(raw_board, dict) and raw_board.get("scenes"):
                        storyboard = raw_board
                    else:
                        raise
                print(f"[Worker:{job_id[:8]}] Resumed directing checkpoint; skipping storyboard regeneration.")
            except Exception as resume_exc:
                print(f"[Worker:{job_id[:8]}] Directing checkpoint unusable ({type(resume_exc).__name__}); regenerating.")
                storyboard = None
        if storyboard is None:
            storyboard = pass2_direct_storyboard(
                genai_client,
                script,
                timestamps_data,
                instructions,
                watermark,
                render_style=render_style,
                work_dir=work_dir,
            )
            dumped = storyboard.model_dump() if hasattr(storyboard, "model_dump") else storyboard
            if isinstance(dumped, dict):
                storyboard_path.write_text(json.dumps(dumped, indent=2), encoding="utf-8")
                if persist_stage_bundle and fingerprint:
                    persist_stage_bundle(
                        sb, job_id, work_dir, fingerprint, "directing",
                        artifacts={
                            "script.json": str(script_path),
                            "voiceover_en_clean.mp3": str(clean_audio),
                            "timestamps.json": str(ts_path),
                            "storyboard.json": str(storyboard_path),
                        },
                        include_patterns=(
                            "script.json",
                            "voiceover_en_clean.mp3",
                            "timestamps.json",
                            "storyboard.json",
                            "checkpoint_manifest.json",
                        ),
                    )

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before Playwright render; halting cleanly.")
            should_cleanup = True
            return

        stage_timings["alignment_direction_sec"] = round(_time.monotonic() - t_direction, 2)
        # 5. Compile + Visual QA + Render + Storage Upload
        stage = "rendering_qa"
        render_out = compile_qa_and_render(
            sb=sb,
            genai_client=genai_client,
            job_id=job_id,
            storyboard=storyboard,
            timestamps_path=ts_path,
            audio_path=clean_audio,
            watermark=watermark,
            work_dir=work_dir,
            stage_timings=stage_timings,
            job_row=job,
        )

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before YouTube strategy/upload; halting cleanly.")
            should_cleanup = True
            return

        from worker.companion import description
        current = sb.table("video_jobs").select("storyboard_json").eq("id",job_id).single().execute().data
        verdict = ((current.get('storyboard_json') or {}).get('meta') or {}).get('qa_report') or {}
        companion.rendered(verdict.get('passed') is True)
        # 6. YouTube Growth Strategist
        stage = "youtube_strategy"
        update_job_status(
            sb, job_id,
            status="strategizing",
            progress_percent=88,
            step_log="Generating YouTube Shorts CTR title, tags & pinned question...",
            extra={
                "video_storage_path": render_out["video_storage_path"],
                "video_public_url": render_out["video_public_url"],
                "thumbnail_public_url": render_out["thumbnail_public_url"],
            },
        )
        meta_fallback_used = False
        try:
            yt_meta = generate_youtube_strategy(genai_client, script.spoken_narration, instructions)
            meta_updates = {
                "yt_title": yt_meta.title,
                "yt_description": description(yt_meta.description, companion.state.get("url")),
                "yt_tags": yt_meta.tags,
                "yt_pinned_comment": yt_meta.pinned_comment,
                "yt_category_id": yt_meta.category_id,
            }
        except Exception as meta_exc:
            meta_fallback_used = True
            print(f"[Worker:{job_id[:8]}] WARNING: YouTube metadata generation failed ({type(meta_exc).__name__}: {str(meta_exc)[:200]}); preserving rendered Short with fallback metadata.")
            fallback = build_fallback_youtube_metadata(
                script_text=script.spoken_narration,
                instructions=instructions,
                topic_hint=str(job.get("title") or job_meta.get("topic") or ""),
            )
            meta_updates = {
                "yt_title": fallback["title"],
                "yt_description": description(fallback["description"], companion.state.get("url")),
                "yt_tags": fallback["tags"],
                "yt_pinned_comment": fallback["pinned_comment"],
                "yt_category_id": fallback["category_id"],
            }

        publish_mode = job.get("publish_mode", "review_before_upload")
        if meta_fallback_used or publish_mode not in ("auto_public", "auto_unlisted") or companion.state.get("social")=="waiting for review":
            update_job_status(
                sb, job_id,
                status="awaiting_review",
                progress_percent=90,
                step_log=(
                    "Ready for review (fallback YouTube metadata applied after strategy error)."
                    if meta_fallback_used
                    else "Ready for mobile preview & YouTube publish approval."
                ),
                error_message=None,
                extra=meta_updates,
            )
        else:
            if is_job_cancelled(sb, job_id):
                print(f"[Worker:{job_id[:8]}] Job cancelled before auto-upload; halting cleanly.")
                should_cleanup = True
                return
            refreshed = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data
            qa_rep = ((refreshed.get("storyboard_json") or {}).get("meta") or {}).get("qa_report") or {}
            from worker.delivery import eligible_for_auto_upload
            qa_score = int(qa_rep.get("score") or 0)
            min_qa = max(88, int(job_meta.get("min_qa_score") or os.getenv("AUTOPILOT_MIN_QA_SCORE", "88")))
            if not eligible_for_auto_upload(qa_rep, min_qa):
                update_job_status(
                    sb, job_id,
                    status="awaiting_review",
                    progress_percent=90,
                    step_log=f"Manual review required. QA {qa_score}/100, minimum {min_qa}.",
                    error_message=None,
                    extra=meta_updates,
                )
            else:
                stage = "youtube_publish"
                update_job_status(sb, job_id, progress_percent=91, step_log="Auto-publishing to YouTube...", extra=meta_updates)
                refreshed = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data
                upload_job_to_youtube(
                    sb,
                    refreshed,
                    work_dir,
                    local_mp4_path=render_out["local_mp4"],
                    local_cover_path=render_out.get("local_cover"),
                )
        should_cleanup = True

    except Exception as exc:
        err_trace = traceback.format_exc()
        print(err_trace)
        run_url = _github_run_url()
        url_tag = f" | Run: {run_url}" if run_url else ""
        if _is_youtube_reauth_error(exc):
            clean_msg = _redact_secret_values(str(exc))
            concise_err = f"{clean_msg[:220]}{url_tag}"
            full_err = f"{clean_msg[:700]}{url_tag}"[:780]
        else:
            safe_exc = _redact_secret_values(str(exc))
            concise_err = f"{type(exc).__name__} [{stage}]: {safe_exc[:220]}{url_tag}"
            full_err = f"{type(exc).__name__} [{stage}]: {safe_exc[:600]}{url_tag}"[:780]
        update_job_status(
            sb, job_id,
            status="failed",
            step_log=concise_err[:240],
            error_message=full_err,
        )
        print(f"[Worker:{job_id[:8]}] Preserving local work_dir for recovery/debugging: {work_dir}")
        # Keep a finished MP4 if a later metadata/upload stage failed.
        local_mp4 = work_dir / f"{job_id}.mp4"
        if local_mp4.is_file() and local_mp4.stat().st_size > 0:
            print(f"[Worker:{job_id[:8]}] Preserved completed Short export at {local_mp4.name}.")
        raise
    finally:
        if should_cleanup and work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def process_upload_only_job(job_id: str) -> None:
    _reset_router_state_safe()
    try:
        from worker.youtube_uploader import upload_job_to_youtube
    except ImportError:
        from youtube_uploader import upload_job_to_youtube

    sb = get_supabase_admin()
    work_dir = ROOT_DIR / ".temp" / "jobs" / f"{job_id}_upload"
    should_cleanup = False
    try:
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")
        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before upload-only; halting cleanly.")
            should_cleanup = True
            return
        upload_job_to_youtube(sb, job, work_dir, privacy_override="public" if job.get("publish_mode") != "auto_unlisted" else "unlisted")
        should_cleanup = True
    except Exception as exc:
        print(traceback.format_exc())
        if _is_youtube_reauth_error(exc):
            clean_msg = _redact_secret_values(str(exc))
            step_log = clean_msg[:240]
            err_msg = clean_msg[:800]
        else:
            step_log = "YouTube upload failed."
            err_msg = f"{type(exc).__name__}: {_redact_secret_values(str(exc))[:800]}"
        update_job_status(
            sb, job_id,
            status="failed",
            step_log=step_log,
            error_message=err_msg,
        )
        raise
    finally:
        if should_cleanup and work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def run_daemon(poll_interval: int = 15) -> None:
    print(f"[Daemon] Polling Supabase `video_jobs` every {poll_interval}s...")
    sb = get_supabase_admin()
    while True:
        try:
            res = (
                sb.table("video_jobs")
                .select("id")
                .eq("status", "queued")
                .order("created_at", desc=False)
                .limit(1)
                .execute()
            )
            rows = res.data or []
            if rows:
                _reset_router_state_safe()
                process_render_job(rows[0]["id"])
        except Exception as err:
            print(f"[Daemon Error] {err}")
        time.sleep(poll_interval)


def _classify_wp_failure(exc: BaseException) -> str:
    name = type(exc).__name__
    if name == "RegistryNetworkError":
        return "registry_network"
    if name == "YouTubeReauthError":
        return "reauth"
    if name == "ValidationError":
        return "validation"
    if name == "Hold" or isinstance(exc, ValueError):
        return "hold"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "runtime"


def process_wp_publish_job(job_id: str, wp_status: Optional[str] = None) -> None:
    sb = get_supabase_admin()
    wp_work_dir = ROOT_DIR / ".temp" / "jobs" / f"{job_id}_wp"
    companion = None
    should_cleanup = False
    try:
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")
        from worker.companion import Companion, Hold
        companion = Companion(sb, job)
        if (wp_status or os.getenv("WP_PUBLISH_STATUS")) == "publish":
            companion.publish(os.getenv("WP_REVISION", ""))
        else:
            if ((job.get("storyboard_json") or {}).get("meta") or {}).get("fetchup_article"):
                raise Hold("Existing article. Review in Editorial.")
            if companion.get('publication.json'):
                raise Hold("Release started. Use retry verification instead.")
            if companion.get("recovery.json"):
                raise Hold("Review the preserved recovery evidence before requesting a new draft.")
            if not job.get("video_storage_path") or not job.get("generated_script"):
                raise Hold("A finished render is required.")
            source_text = job.get("raw_text") or ""
            if str(job.get("source_type") or "text").strip().lower() == "file":
                try:
                    from worker.ingest import ingest_job_source
                except ImportError:
                    from ingest import ingest_job_source
                source_text = ingest_job_source(sb, job, wp_work_dir)
            companion.begin(source_text)
            companion.prepare(job["generated_script"])
            qa = ((job.get('storyboard_json') or {}).get('meta') or {}).get('qa_report') or {}
            companion.rendered(qa.get('passed', qa.get('pass')) is True)
        should_cleanup = True
    except Exception as exc:
        failure_class = _classify_wp_failure(exc)
        safe_msg = _redact_secret_values(str(exc))[:360]
        if companion is not None:
            try:
                events = companion.state.get("events") or []
                last_state = events[-1].get("state") if events else ""
                if last_state == "editorial_hold":
                    companion.state["failure_class"] = failure_class
                    companion.put("lifecycle.json", companion.state)
                else:
                    companion.record(
                        "editorial_hold" if failure_class == "hold" else "failed",
                        failure_class=failure_class,
                        error=safe_msg or f"{type(exc).__name__} during companion workflow",
                        article="private preview" if companion.state.get("revision") else ("held" if failure_class == "hold" else "failed"),
                    )
            except Exception as rec_exc:
                print("[FetchUp] Could not persist failure classification:", type(rec_exc).__name__)
        print(f"[FetchUp] Review publication state: class={failure_class} type={type(exc).__name__}")
        raise RuntimeError(f"Companion workflow stopped ({failure_class}). Inspect Studio.") from None
    finally:
        if should_cleanup and wp_work_dir.exists():
            shutil.rmtree(wp_work_dir, ignore_errors=True)


def process_longform_render_job(job_id: str) -> None:
    """Isolated 16:9 Remotion v4 long-form render pipeline (never alters 9:16 Shorts)."""
    _reset_router_state_safe()
    sb = get_supabase_admin()
    work_dir = ROOT_DIR / ".temp" / "longform_jobs" / job_id
    should_cleanup = False
    try:
        try:
            from worker.longform_pipeline import run_longform_end_to_end
        except ImportError:
            from longform_pipeline import run_longform_end_to_end

        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            should_cleanup = True
            return
        run_longform_end_to_end(sb=sb, job_id=job_id, work_dir=work_dir)
        should_cleanup = True
    except Exception as exc:
        print(traceback.format_exc())
        if "QA Gate Failed" not in str(exc):
            safe_err = _redact_secret_values(str(exc))
            update_job_status(
                sb, job_id,
                status="failed",
                step_log=f"Long-form render failed: {safe_err[:200]}",
                error_message=f"{type(exc).__name__} [longform]: {safe_err[:600]}",
            )
        print(f"[LongformWorker:{job_id[:8]}] Preserving local work_dir for recovery/debugging: {work_dir}")
        raise
    finally:
        if should_cleanup and work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def process_scout_longform_trends(topic_hint: str = "") -> None:
    sb = get_supabase_admin()
    try:
        from worker.longform_trend_scout import scout_longform_trends
    except ImportError:
        from longform_trend_scout import scout_longform_trends
    result = scout_longform_trends(sb=sb, topic_hint=topic_hint, persist_to_supabase=True)
    print(f"[LongformScout] Generated {len(result.get('pitches') or [])} long-form pitches ({result.get('model_used')}).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Viral ReelShort Studio Autonomous Worker")
    parser.add_argument("--job-id", help="Supabase video_jobs UUID")
    parser.add_argument(
        "--action",
        choices=["render", "upload-only", "publish-wp", "render-longform", "scout-longform"],
        default="render",
    )
    parser.add_argument("--wp-status", choices=["draft", "publish"], default=None)
    parser.add_argument("--topic-hint", default="", help="Optional topic hint for scout-longform")
    parser.add_argument("--daemon", action="store_true", help="Poll queued jobs continuously")
    args = parser.parse_args()

    if args.daemon:
        run_daemon()
        return 0

    if args.action == "scout-longform":
        process_scout_longform_trends(topic_hint=args.topic_hint)
        return 0

    if not args.job_id:
        parser.error("--job-id is required unless --daemon or --action scout-longform is set.")

    if args.action == "upload-only":
        process_upload_only_job(args.job_id)
    elif args.action == "publish-wp":
        process_wp_publish_job(args.job_id, wp_status=args.wp_status)
    elif args.action == "render-longform":
        process_longform_render_job(args.job_id)
    else:
        process_render_job(args.job_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
