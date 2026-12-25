"""Modular procedural asset registry with bounding boxes, pivots, and provenance metadata."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple

ASSET_REGISTRY_VERSION = "1.0.0"


@dataclass(frozen=True)
class AssetMetadata:
    asset_id: str
    version: str
    display_name: str
    category: str
    bbox_min: Tuple[float, float, float]
    bbox_max: Tuple[float, float, float]
    pivot: Tuple[float, float, float]
    provenance: str
    license: str
    builder_key: str
    materials: Tuple[str, ...]
    anchor_keys: Tuple[str, ...]
    notes: str = ""

    @property
    def dimensions(self) -> Tuple[float, float, float]:
        return (
            round(self.bbox_max[0] - self.bbox_min[0], 4),
            round(self.bbox_max[1] - self.bbox_min[1], 4),
            round(self.bbox_max[2] - self.bbox_min[2], 4),
        )

    def to_dict(self) -> Dict[str, object]:
        d = asdict(self)
        d["dimensions"] = self.dimensions
        return d


ASSET_REGISTRY: Dict[str, AssetMetadata] = {
    "studio_backdrop": AssetMetadata(
        asset_id="studio_backdrop",
        version="1.0.0",
        display_name="Warm Minimalist Explainer Studio",
        category="environment",
        bbox_min=(-8.0, -8.0, -0.05),
        bbox_max=(8.0, 8.0, 6.0),
        pivot=(0.0, 0.0, 0.0),
        provenance="procedural_internal",
        license="MIT / Repo-Internal",
        builder_key="studio.build_studio",
        materials=("warm_studio_floor",),
        anchor_keys=("studio_origin",),
        notes="Seamless curved cyclorama sweep with 3-point softbox lighting rig and zero horizon seam.",
    ),
    "bicycle_assembly": AssetMetadata(
        asset_id="bicycle_assembly",
        version="1.0.0",
        display_name="Procedural Explainer Bicycle",
        category="mechanical_vehicle",
        bbox_min=(-0.92, -0.26, 0.0),
        bbox_max=(0.94, 0.26, 1.06),
        pivot=(0.0, 0.0, 0.0),
        provenance="procedural_internal",
        license="MIT / Repo-Internal",
        builder_key="bicycle.build_bicycle",
        materials=("painted_frame", "brushed_steel", "anodized_slate", "matte_rubber", "anodized_copper"),
        anchor_keys=("rear_hub", "crankset", "chainring", "chain", "rear_wheel", "saddle", "front_wheel"),
        notes="Diamond frame, spoked wheels, crankset, pedals, roller chain, and rear hub housing the freewheel.",
    ),
    "freewheel_pawl_assembly": AssetMetadata(
        asset_id="freewheel_pawl_assembly",
        version="1.0.0",
        display_name="Pawl-Type Freewheel Cutaway",
        category="mechanical_hero",
        bbox_min=(-0.12, -0.18, -0.12),
        bbox_max=(0.12, 0.18, 0.12),
        pivot=(0.0, 0.0, 0.0),
        provenance="procedural_internal",
        license="MIT / Repo-Internal",
        builder_key="freewheel.build_freewheel",
        materials=(
            "anodized_slate",
            "hardened_chrome",
            "anodized_copper",
            "anodized_teal",
            "brushed_steel",
            "cutaway_glass",
            "accent_coral",
        ),
        anchor_keys=(
            "hub_shell",
            "ratchet_ring",
            "driver_body",
            "pawl_0",
            "pawl_spring_0",
            "sprocket",
            "axle",
            "bearings",
        ),
        notes="Sawtooth ratchet ring, driver body, 3-6 spring-loaded pawls, leaf springs, ball bearings, cutaway hub shell.",
    ),
}


def get_asset(asset_id: str) -> AssetMetadata:
    if asset_id not in ASSET_REGISTRY:
        raise KeyError(f"Unknown procedural asset_id: {asset_id!r}. Allowed: {sorted(ASSET_REGISTRY)}")
    return ASSET_REGISTRY[asset_id]


def list_assets() -> List[AssetMetadata]:
    return [ASSET_REGISTRY[k] for k in sorted(ASSET_REGISTRY)]


def get_asset_version_hash(asset_ids: List[str] | None = None) -> str:
    """Return a deterministic hash over asset registry versions and geometry bounds."""
    keys = sorted(set(asset_ids)) if asset_ids else sorted(ASSET_REGISTRY)
    payload = {
        "registry_version": ASSET_REGISTRY_VERSION,
        "assets": {k: get_asset(k).to_dict() for k in keys},
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]
