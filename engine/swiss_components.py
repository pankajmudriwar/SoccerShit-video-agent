"""
Swiss Studio Minimalist Kinetic UI Component Engine (`engine/swiss_components.py`).

Generates pixel-perfect Apple/Linear-grade 9:16 compositions across 5 rotating Skin Packs
from structured JSON plans (ZERO raw HTML/CSS invented by LLMs), pairing borderless nonstop
word-synced kinetic typography with 17 distinct Kinetic UI primitives (zero repeats per video):
  1.  hub_spoke_intro
  2.  hub_connector_transition
  3.  kinetic_checklist_stage
  4.  before_after_wipe_slider
  5.  shatter_pricing_card (paid beats ONLY, max 1 per video)
  6.  macos_app_window_demo
  7.  multi_phone_showcase (3 distinct mini-app screens)
  8.  price_odometer_drop
  9.  live_node_canvas
  10. terminal_command_runner
  11. chat_agent_thread
  12. bento_metric_grid
  13. notification_stack_cascade
  14. spotlight_command_bar
  15. benchmark_bar_race
  16. debate_poll_cta (binary closing question CTA)
  17. artifact_3d_cta
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field

from engine.swiss_icons import get_swiss_icon

SWISS_COMPONENT_TYPES = (
    "hub_spoke_intro",
    "live_media_plus_cascade",
    "kinetic_type_breather",
    "price_zoom_highlighter",
    "github_repo_proof_card",
    "hub_connector_transition",
    "kinetic_checklist_stage",
    "vertical_split_comparison",
    "shatter_pricing_card",
    "macos_app_window_demo",
    "multi_phone_showcase",
    "live_node_canvas",
    "terminal_command_runner",
    "chat_agent_thread",
    "bento_metric_grid",
    "notification_stack_cascade",
    "spotlight_command_bar",
    "benchmark_bar_race",
    "debate_poll_cta",
    "artifact_3d_cta",
)

SWISS_OPENING_GRAMMARS = (
    "hub_spoke_intro",
    "bento_metric_grid",
    "live_node_canvas",
    "spotlight_command_bar",
    "notification_stack_cascade",
)

MOCKUP_TYPES = (
    "auto",
    "inbox_triage",
    "github_pr_diff",
    "comparison_table",
    "crm_pipeline",
    "approval_modal",
    "ambient_workspace_hud",
)

BANNED_PLACEHOLDER_PATTERNS = (
    "cross-app context",
    "automated triage",
    "verified output",
    "instant sync",
    "verified guardrails",
    "zero manual copy-paste",
    "key step 0",
    "stack ready",
    "workflow overview",
    "preview only",
    "placeholder",
    "lorem ipsum",
    "sample text",
    "open-source/repo",
    "github.com/open-source",
    "github.com/open-stack",
    "benchmark.local",
    "mail.agent.local",
    "security.local",
    "0ms cost",
    "0ms fee",
    "instant ping",
    "88% zapier",
    "1200ms vs 45ms",
    "4.2s -> 0.04s",
)

# 5 Rotating High-Craft Visual DNA Skin Packs
SWISS_SKIN_PACKS: Dict[str, Dict[str, Any]] = {
    "porcelain_cobalt": {
        "name": "Porcelain Cobalt",
        "is_dark": False,
        "canvas": "#F7F8FA",
        "elevated": "#FFFFFF",
        "contrast_canvas": "#0F172A",
        "card": "#FFFFFF",
        "contrast_card": "#1E293B",
        "ink": "#111114",
        "muted": "#6B7280",
        "contrast_ink": "#F8FAFC",
        "contrast_muted": "#94A3B8",
        "accent": "#2563EB",
        "accent_soft": "#DBEAFE",
        "pill_bg": "#111114",
        "pill_fg": "#FFFFFF",
        "pill_shadow": "#3A3D45",
        "dot": "#D1D5DB",
        "contrast_dot": "#334155",
        "border": "rgba(17, 17, 20, 0.08)",
        "contrast_border": "rgba(248, 250, 252, 0.14)",
    },
    "obsidian_emerald": {
        "name": "Obsidian Emerald",
        "is_dark": True,
        "canvas": "#0B0D12",
        "elevated": "#131720",
        "contrast_canvas": "#F1F5F9",
        "card": "#151922",
        "contrast_card": "#FFFFFF",
        "ink": "#F8FAFC",
        "muted": "#94A3B8",
        "contrast_ink": "#0F172A",
        "contrast_muted": "#64748B",
        "accent": "#10B981",
        "accent_soft": "#064E3B",
        "pill_bg": "#10B981",
        "pill_fg": "#042219",
        "pill_shadow": "#047857",
        "dot": "#262E3D",
        "contrast_dot": "#CBD5E1",
        "border": "rgba(248, 250, 252, 0.12)",
        "contrast_border": "rgba(15, 23, 42, 0.10)",
    },
    "editorial_vermilion": {
        "name": "Editorial Vermilion",
        "is_dark": False,
        "canvas": "#FAF7F2",
        "elevated": "#FFFFFF",
        "contrast_canvas": "#181412",
        "card": "#FFFFFF",
        "contrast_card": "#26201C",
        "ink": "#181412",
        "muted": "#78716C",
        "contrast_ink": "#FAF7F2",
        "contrast_muted": "#A8A29E",
        "accent": "#EA580C",
        "accent_soft": "#FFEDD5",
        "pill_bg": "#181412",
        "pill_fg": "#FAF7F2",
        "pill_shadow": "#44403C",
        "dot": "#DDD5C7",
        "contrast_dot": "#44403C",
        "border": "rgba(24, 20, 18, 0.09)",
        "contrast_border": "rgba(250, 247, 242, 0.14)",
    },
    "frosted_violet": {
        "name": "Frosted Violet",
        "is_dark": False,
        "canvas": "#F3F4FA",
        "elevated": "#FFFFFF",
        "contrast_canvas": "#14122B",
        "card": "#FFFFFF",
        "contrast_card": "#1F1B42",
        "ink": "#0F172A",
        "muted": "#64748B",
        "contrast_ink": "#F8FAFC",
        "contrast_muted": "#A5B4FC",
        "accent": "#7C3AED",
        "accent_soft": "#EDE9FE",
        "pill_bg": "#7C3AED",
        "pill_fg": "#FFFFFF",
        "pill_shadow": "#5B21B6",
        "dot": "#CBD5E1",
        "contrast_dot": "#312E81",
        "border": "rgba(15, 23, 42, 0.09)",
        "contrast_border": "rgba(248, 250, 252, 0.14)",
    },
    "carbon_amber": {
        "name": "Carbon Amber",
        "is_dark": True,
        "canvas": "#111317",
        "elevated": "#181B22",
        "contrast_canvas": "#F8FAFC",
        "card": "#1B1F27",
        "contrast_card": "#FFFFFF",
        "ink": "#F8FAFC",
        "muted": "#9CA3AF",
        "contrast_ink": "#111317",
        "contrast_muted": "#6B7280",
        "accent": "#F59E0B",
        "accent_soft": "#451A03",
        "pill_bg": "#F59E0B",
        "pill_fg": "#111317",
        "pill_shadow": "#B45309",
        "dot": "#2B313C",
        "contrast_dot": "#CBD5E1",
        "border": "rgba(248, 250, 252, 0.12)",
        "contrast_border": "rgba(17, 19, 23, 0.10)",
    },
}


def resolve_skin_pack(skin_pack: Optional[str] = None) -> Dict[str, Any]:
    key = (skin_pack or "porcelain_cobalt").strip()
    return SWISS_SKIN_PACKS.get(key, SWISS_SKIN_PACKS["porcelain_cobalt"])


def generate_swiss_skin_css(skin_pack: Optional[str] = None) -> str:
    """Emit scoped CSS variable overrides per skin_pack & surface_mode for full-frame visual variety."""
    s = resolve_skin_pack(skin_pack)
    wm_primary = "rgba(248, 250, 252, 0.44)" if s["is_dark"] else "rgba(17, 17, 20, 0.42)"
    wm_contrast = "rgba(17, 17, 20, 0.44)" if s["is_dark"] else "rgba(248, 250, 252, 0.44)"
    neg_primary = "#2A1215" if s["is_dark"] else "#FFFBFB"
    neg_contrast = "#FFFBFB" if s["is_dark"] else "#2A1215"

    return f"""
    /* Swiss Skin Pack: {s['name']} */
    #root {{
      --swiss-canvas: {s['canvas']};
      --swiss-card: {s['card']};
      --swiss-ink: {s['ink']};
      --swiss-muted: {s['muted']};
      --swiss-accent: {s['accent']};
      --swiss-accent-soft: {s['accent_soft']};
      --swiss-pill-bg: {s['pill_bg']};
      --swiss-pill-fg: {s['pill_fg']};
      --swiss-pill-shadow: {s['pill_shadow']};
      --swiss-dot: {s['dot']};
      --swiss-border: {s['border']};
      --swiss-neg-card: {neg_primary};
      --ink-primary: {s['ink']};
      --ink-secondary: {s['muted']};
      --card-bg: {s['card']};
      --watermark-color: {wm_primary};
    }}
    .scene[data-surface-mode="primary"] .scene-backdrop {{
      position: absolute;
      inset: -192px;
      background-color: {s['canvas']};
      pointer-events: none;
      z-index: 0;
    }}
    .scene[data-surface-mode="elevated_white"] .scene-backdrop {{
      position: absolute;
      inset: -192px;
      background-color: {s['elevated']};
      pointer-events: none;
      z-index: 0;
    }}
    .scene[data-surface-mode="contrast_slate"] {{
      --swiss-canvas: #F4F6FA;
      --swiss-card: #FFFFFF;
      --swiss-ink: #0F172A;
      --swiss-muted: #475569;
      --swiss-dot: rgba(15, 23, 42, 0.05);
      --swiss-border: rgba(15, 23, 42, 0.08);
      --swiss-neg-card: #FFFBFB;
      --ink-primary: #0F172A;
      --ink-secondary: #475569;
      --card-bg: #FFFFFF;
      --watermark-color: rgba(15, 23, 42, 0.42);
    }}
    .scene[data-surface-mode="contrast_slate"] .scene-backdrop {{
      position: absolute;
      inset: -192px;
      background: radial-gradient(circle at 50% 30%, #FFFFFF 0%, #F4F6FA 58%, #E7ECF4 100%);
      background-image: radial-gradient(rgba(15, 23, 42, 0.05) 1.5px, transparent 1.5px), radial-gradient(circle at 50% 30%, #FFFFFF 0%, #F4F6FA 58%, #E7ECF4 100%);
      background-size: 24px 24px, 100% 100%;
      pointer-events: none;
      z-index: 0;
    }}
    """


class SwissChecklistRow(BaseModel):
    label: str = Field(..., description="Short crisp row label (2-5 words max, strictly derived from spoken beat)")
    icon: str = Field(default="sparkle", description="One of bundled 24 monochrome icon keys")
    tone: Literal["positive", "negative"] = Field(default="positive")


class SwissPricingSpec(BaseModel):
    plan_name: str = Field(default="Legacy Option")
    price: str = Field(default="")
    tier_badge: str = Field(default="COST")
    features: List[str] = Field(default_factory=list)
    cta_label: str = Field(default="Compare")
    effect_mode: Literal["shatter_break", "zoom_punch"] = Field(default="shatter_break")
    shatter_trigger_keyword: str = Field(default="free", description="Spoken keyword triggering shatter_break")
    replacement_pill: str = Field(default="FREE ALTERNATIVE")
    dark_card: bool = Field(default=True)


class SwissSliderSpec(BaseModel):
    before_label: str = Field(default="BEFORE")
    after_label: str = Field(default="AFTER")
    after_mode: Literal["image", "ui_comparison"] = Field(default="ui_comparison")
    before_items: List[str] = Field(default_factory=list)
    after_items: List[str] = Field(default_factory=list)
    comparison_rows: List[str] = Field(default_factory=list)
    image_prompt: str = Field(default="")


class SwissWindowSpec(BaseModel):
    url: str = Field(default="", description="Optional verified public HTTPS URL (never invent login/issues/404 URLs)")
    window_title: str = Field(default="Workspace")
    mockup_type: Literal[
        "auto",
        "inbox_triage",
        "github_pr_diff",
        "comparison_table",
        "crm_pipeline",
        "approval_modal",
        "ambient_workspace_hud",
    ] = Field(default="auto")
    mock_heading: str = Field(default="System Workflow")
    mock_metrics: List[str] = Field(default_factory=list)
    image_prompt: str = Field(default="")


class SwissPhoneCardSpec(BaseModel):
    title: str = Field(..., description="Short 2-3 word app screen title")
    badge: str = Field(default="ACTIVE", description="Short status pill e.g. LOCAL, LIVE, READY")
    metric: str = Field(default="", description="Crisp verified metric or qualitative sub-label")
    icon: str = Field(default="zap")
    accent: str = Field(default="#2563EB")


class SwissPhonesSpec(BaseModel):
    labels: List[str] = Field(default_factory=list)
    phone_cards: List[SwissPhoneCardSpec] = Field(default_factory=list)
    image_prompt: str = Field(default="")


class SwissOdometerSpec(BaseModel):
    from_price: str = Field(default="")
    to_price: str = Field(default="")
    label: str = Field(default="Cost Shift")
    savings_badge: str = Field(default="SAVINGS")


class SwissNodeSpec(BaseModel):
    title: str = Field(..., description="2-3 word node name e.g. Webhook Trigger")
    subtitle: str = Field(default="Ready", description="1-2 word subtitle")
    icon: str = Field(default="zap")


class SwissTerminalSpec(BaseModel):
    command: str = Field(default="")
    output_line: str = Field(default="")
    status_badge: str = Field(default="CLI")


class SwissChatSpec(BaseModel):
    user_prompt: str = Field(default="")
    tool_pill: str = Field(default="")
    agent_reply: str = Field(default="")


class SwissBentoSpec(BaseModel):
    gauge_pct: int = Field(default=0, ge=0, le=100)
    gauge_label: str = Field(default="")
    kpi_value: str = Field(default="")
    kpi_label: str = Field(default="")
    trend_bars: List[int] = Field(default_factory=list)


class SwissNotificationItem(BaseModel):
    app: str = Field(default="Update")
    message: str = Field(default="")
    time_label: str = Field(default="now")
    icon: str = Field(default="zap")


class SwissSpotlightSpec(BaseModel):
    query: str = Field(default="")
    results: List[str] = Field(default_factory=list)


class SwissBenchmarkSpec(BaseModel):
    metric_title: str = Field(default="")
    old_label: str = Field(default="")
    old_value: str = Field(default="")
    old_pct: int = Field(default=0, ge=0, le=100)
    new_label: str = Field(default="")
    new_value: str = Field(default="")
    new_pct: int = Field(default=0, ge=0, le=100)


class SwissDebatePollSpec(BaseModel):
    question: str = Field(default="Which tradeoff fits your setup?")
    option_a: str = Field(default="A: Option A")
    option_b: str = Field(default="B: Option B")
    comment_cta: str = Field(default="Compare Options")


class Swiss3DCtaSpec(BaseModel):
    book_title: str = Field(default="KEY TAKEAWAY")
    book_subtitle: str = Field(default="2026 SUMMARY")
    inside_heading: str = Field(default="Key Highlights")
    inside_points: List[str] = Field(default_factory=list)
    cta_pill: str = Field(default="Key Takeaway")
    icon: str = Field(default="book")


class SwissCascadeItem(BaseModel):
    label: str = Field(..., description="1-4 word crisp noun phrase")
    icon_slug: str = Field(default="sparkle", description="Brand logo slug or icon key")
    mode: Literal["sparkle", "cross", "brands"] = Field(default="sparkle")


class SwissPriceZoomSpec(BaseModel):
    brand_name: str = Field(default="Featured")
    brand_logo_slug: str = Field(default="sparkle")
    plan_name: str = Field(default="Overview")
    price: str = Field(default="")
    highlight_color: str = Field(default="rgba(239, 68, 68, 0.28)")
    features: List[str] = Field(default_factory=list)


class SwissScenePlan(BaseModel):
    component_type: Literal[
        "hub_spoke_intro",
        "persistent_hub_chapter",
        "live_media_plus_cascade",
        "kinetic_type_breather",
        "price_zoom_highlighter",
        "github_repo_proof_card",
        "hub_connector_transition",
        "kinetic_checklist_stage",
        "vertical_split_comparison",
        "before_after_wipe_slider",
        "shatter_pricing_card",
        "macos_app_window_demo",
        "multi_phone_showcase",
        "price_odometer_drop",
        "live_node_canvas",
        "terminal_command_runner",
        "chat_agent_thread",
        "bento_metric_grid",
        "notification_stack_cascade",
        "spotlight_command_bar",
        "benchmark_bar_race",
        "debate_poll_cta",
        "artifact_3d_cta",
    ]
    surface_mode: Literal["primary", "elevated_white", "contrast_slate"] = Field(default="primary")
    phrase_position: Literal["auto", "top", "bottom"] = Field(default="auto")
    kicker: str = Field(default="", description="Short 1-3 word pill badge")
    headline: str = Field(..., description="Short 2-3 word Title-Case entity/topic label")
    highlight_words: List[str] = Field(default_factory=list)
    center_icon: str = Field(default="sparkle")
    orbit_icons: List[str] = Field(default_factory=lambda: ["windows", "apple", "linux", "android", "lock", "zap"])
    orbit_brands: List[str] = Field(default_factory=list, description="Real brand/tool slugs for hub_spoke_intro satellites")
    brand_name: str = Field(default="", description="Primary brand or tool name for this scene")
    brand_domain: str = Field(default="", description="Official domain e.g. n8n.io or appflowy.io")
    github_repo: str = Field(default="", description="Optional GitHub owner/repo e.g. n8n-io/n8n")
    capture_url: str = Field(default="", description="Verified public URL for Playwright tall scroll capture")
    competitor_name: str = Field(default="", description="Competitor brand name e.g. Notion or Zapier")
    competitor_logo_slug: str = Field(default="", description="Competitor brand slug e.g. notion, zapier")
    cascade_mode: Literal["sparkle", "cross", "brands"] = Field(default="sparkle")
    cascade_items: List[SwissCascadeItem] = Field(default_factory=list)
    breather_emphasis: List[str] = Field(default_factory=list)
    price_callout: Optional[SwissPriceZoomSpec] = None
    item_number: str = Field(default="01")
    checklist_rows: List[SwissChecklistRow] = Field(default_factory=list)
    pricing: Optional[SwissPricingSpec] = None
    slider: Optional[SwissSliderSpec] = None
    window_demo: Optional[SwissWindowSpec] = None
    phones: Optional[SwissPhonesSpec] = None
    odometer: Optional[SwissOdometerSpec] = None
    canvas_nodes: List[SwissNodeSpec] = Field(default_factory=list)
    terminal: Optional[SwissTerminalSpec] = None
    chat_thread: Optional[SwissChatSpec] = None
    bento: Optional[SwissBentoSpec] = None
    notifications: List[SwissNotificationItem] = Field(default_factory=list)
    spotlight: Optional[SwissSpotlightSpec] = None
    benchmark: Optional[SwissBenchmarkSpec] = None
    debate_poll: Optional[SwissDebatePollSpec] = None
    cta_3d: Optional[Swiss3DCtaSpec] = None


def _norm_w(txt: str) -> str:
    return re.sub(r"[^a-z0-9$]+", "", txt.lower())


def _token_overlap(a: str, b: str) -> float:
    ta = {t for t in re.findall(r"[a-z0-9]+", a.lower()) if len(t) >= 3}
    tb = {t for t in re.findall(r"[a-z0-9]+", b.lower()) if len(t) >= 3}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def compact_word_boundary(text: str, max_chars: int = 36) -> str:
    """Clamp text cleanly on word boundaries (never slice mid-word)."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip(" ,:;—-")
    if len(clean) <= max_chars:
        return clean
    out: List[str] = []
    cur = 0
    for w in clean.split():
        proj = cur + len(w) + (1 if out else 0)
        if proj > max_chars:
            break
        out.append(w)
        cur = proj
    return " ".join(out).rstrip(" ,:;—-") if out else clean.split()[0][:max_chars].rstrip()


def _numeric_tokens(txt: str) -> List[str]:
    return [t.lower().replace(",", "") for t in re.findall(r"\d+(?:[.,]\d+)?", str(txt or ""))]


def _has_verified_numeric_value(val_str: str, spoken_text: str) -> bool:
    """True only when every numeric token in val_str appears verbatim in spoken_text."""
    if not val_str or _contains_banned_placeholder(val_str):
        return False
    nums = _numeric_tokens(val_str)
    if not nums:
        return False
    spoken_nums = set(_numeric_tokens(spoken_text))
    return all(n in spoken_nums for n in nums)


def _has_real_diff_lines(lines: List[str]) -> bool:
    """True only when supplied lines look like real before/after code, config, or CLI lines."""
    clean = [str(x or "").strip() for x in (lines or []) if str(x or "").strip()]
    has_minus = any(ln.startswith("- ") for ln in clean)
    has_plus = any(ln.startswith("+ ") for ln in clean)
    if not (has_minus and has_plus):
        return False
    return not any(_contains_banned_placeholder(ln) for ln in clean)


def _contains_banned_placeholder(txt: str) -> bool:
    low = (txt or "").strip().lower()
    if not low:
        return False
    if re.search(r"\b(?:tbd|todo)\b", low):
        return True
    return any(b in low for b in BANNED_PLACEHOLDER_PATTERNS)


def _is_zero_or_free_price(price_str: str) -> bool:
    low = (price_str or "").strip().lower()
    if not low or "free" in low:
        return True
    nums = re.findall(r"\d+(?:\.\d+)?", low.replace(",", ""))
    if not nums:
        return True
    return all(float(n) <= 0.0 for n in nums)


_WEAK_CONNECTOR_WORDS = {
    "maintains", "observes", "executes", "replaces", "runs", "turns", "uses", "works",
    "creates", "builds", "makes", "takes", "gives", "shows", "keeps", "moves", "stops",
    "starts", "becomes", "seems", "looks", "feels", "needs", "wants", "helps", "lets",
}


def _short_entity_title(plan: SwissScenePlan, beat: Dict[str, Any], max_words: int = 3) -> str:
    spoken = beat.get("text", "")
    raw_hl = plan.headline.strip()
    words = [w for w in raw_hl.split() if w]
    is_weak_single = len(words) == 1 and (words[0].islower() or words[0].lower() in _WEAK_CONNECTOR_WORDS)
    if not is_weak_single and not _contains_banned_placeholder(raw_hl) and 2 <= len(words) <= max_words and _token_overlap(raw_hl, spoken) < 0.75:
        return raw_hl.title() if raw_hl.islower() else raw_hl

    kws = [
        kw.strip(".,!?;:")
        for kw in (beat.get("expected_keywords") or [])
        if len(kw.strip(".,!?;:")) >= 3
        and not re.fullmatch(r"\d+", kw.strip(".,!?;:"))
        and kw.strip(".,!?;:").lower() not in _WEAK_CONNECTOR_WORDS
    ]
    if len(kws) >= 2:
        return f"{kws[0].title()} {kws[1].title()}"
    if len(kws) == 1:
        return f"{kws[0].title()} Engine"
    good_words = [w.strip(".,!?;:") for w in words if w.lower() not in _WEAK_CONNECTOR_WORDS][:max_words]
    if len(good_words) >= 2:
        return " ".join(w.title() for w in good_words)
    return (plan.kicker or f"Phase {plan.item_number or '01'}").strip().title()


_DANGLING_TAIL_WORDS = {
    "that", "this", "these", "those", "is", "are", "was", "were", "be", "been",
    "gives", "giving", "give", "for", "with", "and", "or", "but", "the", "a", "an",
    "to", "of", "in", "on", "at", "by", "from", "as", "into", "which", "who", "what",
}


_EXTRA_DANGLING = {"of", "the", "to", "had", "is", "are", "was", "were", "a", "an", "in", "on", "at", "for", "your", "this", "that", "who", "what", "with", "by", "from"}


def _clean_ui_label(label: str, max_words: int = 4) -> str:
    """Strip dangling trailing stop-words so UI labels never end mid-clause (e.g. 'Workflow Builder That')."""
    words = [w.strip(".,!?;:-") for w in (label or "").split() if w.strip(".,!?;:-")][:max_words]
    while words and (words[-1].lower() in _DANGLING_TAIL_WORDS or words[-1].lower() in _EXTRA_DANGLING):
        words.pop()
    while words and words[0].lower() in {"and", "or", "but", "that", "which", "is", "this"}:
        words.pop(0)
    return " ".join(words)


def _phrases_overlap_too_much(cand: str, existing: List[str]) -> bool:
    cw = {w.lower() for w in cand.split() if len(w) >= 2}
    if not cw:
        return True
    for ex in existing:
        ew = {w.lower() for w in ex.split() if len(w) >= 2}
        if not ew:
            continue
        if len(cw & ew) / max(1, min(len(cw), len(ew))) > 0.60:
            return True
    return False


def _extract_topic_phrases(spoken_text: str, keywords: Optional[List[str]] = None, limit: int = 4) -> List[str]:
    """Extract clean, non-overlapping 2-4 word noun/action phrases without sliding n-gram slicing."""
    phrases: List[str] = []
    for kw in (keywords or []):
        ck = _clean_ui_label(kw, max_words=4)
        if len(ck.split()) >= 2 and not _contains_banned_placeholder(ck) and not _phrases_overlap_too_much(ck, phrases):
            title_ck = ck if any(ch.isupper() for ch in ck[1:]) else ck.title()
            phrases.append(title_ck)
        if len(phrases) >= limit:
            break

    if len(phrases) < limit:
        parts = [
            p.strip(" .,!?;:-")
            for p in re.split(r"[,;—:.?!]+|\band\b|\bor\b|\bbut\b|\bwhile\b|\binstead\b", spoken_text or "", flags=re.IGNORECASE)
            if p.strip()
        ]
        for part in parts:
            cand = _clean_ui_label(part, max_words=4)
            if len(cand.split()) >= 2 and not _contains_banned_placeholder(cand) and not _phrases_overlap_too_much(cand, phrases):
                phrases.append(cand.title())
            if len(phrases) >= limit:
                break

    if not phrases:
        fallback_lbl = _clean_ui_label(spoken_text, max_words=4).title()
        phrases.append(fallback_lbl or "Overview")
    return phrases[:limit]


def parse_debate_options(spoken_text: str) -> Tuple[str, str]:
    """Extract real two-sided debate options from a closing question like 'Is this X or Y?'."""
    txt = re.sub(r"[?!.]+$", "", (spoken_text or "").strip())
    m = re.search(r"\b(?:is this|are these|would you|should|prefer)\s+(.+?)\s+\bor\b\s+(.+)$", txt, flags=re.IGNORECASE)
    if not m:
        m = re.search(r"(.{4,42})\s+\bor\b\s+(.{4,42})$", txt, flags=re.IGNORECASE)
    if m:
        left = _clean_ui_label(re.sub(r"^(?:a|an|the|just)\s+", "", m.group(1).strip(), flags=re.IGNORECASE), max_words=4)
        right = _clean_ui_label(re.sub(r"^(?:a|an|the|just)\s+", "", m.group(2).strip(), flags=re.IGNORECASE), max_words=4)
        if len(left.split()) >= 2 and len(right.split()) >= 2:
            return left.title(), right.title()
    phrases = _extract_topic_phrases(spoken_text, limit=2)
    return phrases[0], (phrases[1] if len(phrases) > 1 else "Alternative View")


def derive_topic_checklist_rows(spoken_text: str, keywords: Optional[List[str]] = None) -> List[SwissChecklistRow]:
    phrases = _extract_topic_phrases(spoken_text, keywords, limit=4)
    rows: List[SwissChecklistRow] = []
    for p in phrases[:3]:
        is_neg = any(n in p.lower() for n in ("no ", "never ", "without ", "zero ", "stop ", "limit", "pay"))
        rows.append(
            SwissChecklistRow(
                label=p,
                icon="x_circle" if is_neg else "check_circle",
                tone="negative" if is_neg else "positive",
            )
        )
    return rows


def sanitize_swiss_plan(plan: SwissScenePlan, beat: Dict[str, Any]) -> SwissScenePlan:
    """Reject and replace any banned placeholder tokens, '$0 PAID TIER', or 'X vs Y' slider rows."""
    spoken = beat.get("text", "")
    kws = beat.get("expected_keywords") or []
    phrases = _extract_topic_phrases(spoken, kws, limit=4)
    updates: Dict[str, Any] = {}

    cleaned_hl = _clean_ui_label(plan.headline, max_words=4)
    if _contains_banned_placeholder(plan.headline) or not cleaned_hl:
        updates["headline"] = _short_entity_title(plan, beat, max_words=3)
    elif cleaned_hl != plan.headline.strip():
        updates["headline"] = cleaned_hl

    if plan.checklist_rows:
        cleaned_rows: List[SwissChecklistRow] = []
        for idx, row in enumerate(plan.checklist_rows):
            lbl = _clean_ui_label(row.label, max_words=4)
            if _contains_banned_placeholder(lbl) or not lbl:
                lbl = phrases[idx % len(phrases)]
            cleaned_rows.append(row.model_copy(update={"label": lbl}))
        updates["checklist_rows"] = cleaned_rows

    if plan.cascade_items:
        cleaned_cas: List[SwissCascadeItem] = []
        single_word_count = sum(1 for item in plan.cascade_items if len(_clean_ui_label(item.label, max_words=4).split()) <= 1)
        is_split_name = (len(plan.cascade_items) >= 2 and single_word_count >= len(plan.cascade_items) - 1 and plan.cascade_mode != "brands")
        multi_phrases = [p for p in phrases if len(p.split()) >= 2] or phrases
        for idx, item in enumerate(plan.cascade_items):
            lbl = _clean_ui_label(item.label, max_words=4)
            if _contains_banned_placeholder(lbl) or not lbl or (is_split_name and len(lbl.split()) <= 1):
                lbl = multi_phrases[idx % len(multi_phrases)]
            cleaned_cas.append(item.model_copy(update={"label": lbl}))
        updates["cascade_items"] = cleaned_cas

    if plan.window_demo:
        wd = plan.window_demo
        wd_updates: Dict[str, Any] = {}
        if _contains_banned_placeholder(wd.mock_heading):
            wd_updates["mock_heading"] = plan.headline or phrases[0]
        if wd.mock_metrics:
            clean_m = [
                phrases[i % len(phrases)] if _contains_banned_placeholder(m) else " ".join(m.split()[:4])
                for i, m in enumerate(wd.mock_metrics)
            ]
            wd_updates["mock_metrics"] = clean_m[:4]
        else:
            wd_updates["mock_metrics"] = phrases[:4]
        if wd_updates:
            updates["window_demo"] = wd.model_copy(update=wd_updates)

    if plan.slider:
        sl = plan.slider
        before_clean = [
            " ".join(re.split(r"\bvs\b", x, flags=re.IGNORECASE)[0].strip().split()[:4])
            for x in (sl.before_items or [])
            if x and not _contains_banned_placeholder(x)
        ][:3]
        after_raw = sl.after_items or sl.comparison_rows or []
        after_clean = []
        for x in after_raw:
            if not x or _contains_banned_placeholder(x):
                continue
            # Never allow "X vs Y" inside the After pane
            rhs = re.split(r"\bvs\b", x, flags=re.IGNORECASE)[-1].strip()
            after_clean.append(" ".join(rhs.split()[:4]))
            if len(after_clean) >= 3:
                break
        while len(before_clean) < 3:
            before_clean.append(phrases[len(before_clean) % len(phrases)])
        while len(after_clean) < 3:
            after_clean.append(phrases[(len(after_clean) + 1) % len(phrases)])
        updates["slider"] = sl.model_copy(update={"before_items": before_clean, "after_items": after_clean})

    if plan.component_type == "shatter_pricing_card":
        pr = plan.pricing or SwissPricingSpec()
        if _is_zero_or_free_price(pr.price):
            nums = re.findall(r"\$\d+(?:,\d+)?(?:/\w+)?", spoken)
            updates["component_type"] = "price_odometer_drop"
            updates["odometer"] = SwissOdometerSpec(
                from_price=(nums[0] if nums else "Paid"),
                to_price="$0",
                label=plan.headline or phrases[0],
                savings_badge="FREE",
            )

    return plan.model_copy(update=updates) if updates else plan


def _find_word_cue_time(beat_words: List[Dict[str, Any]], keyword: str, fallback_t: float) -> float:
    kw_norm = _norm_w(keyword)
    if not kw_norm or not beat_words:
        return round(fallback_t, 2)
    for w in beat_words:
        wn = _norm_w(str(w.get("w", "")))
        if wn == kw_norm or (len(kw_norm) >= 3 and kw_norm in wn):
            return round(float(w.get("t", fallback_t)), 2)
    return round(fallback_t, 2)


def render_kinetic_phrase_block(
    sid: str,
    beat_words: List[Dict[str, Any]],
    spoken_text: str,
    highlight_words: List[str],
    st: float,
    en: float,
    font_size: int = 58,
    ink_hex: str = "#0F172A",
    muted_hex: str = "#475569",
    accent_hex: str = "#4F46E5",
) -> Tuple[str, str]:
    tokens = beat_words if beat_words else [{"w": tok, "t": st + i * 0.22} for i, tok in enumerate(spoken_text.split())]
    if not tokens:
        return f'<div id="{sid}-kphrase" class="{sid}-head headline-main swiss-kphrase" style="font-size: {font_size}px; color: #0F172A;"></div>', ""

    tokens = [{"w": tok.get("w") or tok.get("word") or "", "t": tok.get("t", tok.get("start", st))}
              for tok in tokens]
    # Keep technical terms readable and avoid carrying a phrase across a sentence.
    chunks = []
    chunk = []
    for token in tokens:
        if chunk and (len(chunk) >= 4 or sum(len(t["w"]) + 1 for t in chunk) + len(token["w"]) > 26):
            chunks.append(chunk)
            chunk = []
        chunk.append(token)
        if token["w"].endswith((".", "?", "!", ",")):
            chunks.append(chunk)
            chunk = []
    if chunk:
        chunks.append(chunk)
    hi_set = {_norm_w(hw) for hw in (highlight_words or []) if _norm_w(hw)}
    page_htmls: List[str] = []
    js_lines: List[str] = []
    global_wi = 0

    for p_idx, chunk in enumerate(chunks):
        chunk_start_t = round(st if p_idx == 0 else max(st + 0.08, float(chunk[0].get("t", st))), 2)
        next_chunk_t = (
            round(max(chunk_start_t + 0.15, float(chunks[p_idx + 1][0].get("t", en))), 2)
            if p_idx + 1 < len(chunks)
            else None
        )
        page_id = f"{sid}-kpage-{p_idx}"
        init_disp = "inline" if p_idx == 0 else "none"
        spans: List[str] = []

        if p_idx > 0:
            js_lines.append(f'    tl.set("#{page_id}", {{ display: "none", autoAlpha: 0 }}, st);')
            js_lines.append(f'    tl.set("#{page_id}", {{ display: "inline", autoAlpha: 1 }}, {chunk_start_t:.2f});')
        if next_chunk_t is not None:
            js_lines.append(f'    tl.set("#{page_id}", {{ display: "none", autoAlpha: 0 }}, {next_chunk_t:.2f});')

        for local_i, tok in enumerate(chunk):
            word_str = str(tok.get("w", "")).strip()
            if not word_str:
                continue
            wn = _norm_w(word_str)
            is_power = bool(
                wn in hi_set
                or re.search(r"[\d$₹%]", word_str)
                or (len(word_str) >= 4 and word_str[0].isupper() and global_wi > 0)
            )
            cls = "swiss-kword is-power" if is_power else "swiss-kword"
            spans.append(f'<span id="{sid}-kw-{global_wi}" class="{cls}">{html.escape(word_str)}</span>')

            raw_t = float(tok.get("t", chunk_start_t))
            t_word = round(max(raw_t, chunk_start_t) if local_i == 0 else max(chunk_start_t + 0.04, min(en - 0.12, raw_t)), 2)
            if local_i > 0 and t_word > chunk_start_t + 0.03:
                js_lines.append(f'    tl.set("#{sid}-kw-{global_wi}", {{ autoAlpha: 0.45, y: 10, color: "{muted_hex}" }}, {chunk_start_t:.2f});')
            target_color = accent_hex if is_power else "#0F172A"
            js_lines.append(
                f'    tl.fromTo("#{sid}-kw-{global_wi}", {{ y: 12, autoAlpha: 0.45, color: "{muted_hex}", fontWeight: 600 }}, '
                f'{{ y: 0, autoAlpha: 1, color: "{target_color}", '
                f'fontWeight: {800 if is_power else 700}, scale: {1.03 if is_power else 1.0}, '
                f'duration: 0.16, ease: "power3.out" }}, {t_word:.2f});'
            )
            global_wi += 1

        page_htmls.append(f'<span id="{page_id}" class="swiss-kpage" style="display:{init_disp};">{" ".join(spans)}</span>')

    phrase_html = (
        f'<div id="{sid}-kphrase" class="{sid}-head headline-main swiss-kphrase swiss-kinetic-caption" '
        f'style="font-size: {font_size}px; color: #0F172A !important;">'
        + " ".join(page_htmls)
        + "</div>"
    )
    return phrase_html, "\n".join(js_lines)


def _render_logo_or_icon(
    slug: str,
    resolved_logos: Optional[Dict[str, str]],
    size_px: int = 56,
    fallback_icon: str = "sparkle",
) -> str:
    clean_slug = re.sub(r"[^a-z0-9]+", "", (slug or "").strip().lower())
    logo_rel = (resolved_logos or {}).get(clean_slug) or (resolved_logos or {}).get(slug or "")
    if logo_rel:
        return (
            f'<img class="swiss-brand-logo" src="{html.escape(logo_rel)}" alt="" '
            f'style="width:{size_px}px;height:{size_px}px;object-fit:contain;" />'
        )
    return get_swiss_icon(clean_slug or fallback_icon, size_px, "currentColor")


def _render_hub_spoke_intro(
    sid: str,
    plan: SwissScenePlan,
    st: float,
    en: float,
    cues: Dict[str, float],
    resolved_logos: Optional[Dict[str, str]] = None,
) -> Tuple[str, str, List[float]]:
    """Opening hub with real harvested tool/competitor logos + localized dot-grid halo + HFMotion.blurReveal."""
    orb_list = (plan.orbit_brands or plan.orbit_icons or ["windows", "apple", "linux", "android", "lock", "zap"])[:6]
    cx, cy = 470, 355
    sat_coords = [(470, 92), (710, 226), (710, 494), (470, 628), (230, 494), (230, 226)][: len(orb_list)]

    lines_svg: List[str] = []
    sats_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []

    hub_slug = plan.brand_name or plan.center_icon or "sparkle"
    hub_inner = _render_logo_or_icon(hub_slug, resolved_logos, size_px=96, fallback_icon=plan.center_icon)

    seen_logo_srcs: Set[str] = set()
    hub_src_m = re.search(r'src="([^"]+)"', hub_inner)
    if hub_src_m:
        seen_logo_srcs.add(hub_src_m.group(1))

    concept_icons = ["lock", "smartphone", "shield", "credit_card", "terminal", "globe", "sparkle", "zap", "layers"]
    used_concept_icons: Set[str] = set()

    span = max(1.0, en - st)
    for idx, (slug_key, (sx, sy)) in enumerate(zip(orb_list, sat_coords)):
        line_id = f"{sid}-spoke-{idx}"
        sat_id = f"{sid}-sat-{idx}"
        pop_t = round(st + 0.14 + idx * min(0.45, (span * 0.72) / max(1, len(orb_list))), 2)
        clicks.append(pop_t)
        lines_svg.append(
            f'<line id="{line_id}" x1="{cx}" y1="{cy}" x2="{sx}" y2="{sy}" '
            f'stroke="var(--swiss-dot, #CBD5E1)" stroke-width="3.5" stroke-dasharray="9 9" stroke-linecap="round" />'
        )
        sat_inner = _render_logo_or_icon(slug_key, resolved_logos, size_px=52, fallback_icon="zap")
        sat_src_m = re.search(r'src="([^"]+)"', sat_inner)
        if sat_src_m:
            src_val = sat_src_m.group(1)
            if src_val in seen_logo_srcs:
                # Never clone the same brand logo onto multiple satellites; pick a distinct concept SVG icon
                next_ico = next((c for c in concept_icons if c not in used_concept_icons), concept_icons[idx % len(concept_icons)])
                used_concept_icons.add(next_ico)
                sat_inner = get_swiss_icon(next_ico, 52, "currentColor")
            else:
                seen_logo_srcs.add(src_val)
        sats_html.append(
            f'<div id="{sat_id}" class="swiss-sat-medallion" style="left: {sx - 56}px; top: {sy - 56}px; width: 112px; height: 112px;">'
            f'{sat_inner}</div>'
        )
        js_lines.append(
            f'    HFMotion.addDrawSVGLine(tl, "#{line_id}", {max(st + 0.04, pop_t - 0.10):.2f}, 0.24, "power2.out", st);'
        )
        js_lines.append(
            f'    HFMotion.blurReveal(tl, "#{sat_id}", {pop_t:.2f}, {{ duration: 0.28, y: 14, blur: 7, sceneStart: st }});'
        )
    hub_pill_text = compact_word_boundary(plan.headline, 28) if len(plan.headline.split()) <= 4 else (plan.kicker or "CORE STACK")
    body_html = f"""
    <div class="swiss-hub-stage" style="position: relative; width: 940px; height: 720px; align-self: center; transform: scale(0.82); transform-origin: center center; color: var(--swiss-ink, #111114);">
      <div class="swiss-halo-patch" style="left: {cx - 230}px; top: {cy - 230}px;"></div>
      <svg width="940" height="720" viewBox="0 0 940 720" style="position: absolute; inset: 0; pointer-events: none; z-index: 2;">
        <circle id="{sid}-pulse-ring" cx="{cx}" cy="{cy}" r="145" fill="none" stroke="var(--swiss-accent, #2563EB)" stroke-width="3" stroke-dasharray="14 10" opacity="0.5" />
        {"".join(lines_svg)}
      </svg>
      {"".join(sats_html)}
      <div id="{sid}-hub-center" class="swiss-hub-medallion" style="left: {cx - 103}px; top: {cy - 103}px; width: 206px; height: 206px;">
        {hub_inner}
      </div>
      <div id="{sid}-hub-pill" style="position: absolute; left: 50%; top: {cy + 92}px; transform: translateX(-50%); z-index: 6;">
        <div class="swiss-pill-3d">{html.escape(hub_pill_text)}</div>
      </div>
    </div>"""

    if st <= 0.05:
        js_lines.append(
            f'    tl.set("#{sid}-hub-center", {{ autoAlpha: 1, opacity: 1, filter: "blur(0px)" }}, 0);'
        )
        js_lines.append(
            f'    tl.fromTo("#{sid}-hub-center", {{ scale: 0.94 }}, {{ scale: 1.0, duration: 0.22, ease: "power2.out" }}, 0);'
        )
    else:
        js_lines.append(
            f'    HFMotion.blurReveal(tl, "#{sid}-hub-center", st + 0.02, {{ duration: 0.32, y: 18, blur: 8, sceneStart: st }});'
        )
    js_lines.append(
        f'    tl.to("#{sid}-pulse-ring", {{ rotation: 90, scale: 1.08, transformOrigin: "50% 50%", duration: {max(1.2, span - 0.1):.2f}, ease: "none" }}, st + 0.05);'
    )
    js_lines.append(
        f'    HFMotion.blurReveal(tl, "#{sid}-hub-pill", st + 0.14, {{ duration: 0.24, y: 14, blur: 6, sceneStart: st }});'
    )
    js_lines.append(
        f'    HFMotion.addBeatPunch(tl, "#{sid}-hub-pill", {round(min(en - 0.35, st + span * 0.68), 2):.2f});'
    )
    return body_html, "\n".join(js_lines), clicks


def _render_hub_connector_transition(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    num_txt = plan.kicker or f"Step {plan.item_number or '01'}"
    short_title = _short_entity_title(plan, beat, max_words=3)
    clicks = [round(cues.get("c2", st + 0.45), 2)]

    body_html = f"""
    <div style="position: relative; width: 940px; height: 680px; align-self: center; transform: scale(0.82); transform-origin: center center; display: flex; flex-direction: column; align-items: center; justify-content: center; color: var(--swiss-ink, #111114);">
      <svg width="940" height="680" viewBox="0 0 940 680" style="position: absolute; inset: 0; pointer-events: none;">
        <line id="{sid}-vstem" x1="470" y1="560" x2="470" y2="230" stroke="var(--swiss-accent, #2563EB)" stroke-width="4" stroke-dasharray="11 9" stroke-linecap="round" />
      </svg>
      <div id="{sid}-pop-node" style="position: relative; z-index: 5; display: flex; flex-direction: column; align-items: center; gap: 24px; margin-bottom: 120px;">
        <div class="swiss-pill-3d">{html.escape(num_txt)}</div>
        <div class="swiss-hub-medallion" style="position: relative; width: 196px; height: 196px;">
          {get_swiss_icon(plan.center_icon, 74, "currentColor")}
        </div>
        <div class="swiss-card swiss-connector-title" style="padding: 20px 44px; font-size: 40px; font-weight: 800; letter-spacing: -0.025em;">
          {html.escape(short_title)}
        </div>
      </div>
      <div id="{sid}-base-hub" class="swiss-sat-medallion" style="position: absolute; left: 418px; top: 545px; width: 104px; height: 104px;">
        {get_swiss_icon("sparkle", 38, "currentColor")}
      </div>
    </div>"""

    c2 = clicks[0]
    js_lines = [
        f'    tl.fromTo("#{sid}-base-hub", {{ y: -210, scale: 1.20 }}, {{ y: 0, scale: 1.0, duration: 0.34, ease: "power3.inOut" }}, st + 0.04);',
        f'    HFMotion.addDrawSVGLine(tl, "#{sid}-vstem", {st + 0.14:.2f}, 0.26, "power2.out", st);',
        f'    tl.set("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.65, y: 36 }}, st);',
        f'    tl.fromTo("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.65, y: 36 }}, {{ autoAlpha: 1, scale: 1.0, y: 0, duration: 0.34, ease: "back.out(1.6)" }}, {max(st + 0.22, c2 - 0.10):.2f});',
    ]
    return body_html, "\n".join(js_lines), clicks


def _render_kinetic_checklist_stage(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    raw_rows = list(plan.checklist_rows[:4])
    if len(raw_rows) < 3:
        topic_rows = derive_topic_checklist_rows(beat.get("text", ""), beat.get("expected_keywords"))
        for tr in topic_rows:
            if len(raw_rows) >= 3:
                break
            if not any(tr.label.lower() == r.label.lower() for r in raw_rows):
                raw_rows.append(tr)

    cue_times = [
        round(max(st + 0.06, float(cues.get("c1", st)) + 0.06), 2),
        round(float(cues.get("c2", st + 0.28 * (en - st))), 2),
        round(float(cues.get("c3", st + 0.56 * (en - st))), 2),
        round(min(en - 0.32, float(cues.get("c4", en - 0.45))), 2),
    ]

    rows_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []

    for ri, row in enumerate(raw_rows):
        row_id = f"{sid}-row-{ri}"
        badge_id = f"{sid}-rowb-{ri}"
        enter_t = cue_times[min(ri, len(cue_times) - 1)]
        clicks.append(enter_t)

        concise_label = " ".join(row.label.strip().split()[:5])
        is_neg = (row.tone == "negative")
        badge_bg = "#FEE2E2" if is_neg else "var(--swiss-accent-soft, #DBEAFE)"
        badge_fg = "#DC2626" if is_neg else "var(--swiss-accent, #2563EB)"
        icon_name = "x_circle" if is_neg else (row.icon or "check_circle")

        rows_html.append(
            f'<div id="{row_id}" class="swiss-checklist-row{" is-negative" if is_neg else ""}">'
            f'  <div id="{badge_id}" class="swiss-row-badge" style="background: {badge_bg}; color: {badge_fg};">'
            f'    {get_swiss_icon(icon_name, 34, "currentColor")}'
            f'  </div>'
            f'  <span class="swiss-row-text">{html.escape(concise_label)}</span>'
            f'</div>'
        )
        if ri > 0:
            js_lines.append(f'    tl.set("#{row_id}", {{ autoAlpha: 0, y: 26 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{row_id}", {{ autoAlpha: 0, y: 26, scale: 0.96 }}, '
            f'{{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.26, ease: "power3.out" }}, {enter_t:.2f});'
        )
        js_lines.append(
            f'    tl.fromTo("#{badge_id}", {{ scale: 0.6 }}, {{ scale: 1.0, duration: 0.26, ease: "back.out(1.7)" }}, {enter_t:.2f});'
        )

    body_html = f'<div class="swiss-checklist-wrap">{"".join(rows_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_before_after_wipe_slider(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], img_filename: str, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    """Clean two-panel vertical split comparison card (Before top vs After bottom, zero slider clipping)."""
    sl = plan.slider or SwissSliderSpec()
    before_lbl = html.escape(sl.before_label or "BEFORE")
    after_lbl = html.escape(sl.after_label or "AFTER")
    topic_phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=4)
    before_items = (sl.before_items or topic_phrases[:3])[:3]
    after_items = (sl.after_items or topic_phrases[1:4] or topic_phrases[:3])[:3]

    before_rows_html = "".join(
        f'<div style="display:flex;align-items:center;gap:14px;padding:16px 24px;border-radius:16px;'
        f'background:#FFFFFF;border:1px solid rgba(220,38,38,0.16);">'
        f'{get_swiss_icon("x_circle", 24, "#DC2626")}'
        f'<span style="font-size:24px;font-weight:800;color:#7F1D1D;">{html.escape(" ".join(r.split()[:5]))}</span></div>'
        for r in before_items
    )
    after_rows_html = "".join(
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:14px;padding:16px 24px;'
        f'border-radius:16px;background:#FFFFFF;border:1px solid rgba(37,99,235,0.18);">'
        f'<span style="font-size:24px;font-weight:800;color:#0F172A !important;">{html.escape(" ".join(r.split()[:5]))}</span>'
        f'{get_swiss_icon("check_circle", 24, "#10B981")}</div>'
        for r in after_items
    )

    body_html = f"""
    <div id="{sid}-split-card" style="width: 100%; max-width: 780px; align-self: center; display: flex; flex-direction: column; gap: 20px;">
      <div id="{sid}-before-panel" class="swiss-card" style="padding: 26px 30px; background: linear-gradient(155deg,#FEF2F2,#F8FAFC); display: flex; flex-direction: column; gap: 14px;">
        <div style="display:inline-flex;align-self:flex-start;padding:7px 18px;border-radius:999px;background:#991B1B;color:#FFFFFF;font-size:18px;font-weight:900;letter-spacing:0.06em;">{before_lbl}</div>
        {before_rows_html}
      </div>
      <div id="{sid}-after-panel" class="swiss-card" style="padding: 26px 30px; background: linear-gradient(155deg,#EFF6FF,#FFFFFF); display: flex; flex-direction: column; gap: 14px;">
        <div style="display:inline-flex;align-self:flex-start;padding:7px 18px;border-radius:999px;background:var(--swiss-accent,#2563EB);color:#FFFFFF;font-size:18px;font-weight:900;letter-spacing:0.06em;">{after_lbl}</div>
        {after_rows_html}
      </div>
    </div>"""

    c2 = cues.get("c2", round(st + 0.35, 2))
    js_lines = [
        f'    tl.fromTo("#{sid}-before-panel", {{ y: 20, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, {st + 0.04:.2f});',
        f'    tl.fromTo("#{sid}-after-panel", {{ y: 24, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.30, ease: "power3.out" }}, {c2:.2f});',
    ]
    return body_html, "\n".join(js_lines), [round(st + 0.04, 2), c2]


def _render_shatter_pricing_card(
    sid: str,
    plan: SwissScenePlan,
    beat_words: List[Dict[str, Any]],
    st: float,
    en: float,
    cues: Dict[str, float],
) -> Tuple[str, str, List[float], List[float]]:
    pr = plan.pricing or SwissPricingSpec()
    span = max(1.2, en - st)
    target_shatter = st + max(1.6, span * 0.68)
    latest_safe = en - 1.10 if span >= 2.3 else en - 0.65
    trigger_t = round(max(st + span * 0.56, min(latest_safe, target_shatter)), 2)

    card_bg = "#141519" if pr.dark_card else "#FFFFFF"
    card_ink = "#FFFFFF" if pr.dark_card else "#111114"
    sub_ink = "#9CA3AF" if pr.dark_card else "#6B7280"
    border_css = "rgba(255,255,255,0.12)" if pr.dark_card else "rgba(17,17,20,0.10)"

    feat_html = "".join(
        f'<div style="display:flex;align-items:center;gap:14px;font-size:27px;font-weight:600;color:{sub_ink};">'
        f'{get_swiss_icon("check_circle", 26, "#60A5FA" if pr.dark_card else "#2563EB")}'
        f'<span>{html.escape(f)}</span></div>'
        for f in pr.features[:3]
    )
    badge_txt = html.escape((pr.tier_badge or "PAID TIER").upper())
    inner_card = f"""
      <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
        <span style="font-size:28px;font-weight:800;letter-spacing:-0.02em;color:{card_ink};">{html.escape(pr.plan_name)}</span>
        <span style="background:rgba(239,68,68,0.18);color:#EF4444;padding:8px 16px;border-radius:999px;font-size:19px;font-weight:800;">{badge_txt}</span>
      </div>
      <div id="{sid}-price-badge" style="font-size:82px;font-weight:900;letter-spacing:-0.04em;color:{card_ink};line-height:1.04;margin:10px 0;">
        {html.escape(pr.price)}
      </div>
      <div style="display:flex;flex-direction:column;gap:14px;width:100%;">{feat_html}</div>
      <div style="margin-top:14px;width:100%;padding:18px;border-radius:18px;background:var(--swiss-accent,#2563EB);color:#FFFFFF;font-size:26px;font-weight:800;text-align:center;">
        {html.escape(pr.cta_label)}
      </div>"""

    card_box_style = (
        f"width: 680px; padding: 44px 46px; border-radius: 32px; background: {card_bg}; "
        f"border: 1.5px solid {border_css}; box-shadow: 0 28px 64px rgba(0,0,0,0.22); "
        f"display: flex; flex-direction: column; align-items: flex-start; gap: 18px;"
    )

    if pr.effect_mode == "zoom_punch":
        body_html = f"""
        <div style="position: relative; width: 940px; height: 660px; align-self: center; transform: scale(0.82); transform-origin: center center; display: flex; align-items: center; justify-content: center;">
          <div id="{sid}-price-intact" style="{card_box_style} transform-origin: 50% 34%; will-change: transform;">
            {inner_card}
          </div>
        </div>"""
        js_lines = [
            f'    tl.fromTo("#{sid}-price-intact", {{ scale: 0.92, y: 24 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, st);',
            f'    tl.to("#{sid}-price-intact", {{ scale: 1.24, duration: 0.42, ease: "power3.inOut" }}, {trigger_t:.2f});',
        ]
        return body_html, "\n".join(js_lines), [], []

    pre_t = round(max(st + 0.12, trigger_t - 0.14), 2)
    crack_svg = f"""
      <svg id="{sid}-crack-svg" viewBox="0 0 680 420" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:8;opacity:0;">
        <path class="{sid}-crack-path" d="M340,210 L260,120 L190,40 M340,210 L440,115 L560,35 M340,210 L215,245 L70,295 M340,210 L465,260 L615,345 M340,210 L325,330 L290,410"
              fill="none" stroke="#EF4444" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"
              stroke-dasharray="480" stroke-dashoffset="480" />
      </svg>"""

    shard_polys = [
        ("0% 0%, 27% 0%, 24% 35%, 0% 31%", -340, -260, -34),
        ("27% 0%, 54% 0%, 50% 32%, 24% 35%", -110, -320, -18),
        ("54% 0%, 79% 0%, 75% 36%, 50% 32%", 140, -290, 22),
        ("79% 0%, 100% 0%, 100% 34%, 75% 36%", 340, -220, 40),
        ("0% 31%, 24% 35%, 28% 69%, 0% 66%", -390, 60, -28),
        ("24% 35%, 50% 32%, 53% 66%, 28% 69%", -140, 180, 15),
        ("50% 32%, 75% 36%, 72% 70%, 53% 66%", 160, 150, -24),
        ("75% 36%, 100% 34%, 100% 68%, 72% 70%", 380, 80, 32),
        ("0% 66%, 28% 69%, 25% 100%, 0% 100%", -320, 340, -42),
        ("28% 69%, 53% 66%, 51% 100%, 25% 100%", -90, 390, 20),
        ("53% 66%, 72% 70%, 76% 100%, 51% 100%", 120, 370, -16),
        ("72% 70%, 100% 68%, 100% 100%, 76% 100%", 350, 320, 36),
    ]
    shards_html: List[str] = []
    js_lines = [
        f'    tl.fromTo("#{sid}-price-intact", {{ scale: 0.92, y: 20 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.26, ease: "power3.out" }}, st);',
        f'    tl.set("#{sid}-crack-svg", {{ opacity: 1 }}, {pre_t:.2f});',
        f'    tl.to(".{sid}-crack-path", {{ strokeDashoffset: 0, duration: 0.13, ease: "power2.out" }}, {pre_t:.2f});',
        f'    tl.to("#{sid}-price-intact", {{ x: -2, duration: 0.03 }}, {pre_t:.2f});',
        f'    tl.to("#{sid}-price-intact", {{ x: 2, duration: 0.04 }}, {round(pre_t + 0.03, 2):.2f});',
        f'    tl.to("#{sid}-price-intact", {{ x: 0, duration: 0.04 }}, {round(pre_t + 0.07, 2):.2f});',
        f'    tl.set("#{sid}-price-intact", {{ autoAlpha: 0 }}, {trigger_t:.2f});',
        f'    tl.set("#{sid}-crack-svg", {{ opacity: 0 }}, {trigger_t:.2f});',
        f'    tl.set("#{sid}-replacement-pill", {{ autoAlpha: 0, scale: 0.5 }}, st);',
        f'    tl.fromTo("#{sid}-replacement-pill", {{ autoAlpha: 0, scale: 0.5, y: 24 }}, {{ autoAlpha: 1, scale: 1.06, y: 0, duration: 0.34, ease: "back.out(1.7)" }}, {round(trigger_t + 0.14, 2):.2f});',
    ]

    for si, (poly, dx, dy, rot) in enumerate(shard_polys):
        sh_id = f"{sid}-shard-{si}"
        shards_html.append(
            f'<div id="{sh_id}" class="swiss-shard" data-layout-ignore="true" style="{card_box_style} position: absolute; inset: 0; '
            f'clip-path: polygon({poly}); opacity: 0; pointer-events: none; will-change: transform, opacity;">'
            f'{inner_card}</div>'
        )
        js_lines.append(
            f'    tl.fromTo("#{sh_id}", {{ autoAlpha: 1, x: 0, y: 0, rotation: 0, scale: 1 }}, '
            f'{{ autoAlpha: 0, x: {dx}, y: {dy}, rotation: {rot}, scale: 0.86, duration: 0.55, ease: "power2.out" }}, {trigger_t:.2f});'
        )

    body_html = f"""
    <div style="position: relative; width: 940px; height: 660px; align-self: center; transform: scale(0.82); transform-origin: center center; display: flex; align-items: center; justify-content: center;">
      <div data-layout-ignore="true" style="position: relative; width: 680px;">
        <div id="{sid}-price-intact" style="{card_box_style}">
          {inner_card}
        </div>
        {crack_svg}
        {"".join(shards_html)}
      </div>
      <div id="{sid}-replacement-pill" class="swiss-pill-3d" style="position: absolute; font-size: 42px; padding: 24px 48px; z-index: 12;">
        {get_swiss_icon("sparkle", 38, "currentColor")}
        <span>{html.escape(pr.replacement_pill or "FREE ALTERNATIVE")}</span>
      </div>
    </div>"""
    return body_html, "\n".join(js_lines), [round(trigger_t + 0.14, 2)], [trigger_t]


def _infer_mockup_type(wd: SwissWindowSpec, spoken_text: str) -> str:
    if wd.mockup_type and wd.mockup_type != "auto":
        return wd.mockup_type
    low = f"{wd.window_title} {wd.mock_heading} {spoken_text}".lower()
    if any(k in low for k in ("approve", "approval", "permission", "security", "guardrail", "confirm", "tap", "pause", "verify")):
        return "approval_modal"
    if any(k in low for k in ("ambient", "always-on", "always on", "every app", "across apps", "engine")):
        return "ambient_workspace_hud"
    if any(k in low for k in ("github", "pull request", "pr ", "bug", "test", "code", "devops", "merge", "repo")):
        return "github_pr_diff"
    if any(k in low for k in ("email", "inbox", "calendar", "meeting", "schedule")):
        return "inbox_triage"
    if any(k in low for k in ("crm", "ticket", "salesforce", "support", "escalat", "customer", "pipeline")):
        return "crm_pipeline"
    return "comparison_table"


def _render_native_macos_mockup(
    sid: str,
    wd: SwissWindowSpec,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    spoken_text: str,
    st: float,
    en: float,
    cues: Dict[str, float],
) -> Tuple[str, str, str, List[float]]:
    mtype = _infer_mockup_type(wd, spoken_text)
    c2 = round(float(cues.get("c2", st + 0.30 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.58 * (en - st))), 2)
    clicks: List[float] = [c2, c3]

    if mtype == "inbox_triage":
        url_label = compact_word_boundary(wd.window_title or "Workflow Queue", 36)
        rows = [
            ("Urgent Client Renewal", "Draft Ready", "#DCFCE7", "#15803D"),
            ("Vendor Quote Review", "Booked 2 PM", "#DBEAFE", "#1D4ED8"),
            ("Weekly Digest Sync", "Filed Cleanly", "#EDE9FE", "#5B21B6"),
        ]
        rows_html = "".join(
            f'<div id="{sid}-mi-{ri}" style="display:flex;align-items:center;justify-content:space-between;'
            f'padding:20px 24px;border-radius:16px;background:#F9FAFB;border:1px solid rgba(17,17,20,0.08);">'
            f'<div style="display:flex;align-items:center;gap:14px;">{get_swiss_icon("document", 26, "#111114")}'
            f'<span style="font-size:25px;font-weight:800;color:#111114;">{lbl}</span></div>'
            f'<span id="{sid}-mb-{ri}" style="background:{bg};color:{fg};padding:8px 16px;border-radius:999px;font-size:18px;font-weight:800;">{tag}</span></div>'
            for ri, (lbl, tag, bg, fg) in enumerate(rows)
        )
        inner = f"""
        <div style="padding:32px;display:flex;flex-direction:column;gap:18px;height:100%;background:#FFFFFF;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:30px;font-weight:900;color:#111114;">{html.escape(wd.mock_heading or "Inbox Workflow")}</span>
            <span style="font-size:18px;font-weight:800;color:#10B981;">3 HANDLED</span>
          </div>
          {rows_html}
          <div id="{sid}-cal-slot" style="margin-top:auto;padding:18px 24px;border-radius:16px;background:#111114;color:#FFFFFF;display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:22px;font-weight:700;">Calendar Slot Locked • Tue 2:00 PM</span>
            {get_swiss_icon("check_circle", 26, "#34D399")}
          </div>
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-mi-0, #{sid}-mi-1, #{sid}-mi-2", {{ x: -24, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.24, ease: "power3.out" }}, st + 0.10);',
            f'    tl.fromTo("#{sid}-mb-0, #{sid}-mb-1, #{sid}-mb-2", {{ scale: 0.7 }}, {{ scale: 1.0, stagger: 0.14, duration: 0.24, ease: "back.out(1.7)" }}, {c2:.2f});',
            f'    tl.fromTo("#{sid}-cal-slot", {{ y: 18, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.26, ease: "power3.out" }}, {c3:.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    if mtype == "github_pr_diff" and _has_real_diff_lines(wd.mock_metrics or []):
        url_label = compact_word_boundary(wd.window_title or "Code Diff", 38)
        diff_lines = [ln.strip() for ln in (wd.mock_metrics or []) if ln.strip().startswith(("- ", "+ "))][:4]
        diff_html = "".join(
            (
                f'<div id="{sid}-diff-{di}" style="padding:14px 18px;border-radius:12px;'
                f'background:{"rgba(248,113,113,0.14)" if ln.startswith("- ") else "rgba(74,222,128,0.14)"};'
                f'border-left:4px solid {"#F87171" if ln.startswith("- ") else "#4ADE80"};font-size:20px;">'
                f'{html.escape(ln)}</div>'
            )
            for di, ln in enumerate(diff_lines, start=1)
        )
        inner = f"""
        <div style="padding:30px;display:flex;flex-direction:column;gap:16px;height:100%;background:#0F172A;color:#F8FAFC;font-family:'JetBrains Mono',monospace;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:24px;font-weight:800;">{html.escape(compact_word_boundary(wd.mock_heading or "Verified Diff", 34))}</span>
          </div>
          {diff_html}
        </div>"""
        diff_ids = ", ".join(f"#{sid}-diff-{di}" for di in range(1, len(diff_lines) + 1))
        js = [
            f'    tl.fromTo("{diff_ids}", {{ x: -20, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.24, ease: "power2.out" }}, st + 0.10);',
        ]
        return url_label, inner, "\n".join(js), clicks

    if mtype == "approval_modal":
        url_label = compact_word_boundary(wd.window_title or "Approval Check", 36)
        inner = f"""
        <div style="padding:36px;display:flex;align-items:center;justify-content:center;height:100%;background:linear-gradient(160deg,#F8FAFC,#EEF2FF);">
          <div id="{sid}-modal-box" style="width:760px;background:#FFFFFF;border-radius:26px;padding:34px;border:1px solid rgba(17,17,20,0.10);box-shadow:0 24px 60px rgba(0,0,0,0.10);display:flex;flex-direction:column;gap:22px;">
            <div style="display:flex;align-items:center;gap:14px;">
              {get_swiss_icon("shield", 34, "#2563EB")}
              <span style="font-size:32px;font-weight:900;color:#111114;">{html.escape(wd.mock_heading or "Safety Check")}</span>
            </div>
            <div style="font-size:24px;font-weight:600;color:#4B5563;line-height:1.35;">
              External action paused for 1-tap approval before final execution.
            </div>
            <div style="display:flex;gap:16px;margin-top:8px;">
              <div style="flex:1;padding:18px;border-radius:16px;background:#F3F4F6;color:#4B5563;font-size:24px;font-weight:800;text-align:center;">Inspect Log</div>
              <div id="{sid}-approve-btn" style="flex:1;padding:18px;border-radius:16px;background:#111114;color:#FFFFFF;font-size:24px;font-weight:800;text-align:center;">Approve ✓</div>
            </div>
          </div>
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-modal-box", {{ scale: 0.92, y: 22 }}, {{ scale: 1.0, y: 0, duration: 0.28, ease: "back.out(1.5)" }}, st + 0.10);',
            f'    tl.to("#{sid}-approve-btn", {{ scale: 0.92, backgroundColor: "#16A34A", duration: 0.12 }}, {c3:.2f});',
            f'    tl.to("#{sid}-approve-btn", {{ scale: 1.04, duration: 0.18, ease: "back.out(1.7)" }}, {round(c3 + 0.12, 2):.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    # Topic-specific summary cards (ZERO benchmark.local / CLOUD / SELF-HOST strings)
    url_label = html.escape(wd.window_title or "Overview")
    topic_metrics = _extract_topic_phrases(spoken_text, beat.get("expected_keywords"), limit=4)
    metrics = [m for m in (wd.mock_metrics or []) if m and not _contains_banned_placeholder(m)][:4]
    if not metrics:
        metrics = topic_metrics[:4]
    rows_html = "".join(
        f'<div id="{sid}-cmp-{ri}" style="display:flex;align-items:center;justify-content:space-between;gap:14px;'
        f'padding:20px 24px;border-radius:16px;background:#F9FAFB;border:1px solid rgba(17,17,20,0.06);">'
        f'<span style="font-size:25px;font-weight:800;color:#111114;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(" ".join(m.split()[:5]))}</span>'
        f'{get_swiss_icon("check_circle", 24, "#2563EB")}</div>'
        for ri, m in enumerate(metrics[:4])
    )
    inner = f"""
    <div style="padding:32px;display:flex;flex-direction:column;justify-content:center;gap:16px;height:100%;background:#FFFFFF;">
      <div style="font-size:22px;font-weight:900;color:#111114;letter-spacing:-0.02em;">{html.escape(wd.mock_heading or "Summary")}</div>
      {rows_html}
    </div>"""
    js = [
        f'    tl.fromTo("#{sid}-cmp-0, #{sid}-cmp-1, #{sid}-cmp-2, #{sid}-cmp-3", {{ y: 20, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, stagger: 0.14, duration: 0.25, ease: "power3.out" }}, st + 0.10);',
    ]
    return url_label, inner, "\n".join(js), clicks


def _render_macos_app_window_demo(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    img_filename: str,
    web_img_filename: str,
    spoken_text: str,
    st: float,
    en: float,
    cues: Dict[str, float],
) -> Tuple[str, str, List[float]]:
    wd = plan.window_demo or SwissWindowSpec()
    chosen_img = web_img_filename or img_filename
    span = max(1.0, en - st)

    if chosen_img:
        display_url = html.escape(compact_word_boundary((wd.url or wd.window_title or plan.brand_domain or "Source View").replace("https://", ""), 46))
        viewport_inner = (
            f'<img id="{sid}-win-scroll" src="./assets/{html.escape(chosen_img)}" alt="" '
            f'style="width: 100%; height: auto; min-height: 100%; object-fit: cover; display: block; will-change: transform;" />'
        )
        click_t = round(st + span * 0.55, 2)
        extra_js = [
            f'    tl.fromTo("#{sid}-win-scroll", {{ y: 0 }}, {{ y: -110, duration: {max(0.8, span - 0.3):.2f}, ease: "sine.inOut" }}, st + 0.15);',
        ]
        clicks = [click_t]
    else:
        raw_url, viewport_inner, mockup_js, clicks = _render_native_macos_mockup(
            sid, wd, plan, beat, spoken_text, st, en, cues
        )
        display_url = html.escape(raw_url)
        extra_js = [mockup_js]
        click_t = clicks[-1] if clicks else round(st + span * 0.55, 2)

    body_html = f"""
    <div id="{sid}-mac-wrap" class="swiss-macos-frame" style="width: 940px; height: 660px; align-self: center; transform: scale(0.82); transform-origin: center center;">
      <div class="swiss-macos-bar">
        <div class="swiss-traffic-dots">
          <span style="background:#FF5F56;"></span>
          <span style="background:#FFBD2E;"></span>
          <span style="background:#27C93F;"></span>
        </div>
        <div class="swiss-url-pill">{get_swiss_icon("lock", 16, "#6B7280")}<span>{display_url}</span></div>
      </div>
      <div class="swiss-macos-viewport" style="position: relative; width: 100%; height: 602px; overflow: hidden; background: #FFFFFF;">
        {viewport_inner}
        <div id="{sid}-cursor" style="position: absolute; left: 600px; top: 370px; z-index: 15; pointer-events: none; filter: drop-shadow(0 6px 12px rgba(0,0,0,0.22));">
          {get_swiss_icon("cursor", 40, "#111114")}
        </div>
      </div>
    </div>"""

    js_lines = [
        f'    tl.fromTo("#{sid}-mac-wrap", {{ y: 28, scale: 0.94, rotationX: 4, rotationY: -3 }}, {{ y: 0, scale: 1.0, rotationX: 1.5, rotationY: -1.5, duration: 0.42, ease: "power3.out" }}, st);',
        *extra_js,
        f'    tl.fromTo("#{sid}-cursor", {{ x: 140, y: 120 }}, {{ x: -160, y: -120, duration: {max(0.6, span * 0.52):.2f}, ease: "power2.inOut" }}, st + 0.10);',
        f'    HFMotion.addBeatPunch(tl, "#{sid}-cursor", {click_t:.2f}, 0.82);',
    ]
    return body_html, "\n".join(js_lines), clicks


def _render_multi_phone_showcase(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float
) -> Tuple[str, str, List[float]]:
    """Render 3 distinct bespoke HTML mini-app screens across the 3 iPhones (NEVER duplicates 1 image 3x)."""
    ph = plan.phones or SwissPhonesSpec()
    topic_phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=3)
    labels = [x for x in (ph.labels or []) if x and not _contains_banned_placeholder(x)]
    while len(labels) < 3:
        labels.append(topic_phrases[len(labels) % len(topic_phrases)])
    labels = labels[:3]
    default_cards = [
        SwissPhoneCardSpec(title=labels[0], badge="PART 1", metric="Overview", icon="cpu", accent="#2563EB"),
        SwissPhoneCardSpec(title=labels[1], badge="PART 2", metric="Workflow", icon="zap", accent="#10B981"),
        SwissPhoneCardSpec(title=labels[2], badge="PART 3", metric="Result", icon="shield", accent="#7C3AED"),
    ]
    cards = list(ph.phone_cards[:3])
    while len(cards) < 3:
        cards.append(default_cards[len(cards)])

    configs = [
        (-285, 34, -8, 0.86, 0.08, cards[0], ("#EEF2FF", "#FFFFFF")),
        (0, 0, 0, 1.0, 0.22, cards[1], ("#ECFDF5", "#FFFFFF")),
        (285, 34, 8, 0.86, 0.36, cards[2], ("#F5F3FF", "#FFFFFF")),
    ]
    phones_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []

    for pi, (ox, oy, rot, sc, delay, card, (bg_top, bg_bot)) in enumerate(configs):
        pid = f"{sid}-phone-{pi}"
        enter_t = round(min(en - 0.5, st + delay), 2)
        clicks.append(enter_t)
        accent = html.escape(card.accent or "#2563EB")
        screen_html = f"""
        <div style="width:100%;height:100%;background:linear-gradient(175deg,{bg_top},{bg_bot});padding:56px 22px 24px 22px;display:flex;flex-direction:column;justify-content:space-between;box-sizing:border-box;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="background:{accent};color:#FFFFFF;padding:6px 12px;border-radius:999px;font-size:14px;font-weight:800;">{html.escape(compact_word_boundary(card.badge, 14))}</span>
            <span style="width:10px;height:10px;border-radius:999px;background:#10B981;"></span>
          </div>
          <div style="display:flex;flex-direction:column;align-items:center;gap:14px;text-align:center;">
            <div style="width:86px;height:86px;border-radius:24px;background:#FFFFFF;box-shadow:0 12px 28px rgba(0,0,0,0.08);display:flex;align-items:center;justify-content:center;">
              {get_swiss_icon(card.icon or "zap", 46, accent)}
            </div>
            <div style="font-size:25px;font-weight:900;color:#111114;line-height:1.15;">{html.escape(compact_word_boundary(card.title, 22))}</div>
          </div>
          <div style="padding:14px 16px;border-radius:16px;background:#111114;color:#FFFFFF;font-size:18px;font-weight:800;text-align:center;">
            {html.escape(compact_word_boundary(card.metric or "Detail", 18))}
          </div>
        </div>"""
        phones_html.append(
            f'<div id="{pid}" class="swiss-iphone-frame" style="left: 50%; margin-left: -148px; width: 296px; height: 580px; z-index: {10 if pi == 1 else 6};">'
            f'  <div class="swiss-iphone-notch"></div>'
            f'  <div class="swiss-iphone-screen">{screen_html}</div>'
            f'</div>'
        )
        js_lines.append(
            f'    tl.fromTo("#{pid}", {{ x: {ox}, y: {oy + 70}, rotation: 0, scale: {sc * 0.78}, autoAlpha: 0 }}, '
            f'{{ x: {ox}, y: {oy}, rotation: {rot}, scale: {sc}, autoAlpha: 1, duration: 0.38, ease: "back.out(1.6)" }}, {enter_t:.2f});'
        )

    body_html = f'<div style="position: relative; width: 950px; height: 680px; align-self: center; transform: scale(0.80); transform-origin: center center;">{"".join(phones_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


# ==================== 9 NEW SIGNATURE KINETIC UI PRIMITIVES ====================

def _render_price_odometer_drop(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    od = plan.odometer or SwissOdometerSpec()
    c2 = round(float(cues.get("c2", st + 0.35 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.62 * (en - st))), 2)
    body_html = f"""
    <div class="swiss-card" style="width: 100%; max-width: 780px; padding: 36px 28px; display: flex; flex-direction: column; align-items: center; gap: 32px;">
      <div style="font-size: 26px; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: var(--swiss-muted, #6B7280);">
        {html.escape(od.label)}
      </div>
      <div style="display: flex; align-items: center; justify-content: center; gap: 38px; flex-wrap: wrap;">
        <div id="{sid}-old-price" style="font-size: 82px; font-weight: 900; color: #EF4444; text-decoration: line-through; letter-spacing: -0.04em;">
          {html.escape(od.from_price)}
        </div>
        {get_swiss_icon("arrow_right", 48, "var(--swiss-muted, #6B7280)")}
        <div id="{sid}-new-price" style="font-size: 122px; font-weight: 900; color: #10B981; letter-spacing: -0.05em; line-height: 1.0;">
          {html.escape(od.to_price)}
        </div>
      </div>
      <div id="{sid}-save-pill" class="swiss-pill-3d" style="background: #10B981; color: #052E16; box-shadow: 0 6px 0 #047857; font-size: 32px; padding: 18px 38px;">
        {get_swiss_icon("check_circle", 30, "#052E16")}
        <span>{html.escape(od.savings_badge)}</span>
      </div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-old-price", {{ scale: 0.88, y: 18 }}, {{ scale: 1.0, y: 0, duration: 0.28, ease: "power3.out" }}, st + 0.06);',
        f'    tl.set("#{sid}-new-price", {{ scale: 0.55, autoAlpha: 0 }}, st);',
        f'    tl.fromTo("#{sid}-new-price", {{ scale: 0.55, y: 34, autoAlpha: 0 }}, {{ scale: 1.04, y: 0, autoAlpha: 1, duration: 0.36, ease: "back.out(1.7)" }}, {c2:.2f});',
        f'    tl.set("#{sid}-save-pill", {{ scale: 0.7, autoAlpha: 0 }}, st);',
        f'    tl.fromTo("#{sid}-save-pill", {{ scale: 0.7, y: 16, autoAlpha: 0 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.30, ease: "back.out(1.6)" }}, {c3:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_live_node_canvas(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=3)
    defaults = [
        SwissNodeSpec(title=phrases[0], subtitle="Trigger", icon="zap"),
        SwissNodeSpec(title=phrases[1 % len(phrases)], subtitle="Process", icon="cpu"),
        SwissNodeSpec(title=phrases[2 % len(phrases)], subtitle="Deliver", icon="check_circle"),
    ]
    nodes = list(plan.canvas_nodes[:3])
    while len(nodes) < 3:
        nodes.append(defaults[len(nodes)])

    coords = [(165, 195), (475, 420), (785, 195)]
    wires_svg = (
        f'<path id="{sid}-wire-0" d="M 280 195 C 355 195, 390 420, 475 420" fill="none" stroke="var(--swiss-accent, #2563EB)" stroke-width="5.5" stroke-dasharray="10 8" stroke-linecap="round" />'
        f'<path id="{sid}-wire-1" d="M 475 420 C 570 420, 615 195, 680 195" fill="none" stroke="#10B981" stroke-width="5.5" stroke-dasharray="10 8" stroke-linecap="round" />'
        f'<circle id="{sid}-pulse-dot" cx="165" cy="195" r="12" fill="#10B981" />'
    )
    cards_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []
    span = max(1.0, en - st)

    for ni, (node, (nx, ny)) in enumerate(zip(nodes, coords)):
        nid = f"{sid}-gnode-{ni}"
        pop_t = round(st + 0.10 + ni * min(0.45, span * 0.25), 2)
        clicks.append(pop_t)
        cards_html.append(
            f'<div id="{nid}" class="swiss-card" style="position:absolute;left:{nx - 157}px;top:{ny - 102}px;width:314px;padding:26px 28px;display:flex;flex-direction:column;gap:12px;z-index:4;">'
            f'  <div style="display:flex;align-items:center;justify-content:space-between;">'
            f'    <div style="width:54px;height:54px;border-radius:16px;background:var(--swiss-accent-soft,#DBEAFE);color:var(--swiss-accent,#2563EB);display:flex;align-items:center;justify-content:center;">'
            f'      {get_swiss_icon(node.icon or "zap", 32, "currentColor")}'
            f'    </div>'
            f'    <span style="font-size:17px;font-weight:800;color:#10B981;">{html.escape(compact_word_boundary(node.subtitle, 12))}</span>'
            f'  </div>'
            f'  <div style="font-size:28px;font-weight:900;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(" ".join(node.title.split()[:3]))}</div>'
            f'</div>'
        )
        if ni > 0:
            js_lines.append(f'    tl.set("#{nid}", {{ autoAlpha: 0, scale: 0.78 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{nid}", {{ autoAlpha: 0, scale: 0.78, y: 18 }}, {{ autoAlpha: 1, scale: 1.0, y: 0, duration: 0.30, ease: "back.out(1.6)" }}, {pop_t:.2f});'
        )

    js_lines.append(f'    HFMotion.addDrawSVGLine(tl, "#{sid}-wire-0", {st + 0.22:.2f}, 0.36, "power2.out", st);')
    js_lines.append(f'    HFMotion.addDrawSVGLine(tl, "#{sid}-wire-1", {round(st + span * 0.45, 2):.2f}, 0.36, "power2.out", st);')
    js_lines.append(
        f'    tl.to("#{sid}-pulse-dot", {{ attr: {{ cx: 475, cy: 420 }}, duration: 0.45, ease: "power2.inOut" }}, {st + 0.32:.2f});'
    )
    js_lines.append(
        f'    tl.to("#{sid}-pulse-dot", {{ attr: {{ cx: 785, cy: 195 }}, duration: 0.45, ease: "power2.inOut" }}, {round(st + span * 0.56, 2):.2f});'
    )

    body_html = f"""
    <div style="position:relative;width:950px;height:640px;align-self:center;transform:scale(0.80);transform-origin:center center;">
      <svg width="950" height="640" viewBox="0 0 950 640" style="position:absolute;inset:0;pointer-events:none;z-index:2;">
        {wires_svg}
      </svg>
      {"".join(cards_html)}
    </div>"""
    return body_html, "\n".join(js_lines), clicks


def _render_terminal_command_runner(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    term = plan.terminal or SwissTerminalSpec()
    c2 = round(float(cues.get("c2", st + 0.35 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.65 * (en - st))), 2)
    body_html = f"""
    <div id="{sid}-term-box" style="width:100%;max-width:780px;border-radius:22px;overflow:hidden;background:#0D1117;border:1.5px solid rgba(255,255,255,0.14);box-shadow:0 30px 70px rgba(0,0,0,0.28);font-family:'JetBrains Mono',monospace;">
      <div style="height:56px;background:#161B22;padding:0 24px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid rgba(255,255,255,0.08);">
        <div class="swiss-traffic-dots"><span style="background:#FF5F56;"></span><span style="background:#FFBD2E;"></span><span style="background:#27C93F;"></span></div>
        <span style="font-size:16px;font-weight:700;color:#8B949E;">bash — local</span>
        <span id="{sid}-term-live" style="background:#16A34A;color:#FFFFFF;padding:5px 14px;border-radius:999px;font-size:15px;font-weight:800;">{html.escape(term.status_badge)}</span>
      </div>
      <div style="padding:38px 36px;display:flex;flex-direction:column;gap:26px;color:#F0F6FC;">
        <div id="{sid}-term-cmd" style="font-size:32px;font-weight:700;color:#79C0FF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
          $ {html.escape(term.command)}
        </div>
        <div style="width:100%;height:18px;border-radius:999px;background:rgba(255,255,255,0.10);overflow:hidden;">
          <div id="{sid}-term-bar" style="width:100%;height:100%;background:linear-gradient(90deg,#2563EB,#10B981);transform-origin:left center;transform:scaleX(0.08);"></div>
        </div>
        <div id="{sid}-term-out" style="padding:20px 24px;border-radius:16px;background:rgba(16,185,129,0.12);border:1px solid rgba(16,185,129,0.35);font-size:24px;font-weight:700;color:#4ADE80;">
          ✓ {html.escape(term.output_line)}
        </div>
      </div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-term-box", {{ y: 24, scale: 0.95 }}, {{ y: 0, scale: 1.0, duration: 0.28, ease: "power3.out" }}, st + 0.04);',
        f'    tl.fromTo("#{sid}-term-bar", {{ scaleX: 0.08 }}, {{ scaleX: 1.0, duration: {max(0.45, c3 - st - 0.2):.2f}, ease: "power2.out" }}, {c2:.2f});',
        f'    tl.set("#{sid}-term-out", {{ autoAlpha: 0, y: 14 }}, st);',
        f'    tl.fromTo("#{sid}-term-out", {{ autoAlpha: 0, y: 14 }}, {{ autoAlpha: 1, y: 0, duration: 0.28, ease: "power3.out" }}, {c3:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_chat_agent_thread(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    ch = plan.chat_thread or SwissChatSpec()
    c2 = round(float(cues.get("c2", st + 0.34 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.64 * (en - st))), 2)
    body_html = f"""
    <div style="width:100%;max-width:780px;display:flex;flex-direction:column;gap:16px;">
      <div id="{sid}-msg-u" style="align-self:flex-end;max-width:800px;padding:28px 34px;border-radius:28px 28px 8px 28px;background:var(--swiss-accent,#2563EB);color:#FFFFFF;font-size:34px;font-weight:700;box-shadow:0 18px 40px rgba(37,99,235,0.24);">
        {html.escape(ch.user_prompt)}
      </div>
      <div id="{sid}-msg-tool" class="swiss-pill-3d" style="align-self:flex-start;font-size:25px;padding:14px 30px;">
        {get_swiss_icon("cpu", 26, "currentColor")}
        <span>{html.escape(ch.tool_pill)}</span>
      </div>
      <div id="{sid}-msg-bot" class="swiss-card" style="align-self:flex-start;max-width:840px;padding:32px 36px;display:flex;align-items:center;gap:20px;">
        {get_swiss_icon("check_circle", 42, "#10B981")}
        <span style="font-size:34px;font-weight:800;line-height:1.25;">{html.escape(ch.agent_reply)}</span>
      </div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-msg-u", {{ x: 40, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, st + 0.08);',
        f'    tl.set("#{sid}-msg-tool", {{ autoAlpha: 0, scale: 0.8 }}, st);',
        f'    tl.fromTo("#{sid}-msg-tool", {{ autoAlpha: 0, scale: 0.8 }}, {{ autoAlpha: 1, scale: 1.0, duration: 0.26, ease: "back.out(1.6)" }}, {c2:.2f});',
        f'    tl.set("#{sid}-msg-bot", {{ autoAlpha: 0, y: 22 }}, st);',
        f'    tl.fromTo("#{sid}-msg-bot", {{ autoAlpha: 0, y: 22 }}, {{ autoAlpha: 1, y: 0, duration: 0.30, ease: "power3.out" }}, {c3:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_bento_metric_grid(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float], spoken_text: str = ""
) -> Tuple[str, str, List[float]]:
    bt = plan.bento or SwissBentoSpec()
    c2 = round(float(cues.get("c2", st + 0.35 * (en - st))), 2)
    has_gauge = bool(bt.gauge_pct > 0 and _has_verified_numeric_value(f"{bt.gauge_pct}%", spoken_text))
    has_kpi = bool(bt.kpi_value and not _contains_banned_placeholder(bt.kpi_value))
    if has_kpi and _numeric_tokens(bt.kpi_value):
        has_kpi = _has_verified_numeric_value(bt.kpi_value, spoken_text)
    verified_bars = [
        v for v in (bt.trend_bars or [])[:5]
        if isinstance(v, int) and 0 < v <= 100 and _has_verified_numeric_value(str(v), spoken_text)
    ]
    if not has_gauge and not verified_bars:
        # Clean qualitative summary cards (NEVER fake gauge percentages or invented trend bars)
        label_a = compact_word_boundary(bt.gauge_label or plan.headline or "Highlight", 24)
        label_b = compact_word_boundary(bt.kpi_label or plan.kicker or "Detail", 24)
        val_b = compact_word_boundary(bt.kpi_value, 20) if has_kpi else ""
        body_html = f"""
    <div style="width:100%;max-width:780px;display:grid;grid-template-columns:1fr 1fr;gap:16px;">
      <div id="{sid}-bt-1" class="swiss-card" style="padding:36px 28px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;">
        <div style="font-size:32px;font-weight:900;color:var(--swiss-ink,#0F172A);line-height:1.15;">{html.escape(label_a)}</div>
      </div>
      <div id="{sid}-bt-2" class="swiss-card" style="padding:36px 28px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;text-align:center;">
        {f'<div style="font-size:48px;font-weight:900;color:#047857;letter-spacing:-0.03em;line-height:1.05;">{html.escape(val_b)}</div>' if val_b else ''}
        <div style="font-size:26px;font-weight:800;color:var(--swiss-muted,#475569);">{html.escape(label_b)}</div>
      </div>
    </div>"""
        js_lines = [
            f'    tl.fromTo("#{sid}-bt-1, #{sid}-bt-2", {{ y: 24, scale: 0.94 }}, {{ y: 0, scale: 1.0, stagger: 0.12, duration: 0.30, ease: "back.out(1.4)" }}, st + 0.06);',
        ]
        return body_html, "\n".join(js_lines), [st + 0.18, c2]

    circ = 289.0  # 2 * pi * 46
    dash_end = round(circ * (1.0 - max(0, min(100, bt.gauge_pct)) / 100.0), 1)
    bars_block = ""
    if verified_bars:
        bars_html = "".join(
            f'<div id="{sid}-bbar-{bi}" style="flex:1;height:{max(22, val)}%;border-radius:10px;background:var(--swiss-accent,#2563EB);"></div>'
            for bi, val in enumerate(verified_bars)
        )
        bars_block = f'<div id="{sid}-bt-3" class="swiss-card" style="grid-column:span 2;padding:28px 34px;height:190px;display:flex;align-items:flex-end;gap:18px;">{bars_html}</div>'
    gauge_block = (
        f"""<div id="{sid}-bt-1" class="swiss-card" style="padding:32px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;">
        <svg width="130" height="130" viewBox="0 0 120 120">
          <circle cx="60" cy="60" r="46" fill="none" stroke="var(--swiss-dot,#E5E7EB)" stroke-width="12" />
          <circle id="{sid}-gauge" cx="60" cy="60" r="46" fill="none" stroke="var(--swiss-accent,#2563EB)" stroke-width="12" stroke-linecap="round" stroke-dasharray="{circ}" stroke-dashoffset="{circ}" transform="rotate(-90 60 60)" />
          <text x="60" y="68" text-anchor="middle" fill="var(--swiss-ink,#111114)" font-size="28" font-weight="900">{bt.gauge_pct}%</text>
        </svg>
        <div style="font-size:24px;font-weight:800;">{html.escape(compact_word_boundary(bt.gauge_label, 22))}</div>
      </div>"""
        if has_gauge
        else f"""<div id="{sid}-bt-1" class="swiss-card" style="padding:32px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;">
        <div style="font-size:32px;font-weight:900;color:var(--swiss-ink,#0F172A);">{html.escape(compact_word_boundary(bt.gauge_label or plan.headline, 24))}</div>
      </div>"""
    )
    body_html = f"""
    <div style="width:100%;max-width:780px;display:grid;grid-template-columns:1fr 1fr;gap:16px;">
      {gauge_block}
      <div id="{sid}-bt-2" class="swiss-card" style="padding:32px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;">
        <div style="font-size:58px;font-weight:900;color:#047857;letter-spacing:-0.04em;line-height:1.05;">{html.escape(compact_word_boundary(bt.kpi_value, 18) if has_kpi else compact_word_boundary(plan.headline, 18))}</div>
        <div style="font-size:24px;font-weight:700;color:var(--swiss-muted,#475569);">{html.escape(compact_word_boundary(bt.kpi_label, 22))}</div>
      </div>
      {bars_block}
    </div>"""
    targets = f"#{sid}-bt-1, #{sid}-bt-2" + (f", #{sid}-bt-3" if bars_block else "")
    js_lines = [
        f'    tl.fromTo("{targets}", {{ y: 24, scale: 0.94 }}, {{ y: 0, scale: 1.0, stagger: 0.12, duration: 0.30, ease: "back.out(1.4)" }}, st + 0.06);',
    ]
    if has_gauge:
        js_lines.append(f'    tl.to("#{sid}-gauge", {{ attr: {{ "stroke-dashoffset": {dash_end} }}, duration: 0.55, ease: "power2.out" }}, {c2:.2f});')
    return body_html, "\n".join(js_lines), [st + 0.18, c2]


def _render_notification_stack_cascade(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=3)
    defaults = [
        SwissNotificationItem(app="Runner", message=phrases[0], time_label="now", icon="zap"),
        SwissNotificationItem(app="Security", message=phrases[1 % len(phrases)], time_label="1s ago", icon="shield"),
        SwissNotificationItem(app="Monitor", message=phrases[2 % len(phrases)], time_label="2s ago", icon="check_circle"),
    ]
    items = list(plan.notifications[:3])
    while len(items) < 3:
        items.append(defaults[len(items)])

    cards_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []
    span = max(1.0, en - st)

    for ni, it in enumerate(items):
        nid = f"{sid}-notif-{ni}"
        pop_t = round(st + 0.10 + ni * min(0.45, span * 0.28), 2)
        clicks.append(pop_t)
        cards_html.append(
            f'<div id="{nid}" class="swiss-card" style="width:100%;max-width:780px;padding:18px 22px;display:flex;align-items:center;gap:20px;">'
            f'  <div style="width:62px;height:62px;border-radius:18px;background:var(--swiss-accent,#2563EB);color:#FFFFFF;display:flex;align-items:center;justify-content:center;flex-shrink:0;">'
            f'    {get_swiss_icon(it.icon or "zap", 32, "#FFFFFF")}'
            f'  </div>'
            f'  <div style="flex:1;min-width:0;">'
            f'    <div style="display:flex;justify-content:space-between;font-size:19px;font-weight:700;color:var(--swiss-muted,#6B7280);">'
            f'      <span>{html.escape(it.app)}</span><span>{html.escape(it.time_label)}</span>'
            f'    </div>'
            f'    <div style="font-size:28px;font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(it.message)}</div>'
            f'  </div>'
            f'</div>'
        )
        if ni > 0:
            js_lines.append(f'    tl.set("#{nid}", {{ autoAlpha: 0, y: -36 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{nid}", {{ autoAlpha: 0, y: -36, scale: 0.94 }}, {{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.30, ease: "back.out(1.6)" }}, {pop_t:.2f});'
        )

    body_html = f'<div style="display:flex;flex-direction:column;gap:18px;">{"".join(cards_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_spotlight_command_bar(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    sp = plan.spotlight or SwissSpotlightSpec()
    phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=3)
    res_list = (sp.results or phrases)[:3]
    c2 = round(float(cues.get("c2", st + 0.34 * (en - st))), 2)
    rows_html = "".join(
        f'<div id="{sid}-spot-{ri}" style="display:flex;align-items:center;justify-content:space-between;padding:20px 26px;border-radius:16px;'
        f'background:{"#2563EB" if ri == 0 else "transparent"};color:{"#FFFFFF" if ri == 0 else "var(--swiss-ink,#111114)"};">'
        f'<span style="font-size:28px;font-weight:800;color:{"#FFFFFF" if ri == 0 else "var(--swiss-ink,#111114)"};">{html.escape(r)}</span>'
        f'<span style="font-size:18px;font-weight:800;color:{"#DBEAFE" if ri == 0 else "var(--swiss-accent,#2563EB)"};">↵ Run</span></div>'
        for ri, r in enumerate(res_list)
    )
    body_html = f"""
    <div id="{sid}-spot-box" class="swiss-card" style="width:100%;max-width:780px;padding:22px;display:flex;flex-direction:column;gap:16px;">
      <div style="display:flex;align-items:center;gap:16px;padding:18px 24px;border-radius:18px;background:var(--swiss-canvas,#F5F5F7);border:1px solid var(--swiss-border,rgba(17,17,20,0.08));">
        {get_swiss_icon("search", 30, "var(--swiss-accent,#2563EB)")}
        <span style="font-size:30px;font-weight:800;font-family:'JetBrains Mono',monospace;">{html.escape(sp.query)}</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;">{rows_html}</div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-spot-box", {{ scale: 0.92, y: 20 }}, {{ scale: 1.0, y: 0, duration: 0.28, ease: "back.out(1.4)" }}, st + 0.04);',
        f'    tl.fromTo("#{sid}-spot-0, #{sid}-spot-1, #{sid}-spot-2", {{ x: -18, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.14, duration: 0.22 }}, {c2:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2]


def _render_benchmark_bar_race(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    bm = plan.benchmark or SwissBenchmarkSpec()
    c2 = round(float(cues.get("c2", st + 0.32 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.62 * (en - st))), 2)
    body_html = f"""
    <div class="swiss-card" style="width:100%;max-width:780px;padding:30px 28px;display:flex;flex-direction:column;gap:22px;">
      <div style="font-size:32px;font-weight:900;">{html.escape(bm.metric_title)}</div>
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;justify-content:space-between;font-size:28px;font-weight:800;">
          <span>{html.escape(bm.old_label)}</span><span style="color:#EF4444;">{html.escape(bm.old_value)}</span>
        </div>
        <div style="width:100%;height:40px;border-radius:999px;background:var(--swiss-canvas,#EFEFEF);overflow:hidden;">
          <div id="{sid}-bm-old" style="width:{bm.old_pct}%;height:100%;border-radius:999px;background:#EF4444;transform-origin:left center;"></div>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;justify-content:space-between;font-size:28px;font-weight:800;">
          <span>{html.escape(bm.new_label)}</span><span style="color:#10B981;">{html.escape(bm.new_value)}</span>
        </div>
        <div style="width:100%;height:40px;border-radius:999px;background:var(--swiss-canvas,#EFEFEF);overflow:hidden;">
          <div id="{sid}-bm-new" style="width:{bm.new_pct}%;height:100%;border-radius:999px;background:#10B981;transform-origin:left center;"></div>
        </div>
      </div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-bm-old", {{ scaleX: 0.12 }}, {{ scaleX: 1.0, duration: 0.45, ease: "power3.out" }}, {c2:.2f});',
        f'    tl.fromTo("#{sid}-bm-new", {{ scaleX: 0.12 }}, {{ scaleX: 1.0, duration: 0.45, ease: "back.out(1.4)" }}, {c3:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_debate_poll_cta(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    dp = plan.debate_poll or SwissDebatePollSpec()
    c2 = round(min(cues.get("c2", st + 0.35 * (en - st)), max(st + 0.30, en - 1.2)), 2)
    c3 = round(min(cues.get("c3", st + 0.65 * (en - st)), max(st + 0.55, en - 0.5)), 2)
    opt_a_txt = re.sub(r"^A\s*[:\-]\s*", "", (dp.option_a or "Option A").strip(), flags=re.IGNORECASE)
    opt_b_txt = re.sub(r"^B\s*[:\-]\s*", "", (dp.option_b or "Self-Host Free").strip(), flags=re.IGNORECASE)
    body_html = f"""
    <div style="width:100%;max-width:790px;display:flex;flex-direction:column;align-items:center;gap:18px;background:#F4F6FA;border-radius:24px;padding:14px;">
      <div class="swiss-card" style="width:100%;background:#FFFFFF;color:#0F172A;padding:24px 26px;display:flex;flex-direction:column;gap:14px;border:1px solid #E2E8F0;">
        <div style="font-size:28px;font-weight:900;text-align:center;color:#0F172A;">{html.escape(dp.question)}</div>
        <div id="{sid}-opt-a" style="padding:16px 20px;border-radius:16px;border:2px solid #E2E8F0;background:#F4F6FA;color:#0F172A;font-size:24px;font-weight:800;display:flex;align-items:center;gap:14px;">
          <span style="width:40px;height:40px;border-radius:999px;background:#4F46E5;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:900;flex-shrink:0;">A</span>
          <span>{html.escape(opt_a_txt)}</span>
        </div>
        <div id="{sid}-opt-b" style="padding:16px 20px;border-radius:16px;border:2px solid #E2E8F0;background:#F4F6FA;color:#0F172A;font-size:24px;font-weight:800;display:flex;align-items:center;gap:14px;">
          <span style="width:40px;height:40px;border-radius:999px;background:#0F172A;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:900;flex-shrink:0;">B</span>
          <span>{html.escape(opt_b_txt)}</span>
        </div>
      </div>
      <div id="{sid}-poll-cta" class="swiss-pill-3d" style="background:#4F46E5;color:#FFFFFF;font-size:26px;padding:14px 34px;box-shadow:0 6px 0 #3730A3,0 14px 28px rgba(79,70,229,0.24);">
        {get_swiss_icon("arrow_right", 24, "currentColor")}
        <span>{html.escape(dp.comment_cta)}</span>
      </div>
    </div>"""
    js_lines = [
        f'    tl.fromTo("#{sid}-opt-a, #{sid}-opt-b", {{ x: -24, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.28 }}, {c2:.2f});',
        f'    tl.fromTo("#{sid}-poll-cta", {{ scale: 0.85, y: 14 }}, {{ scale: 1.04, y: 0, duration: 0.30, ease: "back.out(1.7)" }}, {c3:.2f});',
        f'    HFMotion.addBeatPunch(tl, "#{sid}-poll-cta", {min(en - 0.25, c3 + 0.40):.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_artifact_3d_cta(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    cta = plan.cta_3d or Swiss3DCtaSpec()
    c2 = round(min(cues.get("c2", st + 0.5), max(st + 0.35, en - 1.25)), 2)
    pill_t = round(min(en - 0.35, c2 + 0.55), 2)
    pts_html = "".join(
        f'<div style="display:flex;align-items:center;gap:14px;font-size:26px;font-weight:700;color:#111114;">'
        f'{get_swiss_icon("check_circle", 24, "#2563EB")}<span>{html.escape(_clean_ui_label(p, 5))}</span></div>'
        for p in cta.inside_points[:3]
    )

    body_html = f"""
    <div style="position:relative;width:100%;max-width:780px;height:860px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:36px;align-self:center;transform:scale(0.80);transform-origin:center center;">
      <div class="swiss-halo-patch" style="left:230px;top:160px;"></div>
      <div style="perspective: 1600px; width: 440px; height: 470px; position: relative; z-index: 4; margin-left: 280px;">
        <div class="swiss-book-page" style="border-radius:26px;border:1px solid rgba(255,255,255,0.85);box-shadow:0 28px 70px rgba(15,23,42,0.12),0 6px 20px rgba(15,23,42,0.06);">
          <div style="font-size:30px;font-weight:900;color:#111114;letter-spacing:-0.02em;">{html.escape(cta.inside_heading)}</div>
          <div style="display:flex;flex-direction:column;gap:16px;">{pts_html}</div>
        </div>
        <div id="{sid}-book-cover" class="swiss-book-cover" style="border-radius:26px;background:linear-gradient(155deg,#18181B,#0B0B0E);box-shadow:inset 16px 0 28px rgba(255,255,255,0.06),0 30px 70px rgba(15,23,42,0.28);transform-origin:left center;">
          {get_swiss_icon(cta.icon or "book", 64, "#FFFFFF")}
          <div style="font-size:36px;font-weight:900;color:#FFFFFF;letter-spacing:-0.02em;text-align:center;line-height:1.12;">{html.escape(cta.book_title)}</div>
          <div style="font-size:18px;font-weight:700;color:#9CA3AF;letter-spacing:0.14em;">{html.escape(cta.book_subtitle)}</div>
        </div>
      </div>
      <div id="{sid}-cta-pill" class="swiss-pill-3d" style="position:relative;z-index:5;font-size:34px;padding:22px 48px;">
        {get_swiss_icon(cta.icon or "arrow_right", 30, "currentColor")}
        <span>{html.escape(cta.cta_pill)}</span>
      </div>
    </div>"""

    js_lines = [
        f'    HFMotion.blurReveal(tl, "#{sid}-book-cover", st + 0.04, {{ duration: 0.28, y: 20, blur: 8, sceneStart: st }});',
        f'    tl.fromTo("#{sid}-book-cover", {{ rotateY: 0 }}, {{ rotateY: -145, duration: 0.60, ease: "power2.inOut" }}, {c2:.2f});',
        f'    HFMotion.blurReveal(tl, "#{sid}-cta-pill", {c2:.2f}, {{ duration: 0.30, y: 20, blur: 8, sceneStart: st }});',
        f'    HFMotion.addBeatPunch(tl, "#{sid}-cta-pill", {pill_t:.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2, pill_t]


# ==================== 4 INSIDERFORCE-GRADE KINETIC PRIMITIVES ====================

def _render_github_proof_pill(
    github_stats: Optional[Dict[str, Any]],
    resolved_logos: Optional[Dict[str, str]] = None,
) -> str:
    if not github_stats:
        return ""
    parts: List[str] = []
    if github_stats.get("stars_formatted"):
        parts.append(f'★ {github_stats["stars_formatted"]}')
    if github_stats.get("license"):
        parts.append(str(github_stats["license"]))
    if github_stats.get("language"):
        parts.append(str(github_stats["language"]))
    if not parts:
        return ""
    octocat = _render_logo_or_icon("github", resolved_logos, size_px=24, fallback_icon="github")
    return (
        '<div class="swiss-gh-proof-pill" style="display:inline-flex;align-items:center;gap:10px;padding:8px 20px;'
        'border-radius:999px;background:#111114;color:#FFFFFF;font-size:22px;font-weight:800;'
        'box-shadow:0 12px 28px rgba(15,23,42,0.18);letter-spacing:-0.01em;">'
        f'{octocat}<span>{html.escape(" • ".join(parts))}</span></div>'
    )


def _render_github_repo_proof_card(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    st: float,
    en: float,
    cues: Dict[str, float],
    resolved_logos: Optional[Dict[str, str]] = None,
    github_stats: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str, List[float]]:
    """Matte GitHub repo proof card with real avatar, animated star counter, license, and 3 crisp bullets."""
    gh = github_stats or {}
    repo_name = str(gh.get("full_name") or plan.github_repo or plan.brand_name or plan.headline or "Repository")
    stars_num = int(gh.get("stars_count") or 0)
    lic_txt = str(gh.get("license") or "Open Source")
    lang_txt = str(gh.get("language") or "MIT Stack")
    avatar_url = str(gh.get("avatar_url") or "")
    if avatar_url:
        avatar_html = f'<img src="{html.escape(avatar_url)}" alt="" style="width:78px;height:78px;border-radius:20px;object-fit:cover;" />'
    else:
        avatar_html = _render_logo_or_icon(plan.brand_name or "github", resolved_logos, size_px=58, fallback_icon="github")

    raw_bullets = [c.label for c in (plan.cascade_items or []) if getattr(c, "label", "")]
    if not raw_bullets:
        raw_bullets = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=3)
    bullets_html = "".join(
        f'<div id="{sid}-ghb-{bi}" style="display:flex;align-items:center;gap:14px;padding:16px 22px;border-radius:16px;'
        f'background:#F5F5F7;font-size:27px;font-weight:700;color:#111114;">'
        f'{get_swiss_icon("check_circle", 24, "#10B981")}<span>{html.escape(_clean_ui_label(b, 5))}</span></div>'
        for bi, b in enumerate(raw_bullets[:3])
    )
    c2 = round(float(cues.get("c2", st + 0.35)), 2)
    star_block = (
        f'<div id="{sid}-gh-stars" style="font-size:64px;font-weight:900;letter-spacing:-0.03em;color:#111114;">0</div>'
        if stars_num > 0
        else f'<div style="font-size:48px;font-weight:900;letter-spacing:-0.02em;color:#111114;">Verified Repo</div>'
    )

    body_html = f"""
    <div style="position:relative;width:100%;max-width:780px;height:640px;align-self:center;display:flex;align-items:center;justify-content:center;">
      <div class="swiss-halo-patch" style="left:230px;top:140px;"></div>
      <div id="{sid}-gh-card" class="swiss-card" style="position:relative;z-index:4;width:100%;max-width:760px;padding:28px 30px;display:flex;flex-direction:column;gap:26px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:18px;">
          <div style="display:flex;align-items:center;gap:18px;">
            <div style="width:84px;height:84px;border-radius:22px;background:#F5F5F7;display:flex;align-items:center;justify-content:center;overflow:hidden;">
              {avatar_html}
            </div>
            <div>
              <div style="font-size:32px;font-weight:900;color:#111114;letter-spacing:-0.02em;">{html.escape(repo_name)}</div>
              <div style="font-size:21px;font-weight:700;color:#6B7280;">{html.escape(lang_txt)}</div>
            </div>
          </div>
          <span style="padding:10px 20px;border-radius:999px;background:#DBEAFE;color:#1D4ED8;font-size:20px;font-weight:800;">{html.escape(lic_txt)}</span>
        </div>
        <div style="display:flex;align-items:baseline;gap:16px;">
          <span style="font-size:46px;color:#F59E0B;">★</span>
          {star_block}
          <span style="font-size:24px;font-weight:700;color:#6B7280;">GitHub Stars</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px;">
          {bullets_html}
        </div>
      </div>
    </div>"""
    js_lines = [
        f'    HFMotion.blurReveal(tl, "#{sid}-gh-card", st + 0.04, {{ duration: 0.28, y: 20, blur: 8, sceneStart: st }});',
    ]
    clicks: List[float] = []
    if stars_num > 0:
        js_lines.append(
            f'    HFMotion.addNumericCounter(tl, "#{sid}-gh-stars", 0, {stars_num}, {st + 0.16:.2f}, 0.72, {{ suffix: "", decimals: 0 }});'
        )
        clicks.append(round(st + 0.16, 2))
    for bi in range(len(raw_bullets[:3])):
        bt = round(min(en - 0.25, c2 + bi * 0.34), 2)
        clicks.append(bt)
        js_lines.append(f'    HFMotion.blurReveal(tl, "#{sid}-ghb-{bi}", {bt:.2f}, {{ duration: 0.22, y: 14, blur: 6, sceneStart: st }});')
    return body_html, "\n".join(js_lines), clicks


def _render_persistent_hub_chapter(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    st: float,
    en: float,
    cues: Dict[str, float],
    resolved_logos: Optional[Dict[str, str]] = None,
    github_stats: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str, List[float]]:
    """Spatial anchor transition: bottom hub medallion + dashed stem + rising tool logo + competitor anchor."""
    num_txt = plan.kicker or f"Number {plan.item_number or '01'}"
    tool_title = _clean_ui_label(plan.brand_name or plan.headline, max_words=3) or "Featured"
    tool_logo = _render_logo_or_icon(plan.brand_name or tool_title, resolved_logos, size_px=96, fallback_icon=plan.center_icon)
    has_verified_gh = bool(github_stats) or bool(plan.github_repo and "/" in plan.github_repo)
    if has_verified_gh:
        hub_logo = _render_logo_or_icon("github", resolved_logos, size_px=54, fallback_icon="github")
    else:
        hub_logo = _render_logo_or_icon(
            plan.brand_name or plan.center_icon or "layers",
            resolved_logos,
            size_px=54,
            fallback_icon=plan.center_icon or "layers",
        )

    comp_name = (plan.competitor_name or "").strip()
    comp_slug = (plan.competitor_logo_slug or comp_name).strip()
    anchor_html = ""
    if comp_name:
        comp_logo = _render_logo_or_icon(comp_slug, resolved_logos, size_px=34, fallback_icon="sparkle")
        rel_phrase = "free open-source alternative to" if (has_verified_gh or "free" in (beat.get("text") or "").lower()) else "compared to"
        anchor_html = (
            f'<div id="{sid}-anchor-row" style="display:flex;align-items:center;justify-content:center;gap:14px;font-size:34px;font-weight:500;color:var(--swiss-muted,#6B7280);">'
            f'<span>{rel_phrase}</span>'
            f'<span style="display:inline-flex;align-items:center;gap:10px;padding:8px 18px;border-radius:999px;background:var(--swiss-card,#FFFFFF);'
            f'box-shadow:0 12px 30px rgba(15,23,42,0.08);font-weight:800;color:var(--swiss-ink,#111114);">'
            f'{comp_logo}<span>{html.escape(comp_name)}</span></span></div>'
        )
    else:
        spoken_short = " ".join((beat.get("text") or "").split()[:10])
        anchor_html = (
            f'<div id="{sid}-anchor-row" style="font-size:36px;font-weight:700;color:var(--swiss-ink,#111114);text-align:center;max-width:860px;line-height:1.25;">'
            f'{html.escape(spoken_short)}</div>'
        )

    c2 = round(float(cues.get("c2", st + 0.30 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.56 * (en - st))), 2)
    body_html = f"""
    <div style="position:relative;width:100%;max-width:780px;height:760px;align-self:center;display:flex;flex-direction:column;align-items:center;justify-content:center;">
      <div class="swiss-halo-patch" style="left:240px;top:760px;"></div>
      <svg width="100%" height="100%" viewBox="0 0 780 760" style="position:absolute;inset:0;pointer-events:none;z-index:2;">
        <line id="{sid}-ch-stem" x1="390" y1="735" x2="390" y2="370" stroke="var(--swiss-accent,#2563EB)" stroke-width="4" stroke-dasharray="11 9" stroke-linecap="round" />
      </svg>
      <div id="{sid}-ch-node" style="position:relative;z-index:5;display:flex;flex-direction:column;align-items:center;gap:28px;margin-bottom:260px;">
        <div class="swiss-pill-3d">{html.escape(num_txt)}</div>
        <div class="swiss-hub-medallion" style="position:relative;width:214px;height:214px;">
          {tool_logo}
        </div>
        <div style="font-size:66px;font-weight:900;letter-spacing:-0.03em;color:var(--swiss-ink,#111114);text-align:center;">
          {html.escape(tool_title)}
        </div>
        {_render_github_proof_pill(github_stats, resolved_logos)}
        {anchor_html}
      </div>
      <div id="{sid}-ch-base" class="swiss-sat-medallion" style="position:absolute;left:50%;bottom:130px;transform:translateX(-50%);width:120px;height:120px;z-index:4;">
        {hub_logo}
      </div>
    </div>"""
    base_js = (
        f'    tl.set("#{sid}-ch-base", {{ autoAlpha: 1 }}, st);'
        if int(plan.item_number or 1) > 1
        else f'    HFMotion.blurReveal(tl, "#{sid}-ch-base", st + 0.02, {{ duration: 0.26, y: -30, blur: 6, sceneStart: st }});'
    )
    js_lines = [
        base_js,
        f'    HFMotion.addDrawSVGLine(tl, "#{sid}-ch-stem", {st + 0.12:.2f}, 0.28, "power2.out", st);',
        f'    HFMotion.blurReveal(tl, "#{sid}-ch-node", {max(st + 0.22, c2 - 0.10):.2f}, {{ duration: 0.34, y: 28, blur: 8, sceneStart: st }});',
        f'    HFMotion.blurReveal(tl, "#{sid}-anchor-row", {c3:.2f}, {{ duration: 0.28, y: 16, blur: 6, sceneStart: st }});',
    ]
    return body_html, "\n".join(js_lines), [c2, c3]


def _render_live_media_plus_cascade(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    scroll_capture_rel: str,
    st: float,
    en: float,
    cues: Dict[str, float],
    resolved_logos: Optional[Dict[str, str]] = None,
    github_stats: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str, List[float]]:
    """Top 46% smooth-scrolling tall product capture + Bottom 54% word-synced icon cascade."""
    span = max(1.2, en - st)
    brand_title = _clean_ui_label(plan.brand_name or plan.headline, max_words=3) or "Product UI"
    brand_logo = _render_logo_or_icon(plan.brand_name or brand_title, resolved_logos, size_px=54, fallback_icon=plan.center_icon)

    if scroll_capture_rel:
        top_inner = (
            f'<img id="{sid}-scroll-sheet" src="{html.escape(scroll_capture_rel)}" alt="" '
            f'style="width:100%;height:auto;min-height:100%;display:block;will-change:transform;" />'
        )
        scroll_js = (
            f'    tl.fromTo("#{sid}-scroll-sheet", {{ yPercent: 0, scale: 1.0 }}, '
            f'{{ yPercent: -44, scale: 1.04, duration: {max(1.0, span - 0.2):.2f}, ease: "sine.inOut" }}, st + 0.08);'
        )
    else:
        top_inner = f"""
        <div style="width:100%;height:100%;background:linear-gradient(155deg,#FFFFFF,#EEF2FF);padding:44px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:22px;">
          <div style="width:116px;height:116px;border-radius:30px;background:#FFFFFF;box-shadow:0 20px 50px rgba(15,23,42,0.10);display:flex;align-items:center;justify-content:center;">
            {brand_logo}
          </div>
          <div style="font-size:48px;font-weight:900;color:#111114;letter-spacing:-0.03em;">{html.escape(brand_title)}</div>
          <div style="font-size:24px;font-weight:700;color:#6B7280;">{html.escape(plan.brand_domain or plan.github_repo or (plan.headline or "Featured"))}</div>
        </div>"""
        scroll_js = f'    HFMotion.blurReveal(tl, "#{sid}-scroll-card", st + 0.04, {{ duration: 0.30, y: 20, blur: 8, sceneStart: st }});'

    # Bottom 54%: Word-synced icon cascade (3 to 5 items)
    raw_items = list(plan.cascade_items[:5])
    if not raw_items:
        phrases = _extract_topic_phrases(beat.get("text", ""), beat.get("expected_keywords"), limit=4)
        mode_default = plan.cascade_mode or "sparkle"
        raw_items = [
            SwissCascadeItem(label=p, icon_slug="x_circle" if mode_default == "cross" else "sparkle", mode=mode_default)
            for p in phrases[:3]
        ]

    beat_words = beat.get("words") or []
    rows_html: List[str] = []
    js_lines: List[str] = [scroll_js]
    clicks: List[float] = []

    for ri, item in enumerate(raw_items):
        rid = f"{sid}-cas-{ri}"
        enter_t = round(
            _find_word_cue_time(
                beat_words,
                item.label.split()[-1] if item.label else "",
                st + 0.22 + ri * min(0.55, (span * 0.68) / max(1, len(raw_items))),
            ),
            2,
        )
        enter_t = round(max(st + 0.14, min(en - 0.32, enter_t)), 2)
        clicks.append(enter_t)

        mode = item.mode or plan.cascade_mode or "sparkle"
        if mode == "cross":
            badge = f'<div style="width:52px;height:52px;border-radius:999px;background:#FEE2E2;color:#DC2626;display:flex;align-items:center;justify-content:center;flex-shrink:0;">{get_swiss_icon("x_circle", 30, "#DC2626")}</div>'
        elif mode == "brands":
            badge = f'<div style="width:56px;height:56px;border-radius:16px;background:#FFFFFF;box-shadow:0 8px 22px rgba(15,23,42,0.08);display:flex;align-items:center;justify-content:center;padding:8px;flex-shrink:0;">{_render_logo_or_icon(item.icon_slug, resolved_logos, size_px=38, fallback_icon="sparkle")}</div>'
        else:
            badge = f'<div style="width:52px;height:52px;border-radius:16px;background:var(--swiss-accent-soft,#DBEAFE);color:var(--swiss-accent,#2563EB);display:flex;align-items:center;justify-content:center;flex-shrink:0;">{get_swiss_icon("sparkle", 28, "currentColor")}</div>'

        rows_html.append(
            f'<div id="{rid}" class="swiss-cascade-row" style="display:flex;align-items:center;gap:22px;padding:18px 28px;border-radius:22px;'
            f'background:var(--swiss-card,#FFFFFF);border:1px solid rgba(255,255,255,0.85);box-shadow:0 18px 44px rgba(15,23,42,0.08);">'
            f'{badge}'
            f'<span style="font-size:36px;font-weight:800;letter-spacing:-0.02em;color:var(--swiss-ink,#111114);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(_clean_ui_label(item.label, 4))}</span>'
            f'</div>'
        )
        js_lines.append(
            f'    HFMotion.blurReveal(tl, "#{rid}", {enter_t:.2f}, {{ duration: 0.26, y: 18, blur: 8, sceneStart: st }});'
        )

    gh_badge = _render_github_proof_pill(github_stats, resolved_logos)
    gh_top = f'<div style="position:absolute;top:16px;right:18px;z-index:8;">{gh_badge}</div>' if gh_badge else ""
    body_html = f"""
    <div style="width:100%;max-width:780px;height:760px;align-self:center;display:flex;flex-direction:column;justify-content:center;gap:20px;">
      <div id="{sid}-scroll-card" class="swiss-showcase-card swiss-scroll-card" style="width:100%;max-width:780px;height:420px;position:relative;flex-shrink:0;">
        {gh_top}
        {top_inner}
      </div>
      <div style="display:flex;flex-direction:column;gap:18px;width:100%;max-width:780px;">
        {"".join(rows_html)}
      </div>
    </div>"""
    return body_html, "\n".join(js_lines), clicks


def _render_kinetic_type_breather(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    st: float,
    en: float,
    cues: Dict[str, float],
    ink_hex: str = "#111114",
    muted_hex: str = "#6B7280",
    accent_hex: str = "#2563EB",
) -> Tuple[str, str, List[float]]:
    """Full-screen mixed-weight kinetic typography punchline with animated climax underline sweep (zero boxes)."""
    spoken = (beat.get("text") or plan.headline or "").strip()
    beat_words = beat.get("words") or [{"w": t, "t": st + i * 0.22} for i, t in enumerate(spoken.split())]
    emph_set = {_norm_w(w) for w in (plan.breather_emphasis or plan.highlight_words or []) if _norm_w(w)}

    spans: List[str] = []
    js_lines: List[str] = []
    climax_idx = max(0, len(beat_words) - 2)
    for wi, tok in enumerate(beat_words[:16]):
        w_str = str(tok.get("w", "")).strip()
        if not w_str:
            continue
        wn = _norm_w(w_str)
        is_emph = bool(wn in emph_set or re.search(r"[\d$%/]", w_str) or (len(w_str) >= 5 and w_str[0].isupper() and wi > 0))
        if is_emph:
            climax_idx = wi
        t_w = round(st + 0.04 if wi == 0 else max(st + 0.08, min(en - 0.18, float(tok.get("t", st)))), 2)
        spans.append(
            f'<span id="{sid}-bw-{wi}" style="display:inline-block;margin:0 9px;font-weight:{800 if is_emph else 500};'
            f'color:{ink_hex if is_emph else muted_hex};">{html.escape(w_str)}</span>'
        )
        js_lines.append(
            f'    HFMotion.blurReveal(tl, "#{sid}-bw-{wi}", {t_w:.2f}, {{ duration: 0.22, y: 18, blur: 7, sceneStart: st }});'
        )

    sweep_t = round(max(st + 0.35, min(en - 0.35, float(beat_words[climax_idx].get("t", cues.get("c3", st + 1.0))))), 2) if beat_words else round(st + 0.8, 2)
    body_html = f"""
    <div class="swiss-breather-wrap" style="width:100%;max-width:790px;align-self:center;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:24px;padding:28px 16px;background:#FFFFFF;border-radius:24px;border:1px solid #E2E8F0;box-shadow:0 16px 40px rgba(15,23,42,0.06);">
      <div style="font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:56px;line-height:1.14;letter-spacing:-0.02em;word-spacing:0.14em;text-align:center;">
        {" ".join(spans)}
      </div>
      <div style="width:360px;height:10px;border-radius:999px;background:#E2E8F0;overflow:hidden;">
        <div id="{sid}-sweep-bar" style="width:100%;height:100%;background:#4F46E5;transform-origin:left center;transform:scaleX(0.05);"></div>
      </div>
    </div>"""
    js_lines.append(
        f'    tl.fromTo("#{sid}-sweep-bar", {{ scaleX: 0.05 }}, {{ scaleX: 1.0, duration: 0.42, ease: "power3.out" }}, {sweep_t:.2f});'
    )
    return body_html, "\n".join(js_lines), [sweep_t]


def _render_price_zoom_highlighter(
    sid: str,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    st: float,
    en: float,
    cues: Dict[str, float],
    resolved_logos: Optional[Dict[str, str]] = None,
) -> Tuple[str, str, List[float]]:
    """Realistic competitor pricing card zooming into the verified price + animated highlighter sweep."""
    pc = plan.price_callout or SwissPriceZoomSpec(
        brand_name=plan.competitor_name or plan.brand_name or "SaaS Pro",
        brand_logo_slug=plan.competitor_logo_slug or "notion",
        price=plan.pricing.price if plan.pricing else "",
    )
    logo_html = _render_logo_or_icon(pc.brand_logo_slug or pc.brand_name, resolved_logos, size_px=52, fallback_icon="zap")
    feats = "".join(
        f'<div style="display:flex;align-items:center;gap:12px;font-size:26px;font-weight:600;color:#4B5563;">'
        f'{get_swiss_icon("check_circle", 24, "#2563EB")}<span>{html.escape(f)}</span></div>'
        for f in (pc.features or [])[:3]
    )
    span = max(1.2, en - st)
    zoom_t = round(max(st + 0.35, min(en - 0.55, float(cues.get("c2", st + span * 0.42)))), 2)

    body_html = f"""
    <div style="width:100%;max-width:780px;height:640px;align-self:center;display:flex;align-items:center;justify-content:center;">
      <div id="{sid}-pz-card" class="swiss-card" style="width:700px;padding:48px 50px;display:flex;flex-direction:column;gap:22px;transform-origin:50% 42%;will-change:transform;">
        <div style="display:flex;align-items:center;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:16px;">
            <div style="width:68px;height:68px;border-radius:18px;background:#F5F5F7;display:flex;align-items:center;justify-content:center;padding:8px;">
              {logo_html}
            </div>
            <div>
              <div style="font-size:30px;font-weight:900;color:#111114;">{html.escape(pc.brand_name)}</div>
              <div style="font-size:20px;font-weight:700;color:#6B7280;">{html.escape(pc.plan_name)}</div>
            </div>
          </div>
        </div>
        <div style="position:relative;display:inline-flex;align-self:flex-start;padding:4px 12px;">
          <div id="{sid}-pz-hl" style="position:absolute;inset:8px 0;border-radius:14px;background:{html.escape(pc.highlight_color)};transform-origin:left center;transform:scaleX(0);"></div>
          <div style="position:relative;z-index:2;font-size:88px;font-weight:900;letter-spacing:-0.04em;color:#111114;">{html.escape(pc.price)}</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:14px;">{feats}</div>
      </div>
    </div>"""
    js_lines = [
        f'    HFMotion.blurReveal(tl, "#{sid}-pz-card", st + 0.04, {{ duration: 0.30, y: 22, blur: 8, sceneStart: st }});',
        f'    tl.to("#{sid}-pz-card", {{ scale: 1.24, duration: 0.44, ease: "power3.inOut" }}, {zoom_t:.2f});',
        f'    tl.to("#{sid}-pz-hl", {{ scaleX: 1.0, duration: 0.34, ease: "power2.out" }}, {round(zoom_t + 0.10, 2):.2f});',
    ]
    return body_html, "\n".join(js_lines), [zoom_t]


def compile_swiss_scene(
    sid: str,
    idx: int,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    img_filename: str = "",
    web_img_filename: str = "",
    skin_pack: str = "porcelain_cobalt",
    resolved_logos: Optional[Dict[str, str]] = None,
    scroll_capture_rel: str = "",
    github_stats: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically compile any of 21 Kinetic UI primitives into After-Effects-grade HTML + GSAP."""
    plan = sanitize_swiss_plan(plan, beat)
    st = float(beat["start"])
    en = float(beat["end"])
    cues = beat.get("cues") or {"c1": st, "c2": st + 0.3 * (en - st), "c3": st + 0.58 * (en - st), "c4": max(st + 0.7, en - 0.6)}
    beat_words = beat.get("words") or []
    spoken_text = beat.get("text", "")

    sp = resolve_skin_pack(skin_pack)
    comp = plan.component_type
    if comp == "github_repo_proof_card" and (not github_stats or int(github_stats.get("stars_count") or 0) <= 0):
        comp = "live_media_plus_cascade"
    elif comp == "benchmark_bar_race":
        bm = plan.benchmark
        if not bm or not (
            _has_verified_numeric_value(bm.old_value, spoken_text)
            and _has_verified_numeric_value(bm.new_value, spoken_text)
        ):
            comp = "kinetic_type_breather"
    elif comp == "terminal_command_runner":
        tm = plan.terminal
        if not tm or not tm.command.strip() or _contains_banned_placeholder(tm.command):
            comp = "kinetic_type_breather"

    # Force Light Studio palette for kinetic_type_breather & debate_poll_cta (never dark navy)
    is_contrast = False
    ink_hex = "#0F172A"
    muted_hex = "#475569"
    accent_hex = "#047857" if str(sp.get("accent", "")).upper() == "#10B981" else (sp.get("accent") or "#4F46E5")

    omit_chrome = comp in (
        "persistent_hub_chapter",
        "live_media_plus_cascade",
        "kinetic_type_breather",
        "price_zoom_highlighter",
        "github_repo_proof_card",
        "artifact_3d_cta",
    )

    raw_kicker = (plan.kicker or "").strip()
    if comp == "price_odometer_drop" and (not raw_kicker or raw_kicker.upper().startswith("STEP")):
        kicker_txt = "COST SHIFT"
    else:
        kicker_txt = " ".join((raw_kicker or f"STEP {plan.item_number or f'{idx:02d}'}").split()[:3])
    kicker_badge = "" if omit_chrome else f'<div class="{sid}-pill swiss-top-pill">{html.escape(kicker_txt)}</div>'

    if omit_chrome:
        phrase_html, phrase_js = "", ""
    else:
        phrase_html, phrase_js = render_kinetic_phrase_block(
            sid=sid,
            beat_words=beat_words,
            spoken_text=spoken_text,
            highlight_words=plan.highlight_words,
            st=st,
            en=en,
            font_size=44 if len(spoken_text.split()) <= 11 else 38,
            ink_hex=ink_hex,
            muted_hex=muted_hex,
            accent_hex=accent_hex,
        )

    clicks: List[float] = []
    shatters: List[float] = []

    if comp == "hub_spoke_intro":
        comp_html, comp_js, clicks = _render_hub_spoke_intro(sid, plan, st, en, cues, resolved_logos=resolved_logos)
    elif comp == "persistent_hub_chapter":
        comp_html, comp_js, clicks = _render_persistent_hub_chapter(sid, plan, beat, st, en, cues, resolved_logos=resolved_logos, github_stats=github_stats)
    elif comp == "live_media_plus_cascade":
        comp_html, comp_js, clicks = _render_live_media_plus_cascade(sid, plan, beat, scroll_capture_rel, st, en, cues, resolved_logos=resolved_logos, github_stats=github_stats)
    elif comp == "github_repo_proof_card":
        comp_html, comp_js, clicks = _render_github_repo_proof_card(sid, plan, beat, st, en, cues, resolved_logos=resolved_logos, github_stats=github_stats)
    elif comp == "kinetic_type_breather":
        comp_html, comp_js, clicks = _render_kinetic_type_breather(sid, plan, beat, st, en, cues, ink_hex=ink_hex, muted_hex=muted_hex, accent_hex=accent_hex)
    elif comp == "price_zoom_highlighter":
        comp_html, comp_js, clicks = _render_price_zoom_highlighter(sid, plan, beat, st, en, cues, resolved_logos=resolved_logos)
    elif comp == "hub_connector_transition":
        comp_html, comp_js, clicks = _render_hub_connector_transition(sid, plan, beat, st, en, cues)
    elif comp == "kinetic_checklist_stage":
        comp_html, comp_js, clicks = _render_kinetic_checklist_stage(sid, plan, beat, st, en, cues)
    elif comp in ("before_after_wipe_slider", "vertical_split_comparison"):
        comp_html, comp_js, clicks = _render_before_after_wipe_slider(sid, plan, beat, img_filename, st, en, cues)
    elif comp == "shatter_pricing_card":
        comp_html, comp_js, clicks, shatters = _render_shatter_pricing_card(sid, plan, beat_words, st, en, cues)
    elif comp == "macos_app_window_demo":
        comp_html, comp_js, clicks = _render_macos_app_window_demo(sid, plan, beat, img_filename, web_img_filename, spoken_text, st, en, cues)
    elif comp == "multi_phone_showcase":
        comp_html, comp_js, clicks = _render_multi_phone_showcase(sid, plan, beat, st, en)
    elif comp == "price_odometer_drop":
        comp_html, comp_js, clicks = _render_price_odometer_drop(sid, plan, st, en, cues)
    elif comp == "live_node_canvas":
        comp_html, comp_js, clicks = _render_live_node_canvas(sid, plan, beat, st, en, cues)
    elif comp == "terminal_command_runner":
        comp_html, comp_js, clicks = _render_terminal_command_runner(sid, plan, st, en, cues)
    elif comp == "chat_agent_thread":
        comp_html, comp_js, clicks = _render_chat_agent_thread(sid, plan, st, en, cues)
    elif comp == "bento_metric_grid":
        comp_html, comp_js, clicks = _render_bento_metric_grid(sid, plan, st, en, cues, spoken_text=spoken_text)
    elif comp == "notification_stack_cascade":
        comp_html, comp_js, clicks = _render_notification_stack_cascade(sid, plan, beat, st, en, cues)
    elif comp == "spotlight_command_bar":
        comp_html, comp_js, clicks = _render_spotlight_command_bar(sid, plan, beat, st, en, cues)
    elif comp == "benchmark_bar_race":
        comp_html, comp_js, clicks = _render_benchmark_bar_race(sid, plan, st, en, cues)
    elif comp == "debate_poll_cta":
        comp_html, comp_js, clicks = _render_debate_poll_cta(sid, plan, st, en, cues)
    else:
        comp_html, comp_js, clicks = _render_artifact_3d_cta(sid, plan, st, en, cues)

    pos = plan.phrase_position
    if pos == "auto":
        pos = "top" if (idx % 2 == 0 and comp not in ("artifact_3d_cta", "debate_poll_cta")) else "bottom"

    if omit_chrome:
        dots_html = ""
        if comp in ("persistent_hub_chapter", "live_media_plus_cascade"):
            cur_dot = max(1, min(5, int(plan.item_number or idx)))
            dots_spans = "".join(
                f'<span style="width:{14 if d == cur_dot else 8}px;height:8px;border-radius:999px;'
                f'background:{"var(--swiss-accent,#2563EB)" if d == cur_dot else "rgba(17,17,20,0.18)"};'
                f'display:inline-block;"></span>'
                for d in range(1, 6)
            )
            dots_html = (
                f'<div data-layout-ignore="true" style="position:absolute;top:96px;left:50%;transform:translateX(-50%);'
                f'display:flex;align-items:center;gap:8px;padding:8px 16px;border-radius:999px;'
                f'background:rgba(255,255,255,0.72);backdrop-filter:blur(8px);z-index:20;">{dots_spans}</div>'
            )
        stage_blocks = f"""
        {dots_html}
        <div class="swiss-center-stage" style="justify-content: center;">
          {comp_html}
        </div>"""
    elif pos == "top":
        stage_blocks = f"""
        <div class="swiss-header-zone">
          {kicker_badge}
        </div>
        <div class="swiss-phrase-zone">
          {phrase_html}
        </div>
        <div class="swiss-center-stage">
          {comp_html}
        </div>"""
    else:
        stage_blocks = f"""
        <div class="swiss-header-zone">
          {kicker_badge}
        </div>
        <div class="swiss-center-stage">
          {comp_html}
        </div>
        <div class="swiss-phrase-zone">
          {phrase_html}
        </div>"""

    backdrop_style = ' style="background:radial-gradient(circle at 50% 30%, #FFFFFF 0%, #F4F6FA 58%, #E7ECF4 100%) !important;"'
    cam_wrap_style = ' style="--swiss-ink:#0F172A;--swiss-muted:#475569;--swiss-card:#FFFFFF;--swiss-accent:#4F46E5;"'
    full_html = f"""
      <div class="scene-backdrop" data-layout-ignore="true"{backdrop_style}></div>
      <div class="scene-camera-wrap"{cam_wrap_style}>
{stage_blocks}
      </div>"""

    cam_preset = "gentle_pan" if comp == "price_zoom_highlighter" else ("drift_in", "drift_out", "drift_pan")[idx % 3]
    cam_js = f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", st, en, "{cam_preset}");\n'
    pill_head_tween = "" if omit_chrome else f'    tl.fromTo(".{sid}-pill, .{sid}-head", {{ y: 12 }}, {{ y: 0, autoAlpha: 1, opacity: 1, duration: 0.14, ease: "power3.out" }}, st);\n'
    gsap_script = f"""
{cam_js}{pill_head_tween}{phrase_js}
{comp_js}
"""
    sfx_events: List[Dict[str, Any]] = []
    if comp == "persistent_hub_chapter":
        sfx_events.append({"t": round(st + 0.12, 2), "type": "whoosh"})
        for ct in clicks[:1]:
            sfx_events.append({"t": round(float(ct), 2), "type": "tick"})
    elif comp in ("kinetic_type_breather", "price_zoom_highlighter"):
        for ct in clicks:
            sfx_events.append({"t": round(float(ct), 2), "type": "marker"})
    elif comp == "artifact_3d_cta":
        if len(clicks) >= 1:
            sfx_events.append({"t": round(float(clicks[0]), 2), "type": "page_flip"})
        if len(clicks) >= 2:
            sfx_events.append({"t": round(float(clicks[1]), 2), "type": "tick"})
    else:
        for ct in clicks:
            sfx_events.append({"t": round(float(ct), 2), "type": "tick"})
        for sht in shatters:
            sfx_events.append({"t": round(float(sht), 2), "type": "shatter"})

    return {
        "html_content": full_html,
        "gsap_script": gsap_script,
        "sfx_click_times": clicks,
        "sfx_shatter_times": shatters,
        "sfx_events": sfx_events,
    }
