"""Scene Family 1: Subject reveal + motivated camera arc (zero endless idle spinning)."""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Tuple

from worker.blender3d.assets.bicycle import build_bicycle
from worker.blender3d.assets.studio import build_studio, setup_camera_rig
from worker.blender3d.scene_registry import get_framing_profile


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def build_shot(
    bpy: Any,
    mats: Dict[str, Any],
    shot_cfg: Dict[str, Any],
    aspect: str,
    fps: int,
    start_time_sec: float,
) -> Dict[str, Any]:
    """Build the bicycle reveal + push-in toward the rear hub freewheel."""
    params = shot_cfg.get("params") or {}
    cam_cfg = shot_cfg.get("camera") or {}
    duration_sec = float(shot_cfg["duration_sec"])
    frame_count = max(1, int(round(duration_sec * fps)))
    profile = get_framing_profile("reveal_orbit", aspect)

    build_studio(bpy, mats, scale=1.0, floor_z=0.0, target=(-0.08, 0.0, 0.44))
    bike = build_bicycle(bpy, mats, location=(0.0, 0.0, 0.0))

    lens_mm = float(cam_cfg.get("lens_mm", profile.lens_mm))
    cam_obj, cam_target = setup_camera_rig(
        bpy,
        name=f"Cam_{shot_cfg['shot_id']}",
        lens_mm=lens_mm,
        target_loc=(-0.08, 0.0, 0.48),
        use_dof=bool(cam_cfg.get("use_dof", False)),
        fstop=float(cam_cfg.get("dof_fstop", 5.6)),
    )

    from mathutils import Vector

    rear_hub = Vector(bike["rear_hub_pos"])
    # Start framing the whole bike slightly high so bottom captions never cover tires
    full_target = Vector((-0.02, 0.0, 0.44 + profile.target_z_bias))
    focus_part = params.get("focus_part", "rear_drivetrain")
    if focus_part == "freewheel_hub":
        end_target = rear_hub + Vector((0.0, -0.02, 0.0))
    elif focus_part == "rear_drivetrain":
        end_target = rear_hub.lerp(Vector(bike["bb_pos"]), 0.28) + Vector((0.0, -0.02, 0.03))
    else:
        end_target = full_target.copy()

    dist_scale = float(cam_cfg.get("distance_scale", 1.0))
    d_start = profile.base_distance * dist_scale
    push_in = float(params.get("push_in_factor", 0.56))
    d_end = d_start * push_in

    az0 = math.radians(float(cam_cfg.get("azimuth_start_deg", -24.0)))
    az1 = math.radians(float(cam_cfg.get("azimuth_end_deg", 8.0)))
    el0 = math.radians(float(cam_cfg.get("elevation_start_deg", 14.0)))
    el1 = math.radians(float(cam_cfg.get("elevation_end_deg", 8.0)))
    crank_rot = float(params.get("crank_rotations", 0.85)) * 2.0 * math.pi

    def update_frame(local_idx: int) -> Dict[str, Any]:
        u = local_idx / float(max(1, frame_count - 1))
        e = _ease_in_out_cubic(u)

        # Gentle motivated push-in after brief establishing hold
        cam_u = _ease_in_out_cubic(max(0.0, (u - 0.14) / 0.86))
        tgt = full_target.lerp(end_target, cam_u)
        dist = d_start + (d_end - d_start) * cam_u
        az = az0 + (az1 - az0) * e
        el = el0 + (el1 - el0) * e

        # Camera sits on -Y side (drive side) arcing gently
        cx = tgt.x + dist * math.cos(el) * math.sin(az)
        cy = tgt.y - dist * math.cos(el) * math.cos(az)
        cz = max(0.18, tgt.z + dist * math.sin(el))
        cam_obj.location = (cx, cy, cz)
        cam_target.location = tgt

        # Pedal gently during first 60%, then smoothly coast with rear wheel continuing!
        pedal_u = min(1.0, u / 0.62)
        pedal_e = _ease_in_out_cubic(pedal_u)
        crank_cw = crank_rot * pedal_e
        wheel_cw = crank_rot * 1.45 * (pedal_e + 0.34 * _ease_in_out_cubic(max(0.0, (u - 0.55) / 0.45)))

        # Clockwise from -Y is positive rotation around +Y in Blender right-handed coords
        bike["crank_pivot"].rotation_euler = (0.0, crank_cw, 0.0)
        bike["rear_wheel"].rotation_euler = (0.0, wheel_cw, 0.0)
        bike["front_wheel"].rotation_euler = (0.0, wheel_cw, 0.0)

        return {
            "phase": "pedal_reveal" if u < 0.60 else "coast_transition",
            "crank_cw_rad": round(crank_cw, 4),
            "wheel_cw_rad": round(wheel_cw, 4),
            "min_clearance": 0.002,
        }

    return {
        "frame_count": frame_count,
        "camera": cam_obj,
        "anchors": bike["anchors"],
        "update_frame": update_frame,
        "sfx_events": [
            {"sfx": "hook_thump", "time_sec": round(start_time_sec + 0.08, 4), "gain_db": -11.0},
            {"sfx": "whoosh_soft", "time_sec": round(start_time_sec + duration_sec * 0.86, 4), "gain_db": -14.0},
        ],
    }
