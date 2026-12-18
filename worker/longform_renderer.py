"""
Widescreen 1920x1080 Long-Form Motion Renderer V4 (`worker/longform_renderer.py`).
Completely isolated from 9:16 Shorts (`render_pipeline.py`).
Features:
  - Streams 1920x1080 JPEG frames directly into FFmpeg stdin per chapter (zero PNG bloat)
  - Deterministic frame scrubbing via window.__loadBeat / window.__setTime
  - Blank-white screenshot guard & automatic fallback to live_pipeline / versus_battle
  - Cue-synced micro-SFX scheduling + -14.0 LUFS podcast audio mix + 0.65s tail hold
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

try:
    from worker.audio_mix import mix_studio_audio
    from worker.config import ROOT_DIR, update_job_status
    from worker.longform_thumbnail import generate_longform_thumbnail
    from worker.sfx_synth import ensure_longform_v4_sfx_pack
except ImportError:
    from audio_mix import mix_studio_audio
    from config import ROOT_DIR, update_job_status
    from longform_thumbnail import generate_longform_thumbnail
    from sfx_synth import ensure_longform_v4_sfx_pack


STAGE_HTML = ROOT_DIR / "engine" / "longform_stage.html"
TAIL_PAD_SEC = 0.65

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_BAD_PAGE_RE = re.compile(
    r"(verify you are human|just a moment|cloudflare|turnstile|404\s+not\s+found|page not found|sign in to|access denied)",
    re.IGNORECASE,
)

_V4_SFX_TO_MIX_TYPE: Dict[str, str] = {
    "soft_thud": "marker",
    "wood_tick": "tick",
    "airy_whoosh": "whoosh",
    "soft_keys": "tick",
    "alert_chime": "page_flip",
}


def _strip_urls(text: str) -> str:
    cleaned = _URL_RE.sub("", text or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def chunk_subtitle_phrases(text: str, max_words: int = 10) -> List[str]:
    """Split spoken text into concise subtitle chunks."""
    cleaned = _strip_urls(text or "")
    words = cleaned.split()
    if not words:
        return [""]
    step = max(4, min(12, int(max_words)))
    return [" ".join(words[i : i + step]) for i in range(0, len(words), step)]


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
            ev_page.evaluate("() => window.scrollBy(0, 120)")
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


def schedule_v4_sfx_events(
    chapters: List[Dict[str, Any]],
    total_duration_sec: float,
    min_spacing_sec: float = 0.35,
) -> List[Dict[str, Any]]:
    """
    Collect Whisper-aligned cue_events[] and chapter stinger whooshes with >= 0.35s spacing,
    clamped strictly inside [0.0, total_duration_sec - 0.15].
    """
    ensure_longform_v4_sfx_pack(ROOT_DIR / "assets" / "sfx_v4")
    raw_events: List[Dict[str, Any]] = []
    max_t = max(0.2, float(total_duration_sec) - 0.15)

    for ch in chapters:
        for beat in ch.get("beats") or []:
            b_start = float(beat.get("start_sec") or 0.0)
            if beat.get("stinger") and 0.0 <= b_start < max_t:
                raw_events.append({"t": round(b_start, 3), "v4_sfx": "airy_whoosh", "type": "whoosh"})
            for ev in beat.get("cue_events") or []:
                abs_t = float(ev.get("abs_sec") or (b_start + float(ev.get("t_sec") or 0.0)))
                if 0.0 <= abs_t < max_t:
                    v4_name = str(ev.get("sfx") or "wood_tick")
                    raw_events.append({
                        "t": round(abs_t, 3),
                        "v4_sfx": v4_name,
                        "type": _V4_SFX_TO_MIX_TYPE.get(v4_name, "tick"),
                    })

    raw_events.sort(key=lambda e: e["t"])
    filtered: List[Dict[str, Any]] = []
    last_t = -999.0
    for ev in raw_events:
        if ev["t"] - last_t >= min_spacing_sec:
            filtered.append(ev)
            last_t = ev["t"]
    return filtered


def _pipe_jpeg_frames_to_ffmpeg(
    jpeg_frames: Iterable[bytes],
    out_mp4: Path,
    fps: int,
    ffmpeg_cmd: Optional[List[str]] = None,
) -> int:
    """
    Stream JPEG frames into FFmpeg `image2pipe` stdin safely.
    Uses a temp stderr file (never PIPE) and `proc.wait()` (never `communicate()` after close).
    """
    cmd = ffmpeg_cmd or [
        "ffmpeg", "-y",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "faster", "-crf", "25",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    written = 0
    pipe_broken = False
    with tempfile.TemporaryFile(mode="w+b") as stderr_log:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr_log,
        )
        try:
            for jpg_bytes in jpeg_frames:
                if proc.stdin is None or proc.stdin.closed:
                    pipe_broken = True
                    break
                try:
                    proc.stdin.write(jpg_bytes)
                    written += 1
                except (BrokenPipeError, ValueError, OSError):
                    pipe_broken = True
                    break
        finally:
            if proc.stdin is not None and not proc.stdin.closed:
                try:
                    proc.stdin.flush()
                except (BrokenPipeError, ValueError, OSError):
                    pass
                try:
                    proc.stdin.close()
                except (BrokenPipeError, ValueError, OSError):
                    pass

        rc = proc.wait()
        stderr_log.seek(0)
        stderr_text = stderr_log.read().decode("utf-8", errors="ignore")
        tail_lines = "\n".join(stderr_text.splitlines()[-40:])
        if rc != 0 or pipe_broken:
            raise RuntimeError(
                f"FFmpeg JPEG pipe failed (rc={rc}, broken={pipe_broken}) for {out_mp4.name}:\n{tail_lines}"
            )
    return written


def _render_chapter_jpeg_pipe(
    page: Any,
    chapter: Dict[str, Any],
    global_meta: Dict[str, Any],
    out_mp4: Path,
    fps: int,
    extra_tail_sec: float = 0.0,
) -> int:
    """Stream 1920x1080 JPEG frames directly into FFmpeg stdin for one chapter."""
    beats = chapter.get("beats") or []
    if not beats:
        return 0

    ch_start = float(chapter.get("start_sec") or beats[0].get("start_sec") or 0.0)
    ch_end = float(chapter.get("end_sec") or beats[-1].get("end_sec") or (ch_start + 5.0)) + extra_tail_sec
    total_frames = max(1, int(round((ch_end - ch_start) * fps)))

    def _frame_gen():
        loaded_beat_idx = -1
        for f_idx in range(total_frames):
            abs_t = ch_start + (f_idx / float(fps))
            b_idx = len(beats) - 1
            for i, b in enumerate(beats):
                if abs_t <= float(b.get("end_sec") or 0.0) or i == len(beats) - 1:
                    b_idx = i
                    break

            beat = beats[b_idx]
            if b_idx != loaded_beat_idx:
                beat_payload = dict(beat)
                beat_payload["chapter_index"] = chapter.get("chapter_index", 1)
                beat_payload["chapter_title"] = chapter.get("chapter_title", "")
                page.evaluate("([b, m]) => window.__loadBeat(b, m)", [beat_payload, global_meta])
                loaded_beat_idx = b_idx

            local_t = max(0.0, abs_t - float(beat.get("start_sec") or ch_start))
            page.evaluate("([lt, at]) => window.__setTime(lt, at)", [local_t, abs_t])
            yield page.screenshot(type="jpeg", quality=90)

    return _pipe_jpeg_frames_to_ffmpeg(_frame_gen(), out_mp4=out_mp4, fps=fps)


def compute_target_bitrates(duration_sec: float, max_mb: float = 45.0) -> tuple[int, int]:
    """Compute (video_kbps, audio_kbps) so total MP4 stays safely below `max_mb`."""
    target_mb = max(0.5, max_mb - 2.0) if max_mb > 4.0 else max(0.3, max_mb * 0.85)
    audio_kbps = 96 if duration_sec > 540 else 128
    if max_mb < 5.0:
        audio_kbps = 64
    video_kbps = max(350, int((target_mb * 8000.0 / max(duration_sec, 1.0)) - audio_kbps))
    return video_kbps, audio_kbps


def enforce_supabase_size_limit(mp4_path: Path, duration_sec: float, max_mb: float = 45.0) -> float:
    """Ensure `mp4_path` is <= `max_mb` MB before uploading to Supabase Storage (free tier 50 MB cap)."""
    from worker.delivery import RELEASE_BYTES, verify_export
    max_mb = min(max_mb, RELEASE_BYTES / 1_000_000)
    size_mb = os.path.getsize(mp4_path) / 1_000_000
    if size_mb <= max_mb:
        verify_export(mp4_path)
        return size_mb

    print(f"[LongformV4] Master MP4 is {size_mb:.1f} MB > {max_mb} MB limit; running bitrate-capped transcode...")
    video_kbps, audio_kbps = compute_target_bitrates(duration_sec=duration_sec, max_mb=max_mb)
    tmp_out = mp4_path.with_name(f"{mp4_path.stem}_capped.mp4")

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-c:v", "libx264", "-preset", "medium",
            "-b:v", f"{video_kbps}k",
            "-maxrate", f"{int(video_kbps * 1.15)}k",
            "-bufsize", f"{int(video_kbps * 2)}k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", f"{audio_kbps}k",
            "-movflags", "+faststart",
            str(tmp_out),
        ],
        check=True, capture_output=True, text=True,
    )
    tmp_out.replace(mp4_path)
    new_mb = os.path.getsize(mp4_path) / 1_000_000

    if new_mb > max_mb:
        tight_kbps = max(250, int(video_kbps * 0.85))
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp4_path),
                "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
                "-c:v", "libx264", "-preset", "medium",
                "-b:v", f"{tight_kbps}k",
                "-maxrate", f"{int(tight_kbps * 1.10)}k",
                "-bufsize", f"{int(tight_kbps * 1.8)}k",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", f"{min(audio_kbps, 96)}k",
                "-movflags", "+faststart",
                str(tmp_out),
            ],
            check=True, capture_output=True, text=True,
        )
        tmp_out.replace(mp4_path)
        new_mb = os.path.getsize(mp4_path) / 1_000_000

    verify_export(mp4_path, limit=int(max_mb * 1_000_000))
    return new_mb


def render_longform_video(
    sb: Any,
    job_id: str,
    storyboard: Dict[str, Any],
    audio_path: Path,
    work_dir: Path,
    bgm_preset: str = "auto",
    voice_preset: str = "fenrir_investigative",
) -> Dict[str, Any]:
    """Render 1920x1080 V4 Motion Graphics MP4 + 1280x720 thumbnail and upload to Supabase Storage."""
    chunks_dir = work_dir / "lf_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chapters = storyboard.get("chapters") or []
    total_chapters = max(1, len(chapters))
    fps = max(12, min(30, int(os.getenv("LONGFORM_FPS", "24") or "24")))

    # 1. Schedule cue-synced micro-SFX + mix narration with ducked BGM (-14.0 LUFS) + tail pad
    cut_times = [float(ch.get("end_sec") or 0.0) for ch in chapters[:-1] if ch.get("end_sec")]
    total_dur = float(storyboard.get("total_duration_sec") or 0.0) + TAIL_PAD_SEC
    storyboard["total_duration_sec"] = round(total_dur, 2)
    sfx_events = schedule_v4_sfx_events(chapters, total_dur)

    master_audio = mix_studio_audio(
        voiceover_mp3=audio_path,
        cut_times=cut_times,
        pop_times=[],
        work_dir=work_dir,
        theme_id="swiss_studio",
        render_style="swiss_studio",
        sfx_events=sfx_events,
        target_duration_sec=total_dur,
        bgm_preset=bgm_preset,
        job_id=job_id,
    )

    # 2. Generate 1280x720 Founder-Wise thumbnail
    thumb_16x9 = work_dir / f"{job_id}_thumb_16x9.png"
    thumb_meta = generate_longform_thumbnail(thumb_16x9, storyboard)

    # 3. Pre-capture verified spotlight_browser screenshots (max 1 per URL, max 2 total) & stream JPEG pipes
    chapter_mp4s: List[Path] = []
    global_meta = {
        "total_duration_sec": total_dur,
        "total_chapters": total_chapters,
        "caption_groups": storyboard.get("caption_groups") or [],
    }

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True, channel="chrome")
        try:
            # Verify evidence_press_card (web_capture) & legacy spotlight_browser beats upfront
            for ch in chapters:
                ch_idx = int(ch.get("chapter_index") or 1)
                for b_idx, beat in enumerate(ch.get("beats") or []):
                    is_web_ev = (
                        beat.get("archetype") == "evidence_press_card"
                        and beat.get("evidence_mode") == "web_capture"
                    ) or beat.get("archetype") == "spotlight_browser"
                    if is_web_ev:
                        src_url = str(beat.get("source_url") or "").strip()
                        ev_png = chunks_dir / f"spot_ch{ch_idx:02d}_b{b_idx + 1:02d}.png"
                        if src_url.startswith("http") and capture_evidence_screenshot(browser, src_url, ev_png):
                            beat["captured_image_uri"] = ev_png.resolve().as_uri()
                            beat["archetype"] = "evidence_press_card"
                            beat["evidence_mode"] = "web_capture"
                        else:
                            beat["archetype"] = "evidence_press_card"
                            beat["evidence_mode"] = "press_quote"
                            beat["source_url"] = ""
                            beat["focus_box"] = None
                            beat["quote_text"] = beat.get("quote_text") or beat.get("headline") or ""
                            beat["highlight_phrase"] = beat.get("highlight_phrase") or beat.get("headline") or ""

            page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page.goto(STAGE_HTML.resolve().as_uri(), wait_until="domcontentloaded")

            for c_pos, ch in enumerate(chapters):
                t_ch0 = time.monotonic()
                ch_idx = int(ch.get("chapter_index") or (c_pos + 1))
                ch_mp4 = chunks_dir / f"ch_{ch_idx:02d}.mp4"
                is_last = c_pos == len(chapters) - 1
                n_frames = _render_chapter_jpeg_pipe(
                    page=page,
                    chapter=ch,
                    global_meta=global_meta,
                    out_mp4=ch_mp4,
                    fps=fps,
                    extra_tail_sec=(TAIL_PAD_SEC if is_last else 0.35),
                )
                elapsed_ch = round(time.monotonic() - t_ch0, 2)
                print(
                    f"[LongformV4] Ch {ch_idx:02d}/{total_chapters:02d} "
                    f"(1920x1080 @ {fps}fps, {n_frames} frames) rendered in {elapsed_ch}s"
                )
                if ch_mp4.exists():
                    chapter_mp4s.append(ch_mp4)
        finally:
            browser.close()

    if not chapter_mp4s:
        raise RuntimeError("Long-form V4 renderer produced zero chapter MP4s.")

    # 4. Losslessly concat chapter MP4s + mux mastered audio
    concat_file = chunks_dir / "chapters.txt"
    concat_file.write_text(
        "\n".join(f"file '{c.resolve().as_posix()}'" for c in chapter_mp4s),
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
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart", str(out_mp4),
        ],
        check=True, capture_output=True, text=True,
    )

    max_upload_mb = float(os.getenv("LONGFORM_MAX_UPLOAD_MB", "45.0") or "45.0")
    final_mb = enforce_supabase_size_limit(out_mp4, duration_sec=total_dur, max_mb=max_upload_mb)
    print(f"[LongformV4] Final upload size: {final_mb:.1f} MB")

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
        "engine_version": "longform_v4",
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
        step_log="Long-Form V4 16:9 Motion Graphics & 1280x720 thumbnail ready for review.",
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
