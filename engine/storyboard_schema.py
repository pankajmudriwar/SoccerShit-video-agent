"""
Pydantic v2 Schema Definitions for Viral ReelShort Studio Storyboards.
Matches `.agents/skills/viral-reelshort-director/resources/scene_archetypes.json`
1-to-1 so both Gemini Structured Outputs and `engine/compile_hyperframes.py`
share a single strict contract.
"""

from __future__ import annotations

import re
from typing import Annotated, List, Literal, Optional, Union
from pydantic import BaseModel, Field, field_validator, model_validator


class KineticHookScene(BaseModel):
    archetype: Literal["kinetic_hook"] = "kinetic_hook"
    start_keyword: str = Field(..., description="First spoken word/phrase anchoring scene start.")
    end_keyword: str = Field(..., description="Last spoken word/phrase anchoring scene end.")
    eyebrow: str = Field(..., max_length=40)
    headline: str = Field(..., max_length=64)
    prompt_header: str = Field(default="Ask AI anything...", max_length=40)
    prompt_text: str = Field(..., max_length=90)
    shatter_keyword: Optional[str] = Field(
        default=None, description="Keyword triggering prompt fracture into vector reveal."
    )
    reveal_pill: str = Field(..., max_length=34)
    reveal_sub_pill: Optional[str] = Field(default=None, max_length=40)


class LiveTickerChartScene(BaseModel):
    archetype: Literal["live_ticker_chart"] = "live_ticker_chart"
    start_keyword: str
    end_keyword: str
    eyebrow: str = Field(..., max_length=40)
    headline: str = Field(..., max_length=64)
    ticker_badge: str = Field(..., max_length=24)
    live_label: str = Field(default="TRADING LIVE", max_length=24)
    price_prefix: str = Field(default="$", max_length=4)
    price_start: float = Field(default=62.50)
    price_end: float = Field(default=83.00)
    price_decimals: int = Field(default=2, ge=0, le=2)
    delta_start: float = Field(default=0.0)
    delta_end: float = Field(default=18.5)
    callout_label: str = Field(..., max_length=36)
    callout_prefix: str = Field(default="$", max_length=4)
    callout_value: float
    callout_decimals: int = Field(default=1, ge=0, le=2)
    callout_suffix: str = Field(default=" TRILLION", max_length=18)
    callout_keyword: Optional[str] = None
    closing_pill: str = Field(..., max_length=34)


class FlipCardItem(BaseModel):
    icon_kind: Literal["power", "cloud", "ai", "chart", "globe", "shield", "code"] = "ai"
    title: str = Field(..., max_length=38)
    subtitle: str = Field(..., max_length=48)
    accent: Literal["dark", "orange", "indigo", "green"] = "dark"
    cue_keyword: str


class StackedFlipCardsScene(BaseModel):
    archetype: Literal["stacked_flip_cards"] = "stacked_flip_cards"
    start_keyword: str
    end_keyword: str
    flip_from_badge: str = Field(..., max_length=36)
    flip_to_badge: str = Field(..., max_length=36)
    flip_keyword: Optional[str] = None
    headline: str = Field(..., max_length=64)
    cards: List[FlipCardItem] = Field(..., min_length=3, max_length=3)
    closing_pill: str = Field(..., max_length=34)


class IconRatioGridScene(BaseModel):
    archetype: Literal["icon_ratio_grid"] = "icon_ratio_grid"
    start_keyword: str
    end_keyword: str
    subtitle_left: str = Field(..., max_length=36)
    stamp_text: str = Field(..., max_length=28)
    stamp_keyword: Optional[str] = None
    card_title: str = Field(..., max_length=42)
    fade_count: int = Field(..., ge=1, le=9)
    cascade_keyword: Optional[str] = None
    footer_target_pct: int = Field(default=-40)
    footer_label: str = Field(default="Headcount", max_length=24)
    priority_badge: str = Field(..., max_length=32)
    priority_keyword: Optional[str] = None
    quote_text: str = Field(..., max_length=72)
    closing_pill: str = Field(..., max_length=34)


class MacosLiveTerminalScene(BaseModel):
    archetype: Literal["macos_live_terminal"] = "macos_live_terminal"
    start_keyword: str
    end_keyword: str
    eyebrow: str = Field(..., max_length=40)
    window_title: str = Field(default="agent_runner --autonomous", max_length=44)
    log_lines: List[str] = Field(..., min_length=3, max_length=4)
    meter_label: str = Field(..., max_length=32)
    meter_prefix: str = Field(default="$", max_length=6)
    meter_start: float = Field(default=0)
    meter_end: float
    meter_suffix: str = Field(default=" / day", max_length=16)
    meter_keyword: Optional[str] = None
    meter_sublabel: str = Field(..., max_length=36)
    closing_pill: str = Field(..., max_length=34)


class SlopDeckCard(BaseModel):
    title: str = Field(..., max_length=44)
    subtitle: str = Field(..., max_length=48)
    badge_text: str = Field(..., max_length=24)
    cue_keyword: Optional[str] = None


class SlopRejectDeckScene(BaseModel):
    archetype: Literal["slop_reject_deck"] = "slop_reject_deck"
    start_keyword: str
    end_keyword: str
    warning_pill: str = Field(..., max_length=38)
    headline: str = Field(..., max_length=58)
    cards: List[SlopDeckCard] = Field(..., min_length=2, max_length=4)
    subcaption: str = Field(..., max_length=68)
    closing_pill: str = Field(..., max_length=34)


class WorkflowStepItem(BaseModel):
    title: str = Field(..., max_length=36)
    subtitle: str = Field(..., max_length=52)
    accent: Literal["dark", "orange", "green", "indigo"] = "dark"
    cue_keyword: str

    @field_validator("title", mode="before")
    @classmethod
    def strip_duplicate_prefix_number(cls, v: str) -> str:
        # Remove accidental leading "1. ", "✦ 1. ", "2) " so circular badges never duplicate numbers
        cleaned = re.sub(r"^(✦\s*)?\d+[\.\)\:]\s*", r"\1", str(v).strip())
        return cleaned


class NumberedWorkflowStepsScene(BaseModel):
    archetype: Literal["numbered_workflow_steps"] = "numbered_workflow_steps"
    start_keyword: str
    end_keyword: str
    eyebrow: str = Field(..., max_length=40)
    headline: str = Field(..., max_length=58)
    steps: List[WorkflowStepItem] = Field(..., min_length=3, max_length=3)
    closing_pill: str = Field(..., max_length=36)


class PillarItem(BaseModel):
    title: str = Field(..., max_length=28)
    tag: Optional[str] = Field(default=None, max_length=20)
    accent: Literal["orange", "indigo", "green", "dark"] = "orange"
    cue_keyword: str


class PillarHighlightGridScene(BaseModel):
    archetype: Literal["pillar_highlight_grid"] = "pillar_highlight_grid"
    start_keyword: str
    end_keyword: str
    eyebrow: str = Field(..., max_length=40)
    headline: str = Field(..., max_length=64)
    pillars: List[PillarItem] = Field(..., min_length=3, max_length=4)
    closing_pill: str = Field(..., max_length=36)
    closing_keyword: Optional[str] = None


SceneUnion = Annotated[
    Union[
        KineticHookScene,
        LiveTickerChartScene,
        StackedFlipCardsScene,
        IconRatioGridScene,
        MacosLiveTerminalScene,
        SlopRejectDeckScene,
        NumberedWorkflowStepsScene,
        PillarHighlightGridScene,
    ],
    Field(discriminator="archetype"),
]


class ViralStoryboard(BaseModel):
    title: str = Field(..., max_length=100)
    watermark_text: str = Field(default="SoccerShit", max_length=32)
    scenes: List[SceneUnion] = Field(..., min_length=4, max_length=12)

    @model_validator(mode="after")
    def validate_archetype_variety(self) -> "ViralStoryboard":
        for idx in range(1, len(self.scenes)):
            prev_arch = self.scenes[idx - 1].archetype
            curr_arch = self.scenes[idx].archetype
            if prev_arch == curr_arch:
                raise ValueError(
                    f"Back-to-back duplicate archetype '{curr_arch}' at scene index {idx}. "
                    "Use distinct archetypes across adjacent scenes."
                )
        return self
