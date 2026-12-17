"""
Widescreen 1920x1080 Long-Form Hybrid Renderer (`worker/longform_renderer.py`).
Completely isolated from 9:16 Shorts (`render_pipeline.py`).
Uses ONE shared Playwright browser for all UI/diagram/code/chapter beats + fast FFmpeg
zoompan for evidence screenshots, then muxes 24fps H.264 MP4 with -14 LUFS ducked BGM.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

try:
    from worker.audio_mix import mix_studio_audio
    from worker.config import ROOT_DIR, update_job_status
    from worker.longform_thumbnail import generate_longform_thumbnail
except ImportError:
    from audio_mix import mix_studio_audio
    from config import ROOT_DIR, update_job_status
    from longform_thumbnail import generate_longform_thumbnail


STAGE_HTML = ROOT_DIR / "engine" / "longform_stage.html"

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_BAD_PAGE_RE = re.compile(
    r"(verify you are human|just a moment|cloudflare|turnstile|404\s+not\s+found|page not found|sign in to|access denied)",
    re.IGNORECASE,
)


def _strip_urls(text: str) -> str:
    cleaned = _URL_RE.sub("", text or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


TAIL_PAD_SEC = 0.65


def chunk_subtitle_phrases(text: str, max_words: int = 10) -> List[str]:
    """Split spoken text into concise 8-12 word subtitle chunks so the pill never clips."""
    cleaned = _strip_urls(text or "")
    words = cleaned.split()
    if not words:
        return [""]
    chunks: List[str] = []
    step = max(6, min(12, int(max_words)))
    for i in range(0, len(words), step):
        chunks.append(" ".join(words[i : i + step]))
    return chunks


def is_blank_or_low_variance_image(img_path: Path) -> bool:
    """Return True if an image is missing, flat/blank, or >94% pure white."""
    if not img_path.exists() or img_path.stat().st_size < 4000:
        return True
    try:
        with Image.open(img_path) as im:
            rgb = im.convert("RGB").resize((160, 90))
            stat = ImageStat.Stat(rgb)
            avg_std = sum(stat.stddev) / 3.0
            mean_brightness = sum(stat.mean) / 3.0
            if avg_std < 8.0 or (mean_brightness > 248.0 and avg_std < 12.0):
                return True
            pixels = list(rgb.getdata())
            white_count = sum(1 for r, g, b in pixels if r > 245 and g > 245 and b > 245)
            if white_count / max(1, len(pixels)) > 0.94:
                return True
        return False
    except Exception:
        return True


def capture_evidence_screenshot(
    browser: Any,
    url: str,
    out_png: Path,
    fallback_urls: Optional[List[str]] = None,
) -> bool:
    """
    Capture a non-blank widescreen screenshot with networkidle + 2000ms settle wait.
    Retries once on blank/low-variance captures; returns False instead of saving blank frames.
    """
    candidates = [u.strip() for u in ([url] + list(fallback_urls or [])) if u and u.strip().startswith("http")]
    for cand in candidates[:2]:
        ev_page = None
        try:
            ev_page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            resp = ev_page.goto(cand, wait_until="domcontentloaded", timeout=12000)
            if not resp or resp.status >= 400:
                continue
            final_url = (ev_page.url or "").lower()
            if any(tok in final_url for tok in ("/login", "/signin", "/captcha", "/challenge")):
                continue
            try:
                ev_page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            ev_page.wait_for_timeout(2000)
            body_text = ev_page.evaluate("() => (document.body && document.body.innerText ? document.body.innerText.trim() : '')") or ""
            if len(body_text) < 50 or _BAD_PAGE_RE.search(body_text[:2000]):
                continue
            ev_page.screenshot(path=str(out_png))
            if is_blank_or_low_variance_image(out_png):
                ev_page.wait_for_timeout(2500)
                ev_page.screenshot(path=str(out_png))
                if is_blank_or_low_variance_image(out_png):
                    out_png.unlink(missing_ok=True)
                    continue
            return True
        except Exception:
            out_png.unlink(missing_ok=True)
            continue
        finally:
            if ev_page is not None:
                try:
                    ev_page.close()
                except Exception:
                    pass
    return False


def _encode_still_chunk(image_path: Path, duration_sec: float, out_mp4: Path, fps: int = 24) -> None:
    dur = max(0.5, float(duration_sec))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
            "-t", f"{dur:.3f}",
            "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
            "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-an", str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def _encode_zoompan_chunk(image_path: Path, duration_sec: float, out_mp4: Path, fps: int = 24) -> None:
    dur = max(0.5, float(duration_sec))
    frames = max(12, int(round(dur * fps)))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
            "-vf",
            f"scale=2112:1188,zoompan=z='min(zoom+0.0006,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={fps},format=yuv420p",
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-an", str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def render_longform_video(
    sb: Any,
    job_id: str,
    storyboard: Dict[str, Any],
    audio_path: Path,
    work_dir: Path,
    bgm_preset: str = "auto",
    voice_preset: str = "fenrir_investigative",
) -> Dict[str, Any]:
    """Render 1920x1080 24fps MP4 + 1280x720 thumbnail and upload to Supabase Storage."""
    chunks_dir = work_dir / "lf_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chapters = storyboard.get("chapters") or []
    total_chapters = max(1, len(chapters))

    # 1. Mix narration with ducked copyright-free BGM (-14 LUFS) + tail padding
    cut_times = [float(ch.get("end_sec") or 0.0) for ch in chapters[:-1] if ch.get("end_sec")]
    total_dur = float(storyboard.get("total_duration_sec") or 0.0) + TAIL_PAD_SEC
    storyboard["total_duration_sec"] = round(total_dur, 2)
    master_audio = mix_studio_audio(
        voiceover_mp3=audio_path,
        cut_times=cut_times,
        pop_times=[],
        work_dir=work_dir,
        theme_id="swiss_studio",
        render_style="swiss_studio",
        target_duration_sec=total_dur,
        bgm_preset=bgm_preset,
        job_id=job_id,
    )

    # 2. Generate 1280x720 Founder-Wise thumbnail
    thumb_16x9 = work_dir / f"{job_id}_thumb_16x9.png"
    thumb_meta = generate_longform_thumbnail(thumb_16x9, storyboard)

    # 3. Hybrid render using ONE shared Playwright browser instance across all chapters
    chunk_paths: List[Path] = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True, channel="chrome")
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page.goto(STAGE_HTML.resolve().as_uri(), wait_until="domcontentloaded")

            for c_pos, ch in enumerate(chapters):
                ch_idx = int(ch.get("chapter_index") or 1)
                ch_title = str(ch.get("chapter_title") or f"Chapter {ch_idx}")
                ch_beats = ch.get("beats") or []
                is_last_chapter = c_pos == len(chapters) - 1
                for b_idx, beat in enumerate(ch_beats):
                    b_start = float(beat.get("start_sec") or 0.0)
                    b_end = float(beat.get("end_sec") or (b_start + 5.0))
                    is_very_last_beat = is_last_chapter and (b_idx == len(ch_beats) - 1)
                    b_dur = max(1.0, b_end - b_start) + (TAIL_PAD_SEC if is_very_last_beat else 0.0)
                    b_type = str(beat.get("beat_type") or "if_diagram")
                    beat_slug = f"ch{ch_idx:02d}_b{b_idx + 1:02d}"
                    chunk_mp4 = chunks_dir / f"{beat_slug}.mp4"

                    used_zoompan = False
                    source_url = str(beat.get("source_url") or "").strip()
                    if b_type == "evidence_capture" and source_url.startswith("http"):
                        ev_png = chunks_dir / f"{beat_slug}_ev.png"
                        if capture_evidence_screenshot(browser, source_url, ev_png):
                            _encode_zoompan_chunk(ev_png, b_dur, chunk_mp4, fps=24)
                            used_zoompan = True

                    if not used_zoompan:
                        fallback_type = "if_diagram" if b_type == "evidence_capture" else b_type
                        sub_chunks = chunk_subtitle_phrases(str(beat.get("spoken_text") or ""), max_words=10)
                        if fallback_type == "chapter_card":
                            sub_chunks = [" ".join(sub_chunks)[:90]]
                        sub_dur = round(b_dur / max(1, len(sub_chunks)), 3)
                        for sub_idx, sub_text in enumerate(sub_chunks):
                            sub_chunk = chunk_mp4 if len(sub_chunks) == 1 else (chunks_dir / f"{beat_slug}_s{sub_idx + 1}.mp4")
                            payload = {
                                "chapter_index": ch_idx,
                                "total_chapters": total_chapters,
                                "chapter_title": ch_title,
                                "beat_type": fallback_type,
                                "headline": str(beat.get("headline") or ch_title),
                                "sublabel": _strip_urls(str(beat.get("sublabel") or "")),
                                "metric_value": str(beat.get("metric_value") or ""),
                                "metric_label": str(beat.get("metric_label") or ""),
                                "code_lines": beat.get("code_lines") or [],
                                "diagram_nodes": beat.get("diagram_nodes") or [],
                                "active_line": b_idx + sub_idx,
                                "active_node": (b_idx + sub_idx) % 3,
                                "subtitle": sub_text,
                            }
                            page.evaluate("(p) => window.renderLongformBeat(p)", payload)
                            slide_png = chunks_dir / f"{beat_slug}_s{sub_idx + 1}.png"
                            page.screenshot(path=str(slide_png))
                            _encode_still_chunk(slide_png, sub_dur, sub_chunk, fps=24)
                            if len(sub_chunks) > 1 and sub_chunk.exists():
                                chunk_paths.append(sub_chunk)
                        if len(sub_chunks) > 1:
                            continue

                    if chunk_mp4.exists():
                        chunk_paths.append(chunk_mp4)
        finally:
            browser.close()

    if not chunk_paths:
        raise RuntimeError("Long-form renderer produced zero video chunks.")

    # 4. Losslessly concat chunks + mux mastered audio
    concat_file = chunks_dir / "chunks.txt"
    concat_file.write_text(
        "\n".join(f"file '{c.resolve().as_posix()}'" for c in chunk_paths),
        encoding="utf-8",
    )
    silent_mp4 = work_dir / f"{job_id}_silent_16x9.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(silent_mp4)],
        check=True, capture_output=True, text=True,
    )

    out_mp4 = work_dir / f"{job_id}_longform.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(master_audio),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart", str(out_mp4),
        ],
        check=True, capture_output=True, text=True,
    )

    # 5. Upload MP4 & 16:9 thumbnail to Supabase Storage
    video_storage_path = f"{job_id}/video_16x9.mp4"
    thumb_storage_path = f"{job_id}/thumb_16x9.png"
    with open(out_mp4, "rb") as vf:
        sb.storage.from_("job-exports").upload(
            path=video_storage_path,
            file=vf.read(),
            file_options={"content-type": "video/mp4", "upsert": "true"},
        )
    video_public_url = sb.storage.from_("job-exports").get_public_url(video_storage_path)

    thumb_public_url = None
    if thumb_meta.get("ok") and thumb_16x9.exists():
        with open(thumb_16x9, "rb") as tf:
            sb.storage.from_("job-exports").upload(
                path=thumb_storage_path,
                file=tf.read(),
                file_options={"content-type": "image/png", "upsert": "true"},
            )
        thumb_public_url = sb.storage.from_("job-exports").get_public_url(thumb_storage_path)

    meta = dict(storyboard.get("meta") or {})
    meta.update({
        "format_mode": "long_16x9",
        "voice_preset": voice_preset,
        "bgm_preset": bgm_preset,
        "chapter_timestamps_text": storyboard.get("chapter_timestamps_text", ""),
        "duration_sec": storyboard.get("total_duration_sec", 0),
    })
    storyboard["meta"] = meta

    chapters_block = storyboard.get("chapter_timestamps_text") or ""
    yt_desc = str(storyboard.get("yt_description") or "").strip()
    if chapters_block and chapters_block not in yt_desc:
        yt_desc = f"{yt_desc}\n\nChapters:\n{chapters_block}".strip()

    update_job_status(
        sb,
        job_id,
        status="awaiting_review",
        progress_percent=90,
        step_log="Long-Form 16:9 video & 1280x720 thumbnail ready for review.",
        extra={
            "storyboard_json": storyboard,
            "video_storage_path": video_storage_path,
            "video_public_url": video_public_url,
            "thumbnail_public_url": thumb_public_url,
            "yt_title": str(storyboard.get("yt_title") or storyboard.get("title") or "")[:100],
            "yt_description": yt_desc,
            "yt_tags": storyboard.get("yt_tags") or ["AI", "Developer Tools", "Tutorial"],
        },
    )

    return {
        "local_mp4": out_mp4,
        "local_thumb": thumb_16x9 if thumb_16x9.exists() else None,
        "video_storage_path": video_storage_path,
        "video_public_url": video_public_url,
        "thumbnail_public_url": thumb_public_url,
    }
