"""Parameterized pawl-type freewheel assembly with analytical zero-clipping kinematics.

Coordinate convention:
- Rotation axis is +Y. Looking from the front camera (-Y looking toward +Y),
  positive `cw_rad` rotates CLOCKWISE (bicycle forward drive direction when bike faces +X).
- Pure-Python kinematics functions at the top have zero `bpy` dependency so unit tests
  can verify pawl clearance and snap timing directly.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

# Physical freewheel dimensions (meters, slightly scaled up ~1.4x for crisp explainer legibility)
R_AXLE = 0.013
R_BEARING_RACE = 0.024
R_DRIVER_BODY = 0.056
R_PAWL_HINGE = 0.0525
R_TOOTH_TIP = 0.0655
R_TOOTH_ROOT = 0.0755
R_RATCHET_OUTER = 0.0885
R_HUB_INNER = 0.090
R_HUB_OUTER = 0.106
R_SPROCKET_INNER = 0.044
R_SPROCKET_OUTER = 0.084

PAWL_CLEARANCE = 0.0012
PAWL_LENGTH = 0.0265


def ratchet_tooth_radius(phase: float) -> float:
    """Return inner ratchet wall radius at normalized tooth phase `u` in [0, 1).

    - u in [0.00, 0.08]: steep drive wall rising from R_TOOTH_ROOT -> R_TOOTH_TIP.
    - u in (0.08, 1.00): gentle coast ramp sloping from R_TOOTH_TIP -> R_TOOTH_ROOT.
    """
    u = phase % 1.0
    if u < 0.08:
        t = u / 0.08
        return R_TOOTH_ROOT - (R_TOOTH_ROOT - R_TOOTH_TIP) * t
    t = (u - 0.08) / 0.92
    return R_TOOTH_TIP + (R_TOOTH_ROOT - R_TOOTH_TIP) * t


def compute_pawl_lift(
    ratchet_cw_rad: float,
    driver_cw_rad: float,
    pawl_base_cw_rad: float,
    tooth_count: int = 24,
    engaged: bool = False,
) -> Dict[str, float]:
    """Analytically compute pawl radial deflection so the pawl NEVER clips ratchet teeth.

    Returns dict with:
      - `phase`: tooth phase under the pawl tip in [0, 1)
      - `tooth_r`: inner ratchet radius at the pawl tip
      - `tip_r`: pawl tip radius (strictly <= tooth_r - PAWL_CLEARANCE)
      - `swing_rad`: inward pivot angle around hinge (0.0 = fully open/engaged, >0 = depressed)
      - `clearance`: radial clearance >= PAWL_CLEARANCE
    """
    if engaged:
        # Locked firmly into the steep drive wall valley
        tip_r = R_TOOTH_ROOT - PAWL_CLEARANCE * 1.4
        return {
            "phase": 0.02,
            "tooth_r": R_TOOTH_ROOT,
            "tip_r": tip_r,
            "swing_rad": 0.0,
            "clearance": R_TOOTH_ROOT - tip_r,
        }

    pitch = (2.0 * math.pi) / float(tooth_count)
    # Approximate angular lead from hinge to pawl tip along +cw
    tip_lead_rad = 0.25
    pawl_tip_cw = driver_cw_rad + pawl_base_cw_rad + tip_lead_rad
    phase = ((pawl_tip_cw - ratchet_cw_rad) / pitch) % 1.0

    # Sample slight window around tip width so corner never pokes into the ramp
    r_center = ratchet_tooth_radius(phase)
    r_ahead = ratchet_tooth_radius(phase - 0.025)
    r_min = min(r_center, r_ahead)

    max_tip_r = R_TOOTH_ROOT - PAWL_CLEARANCE * 1.4
    tip_r = min(max_tip_r, r_min - PAWL_CLEARANCE)
    # Normalize inward depression to pivot angle
    lift_m = max(0.0, max_tip_r - tip_r)
    swing_rad = min(0.46, math.asin(min(0.95, lift_m / max(0.01, PAWL_LENGTH))))
    return {
        "phase": phase,
        "tooth_r": r_min,
        "tip_r": tip_r,
        "swing_rad": swing_rad,
        "clearance": r_min - tip_r,
    }


def detect_ratchet_click_times(
    frames_data: List[Dict[str, Any]],
    fps: int,
    start_time_sec: float = 0.0,
) -> List[float]:
    """Detect exact timestamps where pawls snap radially outward across a sawtooth drop."""
    clicks: List[float] = []
    min_spacing = 0.032
    last_click = -1.0
    for i in range(1, len(frames_data)):
        prev_s = frames_data[i - 1]["swings"]
        curr_s = frames_data[i]["swings"]
        for p_idx in range(min(len(prev_s), len(curr_s))):
            # Rapid drop in swing_rad = pawl snapping outward into tooth valley!
            if prev_s[p_idx] - curr_s[p_idx] > 0.14:
                t = round(start_time_sec + i / float(fps), 4)
                if t - last_click >= min_spacing:
                    clicks.append(t)
                    last_click = t
                    break
    return clicks


def _cw_xy(radius: float, cw_rad: float) -> Tuple[float, float]:
    """Convert polar (radius, clockwise angle seen from -Y) to (x, z)."""
    return radius * math.cos(-cw_rad), radius * math.sin(-cw_rad)


def _rot_x90():
    from mathutils import Matrix

    return Matrix.Rotation(math.pi * 0.5, 3, "X")


def _link_object(bpy: Any, obj: Any, parent: Any = None, mat: Any = None) -> Any:
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if mat is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
    return obj


def _set_smooth_with_bevel(obj: Any, width: float = 0.0012, segments: int = 2) -> None:
    if hasattr(obj.data, "polygons"):
        for p in obj.data.polygons:
            p.use_smooth = False
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(32.0)


def _build_ratchet_ring(
    bpy: Any,
    bmesh: Any,
    tooth_count: int,
    width_y: float,
    mat: Any,
    parent: Any,
) -> Any:
    bm = bmesh.new()
    y0, y1 = -width_y * 0.5, width_y * 0.5
    sub_steps = 8
    total_pts = tooth_count * sub_steps

    inner_front, inner_back = [], []
    outer_front, outer_back = [], []

    for i in range(total_pts):
        cw = (2.0 * math.pi * i) / float(total_pts)
        phase = (i % sub_steps) / float(sub_steps)
        # Sharpen tooth crest at sub_step == 0/1
        if phase == 0.0:
            r_in = R_TOOTH_ROOT
        elif phase <= 0.13:
            r_in = R_TOOTH_TIP
        else:
            t = (phase - 0.125) / 0.875
            r_in = R_TOOTH_TIP + (R_TOOTH_ROOT - R_TOOTH_TIP) * t

        ix, iz = _cw_xy(r_in, cw)
        ox, oz = _cw_xy(R_RATCHET_OUTER, cw)
        inner_front.append(bm.verts.new((ix, y0, iz)))
        inner_back.append(bm.verts.new((ix, y1, iz)))
        outer_front.append(bm.verts.new((ox, y0, oz)))
        outer_back.append(bm.verts.new((ox, y1, oz)))

    for i in range(total_pts):
        ni = (i + 1) % total_pts
        # Inner sawtooth wall
        bm.faces.new((inner_front[i], inner_front[ni], inner_back[ni], inner_back[i]))
        # Outer cylindrical wall
        bm.faces.new((outer_front[ni], outer_front[i], outer_back[i], outer_back[ni]))
        # Front face (-Y, visible to camera)
        bm.faces.new((inner_front[ni], inner_front[i], outer_front[i], outer_front[ni]))
        # Back face (+Y)
        bm.faces.new((inner_back[i], inner_back[ni], outer_back[ni], outer_back[i]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("RatchetRingMesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("RatchetRing", mesh)
    _link_object(bpy, obj, parent=parent, mat=mat)
    _set_smooth_with_bevel(obj, width=0.0008, segments=1)
    return obj


def _build_hub_shell_cutaway(
    bpy: Any,
    bmesh: Any,
    cutaway_angle_deg: float,
    width_y: float,
    mat_shell: Any,
    mat_cut: Any,
    mat_glass: Any,
    parent: Any,
    ghost_alpha: float = 0.0,
) -> Tuple[Any, Any]:
    bm = bmesh.new()
    y0, y1 = -width_y * 0.5, width_y * 0.5
    solid_deg = max(120.0, 360.0 - max(0.0, min(220.0, cutaway_angle_deg)))
    segs = max(28, int(round(solid_deg / 3.0)))
    # Center the open cutaway window facing lower-front-right (+X / slightly +Z) for instant visibility
    open_center_cw = math.radians(-18.0)
    start_cw = open_center_cw + math.radians(cutaway_angle_deg * 0.5)
    sweep_rad = math.radians(solid_deg)

    if_verts, ib_verts, of_verts, ob_verts = [], [], [], []
    for i in range(segs + 1):
        cw = start_cw + sweep_rad * (i / float(segs))
        ix, iz = _cw_xy(R_HUB_INNER, cw)
        ox, oz = _cw_xy(R_HUB_OUTER, cw)
        if_verts.append(bm.verts.new((ix, y0, iz)))
        ib_verts.append(bm.verts.new((ix, y1, iz)))
        of_verts.append(bm.verts.new((ox, y0, oz)))
        ob_verts.append(bm.verts.new((ox, y1, oz)))

    cut_faces = []
    for i in range(segs):
        bm.faces.new((if_verts[i], if_verts[i + 1], ib_verts[i + 1], ib_verts[i]))
        bm.faces.new((of_verts[i + 1], of_verts[i], ob_verts[i], ob_verts[i + 1]))
        bm.faces.new((if_verts[i + 1], if_verts[i], of_verts[i], of_verts[i + 1]))
        bm.faces.new((ib_verts[i], ib_verts[i + 1], ob_verts[i + 1], ob_verts[i]))

    if solid_deg < 359.0:
        f_a = bm.faces.new((if_verts[0], ib_verts[0], ob_verts[0], of_verts[0]))
        f_b = bm.faces.new((if_verts[-1], of_verts[-1], ob_verts[-1], ib_verts[-1]))
        cut_faces.extend([f_a, f_b])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in cut_faces:
        f.material_index = 1

    mesh = bpy.data.meshes.new("HubShellCutawayMesh")
    bm.to_mesh(mesh)
    bm.free()

    shell = bpy.data.objects.new("HubShellCutaway", mesh)
    shell.data.materials.append(mat_shell)
    shell.data.materials.append(mat_cut)
    _link_object(bpy, shell, parent=parent)
    _set_smooth_with_bevel(shell, width=0.0014, segments=2)

    # Flanged spoke-hole rim ring along the back face so it unmistakably reads as a bike hub!
    bm_fl = bmesh.new()
    fl_segs = 48
    fy0, fy1 = width_y * 0.42, width_y * 0.56
    r_fl_in, r_fl_out = R_HUB_INNER, R_HUB_OUTER + 0.022
    fi_f, fi_b, fo_f, fo_b = [], [], [], []
    for i in range(fl_segs):
        cw = (2.0 * math.pi * i) / float(fl_segs)
        ix, iz = _cw_xy(r_fl_in, cw)
        ox, oz = _cw_xy(r_fl_out, cw)
        fi_f.append(bm_fl.verts.new((ix, fy0, iz)))
        fi_b.append(bm_fl.verts.new((ix, fy1, iz)))
        fo_f.append(bm_fl.verts.new((ox, fy0, oz)))
        fo_b.append(bm_fl.verts.new((ox, fy1, oz)))
    for i in range(fl_segs):
        ni = (i + 1) % fl_segs
        bm_fl.faces.new((fi_f[i], fi_f[ni], fi_b[ni], fi_b[i]))
        bm_fl.faces.new((fo_f[ni], fo_f[i], fo_b[i], fo_b[ni]))
        bm_fl.faces.new((fi_f[ni], fi_f[i], fo_f[i], fo_f[ni]))
        bm_fl.faces.new((fi_b[i], fi_b[ni], fo_b[ni], fo_b[i]))
    bmesh.ops.recalc_face_normals(bm_fl, faces=bm_fl.faces)
    fl_mesh = bpy.data.meshes.new("HubFlangeMesh")
    bm_fl.to_mesh(fl_mesh)
    bm_fl.free()
    flange = bpy.data.objects.new("HubFlange", fl_mesh)
    _link_object(bpy, flange, parent=shell, mat=mat_shell)

    # Optional subtle ghost acrylic front ring showing the missing cutaway sector
    ghost_obj = None
    if ghost_alpha > 0.01 and cutaway_angle_deg > 10.0:
        bm_g = bmesh.new()
        g_segs = max(14, int(round(cutaway_angle_deg / 6.0)))
        g_start = open_center_cw - math.radians(cutaway_angle_deg * 0.5)
        g_sweep = math.radians(cutaway_angle_deg)
        gif, gib, gof, gob = [], [], [], []
        for i in range(g_segs + 1):
            cw = g_start + g_sweep * (i / float(g_segs))
            ix, iz = _cw_xy(R_HUB_INNER + 0.002, cw)
            ox, oz = _cw_xy(R_HUB_OUTER - 0.001, cw)
            gif.append(bm_g.verts.new((ix, y0, iz)))
            gib.append(bm_g.verts.new((ix, y1, iz)))
            gof.append(bm_g.verts.new((ox, y0, oz)))
            gob.append(bm_g.verts.new((ox, y1, oz)))
        for i in range(g_segs):
            bm_g.faces.new((gif[i], gif[i + 1], gib[i + 1], gib[i]))
            bm_g.faces.new((gof[i + 1], gof[i], gob[i], gob[i + 1]))
            bm_g.faces.new((gif[i + 1], gif[i], gof[i], gof[i + 1]))
            bm_g.faces.new((gib[i], gib[i + 1], gob[i + 1], gob[i]))
        bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
        g_mesh = bpy.data.meshes.new("HubShellGhostMesh")
        bm_g.to_mesh(g_mesh)
        bm_g.free()
        ghost_obj = bpy.data.objects.new("HubShellGhost", g_mesh)
        _link_object(bpy, ghost_obj, parent=shell, mat=mat_glass)

    return shell, ghost_obj


def _build_driver_body(
    bpy: Any,
    bmesh: Any,
    pawl_count: int,
    width_y: float,
    mat_body: Any,
    mat_accent: Any,
    parent: Any,
) -> Any:
    bm = bmesh.new()
    y0, y1 = -width_y * 0.44, width_y * 0.44
    segs = 64
    if_v, ib_v, of_v, ob_v = [], [], [], []
    pawl_angles = [(2.0 * math.pi * k) / float(pawl_count) for k in range(pawl_count)]

    for i in range(segs):
        cw = (2.0 * math.pi * i) / float(segs)
        r_out = R_DRIVER_BODY
        # Carve recessed pockets behind each pawl location for machined realism
        for pa in pawl_angles:
            diff = ((cw - pa + math.pi) % (2.0 * math.pi)) - math.pi
            if -0.10 <= diff <= 0.42:
                r_out = R_DRIVER_BODY - 0.0085
                break
        ix, iz = _cw_xy(R_BEARING_RACE, cw)
        ox, oz = _cw_xy(r_out, cw)
        if_v.append(bm.verts.new((ix, y0, iz)))
        ib_v.append(bm.verts.new((ix, y1, iz)))
        of_v.append(bm.verts.new((ox, y0, oz)))
        ob_v.append(bm.verts.new((ox, y1, oz)))

    for i in range(segs):
        ni = (i + 1) % segs
        bm.faces.new((if_v[i], if_v[ni], ib_v[ni], ib_v[i]))
        bm.faces.new((of_v[ni], of_v[i], ob_v[i], ob_v[ni]))
        bm.faces.new((if_v[ni], if_v[i], of_v[i], of_v[ni]))
        bm.faces.new((ib_v[i], ib_v[ni], ob_v[ni], ob_v[i]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DriverBodyMesh")
    bm.to_mesh(mesh)
    bm.free()

    body = bpy.data.objects.new("DriverBody", mesh)
    _link_object(bpy, body, parent=parent, mat=mat_body)
    _set_smooth_with_bevel(body, width=0.001, segments=1)

    # Subtle front chamfer collar to highlight the rotating driver core
    bm_c = bmesh.new()
    bmesh.ops.create_cone(
        bm_c,
        cap_ends=True,
        cap_tris=False,
        segments=32,
        radius1=R_BEARING_RACE + 0.008,
        radius2=R_BEARING_RACE + 0.006,
        depth=0.008,
    )
    bmesh.ops.rotate(
        bm_c,
        verts=bm_c.verts,
        cent=(0.0, 0.0, 0.0),
        matrix=_rot_x90(),
    )
    bmesh.ops.translate(bm_c, verts=bm_c.verts, vec=(0.0, y0 - 0.002, 0.0))
    cmesh = bpy.data.meshes.new("DriverCollarMesh")
    bm_c.to_mesh(cmesh)
    bm_c.free()
    collar = bpy.data.objects.new("DriverCollar", cmesh)
    _link_object(bpy, collar, parent=body, mat=mat_accent)
    return body


def _build_pawl_mesh(bpy: Any, bmesh: Any, name: str, width_y: float) -> Any:
    """Create a precision hooked locking pawl whose local origin is its hinge pivot."""
    bm = bmesh.new()
    # Profile in local (X forward along tangent/+cw, Z outward radially)
    pts = [
        (-0.0055, -0.0040),
        (0.0040, -0.0045),
        (0.0215, 0.0015),
        (PAWL_LENGTH, 0.0110),
        (PAWL_LENGTH - 0.0025, 0.0142),
        (0.0155, 0.0108),
        (0.0020, 0.0058),
        (-0.0055, 0.0038),
    ]
    y0, y1 = -width_y * 0.34, width_y * 0.34
    vf = [bm.verts.new((px, y0, pz)) for px, pz in pts]
    vb = [bm.verts.new((px, y1, pz)) for px, pz in pts]
    bm.faces.new(vf)
    bm.faces.new(list(reversed(vb)))
    n = len(pts)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((vf[i], vf[ni], vb[ni], vb[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _build_sprocket(bpy: Any, bmesh: Any, mat: Any, parent: Any, tooth_count: int = 16) -> Any:
    bm = bmesh.new()
    y0, y1 = -0.006, 0.006
    sub = 4
    total = tooth_count * sub
    if_v, ib_v, of_v, ob_v = [], [], [], []
    for i in range(total):
        cw = (2.0 * math.pi * i) / float(total)
        s = i % sub
        r_out = R_SPROCKET_OUTER + (0.011 if s in (1, 2) else 0.0)
        ix, iz = _cw_xy(R_SPROCKET_INNER, cw)
        ox, oz = _cw_xy(r_out, cw)
        if_v.append(bm.verts.new((ix, y0, iz)))
        ib_v.append(bm.verts.new((ix, y1, iz)))
        of_v.append(bm.verts.new((ox, y0, oz)))
        ob_v.append(bm.verts.new((ox, y1, oz)))
    for i in range(total):
        ni = (i + 1) % total
        bm.faces.new((if_v[i], if_v[ni], ib_v[ni], ib_v[i]))
        bm.faces.new((of_v[ni], of_v[i], ob_v[i], ob_v[ni]))
        bm.faces.new((if_v[ni], if_v[i], of_v[i], of_v[ni]))
        bm.faces.new((ib_v[i], ib_v[ni], ob_v[ni], ob_v[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("RearSprocketMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("RearSprocket", mesh)
    _link_object(bpy, obj, parent=parent, mat=mat)
    _set_smooth_with_bevel(obj, width=0.0008, segments=1)
    return obj


def _build_curved_arrow(
    bpy: Any,
    bmesh: Any,
    name: str,
    radius: float,
    start_cw: float,
    sweep_cw: float,
    y_pos: float,
    mat: Any,
    parent: Any,
) -> Any:
    bm = bmesh.new()
    segs = 20
    half_w = 0.0042
    pts_in, pts_out = [], []
    for i in range(segs + 1):
        cw = start_cw + sweep_cw * (i / float(segs))
        ix, iz = _cw_xy(radius - half_w, cw)
        ox, oz = _cw_xy(radius + half_w, cw)
        pts_in.append(bm.verts.new((ix, y_pos, iz)))
        pts_out.append(bm.verts.new((ox, y_pos, oz)))
    for i in range(segs):
        bm.faces.new((pts_in[i], pts_in[i + 1], pts_out[i + 1], pts_out[i]))
    # Arrowhead at end
    end_cw = start_cw + sweep_cw
    tip_cw = end_cw + (0.14 if sweep_cw > 0 else -0.14)
    tx, tz = _cw_xy(radius, tip_cw)
    v_tip = bm.verts.new((tx, y_pos, tz))
    v_li = bm.verts.new((_cw_xy(radius - half_w * 2.6, end_cw)[0], y_pos, _cw_xy(radius - half_w * 2.6, end_cw)[1]))
    v_lo = bm.verts.new((_cw_xy(radius + half_w * 2.6, end_cw)[0], y_pos, _cw_xy(radius + half_w * 2.6, end_cw)[1]))
    bm.faces.new((v_li, v_tip, v_lo))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.003)
    mesh = bpy.data.meshes.new(f"{name}Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    _link_object(bpy, obj, parent=parent, mat=mat)
    return obj


def build_freewheel(
    bpy: Any,
    mats: Dict[str, Any],
    pawl_count: int = 4,
    ratchet_teeth: int = 24,
    cutaway_angle_deg: float = 155.0,
    ghost_shell_alpha: float = 0.0,
    show_state_ring: bool = False,
    show_direction_arrows: bool = False,
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Dict[str, Any]:
    """Construct the hero pawl-type freewheel cutaway and return animated rig handles."""
    import bmesh

    root = bpy.data.objects.new("FreewheelRoot", None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    width_y = 0.044

    # 1. Outer hub shell cutaway (+ optional translucent ghost cap)
    hub_shell, hub_ghost = _build_hub_shell_cutaway(
        bpy,
        bmesh,
        cutaway_angle_deg=cutaway_angle_deg,
        width_y=width_y + 0.012,
        mat_shell=mats["anodized_slate"],
        mat_cut=mats["cut_edge"],
        mat_glass=mats["cutaway_glass"],
        parent=root,
        ghost_alpha=ghost_shell_alpha,
    )

    # 2. Internal sawtooth ratchet ring (rotates WITH wheel / rear hub)
    ratchet_ring = _build_ratchet_ring(
        bpy,
        bmesh,
        tooth_count=ratchet_teeth,
        width_y=width_y,
        mat=mats["hardened_chrome"],
        parent=root,
    )

    # 3. Inner driver body (rotates WITH pedals / sprocket / chain)
    driver_pivot = bpy.data.objects.new("DriverPivot", None)
    driver_pivot.parent = root
    bpy.context.scene.collection.objects.link(driver_pivot)

    driver_body = _build_driver_body(
        bpy,
        bmesh,
        pawl_count=pawl_count,
        width_y=width_y,
        mat_body=mats["anodized_slate"],
        mat_accent=mats["brushed_steel"],
        parent=driver_pivot,
    )

    # 4. Spring-loaded copper pawls + teal leaf springs + hinge pins
    pawl_mesh = _build_pawl_mesh(bpy, bmesh, "PawlSharedMesh", width_y)
    pawls: List[Dict[str, Any]] = []
    for k in range(pawl_count):
        base_cw = (2.0 * math.pi * k) / float(pawl_count)
        hx, hz = _cw_xy(R_PAWL_HINGE, base_cw)

        p_obj = bpy.data.objects.new(f"Pawl_{k}", pawl_mesh)
        _link_object(bpy, p_obj, parent=driver_pivot, mat=mats["anodized_copper"])
        p_obj.location = (hx, 0.0, hz)
        # Rotate so local +X aligns tangentially along +cw and local +Z points radially OUTWARD into ratchet teeth!
        base_rot_y = base_cw + math.pi * 0.5
        p_obj.rotation_euler = (0.0, base_rot_y, 0.0)
        _set_smooth_with_bevel(p_obj, width=0.0008, segments=1)

        # Hinge pin (bright chrome rivet visible on cutaway face)
        bm_pin = bmesh.new()
        bmesh.ops.create_cone(
            bm_pin,
            cap_ends=True,
            cap_tris=False,
            segments=16,
            radius1=0.0038,
            radius2=0.0038,
            depth=width_y * 0.80,
        )
        bmesh.ops.rotate(
            bm_pin,
            verts=bm_pin.verts,
            cent=(0.0, 0.0, 0.0),
            matrix=_rot_x90(),
        )
        pin_mesh = bpy.data.meshes.new(f"PawlPinMesh_{k}")
        bm_pin.to_mesh(pin_mesh)
        bm_pin.free()
        pin = bpy.data.objects.new(f"PawlPin_{k}", pin_mesh)
        _link_object(bpy, pin, parent=p_obj, mat=mats["hardened_chrome"])

        # Teal spring leaf mounted under pawl arm (local -Z side pushes tip outward along +Z)
        bm_sp = bmesh.new()
        bmesh.ops.create_cube(bm_sp, size=1.0)
        for v in bm_sp.verts:
            v.co.x = v.co.x * 0.017 + 0.011
            v.co.y = v.co.y * (width_y * 0.58)
            v.co.z = v.co.z * 0.0028 - 0.0026
        sp_mesh = bpy.data.meshes.new(f"PawlSpringMesh_{k}")
        bm_sp.to_mesh(sp_mesh)
        bm_sp.free()
        spring = bpy.data.objects.new(f"PawlSpring_{k}", sp_mesh)
        _link_object(bpy, spring, parent=driver_pivot, mat=mats["anodized_teal"])
        spring.location = (hx, 0.0, hz)
        spring.rotation_euler = (0.0, base_rot_y, 0.0)

        pawls.append(
            {
                "object": p_obj,
                "spring": spring,
                "pin": pin,
                "base_cw": base_cw,
                "base_rot_y": base_rot_y,
            }
        )

    # 5. Ball bearings ring (visible around inner race!)
    bearings_root = bpy.data.objects.new("BearingsRoot", None)
    bearings_root.parent = root
    bpy.context.scene.collection.objects.link(bearings_root)
    ball_count = 12
    bm_b = bmesh.new()
    bmesh.ops.create_uvsphere(bm_b, u_segments=14, v_segments=10, radius=0.0062)
    ball_mesh = bpy.data.meshes.new("BearingBallMesh")
    bm_b.to_mesh(ball_mesh)
    bm_b.free()
    for p in ball_mesh.polygons:
        p.use_smooth = True
    for i in range(ball_count):
        ang = (2.0 * math.pi * i) / float(ball_count)
        bx, bz = _cw_xy(R_BEARING_RACE + 0.001, ang)
        b_obj = bpy.data.objects.new(f"BearingBall_{i}", ball_mesh)
        _link_object(bpy, b_obj, parent=bearings_root, mat=mats["hardened_chrome"])
        b_obj.location = (bx, -width_y * 0.28, bz)

    # 6. Rear sprocket flange attached behind/front of driver
    sprocket = _build_sprocket(bpy, bmesh, mats["brushed_steel"], parent=root, tooth_count=16)
    sprocket.location = (0.0, width_y * 0.85, 0.0)

    # 7. Center steel axle shaft
    bm_ax = bmesh.new()
    bmesh.ops.create_cone(
        bm_ax,
        cap_ends=True,
        cap_tris=False,
        segments=28,
        radius1=R_AXLE,
        radius2=R_AXLE,
        depth=width_y * 2.7,
    )
    bmesh.ops.rotate(
        bm_ax,
        verts=bm_ax.verts,
        cent=(0.0, 0.0, 0.0),
        matrix=_rot_x90(),
    )
    ax_mesh = bpy.data.meshes.new("AxleMesh")
    bm_ax.to_mesh(ax_mesh)
    bm_ax.free()
    for p in ax_mesh.polygons:
        p.use_smooth = True
    axle = bpy.data.objects.new("FreewheelAxle", ax_mesh)
    _link_object(bpy, axle, parent=root, mat=mats["brushed_steel"])

    # 8. Optional glowing state indicator ring & directional arrows for mechanical motion shots
    state_ring_lock = None
    state_ring_coast = None
    if show_state_ring:
        for label, mat_key in (("StateRingLock", "state_lock"), ("StateRingCoast", "state_coast")):
            bm_r = bmesh.new()
            segs = 64
            r0, r1 = R_HUB_OUTER + 0.011, R_HUB_OUTER + 0.017
            v_in, v_out = [], []
            for i in range(segs):
                a = (2.0 * math.pi * i) / float(segs)
                v_in.append(bm_r.verts.new((r0 * math.cos(a), -width_y * 0.52, r0 * math.sin(a))))
                v_out.append(bm_r.verts.new((r1 * math.cos(a), -width_y * 0.52, r1 * math.sin(a))))
            for i in range(segs):
                ni = (i + 1) % segs
                bm_r.faces.new((v_in[i], v_in[ni], v_out[ni], v_out[i]))
            bmesh.ops.solidify(bm_r, geom=bm_r.faces[:], thickness=0.003)
            rmesh = bpy.data.meshes.new(f"{label}Mesh")
            bm_r.to_mesh(rmesh)
            bm_r.free()
            r_obj = bpy.data.objects.new(label, rmesh)
            _link_object(bpy, r_obj, parent=root, mat=mats[mat_key])
            if label == "StateRingLock":
                state_ring_lock = r_obj
            else:
                state_ring_coast = r_obj

    arrow_wheel = None
    arrow_driver = None
    if show_direction_arrows:
        arrow_wheel = _build_curved_arrow(
            bpy,
            bmesh,
            "WheelDirArrow",
            radius=R_HUB_OUTER + 0.028,
            start_cw=-0.55,
            sweep_cw=0.72,
            y_pos=-width_y * 0.45,
            mat=mats["anodized_teal"],
            parent=root,
        )
        arrow_driver = _build_curved_arrow(
            bpy,
            bmesh,
            "DriverDirArrow",
            radius=R_BEARING_RACE + 0.015,
            start_cw=-0.65,
            sweep_cw=0.80,
            y_pos=-width_y * 0.52,
            mat=mats["anodized_copper"],
            parent=driver_pivot,
        )

    # Named anchor empties for accurate 3D -> 2D callout projection
    anchors: Dict[str, Any] = {}
    hero_idx = 2 if len(pawls) >= 3 else 0
    anchor_defs = {
        "hub_shell": (-R_HUB_OUTER * 0.85, -width_y * 0.5, R_HUB_OUTER * 0.45, hub_shell),
        "ratchet_ring": (-R_TOOTH_ROOT * 0.15, -width_y * 0.5, R_TOOTH_ROOT * 1.02, ratchet_ring),
        "driver_body": (-R_DRIVER_BODY * 0.55, -width_y * 0.5, -R_DRIVER_BODY * 0.45, driver_body),
        "pawl_0": (PAWL_LENGTH * 0.85, -width_y * 0.42, 0.011, pawls[0]["object"]),
        "pawl_hero": (PAWL_LENGTH * 0.72, -width_y * 0.42, 0.009, pawls[hero_idx]["object"]),
        "pawl_spring_0": (0.013, -width_y * 0.42, -0.003, pawls[0]["spring"]),
        "sprocket": (R_SPROCKET_OUTER * 0.72, width_y * 0.85, -R_SPROCKET_OUTER * 0.48, sprocket),
        "axle": (0.0, -width_y * 1.15, 0.0, axle),
        "bearings": (R_BEARING_RACE, -width_y * 0.35, 0.0, bearings_root),
    }
    for key, (ax, ay, az, par) in anchor_defs.items():
        em = bpy.data.objects.new(f"Anchor_{key}", None)
        em.location = (ax, ay, az)
        em.parent = par
        bpy.context.scene.collection.objects.link(em)
        anchors[key] = em

    return {
        "root": root,
        "hub_shell": hub_shell,
        "hub_ghost": hub_ghost,
        "ratchet_ring": ratchet_ring,
        "driver_pivot": driver_pivot,
        "driver_body": driver_body,
        "pawls": pawls,
        "bearings_root": bearings_root,
        "sprocket": sprocket,
        "axle": axle,
        "state_ring_lock": state_ring_lock,
        "state_ring_coast": state_ring_coast,
        "arrow_wheel": arrow_wheel,
        "arrow_driver": arrow_driver,
        "anchors": anchors,
        "tooth_count": ratchet_teeth,
        "pawl_count": pawl_count,
    }
