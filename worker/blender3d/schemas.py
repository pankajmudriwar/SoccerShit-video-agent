"""Versioned Pydantic schemas with strict allowlists and numeric bounds for Blender 3D jobs."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0.0"

EngineName = Literal["CYCLES", "BLENDER_WORKBENCH", "BLENDER_EEVEE"]
PresetName = Literal["standard", "cinematic", "preview", "draft", "production"]
AspectFormat = Literal["9:16", "16:9"]
SceneFamily = Literal["reveal_orbit", "exploded_cutaway", "mechanical_motion"]
AssetId = Literal["bicycle_assembly", "freewheel_pawl_assembly", "studio_backdrop"]
LanguageCode = Literal["hi", "en"]
SfxName = Literal[
    "ratchet_click",
    "engagement_clunk",
    "whoosh_soft",
    "stat_pop",
    "hook_thump",
]
MaterialPreset = Literal[
    "brushed_steel",
    "hardened_chrome",
    "anodized_slate",
    "anodized_copper",
    "anodized_teal",
    "accent_coral",
    "matte_rubber",
    "painted_frame",
    "cutaway_glass",
    "warm_studio_floor",
]

SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
SAFE_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
UNSAFE_CODE_RE = re.compile(
    r"(__import__|import\s+os|import\s+sys|subprocess|eval\(|exec\(|open\(|os\.system|bpy\.ops)",
    re.IGNORECASE,
)

# Preset defaults tuned for CPU-only GitHub Actions runners (4 vCPU, 15GB RAM)
RENDER_PRESETS: Dict[PresetName, Dict[str, Any]] = {
    "standard": {
        "engine": "BLENDER_WORKBENCH",
        "samples": 8,
        "aa_samples": "8",
        "resolution_scale": 1.0,
        "render_step": 1,
        "per_frame_timeout_sec": 30.0,
        "use_denoising": False,
    },
    "cinematic": {
        "engine": "CYCLES",
        "samples": 16,
        "resolution_scale": 0.67,
        "render_step": 1,
        "max_bounces": 4,
        "diffuse_bounces": 2,
        "glossy_bounces": 2,
        "transmission_bounces": 4,
        "transparent_max_bounces": 4,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.05,
        "per_frame_timeout_sec": 45.0,
        "use_denoising": False,
    },
    "preview": {
        "engine": "CYCLES",
        "samples": 5,
        "resolution_scale": 0.42,
        "render_step": 2,
        "max_bounces": 1,
        "diffuse_bounces": 1,
        "glossy_bounces": 1,
        "transmission_bounces": 2,
        "transparent_max_bounces": 2,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.14,
        "per_frame_timeout_sec": 30.0,
        "use_denoising": False,
    },
    "draft": {
        "engine": "CYCLES",
        "samples": 12,
        "resolution_scale": 0.67,
        "render_step": 1,
        "max_bounces": 3,
        "diffuse_bounces": 1,
        "glossy_bounces": 2,
        "transmission_bounces": 3,
        "transparent_max_bounces": 3,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.05,
        "per_frame_timeout_sec": 45.0,
        "use_denoising": False,
    },
    "production": {
        "engine": "CYCLES",
        "samples": 32,
        "resolution_scale": 1.0,
        "render_step": 1,
        "max_bounces": 6,
        "diffuse_bounces": 2,
        "glossy_bounces": 3,
        "transmission_bounces": 6,
        "transparent_max_bounces": 6,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.025,
        "per_frame_timeout_sec": 90.0,
        "use_denoising": False,
    },
}

ASPECT_DIMENSIONS: Dict[AspectFormat, Tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


def _reject_unsafe_text(value: str, field_name: str, max_len: int = 240) -> str:
    if "\x00" in value:
        raise ValueError(f"{field_name} must not contain null bytes")
    if len(value) > max_len:
        raise ValueError(f"{field_name} exceeds max length {max_len}")
    if UNSAFE_CODE_RE.search(value):
        raise ValueError(f"{field_name} contains disallowed executable token")
    return value


def _validate_slug(value: str, field_name: str) -> str:
    if not SAFE_SLUG_RE.match(value):
        raise ValueError(
            f"{field_name} must match {SAFE_SLUG_RE.pattern} (got {value!r})"
        )
    return value


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class CameraConfig(_StrictModel):
    """Bounded camera rig config; endless idle spinning is disallowed."""

    lens_mm: float = Field(default=50.0, ge=24.0, le=135.0)
    distance_scale: float = Field(default=1.0, ge=0.45, le=2.5)
    azimuth_start_deg: float = Field(default=-35.0, ge=-180.0, le=180.0)
    azimuth_end_deg: float = Field(default=12.0, ge=-180.0, le=180.0)
    elevation_start_deg: float = Field(default=14.0, ge=-5.0, le=65.0)
    elevation_end_deg: float = Field(default=8.0, ge=-5.0, le=65.0)
    target_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    dof_fstop: float = Field(default=5.6, ge=2.0, le=16.0)
    use_dof: bool = False

    @model_validator(mode="after")
    def _no_endless_spin(self) -> "CameraConfig":
        arc = abs(self.azimuth_end_deg - self.azimuth_start_deg)
        if arc > 120.0:
            raise ValueError(
                f"Camera azimuth arc ({arc:.1f} deg) exceeds 120 deg; endless idle spinning is disallowed"
            )
        for coord in self.target_offset:
            if abs(coord) > 3.0:
                raise ValueError("Camera target_offset coordinate out of bounds [-3.0, 3.0]")
        return self


class CalloutSpec(_StrictModel):
    """2D screen-space callout badge optionally pinned to a projected 3D anchor key."""

    callout_id: str
    text: str
    subtext: str = ""
    start_sec: float = Field(ge=0.0, le=120.0)
    end_sec: float = Field(gt=0.0, le=120.0)
    anchor_key: Optional[str] = None
    fallback_xy: Tuple[float, float] = (0.5, 0.45)
    label_xy: Tuple[float, float] = (0.5, 0.25)
    accent_hex: str = "#D97706"

    @field_validator("callout_id")
    @classmethod
    def _chk_id(cls, v: str) -> str:
        return _validate_slug(v, "callout_id")

    @field_validator("text")
    @classmethod
    def _chk_text(cls, v: str) -> str:
        if not v:
            raise ValueError("callout text must not be empty")
        return _reject_unsafe_text(v, "callout.text", max_len=80)

    @field_validator("subtext")
    @classmethod
    def _chk_subtext(cls, v: str) -> str:
        return _reject_unsafe_text(v, "callout.subtext", max_len=100)

    @field_validator("anchor_key")
    @classmethod
    def _chk_anchor(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_slug(v, "anchor_key")

    @field_validator("accent_hex")
    @classmethod
    def _chk_hex(cls, v: str) -> str:
        if not SAFE_HEX_COLOR_RE.match(v):
            raise ValueError(f"Invalid hex color: {v!r}")
        return v

    @model_validator(mode="after")
    def _chk_window_and_coords(self) -> "CalloutSpec":
        if self.end_sec <= self.start_sec:
            raise ValueError("callout end_sec must be greater than start_sec")
        for pair_name, (x, y) in (("fallback_xy", self.fallback_xy), ("label_xy", self.label_xy)):
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError(f"{pair_name} coordinates must be normalized in [0, 1]")
        return self


class CaptionCue(_StrictModel):
    """Synced bottom caption cue rendered with HarfBuzz/raqm Devanagari shaping."""

    start_sec: float = Field(ge=0.0, le=120.0)
    end_sec: float = Field(gt=0.0, le=120.0)
    text: str
    phase_badge: str = ""
    accent_hex: str = "#0EA5A4"

    @field_validator("text")
    @classmethod
    def _chk_text(cls, v: str) -> str:
        if not v:
            raise ValueError("caption text must not be empty")
        return _reject_unsafe_text(v, "caption.text", max_len=160)

    @field_validator("phase_badge")
    @classmethod
    def _chk_badge(cls, v: str) -> str:
        return _reject_unsafe_text(v, "caption.phase_badge", max_len=60)

    @field_validator("accent_hex")
    @classmethod
    def _chk_hex(cls, v: str) -> str:
        if not SAFE_HEX_COLOR_RE.match(v):
            raise ValueError(f"Invalid hex color: {v!r}")
        return v

    @model_validator(mode="after")
    def _chk_window(self) -> "CaptionCue":
        if self.end_sec <= self.start_sec:
            raise ValueError("caption end_sec must be greater than start_sec")
        return self


class AudioCueSpec(_StrictModel):
    """Timed micro-SFX event."""

    sfx: SfxName
    time_sec: float = Field(ge=0.0, le=120.0)
    gain_db: float = Field(default=-10.0, ge=-36.0, le=0.0)


class RevealOrbitParams(_StrictModel):
    focus_part: Literal["bicycle_full", "rear_drivetrain", "freewheel_hub"] = "rear_drivetrain"
    push_in_factor: float = Field(default=0.58, ge=0.35, le=1.0)
    crank_rotations: float = Field(default=0.75, ge=0.0, le=3.0)
    cutaway_angle_deg: float = Field(default=145.0, ge=0.0, le=200.0)


class ExplodedCutawayParams(_StrictModel):
    explode_distance: float = Field(default=0.14, ge=0.05, le=0.45)
    explode_start_frac: float = Field(default=0.14, ge=0.05, le=0.40)
    explode_hold_frac: float = Field(default=0.54, ge=0.20, le=0.80)
    reassemble_end_frac: float = Field(default=0.88, ge=0.60, le=1.0)
    cutaway_angle_deg: float = Field(default=155.0, ge=90.0, le=210.0)
    pawl_count: int = Field(default=4, ge=3, le=6)
    ratchet_teeth: int = Field(default=24, ge=16, le=36)
    ghost_shell_alpha: float = Field(default=0.18, ge=0.0, le=0.5)

    @model_validator(mode="after")
    def _chk_fracs(self) -> "ExplodedCutawayParams":
        if not (self.explode_start_frac < self.explode_hold_frac <= self.reassemble_end_frac):
            raise ValueError("Invalid explode/hold/reassemble phase fractions")
        return self


class MechanicalMotionParams(_StrictModel):
    mode: Literal["engage_then_coast", "macro_coast", "engage_only"] = "engage_then_coast"
    engage_frac: float = Field(default=0.42, ge=0.0, le=1.0)
    engage_rpm: float = Field(default=32.0, ge=5.0, le=120.0)
    coast_rpm: float = Field(default=38.0, ge=5.0, le=120.0)
    cutaway_angle_deg: float = Field(default=170.0, ge=110.0, le=220.0)
    pawl_count: int = Field(default=4, ge=3, le=6)
    ratchet_teeth: int = Field(default=24, ge=16, le=36)
    show_state_ring: bool = True
    show_direction_arrows: bool = True
    macro_zoom: float = Field(default=1.0, ge=0.65, le=2.2)


SceneParams = Union[RevealOrbitParams, ExplodedCutawayParams, MechanicalMotionParams]


class ShotSpec(_StrictModel):
    """Single parameterized shot rendered sequentially by the trusted Blender driver."""

    shot_id: str
    scene_family: SceneFamily
    duration_sec: float = Field(gt=0.5, le=25.0)
    assets: List[AssetId] = Field(min_length=1, max_length=4)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    params: Dict[str, Any] = Field(default_factory=dict)
    callouts: List[CalloutSpec] = Field(default_factory=list, max_length=8)
    title_badge: str = ""

    @field_validator("shot_id")
    @classmethod
    def _chk_shot_id(cls, v: str) -> str:
        return _validate_slug(v, "shot_id")

    @field_validator("title_badge")
    @classmethod
    def _chk_badge(cls, v: str) -> str:
        return _reject_unsafe_text(v, "shot.title_badge", max_len=60)

    @model_validator(mode="after")
    def _validate_family_params(self) -> "ShotSpec":
        if self.scene_family == "reveal_orbit":
            RevealOrbitParams.model_validate(self.params)
        elif self.scene_family == "exploded_cutaway":
            ExplodedCutawayParams.model_validate(self.params)
        elif self.scene_family == "mechanical_motion":
            MechanicalMotionParams.model_validate(self.params)
        return self

    def typed_params(self) -> SceneParams:
        if self.scene_family == "reveal_orbit":
            return RevealOrbitParams.model_validate(self.params)
        if self.scene_family == "exploded_cutaway":
            return ExplodedCutawayParams.model_validate(self.params)
        return MechanicalMotionParams.model_validate(self.params)


class RenderProvenance(_StrictModel):
    """Enforces private Phase 1 boundaries (zero public uploads)."""

    author: str = "blender3d-phase1"
    private_only: Literal[True] = True
    public_upload: Literal[False] = False
    license: str = "MIT / Repo-Internal"
    notes: str = ""

    @field_validator("author", "license", "notes")
    @classmethod
    def _chk_strings(cls, v: str) -> str:
        return _reject_unsafe_text(v, "provenance", max_len=200)


class RenderJobSpec(_StrictModel):
    """Top-level validated job specification handed to `render_worker.py` and `driver.py`."""

    schema_version: Literal["1.0.0"] = SCHEMA_VERSION
    job_id: str
    title: str
    language: LanguageCode = "hi"
    aspect: AspectFormat = "9:16"
    width: int = Field(default=1080, ge=256, le=1920)
    height: int = Field(default=1920, ge=256, le=1920)
    fps: int = Field(default=24, ge=12, le=30)
    preset: PresetName = "standard"
    engine: EngineName = "BLENDER_WORKBENCH"
    samples_override: Optional[int] = Field(default=None, ge=4, le=128)
    seed: int = Field(default=42, ge=0, le=999999)
    shots: List[ShotSpec] = Field(min_length=1, max_length=12)
    captions: List[CaptionCue] = Field(default_factory=list, max_length=60)
    audio_cues: List[AudioCueSpec] = Field(default_factory=list, max_length=200)
    bgm_enabled: bool = True
    bgm_volume_db: float = Field(default=-21.0, ge=-40.0, le=-6.0)
    watermark_text: str = "PRIVATE DEMO · BLENDER3D"
    provenance: RenderProvenance = Field(default_factory=RenderProvenance)

    @field_validator("job_id")
    @classmethod
    def _chk_job_id(cls, v: str) -> str:
        return _validate_slug(v, "job_id")

    @field_validator("title")
    @classmethod
    def _chk_title(cls, v: str) -> str:
        if not v:
            raise ValueError("title must not be empty")
        return _reject_unsafe_text(v, "title", max_len=120)

    @field_validator("watermark_text")
    @classmethod
    def _chk_wm(cls, v: str) -> str:
        return _reject_unsafe_text(v, "watermark_text", max_len=60)

    @model_validator(mode="after")
    def _chk_bounds(self) -> "RenderJobSpec":
        total_sec = sum(s.duration_sec for s in self.shots)
        if total_sec > 90.0:
            raise ValueError(f"Total duration {total_sec:.1f}s exceeds Phase 1 CPU safety limit of 90.0s")
        total_frames = self.total_frames
        if total_frames > 2400:
            raise ValueError(f"Total frames {total_frames} exceeds Phase 1 CPU safety limit of 2400")
        seen_ids = set()
        for shot in self.shots:
            if shot.shot_id in seen_ids:
                raise ValueError(f"Duplicate shot_id: {shot.shot_id}")
            seen_ids.add(shot.shot_id)
        if self.aspect == "9:16" and self.width > self.height:
            raise ValueError("9:16 aspect requires height >= width")
        if self.aspect == "16:9" and self.width < self.height:
            raise ValueError("16:9 aspect requires width >= height")
        return self

    @property
    def total_duration_sec(self) -> float:
        return round(sum(s.duration_sec for s in self.shots), 4)

    @property
    def total_frames(self) -> int:
        return sum(max(1, int(round(s.duration_sec * self.fps))) for s in self.shots)

    @property
    def effective_samples(self) -> int:
        return self.samples_override if self.samples_override is not None else int(RENDER_PRESETS[self.preset]["samples"])

    def shot_frame_ranges(self) -> List[Tuple[str, int, int]]:
        """Return 1-indexed inclusive (shot_id, start_frame, end_frame) tuples."""
        ranges: List[Tuple[str, int, int]] = []
        cursor = 1
        for shot in self.shots:
            count = max(1, int(round(shot.duration_sec * self.fps)))
            ranges.append((shot.shot_id, cursor, cursor + count - 1))
            cursor += count
        return ranges


def validate_job_spec(raw: Union[RenderJobSpec, Dict[str, Any]]) -> RenderJobSpec:
    """Validate and return a frozen `RenderJobSpec` instance."""
    if isinstance(raw, RenderJobSpec):
        return raw
    return RenderJobSpec.model_validate(raw)
