"""Scene Family 3: Synchronized pedaling engagement vs coasting ratchet click + macro detail."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from worker.blender3d.assets.freewheel import (
    build_freewheel,
    compute_pawl_lift,
    detect_ratchet_click_times,
)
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
    """Build synchronized engagement/coasting mechanical motion with exact click SFX timestamps."""
    params = shot_cfg.get("params") or {}
    cam_cfg = shot_cfg.get("camera") or {}
    duration_sec = float(shot_cfg["duration_sec"])
    frame_count = max(1, int(round(duration_sec * fps)))
    profile = get_framing_profile("mechanical_motion", aspect)

    hero_z = 0.145
    build_studio(bpy, mats, scale=0.35, floor_z=0.0, target=(0.0, 0.0, hero_z))

    pawl_count = int(params.get("pawl_count", 4))
    ratchet_teeth = int(params.get("ratchet_teeth", 24))
    show_ring = bool(params.get("show_state_ring", True))
    show_arrows = bool(params.get("show_direction_arrows", True))
    mode = str(params.get("mode", "engage_then_coast"))

    fw = build_freewheel(
        bpy,
        mats,
        pawl_count=pawl_count,
        ratchet_teeth=ratchet_teeth,
        cutaway_angle_deg=float(params.get("cutaway_angle_deg", 172.0)),
        ghost_shell_alpha=0.0,
        show_state_ring=show_ring,
        show_direction_arrows=show_arrows,
        location=(0.0, 0.0, hero_z),
    )

    lens_mm = float(cam_cfg.get("lens_mm", profile.lens_mm))
    cam_obj, cam_target = setup_camera_rig(
        bpy,
        name=f"Cam_{shot_cfg['shot_id']}",
        lens_mm=lens_mm,
        target_loc=(0.0, 0.0, hero_z + profile.target_z_bias),
        use_dof=bool(cam_cfg.get("use_dof", False)),
        fstop=float(cam_cfg.get("dof_fstop", 7.1)),
    )

    engage_frac = float(params.get("engage_frac", 0.42))
    if mode == "macro_coast":
        engage_frac = 0.0
    elif mode == "engage_only":
        engage_frac = 1.0

    omega_engage = float(params.get("engage_rpm", 28.0)) * 2.0 * math.pi / 60.0
    omega_coast = float(params.get("coast_rpm", 26.0)) * 2.0 * math.pi / 60.0
    macro_zoom = float(params.get("macro_zoom", 1.0))

    d_base = (profile.base_distance / macro_zoom) * float(cam_cfg.get("distance_scale", 1.0))
    az0 = math.radians(float(cam_cfg.get("azimuth_start_deg", -12.0)))
    az1 = math.radians(float(cam_cfg.get("azimuth_end_deg", 4.0)))
    el0 = math.radians(float(cam_cfg.get("elevation_start_deg", 6.0)))
    el1 = math.radians(float(cam_cfg.get("elevation_end_deg", 3.0)))

    # Precompute kinematics across all frames so we can detect EXACT metallic snap-click timestamps!
    frames_data: List[Dict[str, Any]] = []
    driver_cw = 0.0
    ratchet_cw = 0.0
    dt = 1.0 / float(fps)

    for idx in range(frame_count):
        u = idx / float(max(1, frame_count - 1))
        engaged = u < engage_frac
        if engaged:
            step = omega_engage * dt
            driver_cw += step
            ratchet_cw += step
        else:
            # Driver brakes to stationary cleanly while rear wheel/ratchet ring coasts forward!
            if mode == "engage_then_coast" and (u - engage_frac) < 0.06:
                ramp = 1.0 - (u - engage_frac) / 0.06
                driver_cw += omega_engage * 0.25 * ramp * dt
            ratchet_cw += omega_coast * dt

        swings = []
        min_clear = 1.0
        for p in fw["pawls"]:
            k = compute_pawl_lift(
                ratchet_cw_rad=ratchet_cw,
                driver_cw_rad=driver_cw,
                pawl_base_cw_rad=p["base_cw"],
                tooth_count=ratchet_teeth,
                engaged=engaged,
            )
            swings.append(k["swing_rad"])
            min_clear = min(min_clear, k["clearance"])

        frames_data.append(
            {
                "engaged": engaged,
                "driver_cw": driver_cw,
                "ratchet_cw": ratchet_cw,
                "swings": swings,
                "min_clearance": min_clear,
            }
        )

    click_times = detect_ratchet_click_times(frames_data, fps=fps, start_time_sec=start_time_sec)
    # Limit SFX density gently while keeping rhythmic accuracy
    sfx_events: List[Dict[str, Any]] = []
    if mode == "engage_then_coast" and engage_frac > 0.05:
        sfx_events.append({"sfx": "engagement_clunk", "time_sec": round(start_time_sec + 0.12, 4), "gain_db": -10.0})
    for ct in click_times:
        sfx_events.append({"sfx": "ratchet_click", "time_sec": ct, "gain_db": -13.0})

    from mathutils import Vector

    center_tgt = Vector((0.0, -0.015, hero_z + profile.target_z_bias))
    # For macro_coast, gently target the top-right hero pawl region!
    macro_tgt = Vector((0.048, -0.022, hero_z - 0.020)) if mode == "macro_coast" else Vector((0.028, -0.020, hero_z - 0.010))

    def update_frame(local_idx: int) -> Dict[str, Any]:
        u = local_idx / float(max(1, frame_count - 1))
        fd = frames_data[local_idx]
        engaged = fd["engaged"]

        fw["ratchet_ring"].rotation_euler = (0.0, fd["ratchet_cw"], 0.0)
        fw["driver_pivot"].rotation_euler = (0.0, fd["driver_cw"], 0.0)
        fw["sprocket"].rotation_euler = (0.0, fd["driver_cw"], 0.0)

        for p_idx, p in enumerate(fw["pawls"]):
            sw = fd["swings"][p_idx]
            p["object"].rotation_euler = (0.0, p["base_rot_y"] + sw, 0.0)
            # Subtle flexing of teal leaf spring synced to pawl deflection!
            p["spring"].rotation_euler = (0.0, p["base_rot_y"] + sw * 0.55, 0.0)

        # Toggle emerald lock ring vs amber coast ring
        if fw["state_ring_lock"] is not None:
            fw["state_ring_lock"].hide_render = not engaged
        if fw["state_ring_coast"] is not None:
            fw["state_ring_coast"].hide_render = engaged
        if fw["arrow_driver"] is not None:
            fw["arrow_driver"].hide_render = not engaged

        # Motivated push-in toward the active pawl-tooth interface
        if mode == "macro_coast":
            push_u = _ease_in_out_cubic(u)
            tgt = center_tgt.lerp(macro_tgt, 0.35 + 0.55 * push_u)
            dist = d_base * (1.05 - 0.22 * push_u)
        else:
            push_u = _ease_in_out_cubic(max(0.0, (u - engage_frac) / max(0.05, 1.0 - engage_frac)))
            tgt = center_tgt.lerp(macro_tgt, 0.30 * push_u)
            dist = d_base * (1.04 - 0.14 * push_u)

        e = _ease_in_out_cubic(u)
        az = az0 + (az1 - az0) * e
        el = el0 + (el1 - el0) * e
        cam_target.location = tgt
        cam_obj.location = (
            tgt.x + dist * math.cos(el) * math.sin(az),
            tgt.y - dist * math.cos(el) * math.cos(az),
            max(0.05, tgt.z + dist * math.sin(el)),
        )

        return {
            "phase": "engaged_lock" if engaged else "coasting_click",
            "driver_cw_rad": round(fd["driver_cw"], 4),
            "ratchet_cw_rad": round(fd["ratchet_cw"], 4),
            "pawl_0_swing_rad": round(fd["swings"][0], 4),
            "min_clearance": round(fd["min_clearance"], 5),
        }

    return {
        "frame_count": frame_count,
        "camera": cam_obj,
        "anchors": fw["anchors"],
        "update_frame": update_frame,
        "sfx_events": sfx_events,
    }
