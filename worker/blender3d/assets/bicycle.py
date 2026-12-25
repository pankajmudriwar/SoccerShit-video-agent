"""Parameterized procedural 3D bicycle assembly with diamond frame, spoked wheels, crankset, and chain."""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple


def _add_tube(
    bpy: Any,
    bmesh: Any,
    name: str,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    radius: float,
    mat: Any,
    parent: Any,
    segments: int = 16,
) -> Any:
    from mathutils import Vector

    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-5:
        return None
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
    )
    mesh = bpy.data.meshes.new(f"{name}Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = (v0 + v1) * 0.5
    obj.rotation_euler = diff.to_track_quat("Z", "Y").to_euler()
    obj.data.materials.append(mat)
    return obj


def _add_torus(
    bpy: Any,
    bmesh: Any,
    name: str,
    major_r: float,
    minor_r: float,
    mat: Any,
    parent: Any,
    major_segs: int = 56,
    minor_segs: int = 16,
) -> Any:
    bm = bmesh.new()
    rings = []
    for i in range(major_segs):
        theta = (2.0 * math.pi * i) / float(major_segs)
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(minor_segs):
            phi = (2.0 * math.pi * j) / float(minor_segs)
            r = major_r + minor_r * math.cos(phi)
            x = r * ct
            z = r * st
            y = minor_r * math.sin(phi)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)
    for i in range(major_segs):
        ni = (i + 1) % major_segs
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def _build_wheel(
    bpy: Any,
    bmesh: Any,
    name: str,
    center: Tuple[float, float, float],
    wheel_r: float,
    mats: Dict[str, Any],
    parent: Any,
    spoke_count: int = 20,
    is_rear: bool = False,
) -> Any:
    pivot = bpy.data.objects.new(name, None)
    pivot.location = center
    pivot.parent = parent
    bpy.context.scene.collection.objects.link(pivot)

    tire_r = 0.028
    rim_r = wheel_r - tire_r * 0.85
    _add_torus(bpy, bmesh, f"{name}_Tire", wheel_r - tire_r, tire_r, mats["matte_rubber"], pivot)
    _add_torus(bpy, bmesh, f"{name}_Rim", rim_r - 0.012, 0.013, mats["brushed_steel"], pivot, minor_segs=12)

    # Spokes alternating left/right flange for realistic cross profile
    flange_y = 0.032 if is_rear else 0.028
    for i in range(spoke_count):
        a0 = (2.0 * math.pi * i) / float(spoke_count)
        side = -1.0 if i % 2 == 0 else 1.0
        a1 = a0 + side * 0.14
        p_hub = (0.042 * math.cos(a0), side * flange_y, 0.042 * math.sin(a0))
        p_rim = ((rim_r - 0.016) * math.cos(a1), 0.0, (rim_r - 0.016) * math.sin(a1))
        _add_tube(bpy, bmesh, f"{name}_Spoke_{i}", p_hub, p_rim, 0.0022, mats["hardened_chrome"], pivot, segments=6)

    # Hub body (rear hub stays open/compact to showcase the freewheel accent ring!)
    if not is_rear:
        _add_tube(
            bpy,
            bmesh,
            f"{name}_Hub",
            (0.0, -0.045, 0.0),
            (0.0, 0.045, 0.0),
            0.028,
            mats["anodized_slate"],
            pivot,
            segments=24,
        )
    else:
        # Distinctive copper-gold accent collar on rear freewheel hub so viewers lock eyes immediately!
        _add_torus(bpy, bmesh, f"{name}_FreewheelBeacon", 0.056, 0.012, mats["anodized_copper"], pivot, major_segs=32, minor_segs=10)
        _add_tube(
            bpy,
            bmesh,
            f"{name}_HubShell",
            (0.0, -0.048, 0.0),
            (0.0, 0.048, 0.0),
            0.044,
            mats["anodized_slate"],
            pivot,
            segments=28,
        )
        # Rear sprocket teeth cluster
        _add_tube(
            bpy,
            bmesh,
            f"{name}_Cassette",
            (0.0, -0.046, 0.0),
            (0.0, -0.026, 0.0),
            0.058,
            mats["hardened_chrome"],
            pivot,
            segments=20,
        )

    return pivot


def _build_chain(
    bpy: Any,
    bmesh: Any,
    p_rear: Tuple[float, float, float],
    p_bb: Tuple[float, float, float],
    r_rear: float,
    r_front: float,
    y_plane: float,
    mat: Any,
    parent: Any,
) -> Any:
    """Build articulated roller chain links along the top/bottom loop between chainring and sprocket."""
    chain_root = bpy.data.objects.new("BicycleChain", None)
    chain_root.parent = parent
    bpy.context.scene.collection.objects.link(chain_root)

    rx, _, rz = p_rear
    fx, _, fz = p_bb

    pts = []
    # Top span (from rear top to front top)
    steps_span = 14
    for i in range(steps_span):
        t = i / float(steps_span)
        x = rx + (fx - rx) * t
        z = (rz + r_rear) + ((fz + r_front) - (rz + r_rear)) * t
        pts.append((x, y_plane, z))
    # Front semicircle
    steps_arc = 10
    for i in range(steps_arc):
        a = math.pi * 0.5 - math.pi * (i / float(steps_arc))
        pts.append((fx + r_front * math.cos(a), y_plane, fz + r_front * math.sin(a)))
    # Bottom span (from front bottom back to rear bottom)
    for i in range(steps_span):
        t = i / float(steps_span)
        x = fx + (rx - fx) * t
        z = (fz - r_front) + ((rz - r_rear) - (fz - r_front)) * t
        pts.append((x, y_plane, z))
    # Rear semicircle
    for i in range(steps_arc):
        a = -math.pi * 0.5 - math.pi * (i / float(steps_arc))
        pts.append((rx + r_rear * math.cos(a), y_plane, rz + r_rear * math.sin(a)))

    bm = bmesh.new()
    n = len(pts)
    for i in range(n):
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        cx = (p0[0] + p1[0]) * 0.5
        cz = (p0[2] + p1[2]) * 0.5
        dx = p1[0] - p0[0]
        dz = p1[2] - p0[2]
        ang = math.atan2(dz, dx)
        seg_len = max(0.012, math.hypot(dx, dz) * 0.88)
        thickness = 0.010 if i % 2 == 0 else 0.0075
        link_bm = bmesh.new()
        bmesh.ops.create_cube(link_bm, size=1.0)
        ca, sa = math.cos(ang), math.sin(ang)
        for v in link_bm.verts:
            lx = v.co.x * seg_len
            ly = v.co.y * thickness
            lz = v.co.z * 0.011
            wx = cx + lx * ca - lz * sa
            wz = cz + lx * sa + lz * ca
            bm.verts.new((wx, y_plane + ly, wz))
        link_bm.free()
        base = bm.verts[-8:]
        faces_idx = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)]
        for fi in faces_idx:
            bm.faces.new([base[idx] for idx in fi])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("BicycleChainMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("ChainLinks", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = chain_root
    obj.data.materials.append(mat)
    return chain_root


def build_bicycle(
    bpy: Any,
    mats: Dict[str, Any],
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Dict[str, Any]:
    """Build a crisp procedural explainer bicycle grounded cleanly on z=0.0."""
    import bmesh

    root = bpy.data.objects.new("BicycleRoot", None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    wheel_r = 0.34
    p_rear = (-0.54, 0.0, wheel_r)
    p_front = (0.56, 0.0, wheel_r)
    p_bb = (-0.09, 0.0, 0.285)
    p_seat_top = (-0.23, 0.0, 0.77)
    p_head_top = (0.37, 0.0, 0.80)
    p_head_bot = (0.41, 0.0, 0.65)
    p_stem_top = (0.34, 0.0, 0.92)
    p_saddle = (-0.27, 0.0, 0.92)

    # 1. Tubular diamond frame
    frame_mat = mats["painted_frame"]
    _add_tube(bpy, bmesh, "TopTube", p_seat_top, p_head_top, 0.019, frame_mat, root)
    _add_tube(bpy, bmesh, "DownTube", p_bb, p_head_bot, 0.022, frame_mat, root)
    _add_tube(bpy, bmesh, "SeatTube", p_bb, p_seat_top, 0.020, frame_mat, root)
    _add_tube(bpy, bmesh, "HeadTube", p_head_bot, p_head_top, 0.023, frame_mat, root)

    # Twin rear stays
    for side in (-1.0, 1.0):
        dy = side * 0.048
        _add_tube(bpy, bmesh, f"Chainstay_{side}", (p_bb[0], side * 0.022, p_bb[2]), (p_rear[0], dy, p_rear[2]), 0.011, frame_mat, root)
        _add_tube(bpy, bmesh, f"Seatstay_{side}", (p_seat_top[0], side * 0.016, p_seat_top[2] - 0.04), (p_rear[0], dy, p_rear[2]), 0.0095, frame_mat, root)
        _add_tube(bpy, bmesh, f"ForkBlade_{side}", (p_head_bot[0], side * 0.018, p_head_bot[2]), (p_front[0], side * 0.042, p_front[2]), 0.0125, frame_mat, root)

    # Bottom bracket shell
    _add_tube(bpy, bmesh, "BBShell", (p_bb[0], -0.04, p_bb[2]), (p_bb[0], 0.04, p_bb[2]), 0.028, mats["anodized_slate"], root)

    # Seatpost & sculpted saddle
    _add_tube(bpy, bmesh, "SeatPost", p_seat_top, p_saddle, 0.014, mats["anodized_slate"], root)
    bm_sad = bmesh.new()
    bmesh.ops.create_cube(bm_sad, size=1.0)
    for v in bm_sad.verts:
        v.co.x *= 0.23
        v.co.y *= 0.11 * (0.55 if v.co.x > 0 else 1.0)
        v.co.z *= 0.042
        if v.co.x > 0:
            v.co.z += 0.008
    sad_mesh = bpy.data.meshes.new("SaddleMesh")
    bm_sad.to_mesh(sad_mesh)
    bm_sad.free()
    saddle = bpy.data.objects.new("Saddle", sad_mesh)
    bpy.context.scene.collection.objects.link(saddle)
    saddle.parent = root
    saddle.location = (p_saddle[0] + 0.01, 0.0, p_saddle[2] + 0.02)
    saddle.data.materials.append(mats["matte_rubber"])
    sub = saddle.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2

    # Stem & flat commuter handlebar with rubber grips
    _add_tube(bpy, bmesh, "StemPost", p_head_top, p_stem_top, 0.015, mats["anodized_slate"], root)
    _add_tube(bpy, bmesh, "StemFwd", p_stem_top, (p_stem_top[0] + 0.09, 0.0, p_stem_top[2] + 0.015), 0.015, mats["anodized_slate"], root)
    hb_x = p_stem_top[0] + 0.09
    hb_z = p_stem_top[2] + 0.015
    _add_tube(bpy, bmesh, "Handlebar", (hb_x, -0.25, hb_z), (hb_x, 0.25, hb_z), 0.013, mats["brushed_steel"], root)
    for side in (-1.0, 1.0):
        _add_tube(bpy, bmesh, f"Grip_{side}", (hb_x, side * 0.15, hb_z), (hb_x, side * 0.255, hb_z), 0.017, mats["matte_rubber"], root)

    # 2. Spoked front & rear wheels
    rear_wheel = _build_wheel(bpy, bmesh, "RearWheel", p_rear, wheel_r, mats, root, spoke_count=20, is_rear=True)
    front_wheel = _build_wheel(bpy, bmesh, "FrontWheel", p_front, wheel_r, mats, root, spoke_count=20, is_rear=False)

    # 3. Crankset, chainring & pedals
    crank_pivot = bpy.data.objects.new("CrankPivot", None)
    crank_pivot.location = p_bb
    crank_pivot.parent = root
    bpy.context.scene.collection.objects.link(crank_pivot)

    chainring = _add_tube(
        bpy,
        bmesh,
        "FrontChainring",
        (0.0, -0.048, 0.0),
        (0.0, -0.036, 0.0),
        0.095,
        mats["anodized_slate"],
        crank_pivot,
        segments=36,
    )
    _add_torus(bpy, bmesh, "ChainringTeethRim", 0.096, 0.008, mats["hardened_chrome"], crank_pivot, major_segs=36, minor_segs=8).location = (0.0, -0.042, 0.0)

    # Left and right crank arms + platform pedals
    for side, ang in ((-1.0, 0.35), (1.0, 0.35 + math.pi)):
        arm_len = 0.165
        tip = (arm_len * math.cos(ang), side * 0.068, arm_len * math.sin(ang))
        _add_tube(bpy, bmesh, f"CrankArm_{side}", (0.0, side * 0.052, 0.0), tip, 0.011, mats["brushed_steel"], crank_pivot)
        bm_p = bmesh.new()
        bmesh.ops.create_cube(bm_p, size=1.0)
        for v in bm_p.verts:
            v.co.x *= 0.088
            v.co.y *= 0.065
            v.co.z *= 0.020
        pmesh = bpy.data.meshes.new(f"PedalMesh_{side}")
        bm_p.to_mesh(pmesh)
        bm_p.free()
        pedal = bpy.data.objects.new(f"Pedal_{side}", pmesh)
        bpy.context.scene.collection.objects.link(pedal)
        pedal.parent = crank_pivot
        pedal.location = (tip[0], side * 0.115, tip[2])
        pedal.data.materials.append(mats["matte_rubber"])

    # 4. Roller chain connecting front chainring to rear sprocket
    chain = _build_chain(bpy, bmesh, p_rear, p_bb, 0.056, 0.098, -0.042, mats["gunmetal"], root)

    # 5. Anchor empties for accurate 3D -> 2D callout projection
    anchors: Dict[str, Any] = {}
    anchor_defs = {
        "rear_hub": (p_rear[0], -0.075, p_rear[2]),
        "crankset": (p_bb[0], -0.08, p_bb[2]),
        "chainring": (p_bb[0] + 0.04, -0.06, p_bb[2] + 0.07),
        "chain": ((p_rear[0] + p_bb[0]) * 0.5, -0.05, p_rear[2] + 0.065),
        "rear_wheel": (p_rear[0] - 0.12, -0.03, p_rear[2] + 0.24),
        "saddle": (p_saddle[0], 0.0, p_saddle[2] + 0.04),
        "front_wheel": (p_front[0], 0.0, p_front[2]),
    }
    for key, loc in anchor_defs.items():
        em = bpy.data.objects.new(f"BikeAnchor_{key}", None)
        em.location = loc
        em.parent = root
        bpy.context.scene.collection.objects.link(em)
        anchors[key] = em

    return {
        "root": root,
        "rear_wheel": rear_wheel,
        "front_wheel": front_wheel,
        "crank_pivot": crank_pivot,
        "chainring": chainring,
        "chain": chain,
        "anchors": anchors,
        "rear_hub_pos": p_rear,
        "bb_pos": p_bb,
    }
