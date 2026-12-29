"""Procedural PBR / studio material library (zero external textures, Blender 3.6/4.x safe)."""

from __future__ import annotations

from typing import Any, Dict, Tuple


def _set_bsdf_input(bsdf: Any, names: Tuple[str, ...], value: Any) -> bool:
    for name in names:
        sock = bsdf.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def _make_base_material(bpy: Any, name: str):
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _add_brushed_bump(nt: Any, bsdf: Any, scale: Tuple[float, float, float], strength: float, distance: float) -> None:
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-720, -200)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-520, -200)
    mapping.inputs["Scale"].default_value = scale
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-320, -200)
    noise.inputs["Scale"].default_value = 32.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-100, -200)
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def build_material_library(bpy: Any) -> Dict[str, Any]:
    """Create and return the full procedural studio PBR material dictionary."""
    mats: Dict[str, Any] = {}

    # 1. Brushed steel (spokes, rims, axle, crank arms, machined trim)
    m = _make_base_material(bpy, "mat_brushed_steel")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.76, 0.78, 0.81, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.94)
    _set_bsdf_input(bsdf, ("Roughness",), 0.24)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.55)
    _add_brushed_bump(m.node_tree, bsdf, (4.0, 40.0, 4.0), strength=0.05, distance=0.002)
    mats["brushed_steel"] = m

    # 2. Hardened chrome steel (ratchet ring sawtooth teeth, ball bearings)
    m = _make_base_material(bpy, "mat_hardened_chrome")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.86, 0.89, 0.93, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.98)
    _set_bsdf_input(bsdf, ("Roughness",), 0.14)
    _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.2)
    mats["hardened_chrome"] = m

    # 3. Anodized charcoal slate (hub shell, driver body, sprocket carrier)
    m = _make_base_material(bpy, "mat_anodized_slate")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.12, 0.14, 0.17, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.82)
    _set_bsdf_input(bsdf, ("Roughness",), 0.30)
    _add_brushed_bump(m.node_tree, bsdf, (18.0, 18.0, 18.0), strength=0.04, distance=0.001)
    mats["anodized_slate"] = m

    # 4. Warm burnished copper / brass gold (HERO locking pawls — instant visual hierarchy)
    m = _make_base_material(bpy, "mat_anodized_copper")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.90, 0.46, 0.14, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.90)
    _set_bsdf_input(bsdf, ("Roughness",), 0.22)
    _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.30)
    mats["anodized_copper"] = m

    # 5. Crisp anodized teal (spring blades, mechanical directional cues, lock accents)
    m = _make_base_material(bpy, "mat_anodized_teal")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.04, 0.62, 0.64, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.72)
    _set_bsdf_input(bsdf, ("Roughness",), 0.26)
    _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (0.04, 0.62, 0.64, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 0.22)
    mats["anodized_teal"] = m

    # 6. Warm coral accent (cutaway rim highlight & engagement/coast state cue)
    m = _make_base_material(bpy, "mat_accent_coral")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.88, 0.26, 0.18, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.35)
    _set_bsdf_input(bsdf, ("Roughness",), 0.28)
    _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (0.88, 0.26, 0.18, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 0.35)
    mats["accent_coral"] = m

    # 7. Matte emerald indicator (active torque lock state ring)
    m = _make_base_material(bpy, "mat_state_lock")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.07, 0.72, 0.44, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.20)
    _set_bsdf_input(bsdf, ("Roughness",), 0.32)
    _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (0.07, 0.72, 0.44, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 0.85)
    mats["state_lock"] = m

    # 8. Matte amber indicator (freewheel coasting / clicking state ring)
    m = _make_base_material(bpy, "mat_state_coast")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.95, 0.56, 0.10, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.20)
    _set_bsdf_input(bsdf, ("Roughness",), 0.32)
    _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (0.95, 0.56, 0.10, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 0.85)
    mats["state_coast"] = m

    # 9. Matte rubber (bicycle tires, grips, saddle)
    m = _make_base_material(bpy, "mat_matte_rubber")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.024, 0.026, 0.030, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.0)
    _set_bsdf_input(bsdf, ("Roughness",), 0.72)
    _add_brushed_bump(m.node_tree, bsdf, (40.0, 40.0, 40.0), strength=0.07, distance=0.002)
    mats["matte_rubber"] = m

    # 10. Satin enamel bicycle frame paint (rich deep slate-teal, high contrast on warm studio)
    m = _make_base_material(bpy, "mat_painted_frame")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.028, 0.175, 0.235, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.26)
    _set_bsdf_input(bsdf, ("Roughness",), 0.22)
    _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.85)
    _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.06)
    mats["painted_frame"] = m

    # 11. Chain / warm gunmetal
    m = _make_base_material(bpy, "mat_gunmetal")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.14, 0.16, 0.19, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.90)
    _set_bsdf_input(bsdf, ("Roughness",), 0.30)
    mats["gunmetal"] = m

    # 12. Cutaway frosted acrylic ghost cap
    m = _make_base_material(bpy, "mat_cutaway_glass")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.82, 0.91, 0.96, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.05)
    _set_bsdf_input(bsdf, ("Roughness",), 0.16)
    _set_bsdf_input(bsdf, ("Alpha",), 0.22)
    _set_bsdf_input(bsdf, ("Transmission Weight", "Transmission"), 0.65)
    if hasattr(m, "blend_method"):
        m.blend_method = "BLEND"
    if hasattr(m, "shadow_method"):
        m.shadow_method = "NONE"
    mats["cutaway_glass"] = m

    # 13. Warm minimalist explainer studio cyclorama (soft ivory-sand gradient feel)
    m = _make_base_material(bpy, "mat_warm_studio_floor")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.89, 0.86, 0.81, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.0)
    _set_bsdf_input(bsdf, ("Roughness",), 0.72)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
    mats["warm_studio_floor"] = m

    # 14. Clean machined cutaway face (bright anodized aluminum-orange bevel so cuts read instantly)
    m = _make_base_material(bpy, "mat_cut_edge")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    _set_bsdf_input(bsdf, ("Base Color",), (0.85, 0.34, 0.14, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.65)
    _set_bsdf_input(bsdf, ("Roughness",), 0.28)
    mats["cut_edge"] = m

    return mats
