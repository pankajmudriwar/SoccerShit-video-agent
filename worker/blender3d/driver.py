"""Trusted Blender `bpy` entrypoint invoked ONLY via CLI with a validated JSON spec.

Invocation:
  blender --background --factory-startup --python-exit-code 1 \
      --python worker/blender3d/driver.py -- \
      --spec /path/to/spec.json --out /path/to/frames --manifest /path/to/manifest.json

Security guarantees:
- Zero `eval`, `exec`, dynamic imports from spec strings, or external .blend loads.
- Strictly allowlisted scene families and CPU-only rendering device.
- All outputs strictly confined inside `--out`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# Ensure repo root is on sys.path inside Blender's bundled Python
_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

ALLOWED_FAMILIES = frozenset({"reveal_orbit", "exploded_cutaway", "mechanical_motion"})
ALLOWED_ENGINES = frozenset({"CYCLES", "BLENDER_WORKBENCH", "BLENDER_EEVEE"})

PRESET_DEFAULTS = {
    "standard": {"engine": "BLENDER_WORKBENCH", "samples": 8, "aa_samples": "8", "resolution_scale": 1.0, "render_step": 1, "per_frame_timeout_sec": 30.0},
    "cinematic": {"engine": "CYCLES", "samples": 16, "resolution_scale": 0.67, "render_step": 1, "max_bounces": 4, "diffuse": 2, "glossy": 2, "transmission": 4, "transparent": 4, "adaptive_threshold": 0.05, "per_frame_timeout_sec": 45.0},
    "preview": {"engine": "CYCLES", "samples": 5, "resolution_scale": 0.42, "render_step": 2, "max_bounces": 1, "diffuse": 1, "glossy": 1, "transmission": 2, "transparent": 2, "adaptive_threshold": 0.14, "per_frame_timeout_sec": 30.0},
    "draft": {"engine": "CYCLES", "samples": 12, "resolution_scale": 0.67, "render_step": 1, "max_bounces": 3, "diffuse": 1, "glossy": 2, "transmission": 3, "transparent": 3, "adaptive_threshold": 0.05, "per_frame_timeout_sec": 45.0},
    "production": {"engine": "CYCLES", "samples": 32, "resolution_scale": 1.0, "render_step": 1, "max_bounces": 6, "diffuse": 2, "glossy": 3, "transmission": 6, "transparent": 6, "adaptive_threshold": 0.025, "per_frame_timeout_sec": 90.0},
}

# High-contrast studio viewport display colors for crisp Workbench cavity/specular rendering
WORKBENCH_DISPLAY_COLORS = {
    "brushed_steel": (0.80, 0.83, 0.88, 1.0),
    "hardened_chrome": (0.93, 0.95, 0.99, 1.0),
    "anodized_slate": (0.24, 0.29, 0.36, 1.0),
    "anodized_copper": (0.96, 0.47, 0.11, 1.0),
    "anodized_teal": (0.05, 0.72, 0.76, 1.0),
    "accent_coral": (0.94, 0.28, 0.17, 1.0),
    "state_lock": (0.09, 0.82, 0.48, 1.0),
    "state_coast": (0.99, 0.62, 0.10, 1.0),
    "matte_rubber": (0.08, 0.09, 0.12, 1.0),
    "painted_frame": (0.08, 0.48, 0.58, 1.0),
    "gunmetal": (0.34, 0.38, 0.44, 1.0),
    "cutaway_glass": (0.76, 0.89, 0.96, 0.20),
    "warm_studio_floor": (0.93, 0.90, 0.85, 1.0),
    "cut_edge": (0.95, 0.38, 0.12, 1.0),
}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Trusted Blender 3D CPU driver")
    parser.add_argument("--spec", required=True, help="Path to validated JSON render spec")
    parser.add_argument("--out", required=True, help="Output directory for PNG frames")
    parser.add_argument("--manifest", required=True, help="Output path for manifest.json")
    parser.add_argument("--shot-id", default="", help="Optional single shot_id to render for CI matrix parallelism")
    return parser.parse_args(argv)


def _clear_scene(bpy: Any) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _apply_workbench_studio_materials(bpy: Any, mats: Dict[str, Any]) -> None:
    """Apply high-contrast viewport display colors and hide curved cyclorama shadow-volume casters."""
    for key, mat in mats.items():
        if key in WORKBENCH_DISPLAY_COLORS:
            mat.diffuse_color = WORKBENCH_DISPLAY_COLORS[key]
        is_metal = key in ("brushed_steel", "hardened_chrome", "anodized_copper", "anodized_teal")
        mat.metallic = 0.62 if is_metal else 0.14
        mat.roughness = 0.22 if is_metal else 0.54
    # Avoid software llvmpipe shadow-volume streaks from the curved studio sweep and translucent ghost cap
    for obj_name in ("StudioCyclorama", "HubShellGhost"):
        obj = bpy.data.objects.get(obj_name)
        if obj is not None:
            obj.hide_render = True


def _configure_render(bpy: Any, spec: Dict[str, Any]) -> Dict[str, Any]:
    scene = bpy.context.scene
    preset_name = str(spec.get("preset", "standard"))
    p_cfg = PRESET_DEFAULTS.get(preset_name, PRESET_DEFAULTS["standard"])
    engine = str(spec.get("engine") or p_cfg["engine"])
    if engine not in ALLOWED_ENGINES:
        raise ValueError(f"Disallowed render engine: {engine!r}")

    width = int(spec["width"])
    height = int(spec["height"])
    fps = int(spec["fps"])
    if not (256 <= width <= 1920 and 256 <= height <= 1920 and 12 <= fps <= 30):
        raise ValueError(f"Out-of-bounds render parameters: {width}x{height}@{fps}")

    res_scale = float(spec.get("resolution_scale_override") or p_cfg["resolution_scale"])
    res_scale = max(0.25, min(1.0, res_scale))
    samples = int(spec.get("samples_override") or p_cfg["samples"])
    samples = max(4, min(128, samples))

    scene.render.engine = engine
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = int(round(res_scale * 100))
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.render.use_motion_blur = False
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "AUTO"

    oidn_used = False
    if engine == "BLENDER_WORKBENCH":
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_cavity = True
        scene.display.shading.cavity_type = "BOTH"  # WORLD + SCREEN ridge/valley edge contrast
        scene.display.shading.cavity_ridge_factor = 1.4
        scene.display.shading.cavity_valley_factor = 1.0
        scene.display.shading.show_object_outline = True
        scene.display.shading.object_outline_color = (0.07, 0.09, 0.13)
        scene.display.shading.show_shadows = True
        scene.display.shading.shadow_intensity = 0.24
        scene.display.shading.show_specular_highlight = True
        scene.display.shading.background_type = "WORLD"
        scene.display.render_aa = str(p_cfg.get("aa_samples", "8"))
        # Deep studio slate world background for crisp metallic contrast & white Devanagari UI
        world = scene.world or bpy.data.worlds.new("WorkbenchStudioWorld")
        scene.world = world
        world.use_nodes = False
        world.color = (0.10, 0.12, 0.16)
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.exposure = 0.0
    elif engine == "CYCLES":
        try:
            scene.view_settings.view_transform = "AgX"
            try:
                scene.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                pass
        except Exception:
            try:
                scene.view_settings.view_transform = "Filmic"
            except Exception:
                pass
        scene.view_settings.exposure = -0.25
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = float(p_cfg["adaptive_threshold"])
        scene.cycles.max_bounces = int(p_cfg["max_bounces"])
        scene.cycles.diffuse_bounces = int(p_cfg["diffuse"])
        scene.cycles.glossy_bounces = int(p_cfg["glossy"])
        scene.cycles.transmission_bounces = int(p_cfg["transmission"])
        scene.cycles.transparent_max_bounces = int(p_cfg["transparent"])
        scene.cycles.caustics_reflective = False
        scene.cycles.caustics_refractive = False
        scene.cycles.sample_clamp_indirect = 8.0
        scene.cycles.use_denoising = False  # Ubuntu Blender 4.0.2 lacks OpenImageDenoise
        scene.cycles.seed = int(spec.get("seed", 42))
    elif engine == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = samples
        scene.eevee.use_gtao = True
        scene.eevee.use_ssr = True

    return {
        "engine": engine,
        "device": "CPU",
        "preset": preset_name,
        "samples": samples,
        "aa_samples": str(p_cfg.get("aa_samples", "8")) if engine == "BLENDER_WORKBENCH" else None,
        "cavity_type": "BOTH" if engine == "BLENDER_WORKBENCH" else None,
        "resolution_x": width,
        "resolution_y": height,
        "resolution_percentage": scene.render.resolution_percentage,
        "fps": fps,
        "oidn_enabled": oidn_used,
        "per_frame_timeout_sec": float(p_cfg.get("per_frame_timeout_sec", 45.0)),
        "view_transform": scene.view_settings.view_transform,
    }


def _project_anchors(bpy: Any, camera: Any, anchors: Dict[str, Any]) -> Dict[str, List[float]]:
    from bpy_extras.object_utils import world_to_camera_view

    scene = bpy.context.scene
    projected: Dict[str, List[float]] = {}
    for key, obj in anchors.items():
        if obj is None:
            continue
        co_2d = world_to_camera_view(scene, camera, obj.matrix_world.translation)
        # Convert Blender bottom-left origin -> standard image top-left normalized (x, y)
        projected[key] = [round(float(co_2d.x), 4), round(float(1.0 - co_2d.y), 4), round(float(co_2d.z), 4)]
    return projected


def _build_scene_for_shot(
    bpy: Any,
    mats: Dict[str, Any],
    shot_cfg: Dict[str, Any],
    aspect: str,
    fps: int,
    start_time_sec: float,
) -> Dict[str, Any]:
    family = shot_cfg.get("scene_family")
    if family not in ALLOWED_FAMILIES:
        raise ValueError(f"Disallowed scene_family: {family!r}")
    if family == "reveal_orbit":
        from worker.blender3d.scenes import reveal_orbit

        return reveal_orbit.build_shot(bpy, mats, shot_cfg, aspect, fps, start_time_sec)
    if family == "exploded_cutaway":
        from worker.blender3d.scenes import exploded_cutaway

        return exploded_cutaway.build_shot(bpy, mats, shot_cfg, aspect, fps, start_time_sec)
    from worker.blender3d.scenes import mechanical_motion

    return mechanical_motion.build_shot(bpy, mats, shot_cfg, aspect, fps, start_time_sec)


def main() -> int:
    import bpy

    args = _parse_args()
    spec_path = Path(args.spec).resolve()
    out_dir = Path(args.out).resolve()
    manifest_path = Path(args.manifest).resolve()
    only_shot_id = (args.shot_id or "").strip()

    if not spec_path.is_file():
        raise FileNotFoundError(f"Spec file not found: {spec_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    shots = spec.get("shots") or []
    if not shots or len(shots) > 12:
        raise ValueError("Spec must define between 1 and 12 shots")

    aspect = str(spec.get("aspect", "9:16"))
    fps = int(spec.get("fps", 24))
    global_frame = 1
    cursor_time = 0.0
    frame_files: List[str] = []
    shot_reports: List[Dict[str, Any]] = []
    all_sfx_events: List[Dict[str, Any]] = list(spec.get("audio_cues") or [])
    t_total_start = time.monotonic()

    from worker.blender3d.assets.materials import build_material_library

    render_info: Dict[str, Any] = {}
    for shot_cfg in shots:
        shot_id = shot_cfg["shot_id"]
        expected_count = max(1, int(round(float(shot_cfg["duration_sec"]) * fps)))
        if only_shot_id and shot_id != only_shot_id:
            global_frame += expected_count
            cursor_time += expected_count / float(fps)
            continue

        t_shot_start = time.monotonic()
        _clear_scene(bpy)
        render_info = _configure_render(bpy, spec)
        mats = build_material_library(bpy)

        shot_ctx = _build_scene_for_shot(bpy, mats, shot_cfg, aspect, fps, cursor_time)
        if render_info["engine"] == "BLENDER_WORKBENCH":
            _apply_workbench_studio_materials(bpy, mats)

        shot_frame_count = int(shot_ctx["frame_count"])
        update_frame = shot_ctx["update_frame"]
        camera = shot_ctx["camera"]
        anchors = shot_ctx["anchors"]
        all_sfx_events.extend(shot_ctx.get("sfx_events") or [])

        shot_start_frame = global_frame
        min_clearance_seen = 1.0
        anchor_samples: Dict[str, List[List[float]]] = {}
        anchor_times: List[float] = []

        sample_stride = max(1, min(6, shot_frame_count // 12 or 1))
        render_step = max(1, min(4, int(spec.get("render_step", 1))))
        per_frame_budget = float(render_info.get("per_frame_timeout_sec", 45.0))
        unique_rendered = 0
        last_rendered_path: Path | None = None
        for local_idx in range(shot_frame_count):
            meta = update_frame(local_idx) or {}
            if "min_clearance" in meta:
                min_clearance_seen = min(min_clearance_seen, float(meta["min_clearance"]))
            bpy.context.view_layer.update()

            if local_idx % sample_stride == 0 or local_idx == shot_frame_count - 1:
                proj = _project_anchors(bpy, camera, anchors)
                t_sec = round(cursor_time + local_idx / float(fps), 4)
                anchor_times.append(t_sec)
                for k, v in proj.items():
                    anchor_samples.setdefault(k, []).append(v)

            fname = f"frame_{global_frame:05d}.png"
            fpath = out_dir / fname
            if (local_idx % render_step == 0) or (last_rendered_path is None):
                t_f0 = time.monotonic()
                bpy.context.scene.render.filepath = str(fpath)
                bpy.ops.render.render(write_still=True)
                dt_f = time.monotonic() - t_f0
                # Allow 2x grace on first frame for shader/BVH compilation
                limit = per_frame_budget * (2.0 if unique_rendered == 0 else 1.0)
                if dt_f > limit:
                    raise TimeoutError(
                        f"Frame {fname} exceeded per-frame budget ({dt_f:.1f}s > {limit:.1f}s) "
                        f"on engine={render_info['engine']} preset={render_info['preset']}. "
                        "Use 'standard' (Workbench Studio) or matrix-chunk 'cinematic' Cycles jobs."
                    )
                last_rendered_path = fpath
                unique_rendered += 1
            else:
                import shutil

                shutil.copyfile(last_rendered_path, fpath)
            frame_files.append(fname)
            global_frame += 1

        shot_elapsed = round(time.monotonic() - t_shot_start, 3)
        shot_reports.append(
            {
                "shot_id": shot_id,
                "scene_family": shot_cfg["scene_family"],
                "start_frame": shot_start_frame,
                "end_frame": global_frame - 1,
                "frame_count": shot_frame_count,
                "unique_frames_rendered": unique_rendered,
                "render_step": render_step,
                "start_sec": round(cursor_time, 4),
                "duration_sec": round(shot_frame_count / float(fps), 4),
                "elapsed_sec": shot_elapsed,
                "sec_per_frame": round(shot_elapsed / float(max(1, shot_frame_count)), 3),
                "sec_per_unique_frame": round(shot_elapsed / float(max(1, unique_rendered)), 3),
                "min_clearance": round(min_clearance_seen, 5),
                "anchor_times": anchor_times,
                "anchors": anchor_samples,
            }
        )
        cursor_time += shot_frame_count / float(fps)
        print(
            f"[blender3d.driver] shot={shot_id} engine={render_info['engine']} "
            f"frames={shot_frame_count} elapsed={shot_elapsed:.2f}s "
            f"({shot_elapsed/max(1, shot_frame_count):.2f}s/f) min_clear={min_clearance_seen:.5f}",
            flush=True,
        )

    if only_shot_id and not shot_reports:
        raise ValueError(f"Requested --shot-id {only_shot_id!r} not found in spec.")

    total_elapsed = round(time.monotonic() - t_total_start, 3)
    sorted_sfx = sorted(all_sfx_events, key=lambda e: float(e.get("time_sec", 0.0)))
    tick_timestamps = [
        round(float(e["time_sec"]), 4)
        for e in sorted_sfx
        if str(e.get("sfx", "")) == "ratchet_click"
    ]
    manifest = {
        "schema_version": "1.0.0",
        "job_id": spec.get("job_id", "unknown"),
        "shot_filter": only_shot_id or None,
        "blender_version": bpy.app.version_string,
        "pid": os.getpid(),
        "render": render_info,
        "total_frames": len(frame_files),
        "total_duration_sec": round(len(frame_files) / float(fps), 4),
        "elapsed_sec": total_elapsed,
        "avg_sec_per_frame": round(total_elapsed / float(max(1, len(frame_files))), 3),
        "frame_files": frame_files,
        "shots": shot_reports,
        "sfx_events": sorted_sfx,
        "tick_timestamps_sec": tick_timestamps,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[blender3d.driver] DONE total_frames={len(frame_files)} ticks={len(tick_timestamps)} elapsed={total_elapsed:.2f}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
