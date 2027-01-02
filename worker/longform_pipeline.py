"""
Isolated 16:9 Long-Form Remotion v4 Pipeline Orchestrator (`worker/longform_pipeline.py`).
Supports both:
  1. Split 3-job GitHub Actions matrix mode (`prepare` -> `render_chunks` -> `stitch-qa-upload`)
  2. Unified local/CLI end-to-end execution (`run_end_to_end`)
Zero modifications to 9:16 Shorts (`render_pipeline.py`).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import sync_playwright

_WORKER_DIR = str(Path(__file__).resolve().parent)
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
for _p in (_REPO_ROOT, _WORKER_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats
from worker.config import ROOT_DIR, get_genai_client, get_supabase_admin, update_job_status
from worker.ingest import ingest_job_source
from worker.longform_audio import mix_longform_master_audio
from worker.longform_director import direct_longform_storyboard, synthesize_longform_chapters_audio
from worker.longform_qa import build_full_arc_contact_sheet, run_gemini_vision_qa, run_pixel_motion_gate, verify_audio_true_peak
from worker.longform_renderer import capture_evidence_screenshot, enforce_supabase_size_limit
from worker.longform_illustrations import illustrated_shots, repeated_lines
from worker.longform_recovery import (
    explain_failure,
    job_fingerprint,
    motion_needs_repair,
    record_failure,
    reusable_prep,
    persist_stage_bundle,
    restore_checkpoint_bundle,
    restore_latest_stage_bundle,
    save_stage_checkpoint,
    still_or_broken_motion,
    write_checkpoint,
)
from worker.llm_router import reset_router_state
from worker.longform_thumbnail import generate_longform_thumbnail_candidates
from worker.verified_evidence import build_verified_evidence_bundle, save_evidence_bundle


def stage_prep_media(prep_dir: Path) -> None:
    """Copy prepared evidence, clips, and 3D media into Remotion's public folder."""
    for name in ("evidence", "clips", "blender3d"):
        source = prep_dir / name
        if source.is_dir():
            shutil.copytree(source, ROOT_DIR / "remotion" / "public" / name, dirs_exist_ok=True)


def save_github_run_id(sb: Any, job_id: str) -> None:
    raw_run_id = (os.environ.get("GITHUB_RUN_ID") or "").strip()
    if not raw_run_id:
        return
    try:
        run_id = int(raw_run_id)
        sb.table("video_jobs").update({"github_run_id": run_id}).eq("id", job_id).execute()
    except Exception as exc:
        print(f"[LongformWorker:{job_id[:8]}] Non-fatal github_run_id update warning: {str(exc)[:120]}")


def is_job_cancelled(sb: Any, job_id: str) -> bool:
    try:
        res = sb.table("video_jobs").select("status").eq("id", job_id).maybe_single().execute()
        return ((res.data or {}).get("status") or "").strip().lower() == "cancelled"
    except Exception:
        return False


def _capture_verified_evidence(storyboard: Dict[str, Any], evidence_dir: Path) -> None:
    """Pre-capture max 2 verified web_capture screenshots; downgrade failed/blank ones to press_quote."""
    chapters = storyboard.get("chapters") or []
    needs_capture = any(
        (b.get("archetype") == "evidence_press_card" and b.get("evidence_mode") == "web_capture" and str(b.get("source_url") or "").startswith("http"))
        for ch in chapters
        for b in (ch.get("beats") or [])
    )
    if not needs_capture:
        return

    evidence_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True, channel="chrome")
        try:
            captured_count = 0
            used_urls: set[str] = set()
            for ch in chapters:
                ch_idx = int(ch.get("chapter_index") or 1)
                for b_idx, beat in enumerate(ch.get("beats") or []):
                    if beat.get("archetype") != "evidence_press_card" or beat.get("evidence_mode") != "web_capture":
                        continue
                    src_url = str(beat.get("source_url") or "").strip()
                    fname = f"spot_ch{ch_idx:02d}_b{b_idx + 1:02d}.png"
                    ev_png = evidence_dir / fname
                    if (
                        captured_count < 2
                        and src_url.startswith("http")
                        and src_url not in used_urls
                        and capture_evidence_screenshot(browser, src_url, ev_png)
                    ):
                        captured_count += 1
                        used_urls.add(src_url)
                        beat["captured_image_path"] = f"evidence/{fname}"
                        beat["captured_image_uri"] = ev_png.resolve().as_uri()
                    else:
                        beat["evidence_mode"] = "press_quote"
                        beat["source_url"] = ""
                        beat["focus_box"] = None
                        beat["quote_text"] = beat.get("quote_text") or beat.get("headline") or ""
                        beat["highlight_phrase"] = beat.get("highlight_phrase") or beat.get("headline") or ""
        finally:
            browser.close()


_GENERIC_EXCERPT_MARKERS = {"google news", "news", "n/a", "none", "loading", "preview only"}


def build_fact_evidence(source_text: str, evidence_excerpt: str, min_chars: int = 120) -> str:
    """Combine original source_text with a valid research excerpt without dropping source facts.

    Ignores empty, generic (e.g. 'Google News'), or < min_chars excerpts so the fact checker
    never loses the full source the script writer saw.
    """
    src = str(source_text or "").strip()
    exc = str(evidence_excerpt or "").strip()
    if not exc:
        return src
    norm_exc = re.sub(r"\s+", " ", exc).strip().lower().strip(".:;,|-— ")
    if norm_exc in _GENERIC_EXCERPT_MARKERS or len(exc) < min_chars:
        return src
    if not src:
        return exc
    if exc in src:
        return src
    if src in exc:
        return exc
    return f"{src}\n\n{exc}"


def _is_true_peak_only_failure(audio_res: Dict[str, Any]) -> bool:
    """Return True only when audio_gate failed strictly due to post-AAC true-peak overshoot."""
    issues = [str(x).strip() for x in (audio_res.get("issues") or []) if str(x).strip()]
    if not issues:
        return False
    return all("true-peak" in i.lower() and "exceeds" in i.lower() for i in issues)


def remux_audio_with_limiter(final_mp4: Path, master_wav: Optional[Path] = None, limit: float = 0.631) -> Path:
    """Re-mux video stream with a tighter pre-AAC brickwall limiter (default 0.631 / -4.0 dBFS)."""
    tmp_mp4 = final_mp4.with_suffix(".remux.tmp.mp4")
    if master_wav is not None and Path(master_wav).exists():
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(final_mp4),
            "-i", str(master_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-af", f"apad,alimiter=limit={limit}:attack=5:release=50:level=0",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart",
            str(tmp_mp4),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(final_mp4),
            "-map", "0:v:0", "-map", "0:a:0",
            "-c:v", "copy",
            "-af", f"apad,alimiter=limit={limit}:attack=5:release=50:level=0",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart",
            str(tmp_mp4),
        ]
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
    tmp_mp4.replace(final_mp4)
    return final_mp4


_NATIVE_LIBRARY_ARCHETYPES = {
    "radial_map", "ranked_pillars", "live_code_tdd", "scrubbing_timeline_ruler", "animated_cta_card",
}


def _scene_has_validated_native_payload(scene: Dict[str, Any]) -> bool:
    arch = str(scene.get("archetype") or "")
    if arch == "mechanism_flow":
        return isinstance(scene.get("nodes"), list) and len(scene["nodes"]) >= 2
    if arch == "clash_scorecard":
        return isinstance(scene.get("rows"), list) and len(scene["rows"]) >= 2
    if arch == "evidence_press_card":
        if scene.get("evidence_mode") == "web_capture" and (scene.get("captured_image_path") or scene.get("captured_image_uri")):
            return True
        return bool(str(scene.get("quote_text") or "").strip()) and bool(
            str(scene.get("publication_name") or "").strip() or str(scene.get("source_url") or "").strip()
        )
    if arch == "economics_chart":
        series = scene.get("series") or []
        return isinstance(series, list) and any(
            isinstance(ser, dict) and (len(ser.get("raw_points") or []) >= 2 or len(ser.get("points") or []) >= 2)
            for ser in series
        )
    if arch == "timeline_escalation":
        return isinstance(scene.get("milestones"), list) and len(scene["milestones"]) >= 2
    if arch == "story_metaphor_stage":
        markup = str(scene.get("svg_markup") or "")
        return "<svg" in markup and not re.search(r"preview\s+only|legacy\s+friction", markup, re.I)
    if arch == "editorial_headline_hook":
        hl = str(scene.get("headline") or "").strip()
        return bool(hl) and not re.search(r"preview\s+only", hl, re.I)
    return False


def _compute_full_canvas_ratio(props: Dict[str, Any]) -> float:
    scenes = props.get("scenes") or []
    if not scenes:
        return 0.0
    motion = props.get("motion") or []
    full = 0
    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        vis = scene.get("visual") if isinstance(scene.get("visual"), dict) else {}
        if scene.get("blenderClip"):
            full += 1
        elif str(scene.get("archetype") or "") in _NATIVE_LIBRARY_ARCHETYPES:
            full += 1
        elif vis.get("layout") == "full":
            full += 1
        elif _scene_has_validated_native_payload(scene):
            full += 1
        elif idx < len(motion) and motion[idx] and not scene.get("surface"):
            full += 1
    return round(full / len(scenes), 3)


def finalize_longform_script(
    storyboard: Dict[str, Any],
    source_text: str,
    instructions: str,
    evidence_excerpt: str,
    evidence_bundle: Any = None,
) -> Dict[str, Any]:
    """Apply the opening, repair repeats, then run the fact check last.

    Spoken text may change after a passing fact check only if the same check runs again.
    """
    from worker.opening_hooks import apply_opening_to_longform
    from worker.longform_semantic import repair_reviewed_narration
    from worker.longform_director import repair_repeated_chapters
    from worker.longform_illustrations import MIN_SCRIPT_WORDS, _word_count

    instructions = (instructions or "").strip()
    fact_evidence = build_fact_evidence(source_text, evidence_excerpt)
    apply_opening_to_longform(storyboard, source_text, instructions)
    repair_repeated_chapters(storyboard, source_text)
    apply_opening_to_longform(storyboard, source_text, instructions)
    repair_reviewed_narration(storyboard, fact_evidence, evidence_bundle=evidence_bundle)
    if repeated_lines([b for ch in storyboard["chapters"] for b in ch["beats"]], []):
        repair_repeated_chapters(storyboard, source_text)
        apply_opening_to_longform(storyboard, source_text, instructions)
        repair_reviewed_narration(storyboard, fact_evidence, evidence_bundle=evidence_bundle)
        if repeated_lines([b for ch in storyboard["chapters"] for b in ch["beats"]], []):
            raise ValueError(
                "Repeated narration after chapter repair. Review the script before synthesis."
            )
    words = _word_count(storyboard.get("chapters") or [])
    if words < MIN_SCRIPT_WORDS:
        raise ValueError(
            f"Repeated narration after chapter repair. Script fell below the {MIN_SCRIPT_WORDS}-word floor."
        )
    return storyboard


def prepare_longform_job(
    sb: Any,
    job_id: str,
    out_dir: Path,
    github_output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Job 1 (`prepare`):
      1. direct_longform_storyboard
      2. synthesize_longform_chapters_audio (with faster-whisper word timestamps)
      3. pre-capture verified web_capture evidence images
      4. compile_micro_beats + validate_micro_beats
      5. generate_longform_thumbnail (thumbnail.jpg)
      6. mix_longform_master_audio (master.wav with -14.0 LUFS & true-peak <= -1.0 dBFS assertion)
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / "_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    res = sb.table("video_jobs").select("*").eq("id", job_id).single().execute()
    job = res.data
    if not job:
        raise RuntimeError(f"Job {job_id} not found.")
    reset_router_state()
    save_github_run_id(sb, job_id)
    if is_job_cancelled(sb, job_id):
        raise RuntimeError("Job cancelled before prepare_longform_job.")

    from worker.longform_preflight import preflight, compact
    fingerprint = job_fingerprint(job)
    if not reusable_prep(out_dir, fingerprint):
        restore_checkpoint_bundle(sb, job_id, out_dir, fingerprint, stage="prepare")
        restore_latest_stage_bundle(sb, job_id, out_dir, fingerprint, ("tts", "script"))
    if reusable_prep(out_dir, fingerprint):
        from worker.animation_style import apply_style_to_prep
        apply_style_to_prep(out_dir, job)
        props = preflight(out_dir / "props.json")
        storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
        total_chunks = 1 if float(props.get("total_duration_sec") or 0.0) <= 90.0 else 6
        chunk_matrix = list(range(total_chunks))
        if github_output_path:
            with open(github_output_path, "a", encoding="utf-8") as gh_out:
                gh_out.write(f"total_chunks={total_chunks}\n")
                gh_out.write(f"chunk_matrix={json.dumps(chunk_matrix)}\n")
                gh_out.write(f"duration_sec={props['total_duration_sec']}\n")
        update_job_status(
            sb, job_id, status="rendering", progress_percent=45,
            step_log="Reused finished prepare assets from the previous attempt.",
            error_message=None,
        )
        return {
            "props_path": out_dir / "props.json",
            "master_wav": out_dir / "master.wav",
            "thumbnail_path": out_dir / "thumbnail.jpg",
            "total_chunks": total_chunks,
            "chunk_matrix": chunk_matrix,
            "props": props,
            "storyboard": storyboard,
            "audio_meta": props.get("audio_meta") or {},
        }

    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    job_meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
    voice_preset = str(job.get("voice_preset") or job_meta.get("voice_preset") or "fenrir_investigative").strip()
    bgm_preset = str(job.get("bgm_preset") or job_meta.get("bgm_preset") or "auto").strip()
    raw_target_min = job.get("target_duration_min") or job_meta.get("target_duration_min") or 6
    try:
        target_duration_min = max(5, min(7, int(raw_target_min)))
    except Exception:
        target_duration_min = 6

    if os.getenv("BLENDER3D_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}:
        from worker.blender3d.hybrid import resolve_blender_mode
        resolve_blender_mode(
            {
                **job_meta,
                "format_mode": str(job.get("format_mode") or job_meta.get("format_mode") or "long_16x9"),
                "render_mode": job.get("render_mode") or job_meta.get("render_mode"),
            }
        )

    source_text = ingest_job_source(sb, job, work_dir)
    genai_client = get_genai_client()
    from worker.companion import Companion
    companion=Companion(sb,job)
    source_text=companion.begin(source_text)
    research_data = companion.get("research.json") or {}
    primary_url = str(research_data.get("evidence_url") or job.get("source_url") or job_meta.get("source_url") or "").strip()
    evidence_bundle = build_verified_evidence_bundle(
        source_text,
        research_data=research_data,
        primary_url=primary_url,
    )
    evidence_bundle_path = out_dir / "evidence_bundle.json"
    save_evidence_bundle(evidence_bundle, evidence_bundle_path)
    script_ckpt_path = out_dir / "script_checkpoint.json"
    resumed_script = False
    if script_ckpt_path.is_file():
        try:
            storyboard = json.loads(script_ckpt_path.read_text(encoding="utf-8"))
            resumed_script = isinstance(storyboard, dict) and bool(storyboard.get("chapters"))
        except Exception:
            resumed_script = False
    if resumed_script:
        print(f"[LongformWorker:{job_id[:8]}] Resumed script checkpoint; skipping regeneration.")
        update_job_status(sb, job_id, status="scripting", progress_percent=18, step_log="Reused finished script from the previous attempt.", error_message=None)
    else:
        update_job_status(sb, job_id, status="scripting", progress_percent=12, step_log="Writing 6-act InsiderForce documentary script...", error_message=None)
        storyboard = direct_longform_storyboard(
            genai_client,
            source_text=source_text,
            instructions=(job.get("instructions") or "").strip(),
            pitch=job_meta.get("longform_pitch") if isinstance(job_meta.get("longform_pitch"), dict) else None,
            target_duration_min=target_duration_min,
            voice_preset=voice_preset,
            evidence_bundle=evidence_bundle,
        )
    from worker.longform_illustrations import _word_count
    evidence_excerpt = str(research_data.get("raw_excerpt") or "")
    if not resumed_script:
        finalize_longform_script(
            storyboard,
            source_text,
            (job.get("instructions") or "").strip(),
            evidence_excerpt,
            evidence_bundle=evidence_bundle,
        )
    if storyboard.get("hook_candidates") or storyboard.get("selected_hook_type"):
        storyboard.setdefault("meta", {})["hook_selection"] = {
            "selected_hook_type": str(storyboard.get("selected_hook_type") or ""),
            "selected_hook": str(storyboard.get("selected_hook_line") or storyboard.get("hook_line") or ""),
            "candidates": list(storyboard.get("hook_candidates") or [])[:5],
        }
        print(
            "[HookEngine] Long-form selected "
            f"{storyboard.get('selected_hook_type') or 'unknown'} "
            f"candidates={len(storyboard.get('hook_candidates') or [])} "
            f"line={str(storyboard.get('selected_hook_line') or (storyboard.get('hook_candidates') or [''])[0])[:140]!r}"
        )
    pf = (storyboard.get("meta") or {}).get("preflight") or {}
    pf_crit = int(pf.get("preflight_critical_count", 0))
    pf_minor = int(pf.get("preflight_minor_count", 0))
    print(f"[LongformWorker:{job_id[:8]}] preflight_critical_count={pf_crit} preflight_minor_count={pf_minor}")
    script=' '.join(b['spoken_text'] for ch in storyboard['chapters'] for b in ch['beats'])
    words=_word_count(storyboard.get("chapters") or [])
    note=""
    if words < 800 or storyboard.get("repair_note"):
        note=f" Script is shorter than the 5-7 minute target ({words} words) because repeats or thin source material were removed without padding."
        storyboard["repair_note"]=note.strip()
    pf_tag = f" (preflight_critical_count={pf_crit}, preflight_minor_count={pf_minor})" if (pf_crit or pf_minor) else ""
    update_job_status(sb,job_id,step_log=("Writing finished."+pf_tag+note)[:200], extra={'generated_script':script})
    companion.prepare(script)
    script_ckpt_path.write_text(json.dumps(storyboard, indent=2), encoding="utf-8")
    persist_stage_bundle(
        sb,
        job_id,
        out_dir,
        fingerprint,
        "script",
        artifacts={
            "script_checkpoint.json": str(script_ckpt_path),
            "evidence_bundle.json": str(evidence_bundle_path),
        },
        metadata={"words": words, "selected_hook_type": str(storyboard.get("selected_hook_type") or "")},
        include_patterns=("script_checkpoint.json", "evidence_bundle.json", "checkpoint_manifest.json"),
    )
    if is_job_cancelled(sb, job_id):
        raise RuntimeError("Job cancelled during scripting.")

    tts_audio_path = out_dir / "voiceover_longform.mp3"
    tts_words_path = out_dir / "longform_words.json"
    resumed_tts = (
        tts_audio_path.is_file()
        and tts_words_path.is_file()
        and (out_dir / "tts_checkpoint.json").is_file()
        and bool(storyboard.get("words") or storyboard.get("chapters"))
    )
    if resumed_tts:
        print(f"[LongformWorker:{job_id[:8]}] Resumed TTS checkpoint; skipping narration regeneration.")
        update_job_status(sb, job_id, status="audio", progress_percent=36, step_log="Reused finished narration from the previous attempt.", error_message=None)
        audio_out = {
            "audio_path": tts_audio_path,
            "timestamps_path": out_dir / "longform_timestamps.json",
            "words": json.loads(tts_words_path.read_text(encoding="utf-8")),
            "duration_sec": storyboard.get("total_duration_sec") or 0.0,
            "storyboard": storyboard,
        }
    else:
        update_job_status(sb, job_id, status="audio", progress_percent=28, step_log="Synthesizing narration and aligning chapter cues...")

        def chapter_progress(number, total, backup):
            if is_job_cancelled(sb, job_id):
                raise RuntimeError("Job cancelled during narration.")
            action = "Matching backup voice" if backup else "Recording narration"
            update_job_status(sb, job_id, status="audio", progress_percent=28 + int(12*(number-1)/total),
                              step_log=f"{action} for chapter {number} of {total}...")

        audio_out = synthesize_longform_chapters_audio(storyboard, work_dir, voice_preset=voice_preset,
                                                       on_chapter=chapter_progress)
        storyboard = audio_out["storyboard"]
        if Path(audio_out["audio_path"]).is_file():
            shutil.copy2(audio_out["audio_path"], tts_audio_path)
        tts_words_path.write_text(json.dumps(audio_out.get("words") or [], indent=2), encoding="utf-8")
        ts_src = Path(audio_out.get("timestamps_path") or "")
        if ts_src.is_file():
            shutil.copy2(ts_src, out_dir / "longform_timestamps.json")
        (out_dir / "script_checkpoint.json").write_text(json.dumps(storyboard, indent=2), encoding="utf-8")
    tts_ckpt_path = out_dir / "tts_checkpoint.json"
    tts_ckpt_path.write_text(
        json.dumps(
            {
                "duration_sec": audio_out.get("duration_sec") or storyboard.get("total_duration_sec") or 0.0,
                "word_count": len(audio_out.get("words") or []),
                "voice_preset": voice_preset,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    persist_stage_bundle(
        sb,
        job_id,
        out_dir,
        fingerprint,
        "tts",
        artifacts={
            "tts_checkpoint.json": str(tts_ckpt_path),
            "voiceover_longform.mp3": str(tts_audio_path),
            "longform_words.json": str(tts_words_path),
            "script_checkpoint.json": str(out_dir / "script_checkpoint.json"),
        },
        metadata={"word_count": len(audio_out.get("words") or [])},
        include_patterns=(
            "tts_checkpoint.json",
            "voiceover_longform.mp3",
            "longform_words.json",
            "longform_timestamps.json",
            "script_checkpoint.json",
            "evidence_bundle.json",
            "checkpoint_manifest.json",
        ),
    )
    if is_job_cancelled(sb, job_id):
        raise RuntimeError("Job cancelled during audio synthesis.")

    if storyboard.get("visual_world") != "context_mode":
        _capture_verified_evidence(storyboard, out_dir / "evidence")

    from worker.longform_resilience import validate_and_repair_scene_visuals
    props = compile_micro_beats(storyboard, words=audio_out.get("words"), evidence_bundle=evidence_bundle)
    props, scene_warn_1 = validate_and_repair_scene_visuals(props, validate_fn=validate_micro_beats, max_retries=2)
    from worker.fetchup_motion import direct
    storyboard['motion_plan'],past=direct(sb,job,storyboard.get("title",""),props['scenes'],evidence_bundle=evidence_bundle)
    from worker.opening_hooks import clamp_headline, prepare_opening_board
    # The hook owns its full spoken sentence. Keep the compact title separately.
    opening = storyboard["motion_plan"]["shots"][0]
    display = opening["headline"]
    prepare_opening_board(storyboard, audio_out.get("words"))
    full_opening_headline = str((opening.get("openingScene") or {}).get("headline") or opening["headline"])
    if len(full_opening_headline.encode("utf-16-le")) > 86:
        from worker.longform_preflight import safe_display
        try:
            opening["headline"] = safe_display(full_opening_headline, display, storyboard.get("title",""))
        except Exception:
            opening["headline"] = clamp_headline(opening["headline"], 43)
    opening_headline = str(opening.get("headline") or "")
    if len(opening_headline) > 43 or len(opening_headline.encode("utf-16-le")) > 86:
        opening["headline"] = clamp_headline(opening_headline, 43)
    props['motion']=storyboard['motion_plan']['shots']
    for shot in props["motion"]:
        headline = str(shot.get("headline") or "")
        if len(headline) > 43 or len(headline.encode("utf-16-le")) > 86:
            compacted = compact(headline, 43, storyboard.get("title",""))
            shot["headline"] = clamp_headline(compacted, 43)
    from worker.longform_toolkit import direct_toolkit
    from worker.companion import Companion
    evidence=Companion(sb,job).get("research.json") or {}
    fact_evidence = evidence_bundle.combined_source_text() or str(evidence.get("raw_excerpt") or "")
    storyboard["motion_plan"]["toolkit"]=direct_toolkit(props,storyboard.get("title",""),str(job.get("instructions")),past,fact_evidence)
    props, scene_warn_2 = validate_and_repair_scene_visuals(props, validate_fn=validate_micro_beats, max_retries=2)
    if storyboard.get("visual_world") == "context_mode":
        props["illustrations"] = illustrated_shots(storyboard)
        props["brand"] = "FetchUp"

    from worker.longform_semantic import plan
    from worker.compile_micro_beats import _words_in_window
    for scene in props["scenes"]:
        segment = _words_in_window(storyboard["words"], scene["start_sec"], scene["end_sec"])
        if segment:
            scene["spoken_text"] = segment
    try:
        plan(props, fact_evidence, evidence_bundle=evidence_bundle)
    except Exception as plan_exc:
        print(f"[LongformWorker:{job_id[:8]}] Semantic plan repair after: {str(plan_exc)[:200]}")
        props, scene_warn_3 = validate_and_repair_scene_visuals(props, validate_fn=validate_micro_beats, max_retries=1)
        scene_warn_2.extend(scene_warn_3)
        try:
            plan(props, fact_evidence, evidence_bundle=evidence_bundle)
        except Exception as plan_exc2:
            raise RuntimeError(
                f"Semantic visual plan failed closed before render: {plan_exc2}"
            ) from plan_exc2
    if scene_warn_1 or scene_warn_2:
        storyboard.setdefault("meta", {})["scene_repair_warnings"] = (scene_warn_1 + scene_warn_2)[:12]
    thumb_path = out_dir / "thumbnail.jpg"
    ev_dir = out_dir / "evidence"
    capture_paths = sorted(ev_dir.glob("*.png")) if ev_dir.is_dir() else []
    thumb_res = generate_longform_thumbnail_candidates(
        thumb_path,
        storyboard,
        source_text=fact_evidence,
        capture_paths=capture_paths,
        sb=sb,
    )
    sb_meta = storyboard.setdefault("meta", {})
    sb_meta["job_id"] = job_id
    sb_meta["cover_archetype"] = str(thumb_res.get("cover_archetype") or "")
    sb_meta["cover_model"] = str(thumb_res.get("cover_model") or "")
    sb_meta["cover_candidates"] = list(thumb_res.get("candidates_meta") or [])
    print(
        "[ThumbnailEngine] Long-form candidates="
        f"{len(sb_meta['cover_candidates'])} "
        f"winner={sb_meta.get('cover_archetype') or ''} "
        f"subject={sb_meta.get('cover_subject') or 'none'} "
        f"source={sb_meta.get('cover_asset_source') or 'illustration'}"
    )
    sb_meta["cover_asset_license"] = str(thumb_res.get("asset_license") or "")
    sb_meta["cover_subject"] = str(thumb_res.get("subject_name") or "")
    sb_meta["cover_asset_source"] = str(thumb_res.get("asset_source") or "")
    sb_meta["cover_asset_credit"] = str(thumb_res.get("asset_credit") or "")

    master_wav = out_dir / "master.wav"
    audio_meta = mix_longform_master_audio(
        voiceover_path=audio_out["audio_path"],
        props=props,
        out_wav_path=master_wav,
        work_dir=work_dir,
        bgm_preset=bgm_preset,
        job_id=job_id,
    )
    props["audio_meta"] = audio_meta

    from worker.animation_style import resolve_animation_style as _resolve_style_for_blender
    _style_for_blender = _resolve_style_for_blender(job, job_meta)
    if (
        _style_for_blender == "mixed"
        and os.getenv("BLENDER3D_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    ):
        from worker.blender3d.hybrid import resolve_blender_mode, stage_hybrid_longform_clips
        _b3d_mode, _b3d_style, _b3d_quality, _b3d_max_sec = resolve_blender_mode(
            {
                **job_meta,
                "format_mode": str(job.get("format_mode") or job_meta.get("format_mode") or "long_16x9"),
                "render_mode": job.get("render_mode") or job_meta.get("render_mode"),
            }
        )
        if _b3d_mode == "hybrid":
            b3d_res = stage_hybrid_longform_clips(
                job_id=job_id,
                props=props,
                out_dir=out_dir,
                remotion_public_dir=ROOT_DIR / "remotion" / "public",
                style=_b3d_style,
                quality=_b3d_quality,
                max_3d_sec=_b3d_max_sec,
                retry_3d_shot_id=job_meta.get("retry_3d_shot_id"),
                cache_dir=ROOT_DIR / ".temp" / "blender3d_cache",
            )
            b3d_meta = storyboard.setdefault("meta", {})
            b3d_meta["render_mode"] = "hybrid"
            b3d_meta["blender_style"] = _b3d_style
            b3d_meta["blender_quality"] = _b3d_quality
            b3d_meta["blender_max_3d_sec"] = _b3d_max_sec
            b3d_meta["blender3d_shots"] = b3d_res.get("clips") or []
            if b3d_res.get("warnings"):
                b3d_meta["blender3d_warnings"] = list(b3d_res["warnings"])

    if os.getenv("CLIP_LIBRARY_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            from worker.clip_library_matcher import attach_cached_3d_clips
            clip_res = attach_cached_3d_clips(
                props=props,
                out_dir=out_dir,
                remotion_public_dir=ROOT_DIR / "remotion" / "public",
            )
            if clip_res.get("attached"):
                storyboard.setdefault("meta", {})["clip_library_shots"] = clip_res["attached"]
            if clip_res.get("warnings"):
                storyboard.setdefault("meta", {})["clip_library_warnings"] = clip_res["warnings"][:12]
        except Exception as clip_exc:
            print(f"[LongformWorker:{job_id[:8]}] Clip library matcher warning (leaving props untouched): {str(clip_exc)[:200]}")

    from worker.fetchup_motion import build_visual_fingerprint, compare_visual_fingerprints
    full_canvas_ratio = _compute_full_canvas_ratio(props)
    visual_fp = build_visual_fingerprint(
        {
            "scenes": props.get("scenes") or [],
            "motion": props.get("motion") or [],
            "opening": (storyboard.get("motion_plan") or {}).get("opening") or "",
            "primary": (storyboard.get("motion_plan") or {}).get("primary") or "",
            "transitions": (storyboard.get("motion_plan") or {}).get("transitions") or [],
            "layout": (storyboard.get("motion_plan") or {}).get("layout") or [],
        }
    )
    sim_report = compare_visual_fingerprints(visual_fp, past, threshold=0.77)
    print(
        "[VisualFingerprint] Long-form "
        f"max_similarity={sim_report.get('max_similarity')} "
        f"too_repetitive={sim_report.get('too_repetitive')} "
        f"violations={sim_report.get('violations') or []} "
        f"full_canvas_ratio={full_canvas_ratio}"
    )
    if sim_report.get("too_repetitive"):
        print("[VisualFingerprint] Replanning long-form motion after structural repetition.")
        storyboard["motion_plan"], past = direct(
            sb, job, storyboard.get("title", ""), props["scenes"], attempt=1, evidence_bundle=evidence_bundle
        )
        visual_fp = build_visual_fingerprint(
            {
                "scenes": props.get("scenes") or [],
                "motion": storyboard["motion_plan"].get("shots") or props.get("motion") or [],
                "opening": (storyboard.get("motion_plan") or {}).get("opening") or "",
                "primary": (storyboard.get("motion_plan") or {}).get("primary") or "",
                "transitions": (storyboard.get("motion_plan") or {}).get("transitions") or [],
                "layout": (storyboard.get("motion_plan") or {}).get("layout") or [],
            }
        )
        sim_report = compare_visual_fingerprints(visual_fp, past, threshold=0.77)
        if sim_report.get("too_repetitive"):
            raise RuntimeError(
                "Repeated visual sequence after replan. Change the brief before rendering."
            )
    props["full_canvas_ratio"] = full_canvas_ratio
    props["scene_signature"] = str((storyboard.get("motion_plan") or {}).get("signature") or "")
    mp = storyboard.setdefault("motion_plan", {})
    mp["visual_fingerprint"] = visual_fp
    mp["similarity_report"] = sim_report
    mp["full_canvas_ratio"] = full_canvas_ratio
    mp["themePreset"] = str(mp.get("themePreset") or mp.get("primary") or "")

    import time
    from worker.llm_router import get_model_telemetry
    storyboard.setdefault('meta',{}).update(
        model_telemetry=get_model_telemetry(),
        render_started_at=time.time(),
        full_canvas_ratio=full_canvas_ratio,
        similarity_report=sim_report,
    )
    from worker.animation_style import apply_cinematic_plan, inspect_cinematic, resolve_animation_style
    animation_style = resolve_animation_style(job, job_meta)
    storyboard.setdefault("meta", {})["animation_style"] = animation_style
    props["animation_style"] = animation_style
    if animation_style == "3d_cinematic":
        from worker.animation_style import load_recent_cinematic
        recent_3d = load_recent_cinematic(sb, str(job_id))
        apply_cinematic_plan(
            props,
            evidence=str(fact_evidence or storyboard.get("title") or ""),
            seed_key=str(job_id),
            recent_types=recent_3d.get("scene_types") or [],
            recent_cameras=recent_3d.get("cameras") or [],
            recent_palettes=recent_3d.get("palettes") or [],
        )
        cinematic_report = inspect_cinematic(props)
        if not cinematic_report["pass"]:
            raise RuntimeError("3D cinematic pre-check failed: " + "; ".join(cinematic_report["issues"][:6]))
        storyboard["meta"]["cinematic_fingerprint"] = props.get("cinematic_fingerprint")
        visual_fp = build_visual_fingerprint(
            {
                "scenes": props.get("scenes") or [],
                "motion": props.get("motion") or [],
                "opening": (storyboard.get("motion_plan") or {}).get("opening") or "",
                "primary": "3d_cinematic",
                "transitions": (storyboard.get("motion_plan") or {}).get("transitions") or [],
                "layout": (props.get("cinematic_fingerprint") or {}).get("scene_types") or [],
            }
        )
        storyboard.setdefault("motion_plan", {})["visual_fingerprint"] = visual_fp
        sim_report = compare_visual_fingerprints(visual_fp, past, threshold=0.77)
        if sim_report.get("too_repetitive"):
            apply_cinematic_plan(
                props,
                evidence=str(fact_evidence or storyboard.get("title") or ""),
                seed_key=f"{job_id}:alt",
                recent_types=recent_3d.get("scene_types") or [],
                recent_cameras=recent_3d.get("cameras") or [],
                recent_palettes=recent_3d.get("palettes") or [],
            )
            visual_fp = build_visual_fingerprint(
                {
                    "scenes": props.get("scenes") or [],
                    "motion": props.get("motion") or [],
                    "opening": (storyboard.get("motion_plan") or {}).get("opening") or "",
                    "primary": "3d_cinematic",
                    "transitions": (storyboard.get("motion_plan") or {}).get("transitions") or [],
                    "layout": (props.get("cinematic_fingerprint") or {}).get("scene_types") or [],
                }
            )
            sim_report = compare_visual_fingerprints(visual_fp, past, threshold=0.77)
            storyboard["meta"]["cinematic_fingerprint"] = props.get("cinematic_fingerprint")
            storyboard["motion_plan"]["visual_fingerprint"] = visual_fp
            if sim_report.get("too_repetitive"):
                raise RuntimeError("3D cinematic sequence repeated a recent video. Change the brief before rendering.")
        storyboard["motion_plan"]["similarity_report"] = sim_report
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
    props = preflight(props_path)
    from worker.longform_layout_qa import inspect_props, repair_props
    props = repair_props(props)
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
    layout_report = inspect_props(props)
    if not layout_report["pass"]:
        raise RuntimeError("Long-form layout pre-check failed: " + "; ".join(layout_report["issues"][:8]))
    storyboard["motion_plan"]["shots"] = props["motion"]
    (out_dir / "storyboard.json").write_text(json.dumps(storyboard, indent=2), encoding="utf-8")
    write_checkpoint(out_dir, fingerprint)
    total_chunks = 1 if float(props.get("total_duration_sec") or 0.0) <= 90.0 else 6
    save_stage_checkpoint(
        out_dir,
        fingerprint,
        "prepare",
        artifacts={
            "props.json": str(props_path),
            "storyboard.json": str(out_dir / "storyboard.json"),
            "master.wav": str(master_wav),
            "thumbnail.jpg": str(thumb_path),
            "evidence_bundle.json": str(evidence_bundle_path),
        },
        metadata={
            "total_chunks": total_chunks,
            "full_canvas_ratio": full_canvas_ratio,
            "max_similarity": sim_report.get("max_similarity", 0.0),
        },
        sb=sb,
        job_id=job_id,
    )

    chunk_matrix = list(range(total_chunks))

    if github_output_path:
        with open(github_output_path, "a", encoding="utf-8") as gh_out:
            gh_out.write(f"total_chunks={total_chunks}\n")
            gh_out.write(f"chunk_matrix={json.dumps(chunk_matrix)}\n")
            gh_out.write(f"duration_sec={props['total_duration_sec']}\n")

    update_job_status(
        sb,
        job_id,
        status="rendering",
        progress_percent=45,
        step_log=f"Compiled {len(props['scenes'])} micro-beat scenes ({total_chunks} matrix chunks)...",
    )
    return {
        "props_path": props_path,
        "master_wav": master_wav,
        "thumbnail_path": thumb_path,
        "total_chunks": total_chunks,
        "chunk_matrix": chunk_matrix,
        "props": props,
        "storyboard": storyboard,
        "audio_meta": audio_meta,
    }


def stitch_qa_and_upload_longform_job(
    sb: Any,
    job_id: str,
    prep_dir: Path,
    chunks_dir: Path,
    artifacts_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Job 3 (`stitch_and_upload`) fail-closed pipeline:
      Step A: Stitch chunks + seam check + mux master.wav -> final_16x9.mp4
      Step B: Pixel-Motion Gate (4 Hz, bottom 18% masked, beat-aware) + audio true-peak <= -1.0 dBFS
      Step C: 8-Frame 1920x540 Contact Sheet + Strict Fail-Closed Gemini Flash Vision QA
      Step D: Pass -> enforce_supabase_size_limit(<= 45 MB), upload MP4 + thumbnail, mark Ready to Review.
              Fail -> save final_16x9.mp4 + qa_contact_sheet.jpg artifacts, log exact issues[], exit non-zero.
    """
    props_path = prep_dir / "props.json"
    sb_path = prep_dir / "storyboard.json"
    master_wav = prep_dir / "master.wav"
    thumb_path = prep_dir / "thumbnail.jpg"

    props = json.loads(props_path.read_text(encoding="utf-8"))
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
    total_dur = float(props.get("total_duration_sec") or 0.0)

    save_github_run_id(sb, job_id)
    if is_job_cancelled(sb, job_id):
        raise RuntimeError("Job cancelled before stitch_qa_and_upload_longform_job.")

    final_mp4 = prep_dir / "final_16x9.mp4"
    from worker.longform_layout_qa import inspect_props, repair_props
    layout_before = inspect_props(props)
    if not layout_before["pass"]:
        props = repair_props(props)
        props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
        layout_after = inspect_props(props)
        if not layout_after["pass"]:
            raise RuntimeError("Long-form layout pre-check failed: " + "; ".join(layout_after["issues"][:8]))
        from worker.compile_micro_beats import plan_transition_safe_chunks
        chunk_count = len(list(chunks_dir.glob("chunk_*.mp4"))) or (1 if total_dur <= 90.0 else 6)
        ranges = plan_transition_safe_chunks(props["durationInFrames"], chunk_count, props["transition_windows"])
        touched = set()
        for scene_index in layout_before["scenes"]:
            scene = props["scenes"][scene_index]
            touched.update(
                chunk_index
                for chunk_index, (start, end) in enumerate(ranges)
                if scene["startFrame"] <= end and scene["startFrame"] + scene["durationInFrames"] > start
            )
        if layout_before["issues"] and not touched:
            touched = set(range(chunk_count))
        stage_prep_media(prep_dir)
        for chunk_index in sorted(touched):
            temp = chunks_dir / f"layout-repair-{chunk_index}.mp4"
            subprocess.run(
                ["node", str((ROOT_DIR / "remotion" / "scripts" / "render-chunk.mjs")),
                 "--props", str(props_path), "--chunk-index", str(chunk_index),
                 "--total-chunks", str(chunk_count), "--out", str(temp)],
                check=True, timeout=2400,
            )
            temp.replace(chunks_dir / f"chunk_{chunk_index}.mp4")
    stitch_script = ROOT_DIR / "remotion" / "scripts" / "stitch-chunks.mjs"
    def stitch():
        subprocess.run(["node",str(stitch_script),"--props",str(props_path),
                        "--chunks-dir",str(chunks_dir),"--audio",str(master_wav),
                        "--out",str(final_mp4)],check=True,capture_output=True,text=True,timeout=600)

    stitch()
    import time
    timing_meta=storyboard.get('meta') or {}
    if timing_meta.get('render_started_at'):
        timing_meta['timings']=dict(render_sec=round(time.time()-timing_meta['render_started_at'],2),render_scope="chunk dispatch through stitch including queue")
    update_job_status(sb, job_id, status="rendering", progress_percent=84, step_log="Running fail-closed visual motion & Vision QA gate...")

    from worker.delivery import verify_export
    from worker.longform_resilience import assert_no_prop_corruption
    assert_no_prop_corruption(props)
    max_upload_mb = float(os.getenv("LONGFORM_MAX_UPLOAD_MB", "45.0") or "45.0")
    from worker.longform_progression import repair_plan
    attempts=[]
    limit=min(2,max(0,int(os.getenv("LONGFORM_MOTION_REPAIRS","2"))))
    for attempt in range(limit+1):
        final_mb=enforce_supabase_size_limit(final_mp4,duration_sec=total_dur,max_mb=max_upload_mb)
        motion_res=run_pixel_motion_gate(final_mp4,props=props)
        if (motion_res["pass"] and not motion_needs_repair(motion_res)) or attempt==limit:
            break
        count=len(list(chunks_dir.glob("chunk_*.mp4")))
        targets=repair_plan(props,motion_res,count,attempt+1)
        if not targets:
            break
        validate_micro_beats(props)
        attempts.append({"chunks":targets,"issues":motion_res["issues"]})
        props_path.write_text(json.dumps(props),encoding="utf-8")
        from worker.longform_preflight import preflight
        props = preflight(props_path)
        stage_prep_media(prep_dir)
        for index in targets:
            temp=chunks_dir/f"replacement-{index}.mp4"
            subprocess.run(["node",str(stitch_script.with_name("render-chunk.mjs")),
                            "--props",str(props_path),"--chunk-index",str(index),
                            "--total-chunks",str(count),"--out",str(temp)],check=True,timeout=2400)
            temp.replace(chunks_dir/f"chunk_{index}.mp4")
        stitch()
    motion_res["repairs"]=attempts
    if motion_res.get("pass") and not still_or_broken_motion(motion_res):
        # Near-threshold windows may remain after bounded repair when beats still progress.
        motion_res["issues"] = [
            issue for issue in (motion_res.get("issues") or [])
            if "MARGINAL" not in issue
        ]
        motion_res["pass"] = not motion_res["issues"]
    audio_res = verify_audio_true_peak(final_mp4, max_true_peak_dbfs=-1.0)
    if not audio_res.get("pass") and _is_true_peak_only_failure(audio_res):
        print(f"[LongformQA:{job_id[:8]}] Post-AAC true-peak overshoot detected ({audio_res.get('issues')}); retrying audio mux once with alimiter=0.631 (-4.0 dBFS).")
        try:
            remux_audio_with_limiter(final_mp4, master_wav if master_wav.exists() else None, limit=0.631)
            audio_res = verify_audio_true_peak(final_mp4, max_true_peak_dbfs=-1.0)
            audio_res["remuxed_with_limiter"] = 0.631
        except Exception as remux_exc:
            audio_res.setdefault("issues", []).append(f"Auto limiter re-mux failed: {str(remux_exc)[:160]}")
    audio_meta = props.get("audio_meta") if isinstance(props.get("audio_meta"), dict) else {}
    bgm_rms = audio_meta.get("bgm_rms_dbfs")
    if bgm_rms is not None and float(bgm_rms) <= -45.0:
        audio_res["pass"] = False
        audio_res.setdefault("issues", []).append(
            f"BGM stem RMS {float(bgm_rms):.2f} dBFS <= -45.0 dBFS threshold (inaudible BGM)."
        )

    qa_sheet = prep_dir / "qa_contact_sheet.jpg"
    sheet = build_full_arc_contact_sheet(
        mp4_path=final_mp4,
        duration_sec=total_dur,
        act_bounds=props.get("act_bounds") or [],
        out_jpg_path=qa_sheet,
        transition_windows=props["transition_windows"],fps=props["fps"],
    )
    passages = [" ".join(w["w"] for w in storyboard.get("words", [])
                         if t-3 <= w["start"] < t+3) for t in sheet["sample_times"]]
    vision_res = run_gemini_vision_qa(
        qa_sheet,
        passages=passages,
        sample_times=sheet["sample_times"],
        props=props,
        mp4_path=final_mp4,
    )

    if vision_res["pass"] and any("visual" in s for s in props["scenes"]):
        from worker.longform_qa import check_scene_panels
        vision_res = check_scene_panels(final_mp4, props)
    if props.get("animation_style") == "3d_cinematic":
        from worker.cinematic_qa import check_cinematic_frames
        cinematic_qa = check_cinematic_frames(final_mp4, props, vision=True)
        if not cinematic_qa.get("pass"):
            vision_res = {
                "pass": False,
                "issues": list(vision_res.get("issues") or []) + list(cinematic_qa.get("issues") or ["3D cinematic QA failed"]),
            }
    from worker.fetchup_motion import history, inspect_frames
    diverse = not storyboard.get("motion_plan") or inspect_frames(final_mp4, storyboard, history(sb, job_id, format_mode="long_16x9"))
    all_issues: List[str] = list(motion_res.get("issues") or []) + list(audio_res.get("issues") or []) + list(vision_res.get("issues") or [])
    deterministic_ok = bool(motion_res.get("pass")) and bool(audio_res.get("pass")) and bool(diverse)
    vision_transient_only = (not bool(vision_res.get("pass"))) and bool(vision_res.get("transient_error")) and deterministic_ok
    qa_passed = deterministic_ok and bool(vision_res.get("pass"))
    if not diverse:
        all_issues.append("Repeated composition. Replan before release.")
    qa_report = {
        "pass": qa_passed,
        "vision_transient_warning": vision_transient_only,
        "sha256": verify_export(final_mp4),
        "size_bytes": final_mp4.stat().st_size,
        "motion_gate": motion_res,
        "audio_gate": audio_res,
        "vision_qa": vision_res,
        "issues": all_issues,
    }
    try:
        job_row = sb.table("video_jobs").select("*").eq("id", job_id).single().execute().data or {"id": job_id}
        save_stage_checkpoint(
            prep_dir,
            job_fingerprint(job_row),
            "stitched",
            artifacts={"final_16x9.mp4": str(final_mp4)},
            metadata={"qa_passed": qa_passed, "upload_size_mb": round(final_mb, 2)},
            sb=sb,
            job_id=job_id,
        )
    except Exception as ckpt_exc:
        print(f"[LongformQA:{job_id[:8]}] Non-fatal stitched checkpoint warning: {str(ckpt_exc)[:120]}")

    if vision_transient_only:
        print(f"[LongformQA:{job_id[:8]}] WARNING: Vision QA transient timeout/error; preserving finished render as 1-day review artifact + awaiting_review ({all_issues[:2]}).")
        if artifacts_dir is not None:
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            (artifacts_dir / "qa_report.json").write_text(json.dumps(qa_report), encoding="utf-8")
            if final_mp4.exists():
                shutil.copy2(final_mp4, artifacts_dir / "final_16x9.mp4")
            if qa_sheet.exists():
                shutil.copy2(qa_sheet, artifacts_dir / "qa_contact_sheet.jpg")

    if not qa_passed and not vision_transient_only:
        if artifacts_dir is not None:
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            (artifacts_dir/"qa_report.json").write_text(json.dumps(qa_report), encoding="utf-8")
            if final_mp4.exists():
                shutil.copy2(final_mp4, artifacts_dir / "final_16x9.mp4")
            if qa_sheet.exists():
                shutil.copy2(qa_sheet, artifacts_dir / "qa_contact_sheet.jpg")

        meta = dict(storyboard.get("meta") or {})
        meta["qa_report"] = qa_report
        storyboard["meta"] = meta
        issues_summary = "; ".join(all_issues)[:500] or "Unknown QA failure"
        raw_qa_exc = RuntimeError(f"QA Gate Failed (fail-closed): {issues_summary}")
        failure = record_failure(raw_qa_exc)
        update_job_status(
            sb,
            job_id,
            status="failed",
            step_log=f"QA gate blocked upload: {failure[:200]}",
            error_message=failure[:600],
            extra={"storyboard_json": storyboard},
        )
        raise RuntimeError(failure)

    if is_job_cancelled(sb, job_id):
        raise RuntimeError("Job cancelled before uploading final long-form export.")

    video_storage_path = f"{job_id}/video_16x9.mp4"
    thumb_storage_path = f"{job_id}/thumb_16x9.jpg"
    with open(final_mp4, "rb") as vf:
        sb.storage.from_("job-exports").upload(
            path=video_storage_path,
            file=vf.read(),
            file_options={"content-type": "video/mp4", "upsert": "true"},
        )
    video_public_url = sb.storage.from_("job-exports").get_public_url(video_storage_path)

    thumb_public_url = None
    if thumb_path.exists():
        with open(thumb_path, "rb") as tf:
            sb.storage.from_("job-exports").upload(
                path=thumb_storage_path,
                file=tf.read(),
                file_options={"content-type": "image/jpeg", "upsert": "true"},
            )
        thumb_public_url = sb.storage.from_("job-exports").get_public_url(thumb_storage_path)

    # Upload candidate thumbnails and QA contact sheet privately (never call get_public_url).
    cand_storage_paths: List[str] = []
    for idx in range(1, 4):
        cand_local = prep_dir / f"thumb_cand_{idx}.jpg"
        if cand_local.is_file():
            cand_remote = f"{job_id}/thumb_cand_{idx}.jpg"
            try:
                with open(cand_local, "rb") as cf:
                    sb.storage.from_("job-exports").upload(
                        path=cand_remote,
                        file=cf.read(),
                        file_options={"content-type": "image/jpeg", "upsert": "true"},
                    )
                cand_storage_paths.append(cand_remote)
            except Exception as up_exc:
                print(f"[LongformQA:{job_id[:8]}] Non-fatal candidate thumbnail upload warning: {str(up_exc)[:120]}")

    if qa_sheet.is_file():
        try:
            with open(qa_sheet, "rb") as qf:
                sb.storage.from_("job-exports").upload(
                    path=f"{job_id}/qa_contact_sheet.jpg",
                    file=qf.read(),
                    file_options={"content-type": "image/jpeg", "upsert": "true"},
                )
        except Exception as qs_exc:
            print(f"[LongformQA:{job_id[:8]}] Non-fatal contact sheet upload warning: {str(qs_exc)[:120]}")

    meta = dict(storyboard.get("meta") or {})
    if cand_storage_paths and isinstance(meta.get("cover_candidates"), list):
        for idx, c_entry in enumerate(meta["cover_candidates"]):
            if isinstance(c_entry, dict) and idx < len(cand_storage_paths):
                c_entry["storage_path"] = cand_storage_paths[idx]
    mp = storyboard.get("motion_plan") if isinstance(storyboard.get("motion_plan"), dict) else {}
    meta.update({
        "format_mode": "long_16x9",
        "engine_version": "remotion_v4_insiderforce",
        "duration_sec": total_dur,
        "upload_size_mb": round(final_mb, 2),
        "qa_report": qa_report,
        "chapter_timestamps_text": storyboard.get("chapter_timestamps_text", ""),
        "full_canvas_ratio": props.get("full_canvas_ratio", meta.get("full_canvas_ratio")),
        "similarity_report": mp.get("similarity_report") or meta.get("similarity_report"),
    })
    storyboard["meta"] = meta

    chapters_block = storyboard.get("chapter_timestamps_text") or ""
    from worker.companion import description
    yt_desc = description(storyboard.get("yt_description") or "")
    if chapters_block and chapters_block not in yt_desc:
        yt_desc = f"{yt_desc}\n\nChapters:\n{chapters_block}".strip()

    transitions_list = [str(t) for t in (mp.get("transitions") or []) if t]
    extra_fields: Dict[str, Any] = {
        "storyboard_json": storyboard,
        "video_storage_path": video_storage_path,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
        "yt_title": str(storyboard.get("yt_title") or storyboard.get("title") or "")[:100],
        "yt_description": yt_desc,
        "yt_tags": storyboard.get("yt_tags") or ["Tech Strategy", "Documentary", "FetchUp"],
    }
    if mp.get("themePreset") or mp.get("primary"):
        extra_fields["theme_id"] = str(mp.get("themePreset") or mp.get("primary"))[:64]
    if transitions_list:
        extra_fields["transition_pack"] = ",".join(dict.fromkeys(transitions_list))[:120]
    if mp.get("signature"):
        extra_fields["scene_signature"] = str(mp.get("signature"))[:120]

    update_job_status(
        sb,
        job_id,
        status="awaiting_review",
        progress_percent=95,
        step_log=(
            "Long-Form Remotion v4 ready for review (Vision QA skipped after transient API timeout — verify 1-day artifact)."
            if vision_transient_only
            else "Long-Form Remotion v4 ready for review (QA Passed)."
        ),
        error_message=None,
        extra=extra_fields,
    )
    from worker.companion import Companion
    job=sb.table('video_jobs').select('*').eq('id',job_id).single().execute().data
    Companion(sb,job).rendered(qa_passed)
    return {
        "ok": True,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
        "upload_size_mb": round(final_mb, 2),
        "qa_report": qa_report,
    }


def run_longform_end_to_end(sb: Any, job_id: str, work_dir: Path) -> Dict[str, Any]:
    """Run full prepare -> Remotion chunk render -> stitch & fail-closed QA upload sequentially."""
    prep_dir = work_dir / "prep"
    chunks_dir = work_dir / "chunks"
    artifacts_dir = work_dir / "qa_failed"
    prep = prepare_longform_job(sb, job_id, prep_dir)

    ev_src = prep_dir / "evidence"
    ev_dst = ROOT_DIR / "remotion" / "public" / "evidence"
    if ev_src.exists():
        shutil.copytree(ev_src, ev_dst, dirs_exist_ok=True)
    b3d_src = prep_dir / "blender3d"
    b3d_dst = ROOT_DIR / "remotion" / "public" / "blender3d"
    if b3d_src.exists():
        shutil.copytree(b3d_src, b3d_dst, dirs_exist_ok=True)
    clips_src = prep_dir / "clips"
    clips_dst = ROOT_DIR / "remotion" / "public" / "clips"
    if clips_src.exists():
        shutil.copytree(clips_src, clips_dst, dirs_exist_ok=True)

    render_script = ROOT_DIR / "remotion" / "scripts" / "render-chunk.mjs"
    total_chunks = int(prep["total_chunks"])
    chunks_dir.mkdir(parents=True, exist_ok=True)
    for idx in range(total_chunks):
        subprocess.run(
            [
                "node",
                str(render_script),
                "--props", str(prep["props_path"]),
                "--chunk-index", str(idx),
                "--total-chunks", str(total_chunks),
                "--out", str(chunks_dir / f"chunk_{idx}.mp4"),
            ],
            check=True,
            timeout=900,
        )

    return stitch_qa_and_upload_longform_job(
        sb=sb,
        job_id=job_id,
        prep_dir=prep_dir,
        chunks_dir=chunks_dir,
        artifacts_dir=artifacts_dir,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Long-Form Remotion v4 Matrix Pipeline")
    parser.add_argument("stage", choices=["prepare", "stitch-qa-upload", "run"])
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--out-dir", default="longform_prep")
    parser.add_argument("--prep-dir", default="longform_prep")
    parser.add_argument("--chunks-dir", default="longform_chunks")
    parser.add_argument("--artifacts-dir", default="longform_qa_failed")
    args = parser.parse_args()

    sb = get_supabase_admin()
    try:
        if args.stage == "prepare":
            gh_out = os.getenv("GITHUB_OUTPUT")
            prepare_longform_job(
                sb=sb,
                job_id=args.job_id,
                out_dir=Path(args.out_dir),
                github_output_path=(Path(gh_out) if gh_out else None),
            )
        elif args.stage == "stitch-qa-upload":
            stitch_qa_and_upload_longform_job(
                sb=sb,
                job_id=args.job_id,
                prep_dir=Path(args.prep_dir),
                chunks_dir=Path(args.chunks_dir),
                artifacts_dir=Path(args.artifacts_dir),
            )
        else:
            run_longform_end_to_end(sb=sb, job_id=args.job_id, work_dir=ROOT_DIR / ".temp" / "longform_jobs" / args.job_id)
        return 0
    except Exception as exc:
        print(traceback.format_exc())
        failure = record_failure(exc)
        if "QA Gate Failed" not in str(exc) and "QA gate blocked" not in failure:
            update_job_status(
                sb,
                args.job_id,
                status="failed",
                step_log=f"Long-form pipeline error: {failure[:200]}",
                error_message=f"{type(exc).__name__} [longform_{args.stage}]: {failure[:600]}",
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
