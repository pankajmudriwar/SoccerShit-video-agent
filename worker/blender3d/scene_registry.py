"""Reusable parameterized scene family registry supporting 9:16 and 16:9 framing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

SCENE_REGISTRY_VERSION = "1.0.0"


@dataclass(frozen=True)
class FramingProfile:
    aspect: str
    base_distance: float
    target_z_bias: float
    lens_mm: float
    safe_margin_top: float
    safe_margin_bottom: float
    safe_margin_x: float


@dataclass(frozen=True)
class SceneFamilyMeta:
    family_id: str
    version: str
    display_name: str
    description: str
    builder_key: str
    default_assets: Tuple[str, ...]
    framing: Dict[str, FramingProfile]


SCENE_REGISTRY: Dict[str, SceneFamilyMeta] = {
    "reveal_orbit": SceneFamilyMeta(
        family_id="reveal_orbit",
        version="1.0.0",
        display_name="Subject Reveal & Motivated Orbit",
        description="Grounding subject reveal with a smooth, bounded camera arc (zero endless idle spinning).",
        builder_key="scenes.reveal_orbit.build_shot",
        default_assets=("studio_backdrop", "bicycle_assembly"),
        framing={
            "9:16": FramingProfile(
                aspect="9:16",
                base_distance=4.65,
                target_z_bias=0.05,
                lens_mm=48.0,
                safe_margin_top=0.14,
                safe_margin_bottom=0.22,
                safe_margin_x=0.07,
            ),
            "16:9": FramingProfile(
                aspect="16:9",
                base_distance=2.85,
                target_z_bias=0.0,
                lens_mm=50.0,
                safe_margin_top=0.10,
                safe_margin_bottom=0.16,
                safe_margin_x=0.08,
            ),
        },
    ),
    "exploded_cutaway": SceneFamilyMeta(
        family_id="exploded_cutaway",
        version="1.0.0",
        display_name="Exploded Axial Cutaway",
        description="Cutaway/transparent housing with smooth axial explosion, labeled hold, and reassembly.",
        builder_key="scenes.exploded_cutaway.build_shot",
        default_assets=("studio_backdrop", "freewheel_pawl_assembly"),
        framing={
            "9:16": FramingProfile(
                aspect="9:16",
                base_distance=0.88,
                target_z_bias=0.012,
                lens_mm=52.0,
                safe_margin_top=0.14,
                safe_margin_bottom=0.22,
                safe_margin_x=0.07,
            ),
            "16:9": FramingProfile(
                aspect="16:9",
                base_distance=0.66,
                target_z_bias=0.0,
                lens_mm=55.0,
                safe_margin_top=0.10,
                safe_margin_bottom=0.16,
                safe_margin_x=0.08,
            ),
        },
    ),
    "mechanical_motion": SceneFamilyMeta(
        family_id="mechanical_motion",
        version="1.0.0",
        display_name="Synchronized Mechanical Motion",
        description="Pedaling engagement lock vs coasting ratchet click with macro cutaway detail and snap timestamps.",
        builder_key="scenes.mechanical_motion.build_shot",
        default_assets=("studio_backdrop", "freewheel_pawl_assembly"),
        framing={
            "9:16": FramingProfile(
                aspect="9:16",
                base_distance=0.78,
                target_z_bias=0.010,
                lens_mm=58.0,
                safe_margin_top=0.14,
                safe_margin_bottom=0.22,
                safe_margin_x=0.07,
            ),
            "16:9": FramingProfile(
                aspect="16:9",
                base_distance=0.44,
                target_z_bias=0.0,
                lens_mm=62.0,
                safe_margin_top=0.10,
                safe_margin_bottom=0.16,
                safe_margin_x=0.08,
            ),
        },
    ),
}


def get_scene_family(family_id: str) -> SceneFamilyMeta:
    if family_id not in SCENE_REGISTRY:
        raise KeyError(f"Unknown scene family: {family_id!r}. Allowed: {sorted(SCENE_REGISTRY)}")
    return SCENE_REGISTRY[family_id]


def list_scene_families() -> List[SceneFamilyMeta]:
    return [SCENE_REGISTRY[k] for k in sorted(SCENE_REGISTRY)]


def get_framing_profile(family_id: str, aspect: str) -> FramingProfile:
    meta = get_scene_family(family_id)
    if aspect not in meta.framing:
        raise KeyError(f"Unsupported aspect {aspect!r} for scene {family_id!r}")
    return meta.framing[aspect]
