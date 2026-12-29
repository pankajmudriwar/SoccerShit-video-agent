"""3D media clip contract, mode/format safety guards, and hybrid long-form staging helpers.

No `bpy` import happens here; Blender executes strictly inside the isolated
subprocess wrapper in `worker/blender3d/render_worker.py`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field

from worker.blender3d import ENV_ENABLED_FLAG
from worker.blender3d.cache import compute_spec_hash
from worker.blender3d.schemas import (
    RENDER_PRESETS,
    RenderJobSpec,
    validate_job_spec,
)

RenderMode = Literal["motion_graphics", "hybrid", "full_3d"]
BlenderStyle = Literal["warm_explainer", "industrial_workshop", "dark_tech_studio", "clean_lab"]
BlenderQuality = Literal["preview", "standard", "cinematic"]
ClipStatus = Literal["ok", "cached", "fallback", "failed", "skipped"]

VALID_RENDER_MODES: Tuple[str, ...] = ("motion_graphics", "hybrid", "full_3d")
VALID_BLENDER_STYLES: Tuple[str, ...] = (
    "warm_explainer",
    "industrial_workshop",
    "dark_tech_studio",
    "clean_lab",
)
VALID_BLENDER_QUALITIES: Tuple[str, ...] = ("preview", "standard", "cinematic")

DEFAULT_BLENDER_STYLE: BlenderStyle = "warm_explainer"
DEFAULT_BLENDER_QUALITY: BlenderQuality = "standard"
DEFAULT_MAX_3D_SEC = 25
MIN_MAX_3D_SEC = 5
MAX_MAX_3D_SEC = 60

_TRUTHY_ENV = {"1", "true", "yes", "on"}
_HARDWARE_ARCHETYPES = ("mechanism_flow", "isometric_stack", "story_metaphor_stage")
_HARDWARE_KEYWORDS_RE = re.compile(
    r"\b(mechanism|mechanical|gear|hub|engine|hardware|chip|gpu|cpu|vram|freewheel|"
    r"ratchet|pawl|drivetrain|bicycle|cutaway|architecture|stack|layer|pipeline|rotor|"
    r"piston|spring|clutch|valve|thermal|silicon|node|memory)\b",
    re.IGNORECASE,
)


class BlenderFull3DFailure(RuntimeError):
    """Fail-closed exception raised when a `full_3d` shot fails to render or pass QA."""

    def __init__(self, shot_id: str, reason: str) -> None:
        self.shot_id = str(shot_id or "unknown_shot")
        self.reason = str(reason or "unknown error")
        super().__init__(f"Blender full_3d failed on shot '{self.shot_id}': {self.reason}")


class BlenderClipManifest(BaseModel):
    """Contract describing one staged 3D media clip (`manifest.json` companion)."""

    model_config = ConfigDict(extra="ignore")

    shot_id: str
    path: str = ""
    fps: int = Field(default=24, ge=1, le=60)
    width: int = Field(default=1920, ge=0, le=3840)
    height: int = Field(default=1080, ge=0, le=3840)
    duration_sec: float = Field(default=0.0, ge=0.0)
    frame_count: int = Field(default=0, ge=0)
    spec_hash: str = ""
    fallback_used: bool = False
    status: ClipStatus = "ok"
    error: Optional[str] = None

    def to_remotion_clip(
        self,
        public_rel_src: Optional[str] = None,
        *,
        start_sec: float = 0.0,
        caption_safe: bool = True,
        simplified_badge: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build the optional `blenderClip` payload expected by `remotion/src/types.ts`."""
        clip: Dict[str, Any] = {
            "src": (public_rel_src or self.path).lstrip("/"),
            "startSec": max(0.0, float(start_sec)),
            "durationSec": max(0.1, round(float(self.duration_sec), 3)),
            "captionSafe": bool(caption_safe),
        }
        if simplified_badge:
            clip["simplifiedBadge"] = str(simplified_badge)[:60]
        return clip


def _is_env_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    src = env if env is not None else os.environ
    return str(src.get(ENV_ENABLED_FLAG, "false")).strip().lower() in _TRUTHY_ENV


def _clamp_max_3d_sec(raw: Any) -> int:
    try:
        val = int(round(float(raw)))
    except Exception:
        return DEFAULT_MAX_3D_SEC
    return max(MIN_MAX_3D_SEC, min(MAX_MAX_3D_SEC, val))


def validate_mode_for_format(render_mode: str, format_mode: Optional[str]) -> None:
    """Reject `full_3d` on `long_16x9` and guide callers to `hybrid`."""
    fmt = str(format_mode or "").strip().lower()
    mode = str(render_mode or "").strip().lower()
    if mode == "full_3d" and fmt == "long_16x9":
        raise ValueError(
            "render_mode='full_3d' is blocked on format_mode='long_16x9' for CPU runner safety. "
            "Use render_mode='hybrid' for 16:9 long-form videos with targeted 3D cutaways."
        )


def resolve_blender_mode(
    job_meta: Optional[Dict[str, Any]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Tuple[RenderMode, BlenderStyle, BlenderQuality, int]:
    """Resolve `(render_mode, style, quality, max_3d_sec)` safely with backward compatibility.

    Returns `"motion_graphics"` whenever `BLENDER3D_ENABLED != "true"` or when a legacy
    job carries no `render_mode`. Raises `ValueError` if `BLENDER3D_ENABLED=true` and
    `full_3d` is requested on `long_16x9`.
    """
    meta = job_meta if isinstance(job_meta, dict) else {}

    raw_style = str(meta.get("blender_style") or DEFAULT_BLENDER_STYLE).strip().lower()
    style: BlenderStyle = raw_style if raw_style in VALID_BLENDER_STYLES else DEFAULT_BLENDER_STYLE  # type: ignore[assignment]

    raw_quality = str(meta.get("blender_quality") or DEFAULT_BLENDER_QUALITY).strip().lower()
    quality: BlenderQuality = (
        raw_quality if raw_quality in VALID_BLENDER_QUALITIES else DEFAULT_BLENDER_QUALITY  # type: ignore[assignment]
    )

    max_3d_sec = _clamp_max_3d_sec(meta.get("blender_max_3d_sec", DEFAULT_MAX_3D_SEC))

    if not _is_env_enabled(env):
        return ("motion_graphics", style, quality, max_3d_sec)

    raw_mode = str(meta.get("render_mode") or "").strip().lower()
    if not raw_mode or raw_mode not in VALID_RENDER_MODES:
        return ("motion_graphics", style, quality, max_3d_sec)

    render_mode: RenderMode = raw_mode  # type: ignore[assignment]
    validate_mode_for_format(render_mode, meta.get("format_mode"))
    return (render_mode, style, quality, max_3d_sec)


def handle_shot_failure(
    render_mode: RenderMode,
    shot_id: str,
    reason: str,
    *,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
    duration_sec: float = 0.0,
    spec_hash: str = "",
) -> BlenderClipManifest:
    """Enforce fail-closed semantics on `full_3d` and single-clip fallback on `hybrid`."""
    clean_reason = str(reason or "unknown render error").strip()[:400]
    if render_mode == "full_3d":
        raise BlenderFull3DFailure(shot_id=shot_id, reason=clean_reason)
    return BlenderClipManifest(
        shot_id=shot_id,
        path="",
        fps=fps,
        width=width,
        height=height,
        duration_sec=duration_sec,
        frame_count=0,
        spec_hash=spec_hash,
        fallback_used=True,
        status="fallback",
        error=clean_reason,
    )


def select_hybrid_cutaway_indices(
    scenes: List[Dict[str, Any]],
    max_clips: int = 2,
) -> List[int]:
    """Select 1–2 mechanical/hardware scenes suitable for 3D cutaways (skipping opening hook)."""
    if not scenes or max_clips <= 0:
        return []

    scored: List[Tuple[int, int]] = []
    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        # Keep scene 0 opening hook as crisp motion graphics unless it is the sole scene
        if idx == 0 and len(scenes) > 1 and not scene.get("blender3d_cutaway"):
            continue
        score = 0
        if scene.get("blender3d_cutaway"):
            score += 10
        archetype = str(scene.get("archetype") or "")
        if archetype in _HARDWARE_ARCHETYPES:
            score += 3
        blob = " ".join(
            str(scene.get(k) or "")
            for k in ("headline", "sublabel", "spoken_text", "purpose", "act_title")
        )
        hits = len(_HARDWARE_KEYWORDS_RE.findall(blob))
        score += min(6, hits * 2)
        if score > 0:
            scored.append((score, idx))

    if not scored:
        return []
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(idx for _, idx in scored[:max_clips])
    return chosen


def _slugify_shot_id(raw: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw).strip("_")[:48]
    if not slug or not slug[0].isalnum():
        slug = f"cut_{slug or 'shot'}"
    return slug


def build_cutaway_spec(
    *,
    job_id: str,
    shot_id: str,
    scene: Dict[str, Any],
    aspect: Literal["16:9", "9:16"],
    width: int,
    height: int,
    fps: int,
    duration_sec: float,
    style: BlenderStyle,
    quality: BlenderQuality,
    scene_family: Optional[str] = None,
) -> RenderJobSpec:
    """Build a strictly validated single-shot `RenderJobSpec` for a muted 3D cutaway."""
    preset_cfg = RENDER_PRESETS[quality]
    engine = preset_cfg["engine"]
    safe_job_id = _slugify_shot_id(f"hyb_{job_id[:20]}_{shot_id}")
    safe_shot_id = _slugify_shot_id(shot_id)
    dur = max(1.0, min(20.0, round(float(duration_sec), 2)))

    text_blob = f"{scene.get('headline', '')} {scene.get('spoken_text', '')}".lower()
    if scene_family in ("reveal_orbit", "exploded_cutaway", "mechanical_motion"):
        family = scene_family
    elif any(k in text_blob for k in ("explode", "layer", "stack", "cutaway", "inside", "housing")):
        family = "exploded_cutaway"
    elif any(k in text_blob for k in ("overview", "system", "full", "bicycle", "reveal")):
        family = "reveal_orbit"
    else:
        family = "mechanical_motion"

    if family == "reveal_orbit":
        assets = ["studio_backdrop", "bicycle_assembly"]
        params: Dict[str, Any] = {
            "focus_part": "rear_drivetrain",
            "push_in_factor": 0.62,
            "crank_rotations": 0.75,
            "cutaway_angle_deg": 145.0,
        }
    elif family == "exploded_cutaway":
        assets = ["studio_backdrop", "freewheel_pawl_assembly"]
        params = {
            "explode_distance": 0.14,
            "explode_start_frac": 0.14,
            "explode_hold_frac": 0.56,
            "reassemble_end_frac": 0.88,
            "cutaway_angle_deg": 155.0,
            "pawl_count": 4,
            "ratchet_teeth": 24,
            "ghost_shell_alpha": 0.18,
        }
    else:
        assets = ["studio_backdrop", "freewheel_pawl_assembly"]
        params = {
            "mode": "engage_then_coast",
            "engage_frac": 0.42,
            "engage_rpm": 32.0,
            "coast_rpm": 38.0,
            "cutaway_angle_deg": 170.0,
            "pawl_count": 4,
            "ratchet_teeth": 24,
            "show_state_ring": True,
            "show_direction_arrows": True,
            "macro_zoom": 1.0,
        }

    raw_title = str(scene.get("headline") or f"3D Cutaway {safe_shot_id}")[:100]
    clean_title = re.sub(r"(__import__|import\s+os|import\s+sys|subprocess|eval\(|exec\(|open\(|os\.system|bpy\.ops)", "", raw_title, flags=re.IGNORECASE).strip() or "3D Cutaway"

    return validate_job_spec(
        {
            "schema_version": "1.0.0",
            "job_id": safe_job_id,
            "title": clean_title,
            "language": "en",
            "aspect": aspect,
            "width": width,
            "height": height,
            "fps": fps,
            "preset": quality,
            "engine": engine,
            "bgm_enabled": False,
            "watermark_text": "",
            "shots": [
                {
                    "shot_id": safe_shot_id,
                    "scene_family": family,
                    "duration_sec": dur,
                    "assets": assets,
                    "params": params,
                    "title_badge": str(style).replace("_", " ").title()[:40],
                }
            ],
            "provenance": {
                "author": "blender3d-phase2-hybrid",
                "private_only": True,
                "public_upload": False,
                "license": "MIT / Repo-Internal",
                "notes": f"style={style};quality={quality}",
            },
        }
    )


def encode_frames_to_muted_mp4(
    frames_dir: Path,
    manifest: Dict[str, Any],
    out_mp4: Path,
    *,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
    crf: int = 20,
) -> Path:
    """Encode rendered PNG frame sequence from `manifest['frame_files']` into a strictly muted (`-an`) CFR H.264 MP4 clip."""
    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    frame_files = sorted(manifest.get("frame_files") or [])
    if not frame_files:
        raise RuntimeError("No frame_files present in Blender manifest.")
    frames_root = Path(frames_dir).resolve()
    frame_paths: List[Path] = []
    for entry in frame_files:
        cand = Path(entry)
        if not cand.is_absolute():
            cand = frames_root / cand
        if not cand.is_file():
            raise RuntimeError(f"Missing rendered frame referenced in manifest: {cand}")
        frame_paths.append(cand.resolve())

    frame_dur = 1.0 / float(max(1, fps))
    concat_list = out_mp4.parent / f".{out_mp4.stem}_frames.txt"
    lines: List[str] = []
    for fp in frame_paths:
        escaped = str(fp).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {frame_dur:.6f}")
    # Repeat final frame per FFmpeg concat demuxer requirement so its full duration is honored.
    last_escaped = str(frame_paths[-1]).replace("\\", "/").replace("'", "'\\''")
    lines.append(f"file '{last_escaped}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-an",
        "-vf",
        f"scale={width}:{height}:flags=lanczos,setsar=1,fps={fps},format=yuv420p",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        str(crf),
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-video_track_timescale",
        "12288",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    finally:
        concat_list.unlink(missing_ok=True)
    if res.returncode != 0 or not out_mp4.is_file():
        raise RuntimeError(f"FFmpeg muted clip encode failed:\n{res.stderr[-1200:]}")
    return out_mp4


def stage_hybrid_longform_clips(
    *,
    job_id: str,
    props: Dict[str, Any],
    out_dir: Path,
    remotion_public_dir: Optional[Path] = None,
    style: BlenderStyle = DEFAULT_BLENDER_STYLE,
    quality: BlenderQuality = DEFAULT_BLENDER_QUALITY,
    max_3d_sec: int = DEFAULT_MAX_3D_SEC,
    retry_3d_shot_id: Optional[str] = None,
    cache_dir: Optional[Path] = None,
    render_fn: Optional[Callable[..., Tuple[Path, Dict[str, Any]]]] = None,
    encode_fn: Optional[Callable[..., Path]] = None,
    probe_fn: Optional[Callable[[Path], Dict[str, Any]]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Render 1–2 muted 1920x1080@24fps 3D cutaways and inject `blenderClip` into `props['scenes']`.

    Strictly enforces:
    - `BLENDER3D_ENABLED=true`
    - Total staged 3D duration `<= max_3d_sec`
    - Single-clip fallback on failure (only the failed cutaway falls back to 2D motion graphics
      while recording a visible warning with `fallback_used=True`).
    """
    if not _is_env_enabled(env):
        return {"clips": [], "warnings": [], "injected_count": 0, "total_3d_sec": 0.0}

    scenes = props.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return {"clips": [], "warnings": [], "injected_count": 0, "total_3d_sec": 0.0}

    budget = float(_clamp_max_3d_sec(max_3d_sec))
    selected = select_hybrid_cutaway_indices(scenes, max_clips=2)
    if not selected:
        return {"clips": [], "warnings": [], "injected_count": 0, "total_3d_sec": 0.0}

    staged_dir = Path(out_dir).resolve() / "blender3d"
    staged_dir.mkdir(parents=True, exist_ok=True)
    pub_dir = (Path(remotion_public_dir).resolve() / "blender3d") if remotion_public_dir else None
    if pub_dir is not None:
        pub_dir.mkdir(parents=True, exist_ok=True)

    if render_fn is None:
        from worker.blender3d.render_worker import run_blender_job

        render_fn = run_blender_job
    if encode_fn is None:
        encode_fn = encode_frames_to_muted_mp4
    if probe_fn is None:
        from worker.blender3d.qa import probe_video_streams

        probe_fn = probe_video_streams

    remaining = budget
    manifests: List[BlenderClipManifest] = []
    warnings: List[str] = []
    injected_count = 0
    total_3d_sec = 0.0
    width, height, fps = 1920, 1080, 24

    for cut_num, scene_idx in enumerate(selected, start=1):
        if remaining < 1.5:
            break
        scene = scenes[scene_idx]
        scene_dur = max(1.5, float(scene.get("end_sec", 0.0)) - float(scene.get("start_sec", 0.0)) or (float(scene.get("durationInFrames", 120)) / float(fps)))
        slots_left = max(1, len(selected) - cut_num + 1)
        per_shot_cap = min(12.0, remaining / slots_left if slots_left > 1 else remaining)
        clip_dur = round(min(scene_dur, per_shot_cap), 2)
        if clip_dur < 1.5:
            continue

        shot_id = _slugify_shot_id(f"cutaway_{cut_num}_s{scene_idx:02d}")
        spec = build_cutaway_spec(
            job_id=job_id,
            shot_id=shot_id,
            scene=scene,
            aspect="16:9",
            width=width,
            height=height,
            fps=fps,
            duration_sec=clip_dur,
            style=style,
            quality=quality,
        )
        spec_hash = compute_spec_hash(spec, blender_version="runtime")
        force_rerender = bool(retry_3d_shot_id and retry_3d_shot_id.strip() == shot_id)
        shot_cache = None if force_rerender else cache_dir
        shot_work = staged_dir / f"_work_{shot_id}"
        out_mp4 = staged_dir / f"{shot_id}.mp4"

        try:
            frames_dir, raw_manifest = render_fn(
                spec,
                work_dir=shot_work,
                cache_dir=shot_cache,
                allow_when_disabled=False,
            )
            spec_hash = compute_spec_hash(
                spec,
                blender_version=str(raw_manifest.get("blender_version") or "runtime"),
            )
            encode_fn(frames_dir, raw_manifest, out_mp4, fps=fps, width=width, height=height)
            probe = probe_fn(out_mp4)
            v = probe.get("video") or {}
            a = probe.get("audio") or {}
            if a.get("present"):
                raise RuntimeError("Staged hybrid 3D cutaway MP4 must be muted (unexpected audio stream).")
            actual_dur = float(probe.get("duration_sec") or clip_dur)
            frame_count = int(raw_manifest.get("total_frames") or round(actual_dur * fps))
            cache_hit = bool(raw_manifest.get("cache_hit", False))

            rel_src = f"blender3d/{shot_id}.mp4"
            if pub_dir is not None:
                shutil.copy2(out_mp4, pub_dir / f"{shot_id}.mp4")

            clip_manifest = BlenderClipManifest(
                shot_id=shot_id,
                path=rel_src,
                fps=int(round(float(v.get("fps") or fps))),
                width=int(v.get("width") or width),
                height=int(v.get("height") or height),
                duration_sec=round(actual_dur, 3),
                frame_count=frame_count,
                spec_hash=spec_hash,
                fallback_used=False,
                status="cached" if cache_hit else "ok",
                error=None,
            )
            badge = f"3D · {style.replace('_', ' ').title()}"
            scene["blenderClip"] = clip_manifest.to_remotion_clip(
                public_rel_src=rel_src,
                start_sec=0.0,
                caption_safe=True,
                simplified_badge=badge,
            )
            manifests.append(clip_manifest)
            injected_count += 1
            total_3d_sec = round(total_3d_sec + clip_dur, 3)
            remaining = max(0.0, remaining - clip_dur)
        except Exception as exc:
            fb_manifest = handle_shot_failure(
                "hybrid",
                shot_id,
                str(exc),
                fps=fps,
                width=width,
                height=height,
                duration_sec=clip_dur,
                spec_hash=spec_hash,
            )
            manifests.append(fb_manifest)
            warnings.append(
                f"3D cutaway '{shot_id}' (scene {scene_idx}) fell back to motion graphics: {fb_manifest.error}"
            )

    manifest_index = {
        "job_id": job_id,
        "style": style,
        "quality": quality,
        "max_3d_sec": budget,
        "total_3d_sec": total_3d_sec,
        "injected_count": injected_count,
        "warnings": warnings,
        "clips": [m.model_dump(mode="json") for m in manifests],
    }
    (staged_dir / "manifest.json").write_text(json.dumps(manifest_index, indent=2), encoding="utf-8")
    return manifest_index
