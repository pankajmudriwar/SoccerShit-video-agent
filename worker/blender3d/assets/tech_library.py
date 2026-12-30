"""Procedural looping 3D tech cutaway clip library (8 clips, 96f @ 24fps, 1920x1080).

No `bpy` import happens at module import time so metadata, periodic loop math,
manifest assembly, and unit tests run cleanly in standard Python environments.

CLI usage (host Python -> isolated Blender subprocess -> FFmpeg CRF 23 muted MP4):
  python -m worker.blender3d.assets.tech_library --list
  python -m worker.blender3d.assets.tech_library --clip-id gpu_vram_stack --out-dir clip_out
  python -m worker.blender3d.assets.tech_library --clip-id all --out-dir clip_out --engine cycles --samples 32
  python -m worker.blender3d.assets.tech_library --manifest --out-dir release_assets \
      --base-url https://github.com/pankajmudriwar/SoccerShit-video-agent/releases/download/tech-3d-clips-v1

Inside Blender (invoked automatically by the host CLI above):
  blender --background --factory-startup --python-exit-code 1 \
      --python worker/blender3d/assets/tech_library.py -- \
      --inside-blender --clip-id gpu_vram_stack --frames-dir /tmp/frames
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

FPS = 24
DURATION_SEC = 4.0
FRAME_COUNT = 96
WIDTH = 1920
HEIGHT = 1080
DEFAULT_CRF = 23
MAX_CLIP_BYTES = 15 * 1024 * 1024
MIN_CLIP_BYTES = 50 * 1024
DEFAULT_RELEASE_TAG = "tech-3d-clips-v1"
DEFAULT_REPO = "pankajmudriwar/SoccerShit-video-agent"

CLIP_IDS: Tuple[str, ...] = (
    "gpu_vram_stack",
    "server_rack_pulse",
    "api_packet_flow",
    "database_cylinder",
    "neural_node_graph",
    "container_cluster",
    "cache_hit_miss",
    "context_window_belt",
)

# Pure-Python catalog with distinct tags/keywords per clip for matcher scoring.
CLIP_CATALOG: Dict[str, Dict[str, Any]] = {
    "gpu_vram_stack": {
        "clip_id": "gpu_vram_stack",
        "title": "GPU HBM VRAM Stack",
        "style": "dark_tech_studio",
        "description": "Cutaway HBM memory die stack beside a ribbed GPU compute die with pulsing TSV copper buses.",
        "tags": ["hardware", "memory", "gpu", "stack"],
        "keywords": ["vram", "hbm", "gpu", "memory", "bandwidth", "silicon", "interposer", "tsv", "die"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "server_rack_pulse": {
        "clip_id": "server_rack_pulse",
        "title": "Server Rack Telemetry Pulse",
        "style": "dark_tech_studio",
        "description": "Cutaway 42U blade server rack with staggered chassis rails, rippling LED bars, and dual cooling fans.",
        "tags": ["infrastructure", "servers", "rack", "datacenter"],
        "keywords": ["server", "rack", "blade", "infra", "infrastructure", "datacenter", "hardware", "host", "fleet"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "api_packet_flow": {
        "clip_id": "api_packet_flow",
        "title": "API Gateway Packet Flow",
        "style": "clean_lab",
        "description": "Central hexagonal API gateway routing glowing request capsules smoothly across curved input/output conduits.",
        "tags": ["networking", "api", "gateway", "routing"],
        "keywords": ["api", "gateway", "request", "http", "rest", "graphql", "endpoint", "packet", "webhook", "payload"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "database_cylinder": {
        "clip_id": "database_cylinder",
        "title": "Database Storage Cylinder Cutaway",
        "style": "dark_tech_studio",
        "description": "Sectioned 4-platter storage cylinder with rotating index discs, sweeping actuator arm, and shard pillars.",
        "tags": ["storage", "database", "indexing", "persistence"],
        "keywords": ["database", "sql", "postgres", "disk", "storage", "shard", "wal", "index", "ledger", "query"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "neural_node_graph": {
        "clip_id": "neural_node_graph",
        "title": "Neural Network Node Graph",
        "style": "dark_tech_studio",
        "description": "Three-layer 3D neural graph with beveled nodes, synaptic struts, and periodic forward-pass signal pulses.",
        "tags": ["ai", "neural", "inference", "graph"],
        "keywords": ["neural", "model", "ai", "graph", "weights", "transformer", "inference", "synapse", "activation", "embedding"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "container_cluster": {
        "clip_id": "container_cluster",
        "title": "Container Cluster Orchestration",
        "style": "clean_lab",
        "description": "Three-host orchestration deck carrying floating chamfered pods linked by a service mesh halo.",
        "tags": ["cloud", "containers", "orchestration", "devops"],
        "keywords": ["docker", "container", "kubernetes", "k8s", "pod", "cluster", "mesh", "orchestration", "replica", "deploy"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "cache_hit_miss": {
        "clip_id": "cache_hit_miss",
        "title": "Cache Hit vs Miss Bypass Loop",
        "style": "clean_lab",
        "description": "Splitter gate contrasting a fast L1 ring buffer hit path against a long serpentine cold-miss vault loop.",
        "tags": ["caching", "latency", "performance", "throughput"],
        "keywords": ["cache", "redis", "latency", "l1", "l2", "memcache", "eviction", "ttl", "cdn", "buffer"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
    "context_window_belt": {
        "clip_id": "context_window_belt",
        "title": "LLM Context Window Conveyor",
        "style": "dark_tech_studio",
        "description": "Closed oval conveyor carrying token blocks seamlessly beneath an active sliding context-window arch.",
        "tags": ["llm", "context", "tokens", "attention"],
        "keywords": ["context", "token", "window", "prompt", "attention", "sliding", "kv", "long-context", "sequence"],
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
    },
}

# Workbench viewport colors calibrated for dark_tech_studio / clean_lab readability
_STYLE_WORLD_COLOR: Dict[str, Tuple[float, float, float]] = {
    "dark_tech_studio": (0.048, 0.064, 0.102),
    "clean_lab": (0.095, 0.130, 0.185),
}

_WORKBENCH_PALETTE: Dict[str, Tuple[float, float, float, float]] = {
    "slate_dark": (0.14, 0.17, 0.23, 1.0),
    "slate_mid": (0.24, 0.29, 0.37, 1.0),
    "steel": (0.76, 0.81, 0.88, 1.0),
    "chrome": (0.90, 0.93, 0.98, 1.0),
    "copper": (0.94, 0.49, 0.15, 1.0),
    "teal": (0.06, 0.78, 0.82, 1.0),
    "emerald": (0.12, 0.86, 0.56, 1.0),
    "amber": (0.98, 0.66, 0.14, 1.0),
    "coral": (0.94, 0.30, 0.22, 1.0),
    "indigo": (0.42, 0.47, 0.96, 1.0),
    "glass": (0.74, 0.88, 0.98, 0.22),
    "floor_dark": (0.065, 0.085, 0.130, 1.0),
    "floor_lab": (0.12, 0.16, 0.22, 1.0),
}


# ---------------------------------------------------------------------------
# Pure-Python periodic seamless loop helpers (zero bpy dependency)
# ---------------------------------------------------------------------------

def loop_phase(frame_idx: int, frame_count: int = FRAME_COUNT) -> float:
    """Return periodic angle `2*pi*(frame/frame_count)` in `[0, 2*pi)` so frame N == frame 0."""
    n = max(1, int(frame_count))
    return 2.0 * math.pi * ((int(frame_idx) % n) / float(n))


def periodic_wave(
    frame_idx: int,
    frame_count: int = FRAME_COUNT,
    *,
    cycles: int = 1,
    phase_offset: float = 0.0,
) -> float:
    """Return `sin(cycles * theta + phase_offset)` with exact integer-cycle wraparound."""
    return math.sin(loop_phase(frame_idx, frame_count) * int(cycles) + float(phase_offset))


def periodic_cos(
    frame_idx: int,
    frame_count: int = FRAME_COUNT,
    *,
    cycles: int = 1,
    phase_offset: float = 0.0,
) -> float:
    """Return `cos(cycles * theta + phase_offset)` with exact integer-cycle wraparound."""
    return math.cos(loop_phase(frame_idx, frame_count) * int(cycles) + float(phase_offset))


def periodic_pulse(
    frame_idx: int,
    frame_count: int = FRAME_COUNT,
    *,
    cycles: int = 1,
    phase_offset: float = 0.0,
    sharpness: float = 3.0,
) -> float:
    """Smooth `[0, 1]` periodic highlight pulse wrapping seamlessly at `frame_count`."""
    raw = 0.5 + 0.5 * periodic_cos(
        frame_idx,
        frame_count,
        cycles=cycles,
        phase_offset=phase_offset,
    )
    return raw ** max(0.5, float(sharpness))


def periodic_orbit_pos(
    frame_idx: int,
    *,
    radius: float,
    elevation_z: float,
    base_azimuth_rad: float = -0.68,
    sway_azimuth_rad: float = 0.22,
    radial_breathe: float = 0.06,
    bob_amp: float = 0.14,
    frame_count: int = FRAME_COUNT,
) -> Tuple[float, float, float]:
    """Gentle swaying 3/4 hero camera arc (never endless dizzy spin) wrapping seamlessly."""
    theta = loop_phase(frame_idx, frame_count)
    az = base_azimuth_rad + sway_azimuth_rad * math.sin(theta)
    r = radius * (1.0 + radial_breathe * math.cos(theta))
    z = elevation_z + bob_amp * math.sin(theta + 0.6)
    return (r * math.sin(az), -r * math.cos(az), z)


def eval_cubic_bezier(
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    p3: Tuple[float, float, float],
    t: float,
) -> Tuple[float, float, float]:
    """Evaluate a 3D cubic Bezier curve at `t` in `[0, 1]`."""
    u = 1.0 - t
    b0 = u * u * u
    b1 = 3.0 * u * u * t
    b2 = 3.0 * u * t * t
    b3 = t * t * t
    return (
        b0 * p0[0] + b1 * p1[0] + b2 * p2[0] + b3 * p3[0],
        b0 * p0[1] + b1 * p1[1] + b2 * p2[1] + b3 * p3[1],
        b0 * p0[2] + b1 * p1[2] + b2 * p2[2] + b3 * p3[2],
    )


def eval_stadium_track(
    u: float,
    *,
    straight_len: float = 3.4,
    arc_radius: float = 0.85,
) -> Tuple[Tuple[float, float, float], float]:
    """Return `((x, y, 0), tangent_yaw)` along a closed rounded-rectangle conveyor loop."""
    half_s = straight_len * 0.5
    arc_len = math.pi * arc_radius
    total_len = 2.0 * straight_len + 2.0 * arc_len
    d = (u % 1.0) * total_len

    if d < straight_len:
        # Front edge moving left -> right (-half_s .. +half_s) at y = -arc_radius
        return ((-half_s + d, -arc_radius, 0.0), 0.0)
    d -= straight_len
    if d < arc_len:
        ang = -math.pi * 0.5 + (d / arc_len) * math.pi
        return ((half_s + arc_radius * math.cos(ang), arc_radius * math.sin(ang), 0.0), ang + math.pi * 0.5)
    d -= arc_len
    if d < straight_len:
        # Back edge moving right -> left at y = +arc_radius
        return ((half_s - d, arc_radius, 0.0), math.pi)
    d -= straight_len
    ang = math.pi * 0.5 + (d / arc_len) * math.pi
    return ((-half_s + arc_radius * math.cos(ang), arc_radius * math.sin(ang), 0.0), ang + math.pi * 0.5)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_library_manifest(
    out_dir: Path,
    *,
    base_url: str = "",
    release_tag: str = DEFAULT_RELEASE_TAG,
    repo: str = DEFAULT_REPO,
) -> Dict[str, Any]:
    """Assemble `clip_library_manifest.json` from rendered `<clip_id>.mp4` and `<clip_id>.json` files."""
    root = Path(out_dir).resolve()
    clean_base = (base_url or f"https://github.com/{repo}/releases/download/{release_tag}").rstrip("/")
    clips: List[Dict[str, Any]] = []
    for clip_id in CLIP_IDS:
        mp4 = root / f"{clip_id}.mp4"
        meta_path = root / f"{clip_id}.json"
        if not mp4.is_file():
            raise FileNotFoundError(f"Missing clip MP4 for manifest: {mp4}")
        spec = CLIP_CATALOG[clip_id]
        raw_meta: Dict[str, Any] = {}
        if meta_path.is_file():
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        size_bytes = mp4.stat().st_size
        digest = sha256_file(mp4)
        clips.append(
            {
                "clip_id": clip_id,
                "title": spec["title"],
                "style": spec["style"],
                "tags": list(spec["tags"]),
                "keywords": list(spec["keywords"]),
                "duration_sec": float(raw_meta.get("duration_sec", spec["duration_sec"])),
                "frame_count": int(raw_meta.get("frame_count", spec["frame_count"])),
                "fps": int(raw_meta.get("fps", spec["fps"])),
                "width": int(raw_meta.get("width", spec["width"])),
                "height": int(raw_meta.get("height", spec["height"])),
                "sha256": digest,
                "size_bytes": int(size_bytes),
                "render_sec": float(raw_meta.get("render_sec", 0.0)),
                "url": f"{clean_base}/{clip_id}.mp4",
            }
        )
    manifest = {
        "schema_version": "1.0.0",
        "release_tag": release_tag,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "clip_count": len(clips),
        "clips": clips,
    }
    manifest_path = root / "clip_library_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# Pure-bmesh procedural Blender helpers (imported lazily only inside Blender)
# ---------------------------------------------------------------------------

def _rgba(rgb: Tuple[float, float, float], alpha: float = 1.0) -> Tuple[float, float, float, float]:
    return (float(rgb[0]), float(rgb[1]), float(rgb[2]), float(alpha))


def _lerp_rgb(
    a: Tuple[float, float, float],
    b: Tuple[float, float, float],
    t: float,
) -> Tuple[float, float, float]:
    u = max(0.0, min(1.0, float(t)))
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def _set_bsdf(bsdf: Any, names: Tuple[str, ...], val: Any) -> None:
    for n in names:
        sock = bsdf.inputs.get(n)
        if sock is not None:
            sock.default_value = val
            return


def _make_mat(
    bpy: Any,
    name: str,
    color: Tuple[float, float, float, float],
    *,
    metallic: float = 0.35,
    roughness: float = 0.32,
    emission_rgb: Optional[Tuple[float, float, float]] = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
    transmission: float = 0.0,
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is not None:
        _set_bsdf(bsdf, ("Base Color",), color)
        _set_bsdf(bsdf, ("Metallic",), metallic)
        _set_bsdf(bsdf, ("Roughness",), roughness)
        _set_bsdf(bsdf, ("Alpha",), alpha)
        if transmission > 0.0:
            _set_bsdf(bsdf, ("Transmission Weight", "Transmission"), transmission)
        if emission_rgb is not None and emission_strength > 0.0:
            _set_bsdf(bsdf, ("Emission Color", "Emission"), _rgba(emission_rgb))
            _set_bsdf(bsdf, ("Emission Strength",), emission_strength)
    if alpha < 0.99:
        if hasattr(mat, "blend_method"):
            try:
                mat.blend_method = "BLEND"
            except Exception:
                pass
        if hasattr(mat, "shadow_method"):
            try:
                mat.shadow_method = "NONE"
            except Exception:
                pass
    # Workbench viewport properties
    mat.diffuse_color = (color[0], color[1], color[2], alpha)
    mat.metallic = metallic
    mat.roughness = roughness
    return mat


def _build_tech_materials(bpy: Any) -> Dict[str, Any]:
    """Create procedural studio materials matching `dark_tech_studio` / `clean_lab`."""
    from worker.blender3d.assets.materials import build_material_library

    base = build_material_library(bpy)
    p = _WORKBENCH_PALETTE
    mats: Dict[str, Any] = {
        "slate_dark": _make_mat(bpy, "tl_slate_dark", p["slate_dark"], metallic=0.62, roughness=0.34),
        "slate_mid": _make_mat(bpy, "tl_slate_mid", p["slate_mid"], metallic=0.58, roughness=0.28),
        "steel": base.get("brushed_steel") or _make_mat(bpy, "tl_steel", p["steel"], metallic=0.92, roughness=0.24),
        "chrome": base.get("hardened_chrome") or _make_mat(bpy, "tl_chrome", p["chrome"], metallic=0.96, roughness=0.14),
        "copper": base.get("anodized_copper") or _make_mat(bpy, "tl_copper", p["copper"], metallic=0.88, roughness=0.22),
        "teal": _make_mat(bpy, "tl_teal", p["teal"], metallic=0.55, roughness=0.22, emission_rgb=(0.06, 0.78, 0.82), emission_strength=0.45),
        "emerald": _make_mat(bpy, "tl_emerald", p["emerald"], metallic=0.35, roughness=0.22, emission_rgb=(0.12, 0.86, 0.56), emission_strength=0.75),
        "amber": _make_mat(bpy, "tl_amber", p["amber"], metallic=0.35, roughness=0.22, emission_rgb=(0.98, 0.66, 0.14), emission_strength=0.70),
        "coral": _make_mat(bpy, "tl_coral", p["coral"], metallic=0.35, roughness=0.24, emission_rgb=(0.94, 0.30, 0.22), emission_strength=0.65),
        "indigo": _make_mat(bpy, "tl_indigo", p["indigo"], metallic=0.40, roughness=0.24, emission_rgb=(0.42, 0.47, 0.96), emission_strength=0.55),
        "glass": _make_mat(bpy, "tl_glass", p["glass"], metallic=0.05, roughness=0.14, alpha=0.22, transmission=0.68),
        "floor_dark": _make_mat(bpy, "tl_floor_dark", p["floor_dark"], metallic=0.20, roughness=0.62),
        "floor_lab": _make_mat(bpy, "tl_floor_lab", p["floor_lab"], metallic=0.18, roughness=0.55),
    }
    # Ensure Workbench display colors stay crisp on shared base materials too
    for k in ("steel", "chrome", "copper"):
        c = p[k]
        mats[k].diffuse_color = c
        mats[k].metallic = 0.72
        mats[k].roughness = 0.22
    return mats


def _set_glow(
    mat: Any,
    base_rgb: Tuple[float, float, float],
    glow_rgb: Tuple[float, float, float],
    factor: float,
    max_emission: float = 3.2,
) -> None:
    """Update BOTH Workbench `diffuse_color` and Cycles emission so pulses animate in either engine."""
    f = max(0.0, min(1.0, float(factor)))
    rgb = _lerp_rgb(base_rgb, glow_rgb, f)
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], mat.diffuse_color[3])
    if mat.use_nodes and mat.node_tree is not None:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            _set_bsdf(bsdf, ("Base Color",), _rgba(rgb))
            _set_bsdf(bsdf, ("Emission Color", "Emission"), _rgba(glow_rgb))
            _set_bsdf(bsdf, ("Emission Strength",), 0.12 + max_emission * f)


def _link_mesh(bpy: Any, name: str, bm: Any, mat: Any, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), smooth: bool = False) -> Any:
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    if mat is not None:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _add_box(bpy: Any, name: str, size: Tuple[float, float, float], loc, mat, bevel: float = 0.0, rot=(0.0, 0.0, 0.0)) -> Any:
    import bmesh
    from mathutils import Matrix

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    return _link_mesh(bpy, name, bm, mat, loc=loc, rot=rot, smooth=(bevel > 0.0))


def _add_cylinder(bpy: Any, name: str, radius: float, depth: float, loc, mat, segments: int = 32, rot=(0.0, 0.0, 0.0)) -> Any:
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    return _link_mesh(bpy, name, bm, mat, loc=loc, rot=rot, smooth=True)


def _add_sphere(bpy: Any, name: str, radius: float, loc, mat, u_seg: int = 20, v_seg: int = 12) -> Any:
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_seg, v_segments=v_seg, radius=radius)
    return _link_mesh(bpy, name, bm, mat, loc=loc, smooth=True)


def _add_torus(bpy: Any, name: str, major_r: float, minor_r: float, loc, mat, major_seg: int = 48, minor_seg: int = 14, rot=(0.0, 0.0, 0.0)) -> Any:
    import bmesh

    bm = bmesh.new()
    rings = []
    for i in range(major_seg):
        u = 2.0 * math.pi * i / major_seg
        cu, su = math.cos(u), math.sin(u)
        ring = []
        for j in range(minor_seg):
            v = 2.0 * math.pi * j / minor_seg
            cv, sv = math.cos(v), math.sin(v)
            rr = major_r + minor_r * cv
            ring.append(bm.verts.new((rr * cu, rr * su, minor_r * sv)))
        rings.append(ring)
    for i in range(major_seg):
        ni = (i + 1) % major_seg
        for j in range(minor_seg):
            nj = (j + 1) % minor_seg
            bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))
    return _link_mesh(bpy, name, bm, mat, loc=loc, rot=rot, smooth=True)


def _add_arc_shell(
    bpy: Any,
    name: str,
    inner_r: float,
    outer_r: float,
    height: float,
    start_ang: float,
    end_ang: float,
    loc,
    mat,
    segments: int = 36,
) -> Any:
    """Create a cutaway cylindrical wall spanning `[start_ang, end_ang]`."""
    import bmesh

    bm = bmesh.new()
    hz = height * 0.5
    cols = []
    for i in range(segments + 1):
        a = start_ang + (end_ang - start_ang) * (i / segments)
        ca, sa = math.cos(a), math.sin(a)
        v_ib = bm.verts.new((inner_r * ca, inner_r * sa, -hz))
        v_it = bm.verts.new((inner_r * ca, inner_r * sa, hz))
        v_ot = bm.verts.new((outer_r * ca, outer_r * sa, hz))
        v_ob = bm.verts.new((outer_r * ca, outer_r * sa, -hz))
        cols.append((v_ib, v_it, v_ot, v_ob))
    for i in range(segments):
        a = cols[i]
        b = cols[i + 1]
        bm.faces.new((a[0], a[1], b[1], b[0]))  # inner
        bm.faces.new((a[2], a[3], b[3], b[2]))  # outer
        bm.faces.new((a[1], a[2], b[2], b[1]))  # top
        bm.faces.new((a[3], a[0], b[0], b[3]))  # bottom
    # End caps (clean cutaway faces)
    bm.faces.new((cols[0][0], cols[0][3], cols[0][2], cols[0][1]))
    bm.faces.new((cols[-1][0], cols[-1][1], cols[-1][2], cols[-1][3]))
    return _link_mesh(bpy, name, bm, mat, loc=loc, smooth=False)


def _add_tube_points(bpy: Any, name: str, points: Sequence[Tuple[float, float, float]], radius: float, mat, sides: int = 10) -> Any:
    import bmesh
    from mathutils import Vector

    bm = bmesh.new()
    vecs = [Vector(pt) for pt in points]
    rings = []
    for i, pt in enumerate(vecs):
        if i == 0:
            tangent = (vecs[1] - vecs[0]).normalized()
        elif i == len(vecs) - 1:
            tangent = (vecs[-1] - vecs[-2]).normalized()
        else:
            tangent = (vecs[i + 1] - vecs[i - 1]).normalized()
        ref = Vector((0.0, 0.0, 1.0)) if abs(tangent.z) < 0.92 else Vector((0.0, 1.0, 0.0))
        normal = tangent.cross(ref).normalized()
        binorm = tangent.cross(normal).normalized()
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            offset = (normal * math.cos(ang) + binorm * math.sin(ang)) * radius
            ring.append(bm.verts.new(pt + offset))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for s in range(sides):
            ns = (s + 1) % sides
            bm.faces.new((rings[i][s], rings[i + 1][s], rings[i + 1][ns], rings[i][ns]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return _link_mesh(bpy, name, bm, mat, smooth=True)


def _add_link_rod(bpy: Any, name: str, p0: Tuple[float, float, float], p1: Tuple[float, float, float], radius: float, mat, sides: int = 8) -> Any:
    return _add_tube_points(bpy, name, [p0, p1], radius, mat, sides=sides)


def _add_studio_stage(bpy: Any, style: str, mats: Dict[str, Any], floor_z: float = -1.25, radius: float = 5.5) -> None:
    """Add subtle plinth floor + crisp 3-point area lighting for Cycles and depth for Workbench."""
    from worker.blender3d.assets.studio import _create_area_light

    is_lab = style == "clean_lab"
    floor_mat = mats["floor_lab"] if is_lab else mats["floor_dark"]
    floor_obj = _add_cylinder(bpy, "TechStageFloor", radius=radius, depth=0.14, loc=(0.0, 0.0, floor_z - 0.07), mat=floor_mat, segments=64)
    # Trim ring around plinth for clean framing
    _add_torus(bpy, "TechStageRing", major_r=radius * 0.72, minor_r=0.018, loc=(0.0, 0.0, floor_z + 0.012), mat=mats["teal" if is_lab else "slate_mid"], major_seg=72, minor_seg=8)
    # Subtle coordinate grid ribs
    grid_mat = mats["slate_mid"]
    for idx in range(-3, 4):
        coord = idx * 0.9
        _add_box(bpy, f"GridX_{idx}", (5.6, 0.012, 0.008), (0.0, coord, floor_z + 0.004), grid_mat)
        _add_box(bpy, f"GridY_{idx}", (0.012, 5.6, 0.008), (coord, 0.0, floor_z + 0.004), grid_mat)

    world = bpy.context.scene.world or bpy.data.worlds.new("TechWorld")
    bpy.context.scene.world = world
    bg_rgb = _STYLE_WORLD_COLOR.get(style, _STYLE_WORLD_COLOR["dark_tech_studio"])
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = _rgba(bg_rgb)
        bg.inputs["Strength"].default_value = 0.45 if is_lab else 0.30

    _create_area_light(bpy, "KeyLight", (-3.8, -4.2, 4.6), (0.0, 0.0, 0.0), energy=360.0 if is_lab else 290.0, color=(0.96, 0.98, 1.0), size=3.4, size_y=2.4)
    _create_area_light(bpy, "FillLight", (4.2, -3.1, 2.2), (0.0, 0.0, 0.0), energy=150.0 if is_lab else 115.0, color=(0.74, 0.89, 1.0), size=3.2, size_y=2.2)
    _create_area_light(bpy, "RimLight", (2.2, 4.2, 3.6), (0.0, 0.0, 0.0), energy=260.0, color=(0.24, 0.88, 0.96) if not is_lab else (1.0, 0.92, 0.82), size=2.6, size_y=1.2)
    # Keep floor softly visible in Workbench too (flat disc has no shadow-volume streak artifacts)
    floor_obj.hide_render = False


def _setup_hero_camera(bpy: Any, lens_mm: float = 46.0, target_loc=(0.0, 0.0, 0.0)) -> Tuple[Any, Any]:
    from worker.blender3d.assets.studio import setup_camera_rig

    return setup_camera_rig(bpy, name="TechClipCam", lens_mm=lens_mm, target_loc=target_loc)


# ---------------------------------------------------------------------------
# 8 Seamless Looping Procedural Tech Cutaway Builders
# ---------------------------------------------------------------------------

def _build_gpu_vram_stack(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "dark_tech_studio", mats, floor_z=-0.95)
    # Substrate & silicon interposer
    _add_box(bpy, "PackageSubstrate", (4.2, 2.7, 0.16), (0.0, 0.0, -0.46), mats["slate_dark"], bevel=0.03)
    _add_box(bpy, "SiliconInterposer", (3.7, 2.2, 0.09), (0.0, 0.0, -0.32), mats["slate_mid"], bevel=0.02)

    # Ribbed GPU compute die (left)
    _add_box(bpy, "GpuComputeDie", (1.65, 1.65, 0.22), (-0.78, 0.0, -0.14), mats["steel"], bevel=0.025)
    _add_box(bpy, "GpuCoreWindow", (1.18, 1.18, 0.06), (-0.78, 0.0, 0.0), mats["slate_dark"], bevel=0.01)
    core_mats = []
    for ix in range(3):
        for iy in range(3):
            cm = _make_mat(bpy, f"gpu_core_{ix}_{iy}", (0.08, 0.72, 0.80, 1.0), metallic=0.4, roughness=0.22, emission_rgb=(0.06, 0.85, 0.90), emission_strength=0.6)
            _add_box(bpy, f"GpuTile_{ix}_{iy}", (0.31, 0.31, 0.07), (-1.12 + ix * 0.34, -0.34 + iy * 0.34, 0.04), cm, bevel=0.01)
            core_mats.append((cm, ix * 0.7 + iy * 0.5))

    # HBM3E vertical DRAM die stack (right cutaway)
    base_die_z = -0.18
    stack_layers = []
    layer_mats = []
    for i in range(6):
        lm = _make_mat(bpy, f"hbm_die_{i}", (0.18, 0.24, 0.34, 1.0), metallic=0.62, roughness=0.22, emission_rgb=(0.08, 0.84, 0.86), emission_strength=0.35)
        die = _add_box(bpy, f"HbmLayer_{i}", (1.36, 1.56, 0.10), (0.94, 0.0, base_die_z + i * 0.20), lm, bevel=0.016)
        stack_layers.append((die, base_die_z + i * 0.20))
        layer_mats.append(lm)
        # Gold micro-bump solder grid between layers
        if i < 5:
            for bx in (-0.42, 0.0, 0.42):
                for by in (-0.48, 0.0, 0.48):
                    _add_sphere(bpy, f"Bump_{i}_{bx}_{by}", 0.032, (0.94 + bx, by, base_die_z + i * 0.20 + 0.10), mats["copper"], u_seg=10, v_seg=8)

    # Vertical TSV copper bus pillars linking interposer -> top die
    tsv_pulses = []
    for idx in range(5):
        y = -0.56 + idx * 0.28
        _add_cylinder(bpy, f"TsvPillar_{idx}", 0.032, 1.18, (0.26, y, 0.36), mats["copper"], segments=12)
        pulse = _add_sphere(bpy, f"TsvPulse_{idx}", 0.068, (0.26, y, 0.0), mats["amber"], u_seg=12, v_seg=10)
        tsv_pulses.append((pulse, y, idx / 5.0))

    # Cutaway horizontal bus traces connecting GPU <-> HBM stack
    bus_packets = []
    for idx in range(6):
        y = -0.58 + idx * 0.23
        _add_box(bpy, f"BusTrace_{idx}", (0.76, 0.035, 0.025), (0.12, y, -0.25), mats["chrome"])
        pkt = _add_box(bpy, f"BusPkt_{idx}", (0.14, 0.055, 0.048), (0.12, y, -0.22), mats["teal"], bevel=0.01)
        bus_packets.append((pkt, y, idx / 6.0))

    # Translucent lifted heat-spreader hood for unmistakable cutaway silhouette
    _add_box(bpy, "HeatSpreaderGlass", (1.62, 1.80, 0.06), (0.94, 0.0, 1.24), mats["glass"], bevel=0.015)
    # Front VRAM capacity meter bars
    bar_objs = []
    for i in range(6):
        bm_mat = _make_mat(bpy, f"vram_bar_{i}", (0.08, 0.80, 0.82, 1.0), metallic=0.25, roughness=0.22, emission_rgb=(0.08, 0.86, 0.82), emission_strength=0.6)
        b_obj = _add_box(bpy, f"VramBar_{i}", (0.16, 0.06, 0.24), (0.34 + i * 0.24, -1.16, -0.24), bm_mat, bevel=0.01)
        bar_objs.append((b_obj, bm_mat, i))

    cam, _ = _setup_hero_camera(bpy, lens_mm=48.0, target_loc=(0.05, 0.0, 0.28))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=5.65, elevation_z=2.35, base_azimuth_rad=-0.52, sway_azimuth_rad=0.20, bob_amp=0.12)
        phase = frame_idx / float(FRAME_COUNT)
        for i, (die, z0) in enumerate(stack_layers):
            lift = 0.065 * periodic_pulse(frame_idx, cycles=1, phase_offset=-i * 0.85, sharpness=2.2)
            die.location.z = z0 + lift
            _set_glow(layer_mats[i], (0.20, 0.26, 0.36), (0.06, 0.86, 0.88), periodic_pulse(frame_idx, cycles=2, phase_offset=-i * 0.72, sharpness=4.0), max_emission=2.4)
        for cm, off in core_mats:
            _set_glow(cm, (0.12, 0.28, 0.38), (0.08, 0.90, 0.96), periodic_pulse(frame_idx, cycles=2, phase_offset=off, sharpness=3.5), max_emission=2.6)
        for pulse, y, off in tsv_pulses:
            u = (phase * 2.0 + off) % 1.0
            pulse.location = (0.26, y, -0.18 + u * 1.12)
        for pkt, y, off in bus_packets:
            u = (phase * 3.0 + off) % 1.0
            pkt.location = (-0.18 + u * 0.62, y, -0.22)
        for b_obj, bm_mat, idx in bar_objs:
            p_val = periodic_pulse(frame_idx, cycles=2, phase_offset=-idx * 0.55, sharpness=2.0)
            b_obj.scale.z = 0.45 + 0.95 * p_val
            _set_glow(bm_mat, (0.06, 0.42, 0.48), (0.12, 0.95, 0.72), p_val, max_emission=2.2)

    return update


def _build_server_rack_pulse(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "dark_tech_studio", mats, floor_z=-1.65)
    # 4 vertical steel corner posts + top/bottom caps
    for sx in (-1.05, 1.05):
        for sy in (-0.72, 0.72):
            _add_box(bpy, f"RackPost_{sx}_{sy}", (0.11, 0.11, 3.15), (sx, sy, -0.05), mats["steel"], bevel=0.015)
    _add_box(bpy, "RackBase", (2.28, 1.62, 0.14), (0.0, 0.0, -1.56), mats["slate_dark"], bevel=0.025)
    _add_box(bpy, "RackCap", (2.28, 1.62, 0.12), (0.0, 0.0, 1.48), mats["slate_dark"], bevel=0.025)
    _add_box(bpy, "RackBackWall", (2.06, 0.06, 2.94), (0.0, 0.70, -0.05), mats["slate_mid"], bevel=0.01)

    # 8 staggered cutaway blade servers + pulsing telemetry LED bars
    blades = []
    for i in range(8):
        z = -1.24 + i * 0.35
        stagger = -0.18 if i in (2, 5) else (-0.06 if i in (1, 4, 6) else 0.0)
        b_obj = _add_box(bpy, f"Blade_{i}", (1.92, 1.24, 0.25), (0.0, stagger, z), mats["slate_mid"] if i % 2 == 0 else mats["slate_dark"], bevel=0.018)
        # Front intake grille slats
        for gx in (-0.64, -0.32, 0.0, 0.32):
            _add_box(bpy, f"Vent_{i}_{gx}", (0.22, 0.04, 0.13), (gx, stagger - 0.62, z), mats["chrome"], bevel=0.004)
        led_mat = _make_mat(bpy, f"rack_led_{i}", (0.06, 0.78, 0.82, 1.0), metallic=0.2, roughness=0.2, emission_rgb=(0.06, 0.88, 0.90), emission_strength=0.9)
        led = _add_box(bpy, f"BladeLed_{i}", (0.28, 0.05, 0.055), (0.72, stagger - 0.62, z + 0.04), led_mat, bevel=0.008)
        blades.append((b_obj, led, led_mat, stagger, z, i))

    # Dual top/side cooling fan rotors (exact integer rotations per 96f)
    fans = []
    for idx, x in enumerate((-0.56, 0.56)):
        _add_torus(bpy, f"FanShroud_{idx}", 0.34, 0.032, (x, 0.0, 1.56), mats["steel"], major_seg=32, minor_seg=10)
        hub = _add_cylinder(bpy, f"FanHub_{idx}", 0.09, 0.08, (x, 0.0, 1.56), mats["copper"], segments=18)
        blades_grp = [hub]
        for b in range(5):
            ang = 2.0 * math.pi * b / 5.0
            fb = _add_box(bpy, f"FanBlade_{idx}_{b}", (0.26, 0.075, 0.02), (math.cos(ang) * 0.18, math.sin(ang) * 0.18, 0.0), mats["chrome"], rot=(0.35, 0.0, ang))
            fb.parent = hub
            blades_grp.append(fb)
        fans.append((hub, 1 if idx == 0 else -1))

    # Vertical optical fiber trunk on right side + glowing pulse rings
    _add_cylinder(bpy, "FiberTrunk", 0.065, 2.95, (1.30, -0.18, -0.05), mats["teal"], segments=18)
    trunk_rings = []
    for r_i in range(4):
        ring = _add_torus(bpy, f"FiberPulse_{r_i}", 0.11, 0.024, (1.30, -0.18, -1.2), mats["amber"], major_seg=24, minor_seg=8)
        trunk_rings.append((ring, r_i / 4.0))

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.05, 0.0, 0.0))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.4, elevation_z=1.55, base_azimuth_rad=-0.56, sway_azimuth_rad=0.22, bob_amp=0.14)
        theta = loop_phase(frame_idx)
        phase = frame_idx / float(FRAME_COUNT)
        for b_obj, led, led_mat, stagger, z, i in blades:
            slide = -0.12 * periodic_pulse(frame_idx, cycles=1, phase_offset=-i * 0.65, sharpness=2.5) if i in (2, 5) else 0.0
            b_obj.location.y = stagger + slide
            led.location.y = stagger + slide - 0.62
            p_val = periodic_pulse(frame_idx, cycles=2, phase_offset=-i * 0.78, sharpness=3.5)
            glow = (0.98, 0.68, 0.14) if i == 5 else (0.06, 0.90, 0.88)
            _set_glow(led_mat, (0.10, 0.25, 0.32), glow, p_val, max_emission=3.0)
        for hub, sign in fans:
            hub.rotation_euler.z = sign * theta * 3.0
        for ring, off in trunk_rings:
            u = (phase * 2.0 + off) % 1.0
            ring.location.z = -1.40 + u * 2.75

    return update


def _build_api_packet_flow(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "clean_lab", mats, floor_z=-1.05)
    # Central hexagonal API Gateway hub
    _add_cylinder(bpy, "GatewayPlinth", 0.86, 0.18, (0.0, 0.0, -0.52), mats["slate_dark"], segments=6)
    gateway_core = _add_cylinder(bpy, "GatewayCore", 0.68, 0.86, (0.0, 0.0, 0.05), mats["slate_mid"], segments=6)
    ring_outer = _add_torus(bpy, "GatewayHaloOuter", 0.98, 0.042, (0.0, 0.0, 0.08), mats["teal"], major_seg=48, minor_seg=10)
    ring_inner = _add_torus(bpy, "GatewayHaloInner", 0.82, 0.028, (0.0, 0.0, 0.48), mats["amber"], major_seg=40, minor_seg=8)
    _add_sphere(bpy, "GatewayBeacon", 0.22, (0.0, 0.0, 0.72), mats["emerald"], u_seg=18, v_seg=12)

    # 3 left client endpoints + 3 right microservice cubes
    routes: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]] = []
    client_ys = (-1.15, 0.0, 1.15)
    for idx, cy in enumerate(client_ys):
        _add_box(bpy, f"ClientNode_{idx}", (0.58, 0.58, 0.52), (-2.65, cy, 0.02), mats["steel"], bevel=0.05)
        _add_box(bpy, f"ClientTop_{idx}", (0.40, 0.40, 0.08), (-2.65, cy, 0.30), mats["indigo"], bevel=0.015)
        p0, p1, p2, p3 = (-2.34, cy, 0.05), (-1.45, cy * 0.9, 0.52 - idx * 0.12), (-1.10, cy * 0.25, 0.18), (-0.65, cy * 0.18, 0.05)
        routes.append((p0, p1, p2, p3))
        pts = [eval_cubic_bezier(p0, p1, p2, p3, k / 20.0) for k in range(21)]
        _add_tube_points(bpy, f"InTube_{idx}", pts, 0.042, mats["glass"], sides=10)

    svc_mats = [mats["emerald"], mats["teal"], mats["copper"]]
    for idx, sy in enumerate(client_ys):
        _add_box(bpy, f"ServiceNode_{idx}", (0.64, 0.64, 0.62), (2.68, sy, 0.05), mats["slate_mid"], bevel=0.05)
        _add_box(bpy, f"ServiceCap_{idx}", (0.46, 0.46, 0.10), (2.68, sy, 0.38), svc_mats[idx], bevel=0.02)
        p0, p1, p2, p3 = (0.65, sy * 0.18, 0.05), (1.18, sy * 0.32, 0.45 - idx * 0.10), (1.58, sy * 0.92, -0.08), (2.34, sy, 0.05)
        routes.append((p0, p1, p2, p3))
        pts = [eval_cubic_bezier(p0, p1, p2, p3, k / 20.0) for k in range(21)]
        _add_tube_points(bpy, f"OutTube_{idx}", pts, 0.042, mats["glass"], sides=10)

    # 18 glowing capsule data packets traveling seamlessly along Bezier routes
    packets = []
    for r_idx, bez in enumerate(routes):
        p_mat = mats["amber"] if r_idx < 3 else (mats["emerald"] if r_idx == 3 else (mats["teal"] if r_idx == 4 else mats["coral"]))
        for k in range(3):
            pkt = _add_sphere(bpy, f"Packet_{r_idx}_{k}", 0.088, bez[0], p_mat, u_seg=14, v_seg=10)
            packets.append((pkt, bez, k / 3.0 + (r_idx % 3) * 0.11))

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.0, 0.0, 0.12))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.4, elevation_z=2.45, base_azimuth_rad=-0.28, sway_azimuth_rad=0.22, bob_amp=0.14)
        theta = loop_phase(frame_idx)
        phase = frame_idx / float(FRAME_COUNT)
        gateway_core.rotation_euler.z = theta
        ring_outer.rotation_euler = (0.35 * math.sin(theta), 0.25 * math.cos(theta), theta)
        ring_inner.rotation_euler = (0.0, 0.0, -theta * 2.0)
        for pkt, bez, off in packets:
            u = (phase * 2.0 + off) % 1.0
            pkt.location = eval_cubic_bezier(bez[0], bez[1], bez[2], bez[3], u)
            s = 0.78 + 0.35 * math.sin(math.pi * u)
            pkt.scale = (s, s, s)

    return update


def _build_database_cylinder(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "dark_tech_studio", mats, floor_z=-1.35)
    # Cutaway cylindrical outer casing open ~140 degrees toward front camera (-Y)
    _add_arc_shell(bpy, "DbShellOuter", 1.38, 1.56, 2.35, -0.32, 3.46, (0.0, 0.0, 0.0), mats["slate_dark"], segments=40)
    _add_arc_shell(bpy, "DbTrimTop", 1.36, 1.62, 0.14, -0.34, 3.48, (0.0, 0.0, 1.18), mats["steel"], segments=40)
    _add_arc_shell(bpy, "DbTrimBot", 1.36, 1.62, 0.14, -0.34, 3.48, (0.0, 0.0, -1.18), mats["steel"], segments=40)
    # Cutaway vertical beveled edge highlight bars
    for ang in (-0.32, 3.46):
        _add_box(bpy, f"CutEdge_{ang:.2f}", (0.08, 0.20, 2.35), (1.47 * math.cos(ang), 1.47 * math.sin(ang), 0.0), mats["copper"], rot=(0.0, 0.0, ang))
    # Central spindle
    _add_cylinder(bpy, "DbSpindle", 0.22, 2.48, (0.0, 0.0, 0.0), mats["chrome"], segments=28)

    # 4 rotating indexed platters + glowing sector rings
    platters = []
    platter_mats = []
    for i in range(4):
        z = -0.78 + i * 0.52
        pl = _add_cylinder(bpy, f"Platter_{i}", 1.24, 0.10, (0.0, 0.0, z), mats["steel"] if i % 2 == 0 else mats["slate_mid"], segments=48)
        rm = _make_mat(bpy, f"db_ring_{i}", (0.08, 0.72, 0.80, 1.0), metallic=0.35, roughness=0.2, emission_rgb=(0.08, 0.88, 0.84), emission_strength=0.6)
        ring = _add_torus(bpy, f"SectorRing_{i}", 0.96, 0.036, (0.0, 0.0, z + 0.068), rm, major_seg=48, minor_seg=10)
        # Index wedge marker rotating cleanly with platter
        notch = _add_box(bpy, f"SectorNotch_{i}", (0.42, 0.10, 0.08), (0.62, 0.0, 0.07), mats["amber"], bevel=0.01)
        notch.parent = pl
        platters.append((pl, ring, i))
        platter_mats.append(rm)

    # Sweeping actuator read/write arm
    arm_pivot = _add_cylinder(bpy, "ActuatorPivot", 0.16, 2.30, (1.58, -1.05, 0.0), mats["copper"], segments=22)
    arm_blades = []
    for i in range(4):
        z = -0.78 + i * 0.52 + 0.12
        blade = _add_box(bpy, f"ActuatorArm_{i}", (1.18, 0.12, 0.045), (-0.58, 0.0, z), mats["chrome"], bevel=0.008)
        blade.parent = arm_pivot
        tip = _add_sphere(bpy, f"ReadHead_{i}", 0.065, (-0.58, 0.0, 0.0), mats["emerald"], u_seg=12, v_seg=8)
        tip.parent = blade
        arm_blades.append(blade)

    # 3 vertical shard index pillars orbiting rear
    shard_pulses = []
    for i in range(3):
        ang = 0.7 + i * 0.85
        px, py = 1.92 * math.cos(ang), 1.92 * math.sin(ang)
        _add_cylinder(bpy, f"ShardPillar_{i}", 0.12, 2.0, (px, py, -0.15), mats["slate_mid"], segments=16)
        cap = _add_sphere(bpy, f"ShardBeacon_{i}", 0.13, (px, py, 0.92), mats["teal"], u_seg=14, v_seg=10)
        shard_pulses.append((cap, i))

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.0, 0.0, 0.0))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.1, elevation_z=2.1, base_azimuth_rad=-0.26, sway_azimuth_rad=0.24, bob_amp=0.14)
        theta = loop_phase(frame_idx)
        for pl, _ring, i in platters:
            pl.rotation_euler.z = theta * (1 if i % 2 == 0 else 2)
            _set_glow(platter_mats[i], (0.08, 0.34, 0.44), (0.08, 0.94, 0.78), periodic_pulse(frame_idx, cycles=2, phase_offset=-i * 1.1, sharpness=3.2), max_emission=2.4)
        arm_pivot.rotation_euler.z = -0.59 + 0.26 * math.sin(theta * 2.0)
        for cap, i in shard_pulses:
            s = 0.85 + 0.30 * periodic_pulse(frame_idx, cycles=2, phase_offset=-i * 1.3, sharpness=3.0)
            cap.scale = (s, s, s)

    return update


def _build_neural_node_graph(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "dark_tech_studio", mats, floor_z=-1.35)
    layers_x = (-2.35, 0.0, 2.35)
    layer_layouts = [
        [(-0.9, -0.55), (-0.9, 0.55), (0.9, -0.55), (0.9, 0.55)],
        [(-1.25, 0.0), (-0.55, -0.95), (-0.55, 0.95), (0.55, -0.95), (0.55, 0.95), (1.25, 0.0)],
        [(-0.85, -0.5), (-0.85, 0.5), (0.85, -0.5), (0.85, 0.5)],
    ]
    layer_mats = [mats["indigo"], mats["teal"], mats["emerald"]]
    nodes: List[List[Tuple[Any, Tuple[float, float, float]]]] = []

    for l_idx, coords in enumerate(layer_layouts):
        grp = []
        for n_idx, (ny, nz) in enumerate(coords):
            pos = (layers_x[l_idx], ny * 0.85, nz * 0.85 + 0.15)
            sp = _add_sphere(bpy, f"Neuron_{l_idx}_{n_idx}", 0.24, pos, layer_mats[l_idx], u_seg=20, v_seg=14)
            collar = _add_torus(bpy, f"NeuronCollar_{l_idx}_{n_idx}", 0.30, 0.025, (0.0, 0.0, 0.0), mats["steel"], major_seg=28, minor_seg=8, rot=(0.0, math.pi * 0.5, 0.0))
            collar.parent = sp
            grp.append((sp, pos))
        nodes.append(grp)

    # Synaptic cylinder connections & traveling activation pulses
    pulses = []
    link_counter = 0
    for l_idx in range(2):
        for i_idx, (_, p0) in enumerate(nodes[l_idx]):
            for j_idx, (_, p1) in enumerate(nodes[l_idx + 1]):
                if (i_idx + j_idx) % 2 == 0 or l_idx == 1 and i_idx in (0, 5) and j_idx in (0, 3):
                    _add_link_rod(bpy, f"Synapse_{link_counter}", p0, p1, 0.024, mats["slate_mid"], sides=8)
                    pm = mats["amber"] if link_counter % 3 == 0 else mats["teal"]
                    orb = _add_sphere(bpy, f"Signal_{link_counter}", 0.068, p0, pm, u_seg=10, v_seg=8)
                    pulses.append((orb, p0, p1, (link_counter * 0.19) % 1.0, l_idx))
                    link_counter += 1

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.0, 0.0, 0.12))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.4, elevation_z=1.55, base_azimuth_rad=-0.34, sway_azimuth_rad=0.28, bob_amp=0.16)
        phase = frame_idx / float(FRAME_COUNT)
        for l_idx, grp in enumerate(nodes):
            for n_idx, (sp, pos) in enumerate(grp):
                pulse = periodic_pulse(frame_idx, cycles=2, phase_offset=-(l_idx * 1.15 + n_idx * 0.4), sharpness=3.5)
                s = 0.90 + 0.24 * pulse
                sp.scale = (s, s, s)
                sp.location.z = pos[2] + 0.06 * math.sin(loop_phase(frame_idx) + l_idx + n_idx * 0.8)
        for orb, p0, p1, off, l_idx in pulses:
            u = (phase * 2.0 + off + l_idx * 0.35) % 1.0
            orb.location = (
                p0[0] + (p1[0] - p0[0]) * u,
                p0[1] + (p1[1] - p0[1]) * u,
                p0[2] + (p1[2] - p0[2]) * u,
            )

    return update


def _build_container_cluster(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "clean_lab", mats, floor_z=-1.05)
    host_xs = (-1.95, 0.0, 1.95)
    pod_palette = [mats["teal"], mats["copper"], mats["steel"], mats["indigo"]]
    pods = []
    beacons = []
    for h_idx, hx in enumerate(host_xs):
        _add_box(bpy, f"HostDeck_{h_idx}", (1.58, 2.15, 0.22), (hx, 0.0, -0.45), mats["slate_dark"], bevel=0.03)
        _add_box(bpy, f"HostPlate_{h_idx}", (1.42, 1.98, 0.06), (hx, 0.0, -0.31), mats["slate_mid"], bevel=0.015)
        for px_i, ox in enumerate((-0.36, 0.36)):
            for py_i, oy in enumerate((-0.46, 0.46)):
                pz = 0.06 + (0.28 if (h_idx + px_i + py_i) % 3 == 0 else 0.0)
                pm = pod_palette[(h_idx + px_i + py_i * 2) % len(pod_palette)]
                pod = _add_box(bpy, f"Pod_{h_idx}_{px_i}_{py_i}", (0.56, 0.56, 0.46), (hx + ox, oy, pz), pm, bevel=0.045)
                bc = _add_sphere(bpy, f"PodBeacon_{h_idx}_{px_i}_{py_i}", 0.07, (hx + ox, oy, pz + 0.30), mats["emerald"], u_seg=10, v_seg=8)
                pods.append((pod, hx + ox, oy, pz, h_idx * 0.9 + px_i * 0.7 + py_i * 0.5))
                beacons.append((bc, hx + ox, oy, pz + 0.30, h_idx * 0.9 + px_i * 0.7 + py_i * 0.5))

    # Service-mesh backbone bars connecting hosts
    _add_box(bpy, "MeshBackboneA", (3.95, 0.08, 0.06), (0.0, -0.92, -0.24), mats["teal"], bevel=0.01)
    _add_box(bpy, "MeshBackboneB", (3.95, 0.08, 0.06), (0.0, 0.92, -0.24), mats["teal"], bevel=0.01)

    # Overhead load-balancer halo + orbiting health beacons
    lb_hub = _add_torus(bpy, "LoadBalancerHalo", 1.35, 0.045, (0.0, 0.0, 1.32), mats["amber"], major_seg=56, minor_seg=10)
    orbiters = []
    for k in range(3):
        orb = _add_sphere(bpy, f"MeshOrb_{k}", 0.11, (0.0, 0.0, 1.32), mats["emerald"], u_seg=14, v_seg=10)
        orbiters.append((orb, k * (2.0 * math.pi / 3.0)))

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.0, 0.0, 0.25))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.6, elevation_z=2.65, base_azimuth_rad=-0.46, sway_azimuth_rad=0.20, bob_amp=0.14)
        theta = loop_phase(frame_idx)
        for pod, px, oy, pz, off in pods:
            pod.location.z = pz + 0.10 * math.sin(theta + off)
        for bc, px, oy, pz, off in beacons:
            bc.location.z = pz + 0.10 * math.sin(theta + off)
            s = 0.8 + 0.45 * periodic_pulse(frame_idx, cycles=2, phase_offset=off, sharpness=3.0)
            bc.scale = (s, s, s)
        lb_hub.rotation_euler = (0.10 * math.sin(theta), 0.10 * math.cos(theta), theta)
        for orb, ang0 in orbiters:
            ang = theta + ang0
            orb.location = (1.35 * math.cos(ang), 1.35 * math.sin(ang), 1.32 + 0.08 * math.sin(theta * 2.0 + ang0))

    return update


def _build_cache_hit_miss(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "clean_lab", mats, floor_z=-1.05)
    # Fast foreground L1/Redis hit ring buffer (left)
    _add_cylinder(bpy, "CacheBase", 1.15, 0.20, (-1.45, -0.15, -0.45), mats["slate_dark"], segments=40)
    fast_ring = _add_torus(bpy, "FastCacheRing", 0.92, 0.11, (-1.45, -0.15, 0.08), mats["teal"], major_seg=56, minor_seg=14)
    _add_torus(bpy, "FastCacheInner", 0.62, 0.04, (-1.45, -0.15, 0.18), mats["emerald"], major_seg=44, minor_seg=10)
    # Slow cold-storage vault tower (right)
    _add_box(bpy, "ColdVaultBase", (1.38, 1.38, 1.75), (1.88, 0.25, 0.25), mats["slate_dark"], bevel=0.05)
    _add_box(bpy, "ColdVaultCap", (1.46, 1.46, 0.16), (1.88, 0.25, 1.16), mats["copper"], bevel=0.03)
    for lvl in range(3):
        _add_box(bpy, f"VaultBay_{lvl}", (1.10, 0.10, 0.24), (1.88, -0.46, -0.18 + lvl * 0.42), mats["copper"], bevel=0.015)

    # Central splitter gate with oscillating lever
    _add_box(bpy, "SplitterBase", (0.58, 0.62, 0.52), (0.18, -0.15, -0.18), mats["steel"], bevel=0.03)
    gate_lever = _add_box(bpy, "SplitterGate", (0.72, 0.14, 0.14), (0.18, -0.15, 0.26), mats["amber"], bevel=0.02)

    # Serpentine long miss path connecting splitter -> cold vault -> back
    miss_pts = [
        (0.18, -0.15, 0.12),
        (0.72, -1.02, 0.12),
        (1.30, -1.10, 0.12),
        (1.88, -0.60, 0.28),
        (1.88, 0.25, 1.32),
        (1.18, 0.85, 0.88),
        (0.65, 0.35, 0.35),
        (0.18, -0.15, 0.12),
    ]
    _add_tube_points(bpy, "MissLoopTube", miss_pts, 0.04, mats["glass"], sides=10)

    # 6 fast cache-hit packets (3 full laps per 96f!)
    fast_pkts = []
    for k in range(6):
        pkt = _add_sphere(bpy, f"HitPkt_{k}", 0.10, (-1.45, -0.15, 0.08), mats["emerald"], u_seg=14, v_seg=10)
        fast_pkts.append((pkt, k / 6.0))

    # 3 slow miss packets (1 full lap per 96f!)
    slow_pkts = []
    for k in range(3):
        pkt = _add_sphere(bpy, f"MissPkt_{k}", 0.105, miss_pts[0], mats["coral"], u_seg=14, v_seg=10)
        slow_pkts.append((pkt, k / 3.0))

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.18, 0.0, 0.24))

    def _sample_polyline(pts: Sequence[Tuple[float, float, float]], u: float) -> Tuple[float, float, float]:
        segs = len(pts) - 1
        scaled = (u % 1.0) * segs
        idx = min(segs - 1, int(scaled))
        t = scaled - idx
        a, b = pts[idx], pts[idx + 1]
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.4, elevation_z=2.55, base_azimuth_rad=-0.28, sway_azimuth_rad=0.22, bob_amp=0.14)
        theta = loop_phase(frame_idx)
        phase = frame_idx / float(FRAME_COUNT)
        fast_ring.rotation_euler.z = theta * 2.0
        gate_lever.rotation_euler.z = 0.55 * math.sin(theta * 2.0)
        for pkt, off in fast_pkts:
            ang = 2.0 * math.pi * ((phase * 3.0 + off) % 1.0)
            pkt.location = (-1.45 + 0.92 * math.cos(ang), -0.15 + 0.92 * math.sin(ang), 0.16)
        for pkt, off in slow_pkts:
            pkt.location = _sample_polyline(miss_pts, phase + off)

    return update


def _build_context_window_belt(bpy: Any, mats: Dict[str, Any]) -> Callable[[int], None]:
    _add_studio_stage(bpy, "dark_tech_studio", mats, floor_z=-1.05)
    # Closed oval conveyor rails
    rail_pts_in = []
    rail_pts_out = []
    for k in range(65):
        (cx, cy, _), yaw = eval_stadium_track(k / 64.0, straight_len=3.4, arc_radius=0.85)
        nx, ny = -math.sin(yaw), math.cos(yaw)
        rail_pts_in.append((cx - nx * 0.24, cy - ny * 0.24, -0.05))
        rail_pts_out.append((cx + nx * 0.24, cy + ny * 0.24, -0.05))
    _add_tube_points(bpy, "BeltRailIn", rail_pts_in, 0.045, mats["steel"], sides=10)
    _add_tube_points(bpy, "BeltRailOut", rail_pts_out, 0.045, mats["steel"], sides=10)
    # Central structural deck
    _add_box(bpy, "BeltCorePlate", (3.35, 1.18, 0.24), (0.0, 0.0, -0.14), mats["slate_dark"], bevel=0.04)

    # 16 chamfered token blocks sliding seamlessly along the closed oval track
    tokens = []
    token_mats = []
    for i in range(16):
        tm = _make_mat(bpy, f"token_mat_{i}", (0.24, 0.29, 0.38, 1.0), metallic=0.45, roughness=0.25, emission_rgb=(0.08, 0.88, 0.84), emission_strength=0.2)
        obj = _add_box(bpy, f"Token_{i}", (0.34, 0.36, 0.36), (0.0, 0.0, 0.16), tm, bevel=0.032)
        tokens.append((obj, tm, i))
        token_mats.append(tm)

    # Active sliding context-window arch gantry over the front center segment
    for px in (-1.05, 1.05):
        _add_box(bpy, f"GantryLeg_{px}", (0.14, 0.90, 1.08), (px, -0.85, 0.42), mats["slate_mid"], bevel=0.02)
    _add_box(bpy, "GantryTopBar", (2.28, 0.86, 0.14), (0.0, -0.85, 0.94), mats["teal"], bevel=0.025)
    _add_box(bpy, "GantryGlass", (1.96, 0.82, 0.72), (0.0, -0.85, 0.48), mats["glass"], bevel=0.015)

    cam, _ = _setup_hero_camera(bpy, lens_mm=46.0, target_loc=(0.0, -0.15, 0.22))

    def update(frame_idx: int) -> None:
        cam.location = periodic_orbit_pos(frame_idx, radius=6.4, elevation_z=2.25, base_azimuth_rad=-0.22, sway_azimuth_rad=0.22, bob_amp=0.14)
        phase = frame_idx / float(FRAME_COUNT)
        for obj, tm, i in tokens:
            # Advance by exactly 2 slots over 96 frames -> mathematically seamless wrap!
            u = (i / 16.0 + phase * (2.0 / 16.0)) % 1.0
            (cx, cy, _), yaw = eval_stadium_track(u, straight_len=3.4, arc_radius=0.85)
            in_window = (cy < -0.5) and (abs(cx) < 0.98)
            glow_f = max(0.0, 1.0 - abs(cx) / 1.15) if cy < -0.4 else 0.0
            obj.location = (cx, cy, 0.18 + 0.14 * glow_f)
            obj.rotation_euler = (0.0, 0.0, yaw)
            obj.scale = (1.0, 1.0, 1.0 + 0.35 * glow_f)
            if in_window:
                _set_glow(tm, (0.12, 0.56, 0.62), (0.14, 0.96, 0.78), 0.55 + 0.45 * glow_f, max_emission=2.4)
            else:
                _set_glow(tm, (0.24, 0.29, 0.38), (0.95, 0.58, 0.14), 0.10 if cy > 0.3 else 0.22, max_emission=0.8)

    return update


_BUILDERS: Dict[str, Callable[[Any, Dict[str, Any]], Callable[[int], None]]] = {
    "gpu_vram_stack": _build_gpu_vram_stack,
    "server_rack_pulse": _build_server_rack_pulse,
    "api_packet_flow": _build_api_packet_flow,
    "database_cylinder": _build_database_cylinder,
    "neural_node_graph": _build_neural_node_graph,
    "container_cluster": _build_container_cluster,
    "cache_hit_miss": _build_cache_hit_miss,
    "context_window_belt": _build_context_window_belt,
}


def _configure_blender_render(bpy: Any, clip_id: str, engine: str, samples: int, res_scale: float) -> str:
    scene = bpy.context.scene
    style = CLIP_CATALOG[clip_id]["style"]
    eng = "CYCLES" if engine.lower() == "cycles" else "BLENDER_WORKBENCH"
    scene.render.engine = eng
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = int(round(max(0.25, min(1.0, res_scale)) * 100))
    scene.render.fps = FPS
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.render.use_motion_blur = False
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "AUTO"

    if eng == "BLENDER_WORKBENCH":
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_cavity = True
        scene.display.shading.cavity_type = "BOTH"
        scene.display.shading.cavity_ridge_factor = 1.35
        scene.display.shading.cavity_valley_factor = 0.95
        scene.display.shading.show_object_outline = True
        scene.display.shading.object_outline_color = (0.04, 0.06, 0.09)
        scene.display.shading.show_shadows = True
        scene.display.shading.shadow_intensity = 0.22
        scene.display.shading.show_specular_highlight = True
        scene.display.shading.background_type = "WORLD"
        scene.display.render_aa = "8"
        world = scene.world or bpy.data.worlds.new("WorkbenchWorld")
        scene.world = world
        world.use_nodes = False
        world.color = _STYLE_WORLD_COLOR.get(style, _STYLE_WORLD_COLOR["dark_tech_studio"])
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.exposure = 0.0
    else:
        try:
            scene.view_settings.view_transform = "AgX"
        except Exception:
            try:
                scene.view_settings.view_transform = "Filmic"
            except Exception:
                pass
        scene.view_settings.exposure = 0.0
        scene.cycles.samples = max(4, min(256, int(samples)))
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.04
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 4
        scene.cycles.transparent_max_bounces = 4
        scene.cycles.caustics_reflective = False
        scene.cycles.caustics_refractive = False
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            gpu_enabled = False
            for backend in ("OPTIX", "CUDA"):
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    devs = [d for d in prefs.devices if d.type == backend]
                    if devs:
                        for d in prefs.devices:
                            d.use = (d.type == backend)
                        scene.cycles.device = "GPU"
                        gpu_enabled = True
                        break
                except Exception:
                    continue
            if not gpu_enabled:
                scene.cycles.device = "CPU"
        except Exception:
            scene.cycles.device = "CPU"
        try:
            scene.cycles.use_denoising = (scene.cycles.device == "GPU")
        except Exception:
            scene.cycles.use_denoising = False
    return eng


def _run_inside_blender(args: argparse.Namespace) -> int:
    import bpy

    repo_root = str(Path(__file__).resolve().parents[3])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    clip_id = args.clip_id
    if clip_id not in _BUILDERS:
        raise ValueError(f"Unknown clip_id: {clip_id!r}. Valid: {CLIP_IDS}")

    frames_dir = Path(args.frames_dir).resolve()
    frames_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = _build_tech_materials(bpy)
    update_fn = _BUILDERS[clip_id](bpy, mats)
    engine_used = _configure_blender_render(bpy, clip_id, args.engine, args.samples, args.res_scale)

    # Set world color cleanly after scene builder in Workbench mode
    if engine_used == "BLENDER_WORKBENCH":
        style = CLIP_CATALOG[clip_id]["style"]
        world = bpy.context.scene.world or bpy.data.worlds.new("WorkbenchWorld")
        bpy.context.scene.world = world
        world.use_nodes = False
        world.color = _STYLE_WORLD_COLOR.get(style, _STYLE_WORLD_COLOR["dark_tech_studio"])

    t0 = time.monotonic()
    for frame_idx in range(FRAME_COUNT):
        update_fn(frame_idx)
        bpy.context.view_layer.update()
        out_png = frames_dir / f"frame_{frame_idx:05d}.png"
        bpy.context.scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)

    elapsed = round(time.monotonic() - t0, 3)
    print(f"[tech_library] rendered clip={clip_id} engine={engine_used} frames={FRAME_COUNT} elapsed={elapsed:.2f}s", flush=True)
    return 0


def _encode_seamless_mp4(frames_dir: Path, out_mp4: Path, *, crf: int = DEFAULT_CRF) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(FPS),
        "-start_number",
        "0",
        "-i",
        str(frames_dir / "frame_%05d.png"),
        "-frames:v",
        str(FRAME_COUNT),
        "-an",
        "-vf",
        f"scale={WIDTH}:{HEIGHT}:flags=lanczos,setsar=1,format=yuv420p",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        str(int(crf)),
        "-fps_mode",
        "cfr",
        "-r",
        str(FPS),
        "-video_track_timescale",
        "12288",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0 or not out_mp4.is_file():
        raise RuntimeError(f"FFmpeg encode failed for {out_mp4.name}:\n{res.stderr[-1200:]}")
    return out_mp4


def render_clip(
    clip_id: str,
    out_dir: Path,
    *,
    engine: str = "workbench",
    samples: int = 32,
    res_scale: float = 1.0,
    crf: int = DEFAULT_CRF,
    blender_bin: Optional[str] = None,
    keep_frames: bool = False,
    timeout_sec: float = 900.0,
) -> Dict[str, Any]:
    """Render one procedural looping tech cutaway MP4 and write its metadata JSON."""
    if clip_id not in CLIP_CATALOG:
        raise ValueError(f"Unknown clip_id: {clip_id!r}. Valid: {CLIP_IDS}")

    from worker.blender3d.render_worker import detect_blender_binary, sanitize_subprocess_env

    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    frames_dir = out_root / f"_frames_{clip_id}"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    binary = detect_blender_binary(blender_bin)
    script_path = Path(__file__).resolve()
    cmd = [
        binary,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(script_path),
        "--",
        "--inside-blender",
        "--clip-id",
        clip_id,
        "--frames-dir",
        str(frames_dir),
        "--engine",
        engine,
        "--samples",
        str(int(samples)),
        "--res-scale",
        str(float(res_scale)),
    ]
    if engine.lower() == "workbench" and not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a", "-s", f"-screen 0 {WIDTH}x{HEIGHT}x24"] + cmd

    t0 = time.monotonic()
    res = subprocess.run(cmd, env=sanitize_subprocess_env(), timeout=timeout_sec)
    if res.returncode != 0:
        raise RuntimeError(f"Blender exited with code {res.returncode} while rendering {clip_id}")

    out_mp4 = out_root / f"{clip_id}.mp4"
    _encode_seamless_mp4(frames_dir, out_mp4, crf=crf)
    render_sec = round(time.monotonic() - t0, 2)

    if not keep_frames:
        shutil.rmtree(frames_dir, ignore_errors=True)

    spec = CLIP_CATALOG[clip_id]
    meta = {
        "clip_id": clip_id,
        "title": spec["title"],
        "style": spec["style"],
        "tags": list(spec["tags"]),
        "keywords": list(spec["keywords"]),
        "duration_sec": DURATION_SEC,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "width": WIDTH,
        "height": HEIGHT,
        "engine": engine.lower(),
        "crf": int(crf),
        "sha256": sha256_file(out_mp4),
        "size_bytes": int(out_mp4.stat().st_size),
        "render_sec": render_sec,
    }
    meta_path = out_root / f"{clip_id}.json"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[tech_library] DONE {clip_id}.mp4 ({meta['size_bytes']/1024:.1f} KB, sha256={meta['sha256'][:12]}..., {render_sec:.1f}s)", flush=True)
    return meta


def _parse_cli_args(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Procedural looping 3D tech cutaway clip library")
    parser.add_argument("--inside-blender", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--list", action="store_true", help="Print clip catalog JSON and exit")
    parser.add_argument("--manifest", action="store_true", help="Build clip_library_manifest.json in --out-dir")
    parser.add_argument("--clip-id", default="", help=f"Clip ID ({', '.join(CLIP_IDS)}, or 'all')")
    parser.add_argument("--out-dir", default="clip_out", help="Output directory for MP4/JSON files")
    parser.add_argument("--frames-dir", default="", help=argparse.SUPPRESS)
    parser.add_argument("--engine", choices=["workbench", "cycles"], default="workbench")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--res-scale", type=float, default=1.0)
    parser.add_argument("--crf", type=int, default=DEFAULT_CRF)
    parser.add_argument("--blender-bin", default=None)
    parser.add_argument("--keep-frames", action="store_true")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--release-tag", default=DEFAULT_RELEASE_TAG)
    parser.add_argument("--repo", default=DEFAULT_REPO)
    return parser.parse_args(list(argv))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_cli_args(sys.argv[1:] if argv is None else argv)
    if args.inside_blender:
        return _run_inside_blender(args)
    if args.list:
        print(json.dumps({"clip_ids": list(CLIP_IDS), "clips": [CLIP_CATALOG[c] for c in CLIP_IDS]}, indent=2))
        return 0
    if args.manifest:
        manifest = build_library_manifest(Path(args.out_dir), base_url=args.base_url, release_tag=args.release_tag, repo=args.repo)
        print(json.dumps({"clip_count": manifest["clip_count"], "manifest": str(Path(args.out_dir) / "clip_library_manifest.json")}))
        return 0
    if not args.clip_id:
        raise SystemExit("Provide --clip-id <id|all>, --list, or --manifest")
    targets = list(CLIP_IDS) if args.clip_id == "all" else [args.clip_id]
    for cid in targets:
        render_clip(
            cid,
            Path(args.out_dir),
            engine=args.engine,
            samples=args.samples,
            res_scale=args.res_scale,
            crf=args.crf,
            blender_bin=args.blender_bin,
            keep_frames=args.keep_frames,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
