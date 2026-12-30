"""Warm minimalist explainer studio backdrop with curved cyclorama and 3-point lighting."""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple


def _create_area_light(
    bpy: Any,
    name: str,
    location: Tuple[float, float, float],
    target: Tuple[float, float, float],
    energy: float,
    color: Tuple[float, float, float],
    size: float,
    size_y: float | None = None,
) -> Any:
    light_data = bpy.data.lights.new(name=name, type="AREA")
    light_data.energy = energy
    light_data.color = color
    light_data.shape = "RECTANGLE" if size_y is not None else "DISK"
    light_data.size = size
    if size_y is not None:
        light_data.size_y = size_y
    obj = bpy.data.objects.new(name=name, object_data=light_data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location

    from mathutils import Vector

    direction = Vector(target) - Vector(location)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj


def build_studio(
    bpy: Any,
    mats: Dict[str, Any],
    scale: float = 1.0,
    floor_z: float = 0.0,
    target: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Dict[str, Any]:
    """Build a seamless curved cyclorama sweep, soft world bounce, and 3-point softbox rig."""
    import bmesh

    # Seamless L-sweep cyclorama along +Y back wall, centered on X
    bm = bmesh.new()
    half_w = 12.0 * scale
    front_y = -8.0 * scale
    curve_start_y = 2.2 * scale
    curve_r = 2.2 * scale
    top_z = 8.0 * scale
    segments = 16

    profile_pts = [(front_y, floor_z), (curve_start_y, floor_z)]
    for i in range(1, segments + 1):
        ang = (math.pi / 2.0) * (i / segments)
        py = curve_start_y + curve_r * math.sin(ang)
        pz = floor_z + curve_r * (1.0 - math.cos(ang))
        profile_pts.append((py, pz))
    profile_pts.append((curve_start_y + curve_r, top_z))

    prev_row = None
    for py, pz in profile_pts:
        v_left = bm.verts.new((-half_w, py, pz))
        v_right = bm.verts.new((half_w, py, pz))
        if prev_row is not None:
            bm.faces.new((prev_row[0], prev_row[1], v_right, v_left))
        prev_row = (v_left, v_right)

    mesh = bpy.data.meshes.new("StudioCycloramaMesh")
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True

    cyc_obj = bpy.data.objects.new("StudioCyclorama", mesh)
    cyc_obj.data.materials.append(mats["warm_studio_floor"])
    bpy.context.scene.collection.objects.link(cyc_obj)

    # Subtle warm studio ambient world light
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("ExplainerWorld")
        bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (0.91, 0.87, 0.81, 1.0)
        bg.inputs["Strength"].default_value = 0.28

    tx, ty, tz = target
    # Power scales with square of distance for consistent exposure across bike vs macro scenes
    power_scale = max(0.08, scale * scale)

    key_light = _create_area_light(
        bpy,
        "StudioKeyLight",
        location=(tx - 2.4 * scale, ty - 2.6 * scale, tz + 2.8 * scale),
        target=target,
        energy=185.0 * power_scale,
        color=(1.0, 0.95, 0.89),
        size=2.2 * scale,
        size_y=1.6 * scale,
    )
    fill_light = _create_area_light(
        bpy,
        "StudioFillLight",
        location=(tx + 2.8 * scale, ty - 2.1 * scale, tz + 1.4 * scale),
        target=target,
        energy=68.0 * power_scale,
        color=(0.86, 0.93, 1.0),
        size=2.8 * scale,
        size_y=2.0 * scale,
    )
    rim_light = _create_area_light(
        bpy,
        "StudioRimLight",
        location=(tx + 1.6 * scale, ty + 2.1 * scale, tz + 2.2 * scale),
        target=target,
        energy=145.0 * power_scale,
        color=(0.98, 0.97, 0.95),
        size=1.8 * scale,
        size_y=0.9 * scale,
    )
    # Extra gentle front-bottom grazing light for metallic sawtooth glint in macro scenes
    bounce_light = _create_area_light(
        bpy,
        "StudioMacroGlint",
        location=(tx + 0.6 * scale, ty - 2.4 * scale, tz + 0.35 * scale),
        target=target,
        energy=38.0 * power_scale,
        color=(1.0, 0.97, 0.93),
        size=1.4 * scale,
        size_y=0.6 * scale,
    )

    return {
        "cyclorama": cyc_obj,
        "lights": [key_light, fill_light, rim_light, bounce_light],
    }


def setup_camera_rig(
    bpy: Any,
    name: str = "StudioCamera",
    lens_mm: float = 50.0,
    target_loc: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    use_dof: bool = False,
    fstop: float = 5.6,
):
    """Create a camera locked via TRACK_TO constraint to a target Empty."""
    target = bpy.data.objects.new(f"{name}_Target", None)
    target.empty_display_type = "PLAIN_AXES"
    target.location = target_loc
    bpy.context.scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.01
    cam_data.clip_end = 100.0
    if use_dof:
        cam_data.dof.use_dof = True
        cam_data.dof.focus_object = target
        cam_data.dof.aperture_fstop = fstop

    cam_obj = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    bpy.context.scene.camera = cam_obj
    return cam_obj, target
