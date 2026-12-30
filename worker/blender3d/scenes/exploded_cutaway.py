"""Scene Family 2: Cutaway hub housing + exploded axial assembly & reassembly."""

from __future__ import annotations

import math
from typing import Any, Dict

from worker.blender3d.assets.freewheel import build_freewheel, compute_pawl_lift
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
    """Build the axial exploded cutaway of the pawl-type freewheel."""
    params = shot_cfg.get("params") or {}
    cam_cfg = shot_cfg.get("camera") or {}
    duration_sec = float(shot_cfg["duration_sec"])
    frame_count = max(1, int(round(duration_sec * fps)))
    profile = get_framing_profile("exploded_cutaway", aspect)

    hero_z = 0.145
    build_studio(bpy, mats, scale=0.38, floor_z=0.0, target=(0.0, 0.0, hero_z))

    fw = build_freewheel(
        bpy,
        mats,
        pawl_count=int(params.get("pawl_count", 4)),
        ratchet_teeth=int(params.get("ratchet_teeth", 24)),
        cutaway_angle_deg=float(params.get("cutaway_angle_deg", 155.0)),
        ghost_shell_alpha=float(params.get("ghost_shell_alpha", 0.18)),
        show_state_ring=False,
        show_direction_arrows=False,
        location=(0.0, 0.0, hero_z),
    )

    lens_mm = float(cam_cfg.get("lens_mm", profile.lens_mm))
    cam_obj, cam_target = setup_camera_rig(
        bpy,
        name=f"Cam_{shot_cfg['shot_id']}",
        lens_mm=lens_mm,
        target_loc=(0.0, 0.0, hero_z + profile.target_z_bias),
        use_dof=bool(cam_cfg.get("use_dof", False)),
        fstop=float(cam_cfg.get("dof_fstop", 6.3)),
    )

    explode_d = float(params.get("explode_distance", 0.14))
    e_start = float(params.get("explode_start_frac", 0.12))
    e_hold = float(params.get("explode_hold_frac", 0.34))
    r_end = float(params.get("reassemble_end_frac", 0.90))
    r_start = max(e_hold + 0.10, r_end - 0.18)

    d_base = profile.base_distance * float(cam_cfg.get("distance_scale", 1.0))
    az0 = math.radians(float(cam_cfg.get("azimuth_start_deg", -42.0)))
    az1 = math.radians(float(cam_cfg.get("azimuth_end_deg", -18.0)))
    el0 = math.radians(float(cam_cfg.get("elevation_start_deg", 18.0)))
    el1 = math.radians(float(cam_cfg.get("elevation_end_deg", 12.0)))

    # Base resting Y positions inside assembly
    sprocket_y0 = 0.044 * 0.85

    def update_frame(local_idx: int) -> Dict[str, Any]:
        u = local_idx / float(max(1, frame_count - 1))

        # Smooth explode -> labeled hold -> clean reassemble
        if u < e_start:
            exp = 0.0
            phase = "assembled_intro"
        elif u < e_hold:
            exp = _ease_in_out_cubic((u - e_start) / max(1e-4, e_hold - e_start))
            phase = "exploding"
        elif u < r_start:
            exp = 1.0
            phase = "exploded_hold"
        elif u < r_end:
            exp = 1.0 - _ease_in_out_cubic((u - r_start) / max(1e-4, r_end - r_start))
            phase = "reassembling"
        else:
            exp = 0.0
            phase = "reassembled_lock"

        # Axial separation fanned so the camera (-Y, -X side) sees EVERY layer unobstructed:
        # Back-to-front (+Y -> -Y): Sprocket -> Hub Shell -> Ratchet Ring -> Driver & 4 Copper Pawls -> Bearings
        fw["sprocket"].location.y = sprocket_y0 + explode_d * 0.90 * exp
        fw["hub_shell"].location.y = explode_d * 0.56 * exp
        fw["ratchet_ring"].location.y = explode_d * 0.04 * exp
        fw["driver_pivot"].location.y = -explode_d * 0.48 * exp
        fw["bearings_root"].location.y = -explode_d * 0.88 * exp

        # Subtle alive slow rotation on ratchet/driver during hold so steel teeth sparkle
        ratchet_cw = 0.38 * math.sin(u * math.pi)
        fw["ratchet_ring"].rotation_euler = (0.0, ratchet_cw, 0.0)
        fw["driver_pivot"].rotation_euler = (0.0, ratchet_cw * 0.45, 0.0)

        min_clear = 1.0
        for p in fw["pawls"]:
            k = compute_pawl_lift(
                ratchet_cw_rad=ratchet_cw,
                driver_cw_rad=ratchet_cw * 0.45,
                pawl_base_cw_rad=p["base_cw"],
                tooth_count=fw["tooth_count"],
                engaged=(exp < 0.1),
            )
            p["object"].rotation_euler = (0.0, p["base_rot_y"] + k["swing_rad"], 0.0)
            min_clear = min(min_clear, k["clearance"])

        # Camera gently backs slightly while exploded so full stack fits cleanly inside 9:16 safe margins
        e_cam = _ease_in_out_cubic(u)
        dist = d_base * (1.02 + 0.34 * exp)
        az = az0 + (az1 - az0) * e_cam
        el = el0 + (el1 - el0) * e_cam
        tgt_y = 0.01 * exp
        tgt_z = hero_z + profile.target_z_bias
        cam_target.location = (0.0, tgt_y, tgt_z)
        cam_obj.location = (
            dist * math.cos(el) * math.sin(az),
            tgt_y - dist * math.cos(el) * math.cos(az),
            max(0.06, tgt_z + dist * math.sin(el)),
        )

        return {
            "phase": phase,
            "explode_factor": round(exp, 4),
            "min_clearance": round(min_clear, 5),
        }

    return {
        "frame_count": frame_count,
        "camera": cam_obj,
        "anchors": fw["anchors"],
        "update_frame": update_frame,
        "sfx_events": [
            {"sfx": "whoosh_soft", "time_sec": round(start_time_sec + duration_sec * e_start, 4), "gain_db": -14.0},
            {"sfx": "stat_pop", "time_sec": round(start_time_sec + duration_sec * (e_hold + 0.04), 4), "gain_db": -13.0},
            {"sfx": "stat_pop", "time_sec": round(start_time_sec + duration_sec * (e_hold + 0.14), 4), "gain_db": -13.0},
            {"sfx": "engagement_clunk", "time_sec": round(start_time_sec + duration_sec * r_end, 4), "gain_db": -10.0},
        ],
    }
