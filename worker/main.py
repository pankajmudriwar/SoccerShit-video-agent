"""
Main Autonomous Cloud/Local Worker CLI (`worker/main.py`).
Supports:
  python worker/main.py --job-id <uuid>
  python worker/main.py --job-id <uuid> --action upload-only
  python worker/main.py --daemon
"""

from __future__ import annotations

import argparse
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


def process_render_job(job_id: str) -> None:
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

    try:
        stage = "fetch_job"
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")

        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before start; halting cleanly.")
            return

        job_meta_pre = ((job.get("storyboard_json") or {}).get("meta") if isinstance(job.get("storyboard_json"), dict) else None) or {}
        format_mode = str(job.get("format_mode") or job_meta_pre.get("format_mode") or "short_9x16").strip()
        if format_mode == "long_16x9":
            process_longform_render_job(job_id)
            return

        watermark = get_channel_watermark(job.get("watermark_text"))
        instructions = (job.get("instructions") or "").strip()
        render_style = (job.get("render_style") or os.getenv("JOB_RENDER_STYLE") or "auto").strip()

        # 1. Source Ingestion & Scripting
        import time as _time
        stage_timings: Dict[str, float] = {}
        t_s0 = _time.monotonic()
        stage = "ingest_script"
        update_job_status(sb, job_id, status="scripting", progress_percent=12, step_log="Ingesting source & writing high-retention script...")
        source_text = ingest_job_source(sb, job, work_dir)
        script = pass1_generate_script(genai_client, source_text, instructions, watermark)
        stage_timings["script_sec"] = round(_time.monotonic() - t_s0, 2)

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before TTS; halting cleanly.")
            return

        update_job_status(
            sb, job_id,
            status="audio",
            progress_percent=28,
            step_log="Generating studio voiceover...",
            extra={"generated_script": script.spoken_narration},
        )

        # 2. Voiceover + Clean Audio
        stage = "audio_tts"
        t_t0 = _time.monotonic()
        job_meta = ((job.get("storyboard_json") or {}).get("meta") if isinstance(job.get("storyboard_json"), dict) else None) or {}
        voice_preset = str(job.get("voice_preset") or job_meta.get("voice_preset") or "fenrir_investigative").strip()
        bgm_preset = str(job.get("bgm_preset") or job_meta.get("bgm_preset") or "auto").strip()
        print(f"[Worker:{job_id[:8]}] Resolved audio presets: voice_preset={voice_preset}, bgm_preset={bgm_preset}")
        clean_audio = synthesize_and_clean_audio(
            script.spoken_narration,
            work_dir,
            narration_beats=getattr(script, "narration_beats", None),
            voice_preset=voice_preset,
        )
        stage_timings["tts_sec"] = round(_time.monotonic() - t_t0, 2)

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before Whisper sync; halting cleanly.")
            return

        # 3. Word-Level Whisper Alignment + Ground-Truth Script Alignment
        stage = "whisper_sync"
        update_job_status(sb, job_id, status="syncing", progress_percent=42, step_log="Running faster-whisper + ground-truth script alignment...")
        ts_path = work_dir / "timestamps.json"
        timestamps_data = extract_word_timestamps(clean_audio, ts_path, canonical_script=script.spoken_narration)

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before storyboarding; halting cleanly.")
            return

        # 4. AI Visual Direction
        stage = "directing_storyboard"
        update_job_status(sb, job_id, status="directing", progress_percent=54, step_log=f"Directing storyboard (render_style={render_style}) locked to word timestamps...")
        storyboard = pass2_direct_storyboard(
            genai_client,
            script,
            timestamps_data,
            instructions,
            watermark,
            render_style=render_style,
            work_dir=work_dir,
        )

        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before Playwright render; halting cleanly.")
            return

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
            return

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
        yt_meta = generate_youtube_strategy(genai_client, script.spoken_narration, instructions)

        meta_updates = {
            "yt_title": yt_meta.title,
            "yt_description": yt_meta.description,
            "yt_tags": yt_meta.tags,
            "yt_pinned_comment": yt_meta.pinned_comment,
            "yt_category_id": yt_meta.category_id,
        }

        publish_mode = job.get("publish_mode", "review_before_upload")
        if publish_mode == "review_before_upload":
            update_job_status(
                sb, job_id,
                status="awaiting_review",
                progress_percent=90,
                step_log="Ready for mobile preview & YouTube publish approval.",
                extra=meta_updates,
            )
        else:
            if is_job_cancelled(sb, job_id):
                print(f"[Worker:{job_id[:8]}] Job cancelled before auto-upload; halting cleanly.")
                return
            refreshed = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data
            qa_rep = ((refreshed.get("storyboard_json") or {}).get("meta") or {}).get("qa_report") or {}
            qa_score = int(qa_rep.get("score") if qa_rep.get("score") is not None else 100)
            min_qa = int(os.getenv("AUTOPILOT_MIN_QA_SCORE", "88"))
            if qa_score < min_qa:
                print(f"[Worker:{job_id[:8]}] QA score {qa_score} < {min_qa}; holding in awaiting_review instead of auto-publishing.")
                update_job_status(
                    sb, job_id,
                    status="awaiting_review",
                    progress_percent=90,
                    step_log=f"QA score {qa_score}/100 below {min_qa}; held for manual review.",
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
                if (
                    (os.getenv("WP_AUTO_PUBLISH_GUIDE") or "").strip().lower() == "true"
                    and (os.getenv("WP_USERNAME") or "").strip()
                    and (os.getenv("WP_APP_PASSWORD") or "").strip()
                ):
                    try:
                        try:
                            from worker.wp_blog_publisher import publish_short_resource_to_fetchup
                        except ImportError:
                            from wp_blog_publisher import publish_short_resource_to_fetchup
                        post_yt_row = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data or refreshed
                        publish_short_resource_to_fetchup(sb, post_yt_row)
                    except Exception as wp_exc:
                        print(f"[Worker:{job_id[:8]}] Non-fatal post-YouTube FetchUp guide warning: {wp_exc}")

    except Exception as exc:
        err_trace = traceback.format_exc()
        print(err_trace)
        run_url = _github_run_url()
        url_tag = f" | Run: {run_url}" if run_url else ""
        concise_err = f"{type(exc).__name__} [{stage}]: {str(exc)[:220]}{url_tag}"
        update_job_status(
            sb, job_id,
            status="failed",
            step_log=concise_err[:240],
            error_message=f"{type(exc).__name__} [{stage}]: {str(exc)[:600]}{url_tag}"[:780],
        )
        raise
    finally:
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def process_upload_only_job(job_id: str) -> None:
    try:
        from worker.youtube_uploader import upload_job_to_youtube
    except ImportError:
        from youtube_uploader import upload_job_to_youtube

    sb = get_supabase_admin()
    work_dir = ROOT_DIR / ".temp" / "jobs" / f"{job_id}_upload"
    try:
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")
        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            print(f"[Worker:{job_id[:8]}] Job cancelled before upload-only; halting cleanly.")
            return
        upload_job_to_youtube(sb, job, work_dir, privacy_override="public" if job.get("publish_mode") != "auto_unlisted" else "unlisted")
    except Exception as exc:
        print(traceback.format_exc())
        update_job_status(
            sb, job_id,
            status="failed",
            step_log="YouTube upload failed.",
            error_message=f"{type(exc).__name__}: {str(exc)[:800]}",
        )
        raise
    finally:
        if work_dir.exists():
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
                process_render_job(rows[0]["id"])
        except Exception as err:
            print(f"[Daemon Error] {err}")
        time.sleep(poll_interval)


def process_wp_publish_job(job_id: str, wp_status: Optional[str] = None) -> None:
    t0 = time.monotonic()
    sb = get_supabase_admin()
    try:
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")
        save_github_run_id(sb, job_id)
        try:
            from worker.wp_blog_publisher import publish_short_resource_to_fetchup
        except ImportError:
            from wp_blog_publisher import publish_short_resource_to_fetchup

        article_meta = publish_short_resource_to_fetchup(sb, job, status_override=wp_status)
        elapsed = round(time.monotonic() - t0, 2)
        print(
            f"[Worker:{job_id[:8]}] Phase timings: {{'wp_publish': {elapsed}}} | "
            f"Published FetchUp guide ({article_meta['wp_post_status']}): {article_meta['wp_post_url']}"
        )
    except Exception as exc:
        print(traceback.format_exc())
        run_url = _github_run_url()
        url_tag = f" | Run: {run_url}" if run_url else ""
        msg = f"{type(exc).__name__} [wp_publish]: {str(exc)[:600]}{url_tag}"[:780]
        update_job_status(sb, job_id, step_log=msg[:240], error_message=msg)
        raise


def process_longform_render_job(job_id: str) -> None:
    """Isolated 16:9 long-form render pipeline (never alters 9:16 Shorts)."""
    sb = get_supabase_admin()
    work_dir = ROOT_DIR / ".temp" / "longform_jobs" / job_id
    try:
        from worker.config import get_genai_client
        from worker.ingest import ingest_job_source
        from worker.longform_director import direct_longform_storyboard, synthesize_longform_chapters_audio
        from worker.longform_renderer import render_longform_video
    except ImportError:
        from config import get_genai_client
        from ingest import ingest_job_source
        from longform_director import direct_longform_storyboard, synthesize_longform_chapters_audio
        from longform_renderer import render_longform_video

    try:
        res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
        job = res.data
        if not job:
            raise RuntimeError(f"Job {job_id} not found.")
        save_github_run_id(sb, job_id)
        if is_job_cancelled(sb, job_id):
            return

        work_dir.mkdir(parents=True, exist_ok=True)
        sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
        job_meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
        voice_preset = str(job.get("voice_preset") or job_meta.get("voice_preset") or "fenrir_investigative").strip()
        bgm_preset = str(job.get("bgm_preset") or job_meta.get("bgm_preset") or "auto").strip()
        print(f"[LongformWorker:{job_id[:8]}] Audio presets: voice_preset={voice_preset}, bgm_preset={bgm_preset}")

        update_job_status(sb, job_id, status="scripting", progress_percent=12, step_log="Scouting & writing 6-8 chapter 16:9 script...")
        source_text = ingest_job_source(sb, job, work_dir)
        genai_client = get_genai_client()
        raw_target_min = job.get("target_duration_min") or job_meta.get("target_duration_min") or 8
        try:
            target_duration_min = max(2, min(12, int(raw_target_min)))
        except Exception:
            target_duration_min = 8
        storyboard = direct_longform_storyboard(
            genai_client,
            source_text=source_text,
            instructions=(job.get("instructions") or "").strip(),
            pitch=job_meta.get("longform_pitch") if isinstance(job_meta.get("longform_pitch"), dict) else None,
            target_duration_min=target_duration_min,
            voice_preset=voice_preset,
        )
        if is_job_cancelled(sb, job_id):
            return

        update_job_status(sb, job_id, status="audio", progress_percent=30, step_log="Synthesizing chapter-by-chapter Gemini 3.8 TTS...")
        audio_out = synthesize_longform_chapters_audio(storyboard, work_dir, voice_preset=voice_preset)
        if is_job_cancelled(sb, job_id):
            return

        update_job_status(sb, job_id, status="rendering", progress_percent=65, step_log="Rendering 1920x1080 widescreen chapters & 1280x720 thumbnail...")
        render_longform_video(
            sb=sb,
            job_id=job_id,
            storyboard=audio_out["storyboard"],
            audio_path=audio_out["audio_path"],
            work_dir=work_dir,
            bgm_preset=bgm_preset,
            voice_preset=voice_preset,
        )
    except Exception as exc:
        print(traceback.format_exc())
        update_job_status(
            sb, job_id,
            status="failed",
            step_log=f"Long-form render failed: {str(exc)[:200]}",
            error_message=f"{type(exc).__name__} [longform]: {str(exc)[:600]}",
        )
        raise
    finally:
        if work_dir.exists():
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
