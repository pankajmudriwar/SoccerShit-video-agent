"""Muted Shorts hook cutaways from the shared tech-3d-clips-v1 library.

The matched clip is composited in FFmpeg under a transparent Playwright overlay
for the opening hook window only. Proof beats stay on the normal HTML render.
Any miss, download error, or SHA256 failure logs a warning and leaves the
SHORTS_MOTION_V2 hook untouched.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from worker.clip_library_matcher import (
    download_and_verify_clip,
    fetch_manifest,
    resolve_manifest_url,
    select_shorts_hook_clip,
)

ENV_SHORTS_CLIP_LIBRARY_ENABLED = "SHORTS_CLIP_LIBRARY_ENABLED"
_TRUTHY = {"1", "true", "yes", "on"}
HOOK_FPS = 30
HOOK_MAX_SEC = 6.0
SCRIM_ALPHA = 0.40

# Hide opaque stage paint so the FFmpeg clip shows through. Captions, headline
# type, and the watermark stay visible for the overlay pass.
HOOK_OVERLAY_CSS = """
html, body, #root, .stage, .scene, .scene-bespoke,
html[data-theme-id="swiss_studio"],
html[data-theme-id="swiss_studio"] body,
html[data-theme-id="swiss_studio"] #root,
html[data-theme-id="swiss_studio"] .stage,
html[data-theme-id="swiss_studio"] .scene,
html[data-theme-id="swiss_studio"] .scene.scene-bespoke {
  background: transparent !important;
  background-color: transparent !important;
  background-image: none !important;
}
.theme-background-layer,
.scene-backdrop,
.scene-bg-image-wrap,
.scene-bg-image,
.scene-scrim,
.film-grain-overlay,
#cinematic-light-leak,
#editorial-flash-overlay,
.ambient-eq-strip {
  opacity: 0 !important;
  background: transparent !important;
  background-image: none !important;
}
"""


def is_shorts_clip_library_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Shorts hook clips default on. Set SHORTS_CLIP_LIBRARY_ENABLED=false to disable."""
    src = env if env is not None else os.environ
    raw = str(src.get(ENV_SHORTS_CLIP_LIBRARY_ENABLED, "true")).strip().lower()
    return raw in _TRUTHY


def hook_window_seconds(storyboard: Mapping[str, Any]) -> Tuple[float, float]:
    """Return the opening hook window, bounded to beat 0 and at most 6 seconds."""
    scenes = storyboard.get("scenes") if isinstance(storyboard, Mapping) else None
    scene0 = scenes[0] if isinstance(scenes, list) and scenes and isinstance(scenes[0], dict) else {}
    start = float(scene0.get("start_sec") or 0.0)
    end = float(scene0.get("cut_sec") or scene0.get("end_sec") or (start + 4.0))
    if end <= start:
        end = start + 4.0
    end = min(end, start + HOOK_MAX_SEC)
    if end - start < 0.4:
        end = start + 0.4
    return round(start, 3), round(end, 3)


def topic_text_for_hook(storyboard: Mapping[str, Any]) -> str:
    scenes = storyboard.get("scenes") if isinstance(storyboard, Mapping) else None
    scene0 = scenes[0] if isinstance(scenes, list) and scenes and isinstance(scenes[0], dict) else {}
    parts = [
        storyboard.get("title"),
        storyboard.get("source_text"),
        scene0.get("headline"),
        scene0.get("spoken_text"),
        scene0.get("eyebrow"),
        scene0.get("sublabel"),
    ]
    return " ".join(str(part) for part in parts if part)


def build_shorts_hook_filtergraph(
    hook_start: float,
    hook_end: float,
    *,
    fps: int = HOOK_FPS,
    scrim_alpha: float = SCRIM_ALPHA,
    base_duration: Optional[float] = None,
) -> str:
    """Muted 1080x1920 hook composite: looped clip, dark scrim, transparent overlay."""
    duration = max(0.4, float(hook_end) - float(hook_start))
    alpha = min(0.45, max(0.35, float(scrim_alpha)))
    # Input 0 = base Shorts MP4, input 1 = library clip, input 2 = PNG overlay sequence.
    parts = [
        f"[1:v]fps={fps},format=yuv420p,"
        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,"
        f"trim=duration={duration:.3f},setpts=PTS-STARTPTS,"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{alpha:.2f}:t=fill[clip]",
        f"[2:v]fps={fps},format=rgba,trim=duration={duration:.3f},setpts=PTS-STARTPTS[ov]",
        "[clip][ov]overlay=0:0:format=auto,format=yuv420p,setsar=1[hookv]",
    ]
    has_prefix = float(hook_start) > 0.05
    has_rest = base_duration is None or float(base_duration) > float(hook_end) + 0.05
    labels = []
    if has_prefix:
        parts.append(
            f"[0:v]trim=end={float(hook_start):.3f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p,setsar=1[pre]"
        )
        labels.append("[pre]")
    labels.append("[hookv]")
    if has_rest:
        parts.append(
            f"[0:v]trim=start={float(hook_end):.3f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p,setsar=1[rest]"
        )
        labels.append("[rest]")
    if len(labels) == 1:
        parts.append("[hookv]null[v]")
    else:
        parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[v]")
    return ";".join(parts)


def build_shorts_hook_ffmpeg_cmd(
    base_mp4: Path,
    clip_mp4: Path,
    overlay_pattern: Path,
    out_mp4: Path,
    hook_start: float,
    hook_end: float,
    *,
    fps: int = HOOK_FPS,
    base_duration: Optional[float] = None,
) -> List[str]:
    graph = build_shorts_hook_filtergraph(
        hook_start, hook_end, fps=fps, base_duration=base_duration
    )
    return [
        "ffmpeg", "-y",
        "-i", str(base_mp4),
        "-stream_loop", "-1",
        "-an",
        "-i", str(clip_mp4),
        "-framerate", str(fps),
        "-i", str(overlay_pattern),
        "-filter_complex", graph,
        "-map", "[v]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "medium",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]


def prepare_shorts_hook_clip(
    storyboard: Mapping[str, Any],
    work_dir: Path,
    *,
    env: Optional[Mapping[str, str]] = None,
    manifest_fetcher: Optional[Callable[[str], Dict[str, Any]]] = None,
    clip_downloader: Optional[Callable[[Dict[str, Any], Path], Path]] = None,
) -> Dict[str, Any]:
    """Select and SHA256-verify one hook clip. Never raises."""
    result: Dict[str, Any] = {
        "enabled": is_shorts_clip_library_enabled(env),
        "matched": False,
        "clip_id": "",
        "orientation": "",
        "sha256_ok": False,
        "path": "",
        "hook_start": 0.0,
        "hook_end": 0.0,
        "warning": "",
    }
    hook_start, hook_end = hook_window_seconds(storyboard)
    result["hook_start"] = hook_start
    result["hook_end"] = hook_end
    if not result["enabled"]:
        result["warning"] = "SHORTS_CLIP_LIBRARY_ENABLED is off; keeping SHORTS_MOTION_V2 hook."
        print(f"[ShortsClip] {result['warning']}", flush=True)
        return result

    manifest_url = resolve_manifest_url(env)
    fetcher = manifest_fetcher or fetch_manifest
    downloader = clip_downloader or download_and_verify_clip
    try:
        manifest = fetcher(manifest_url)
        clips = manifest.get("clips") if isinstance(manifest, dict) else None
        if not isinstance(clips, list):
            raise ValueError("Manifest JSON missing 'clips' list")
        picked = select_shorts_hook_clip(topic_text_for_hook(storyboard), clips)
        if not picked:
            result["warning"] = "No keyword-matched tech-3d-clips-v1 clip; keeping SHORTS_MOTION_V2 hook."
            print(f"[ShortsClip] {result['warning']}", flush=True)
            return result
        entry, score = picked
        clips_dir = Path(work_dir).resolve() / "clips"
        local_mp4 = downloader(entry, clips_dir)
        result.update(
            matched=True,
            clip_id=entry["clip_id"],
            orientation=entry.get("orientation") or "16:9",
            sha256_ok=True,
            path=str(local_mp4),
            score=score,
            sha256=entry["sha256"],
        )
        print(
            "[ShortsClip] matched "
            f"clip_id={result['clip_id']} orientation={result['orientation']} "
            f"sha256=verified hook_window={hook_start:.3f}-{hook_end:.3f}s score={score}",
            flush=True,
        )
        sidecar = Path(work_dir) / "shorts_hook_clip.json"
        sidecar.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except Exception as exc:
        result["warning"] = (
            f"Clip download or SHA256 verification failed ({exc}); keeping SHORTS_MOTION_V2 hook."
        )
        print(f"[ShortsClip] {result['warning']}", flush=True)
        return result


def capture_transparent_hook_overlay(
    html_path: Path,
    overlay_dir: Path,
    hook_start: float,
    hook_end: float,
    *,
    fps: int = HOOK_FPS,
) -> Path:
    """Capture hook frames with a transparent background. Does not play clip video in Chromium."""
    from playwright.sync_api import sync_playwright
    from worker.render_pipeline import _start_static_server
    from visual_qa import find_fallback_chromium, wait_for_theme_fonts

    html_path = Path(html_path).resolve()
    overlay_dir = Path(overlay_dir)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    server, port = _start_static_server(html_path.parent)
    url = f"http://127.0.0.1:{port}/{html_path.name}"
    frame_count = max(1, int(round((hook_end - hook_start) * fps)))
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
            page.add_style_tag(content=HOOK_OVERLAY_CSS)
            for frame_idx in range(frame_count):
                t = round(hook_start + (frame_idx / fps), 4)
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
                page.screenshot(
                    path=str(overlay_dir / f"overlay_{frame_idx:05d}.png"),
                    omit_background=True,
                )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    return overlay_dir / "overlay_%05d.png"


def composite_shorts_hook(
    base_mp4: Path,
    clip_mp4: Path,
    overlay_pattern: Path,
    out_mp4: Path,
    hook_start: float,
    hook_end: float,
) -> None:
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(base_mp4),
        ],
        capture_output=True,
        text=True,
    )
    try:
        base_duration = float((probe.stdout or "").strip())
    except ValueError:
        base_duration = None
    cmd = build_shorts_hook_ffmpeg_cmd(
        base_mp4,
        clip_mp4,
        overlay_pattern,
        out_mp4,
        hook_start,
        hook_end,
        base_duration=base_duration,
    )
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not Path(out_mp4).exists():
        raise RuntimeError(f"Shorts hook composite failed:\n{(res.stderr or '')[-800:]}")


def apply_shorts_hook_clip(
    *,
    storyboard: Dict[str, Any],
    html_path: Path,
    base_mp4: Path,
    work_dir: Path,
    env: Optional[Mapping[str, str]] = None,
    manifest_fetcher: Optional[Callable[[str], Dict[str, Any]]] = None,
    clip_downloader: Optional[Callable[[Dict[str, Any], Path], Path]] = None,
    overlay_capture: Optional[Callable[..., Path]] = None,
) -> Dict[str, Any]:
    """Composite a verified hook clip onto `base_mp4`. On any failure, keep the base MP4."""
    prepared = prepare_shorts_hook_clip(
        storyboard,
        work_dir,
        env=env,
        manifest_fetcher=manifest_fetcher,
        clip_downloader=clip_downloader,
    )
    meta = storyboard.setdefault("meta", {})
    meta["shorts_hook_clip"] = {
        "matched": prepared.get("matched"),
        "clip_id": prepared.get("clip_id"),
        "orientation": prepared.get("orientation"),
        "sha256_ok": prepared.get("sha256_ok"),
        "hook_start": prepared.get("hook_start"),
        "hook_end": prepared.get("hook_end"),
        "warning": prepared.get("warning") or "",
    }
    if not prepared.get("matched"):
        return prepared

    overlay_dir = Path(work_dir) / "hook_overlay_frames"
    composited = Path(work_dir) / f"{Path(base_mp4).stem}_hookclip.mp4"
    try:
        capture = overlay_capture or capture_transparent_hook_overlay
        overlay_pattern = capture(
            html_path,
            overlay_dir,
            float(prepared["hook_start"]),
            float(prepared["hook_end"]),
        )
        composite_shorts_hook(
            Path(base_mp4),
            Path(prepared["path"]),
            Path(overlay_pattern),
            composited,
            float(prepared["hook_start"]),
            float(prepared["hook_end"]),
        )
        os.replace(composited, base_mp4)
        prepared["composited"] = True
        print(
            "[ShortsClip] composited muted hook "
            f"clip_id={prepared['clip_id']} window={prepared['hook_start']}-{prepared['hook_end']}s",
            flush=True,
        )
    except Exception as exc:
        prepared["composited"] = False
        prepared["warning"] = f"Hook composite failed ({exc}); keeping SHORTS_MOTION_V2 hook."
        print(f"[ShortsClip] {prepared['warning']}", flush=True)
        meta["shorts_hook_clip"]["warning"] = prepared["warning"]
        meta["shorts_hook_clip"]["composited"] = False
        if composited.exists():
            composited.unlink(missing_ok=True)
    return prepared
