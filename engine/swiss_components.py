"""
Swiss Studio Minimalist Kinetic UI Component Engine (`engine/swiss_components.py`).

Generates pixel-perfect Apple/Linear-grade 9:16 compositions on `#F5F5F7` canvas from clean
structured JSON plans (ZERO raw HTML/CSS invented by LLMs), pairing borderless nonstop
word-synced kinetic typography with 6 enlarged (920-960px x 620-780px) components:
  1. hub_spoke_intro & hub_connector_transition (concise 2-4 word entity title only)
  2. kinetic_checklist_stage (3-4 concise items staggered cleanly on c1..c4 + ui_click SFX)
  3. before_after_wipe_slider (supports both FLUX photos & crisp native HTML UI comparisons)
  4. shatter_pricing_card (zoom_punch & 12-shard shatter_break + glass_shatter SFX cue)
  5. macos_app_window_demo (verified Playwright 200 non-CAPTCHA capture OR 5 GSAP-animated native UI mockups)
  6. multi_phone_showcase & artifact_3d_cta (strictly single final closing CTA)
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field

from engine.swiss_icons import get_swiss_icon

SWISS_COMPONENT_TYPES = (
    "hub_spoke_intro",
    "hub_connector_transition",
    "kinetic_checklist_stage",
    "before_after_wipe_slider",
    "shatter_pricing_card",
    "macos_app_window_demo",
    "multi_phone_showcase",
    "artifact_3d_cta",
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


class SwissChecklistRow(BaseModel):
    label: str = Field(..., description="Short crisp row label (2-5 words max, no hallucinated stats)")
    icon: str = Field(default="sparkle", description="One of bundled 24 monochrome icon keys")
    tone: Literal["positive", "negative"] = Field(default="positive")


class SwissPricingSpec(BaseModel):
    plan_name: str = Field(default="Pro Plan")
    price: str = Field(default="$12/month")
    features: List[str] = Field(default_factory=lambda: ["Cloud workspace lock-in", "Per-seat billing", "Export limits"])
    cta_label: str = Field(default="Start Paid Trial")
    effect_mode: Literal["shatter_break", "zoom_punch"] = Field(default="shatter_break")
    shatter_trigger_keyword: str = Field(default="free", description="Spoken keyword triggering shatter_break")
    replacement_pill: str = Field(default="FREE & OPEN SOURCE")
    dark_card: bool = Field(default=True)


class SwissSliderSpec(BaseModel):
    before_label: str = Field(default="BEFORE")
    after_label: str = Field(default="AFTER")
    after_mode: Literal["image", "ui_comparison"] = Field(default="image")
    comparison_rows: List[str] = Field(
        default_factory=lambda: ["Execution: Autonomous", "Latency: Sub-second", "Cost: Zero SaaS Fee"]
    )
    image_prompt: str = Field(default="Crisp portrait macro photograph of classic workspace and sharp detail")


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
    mock_heading: str = Field(default="Autonomous Workflow")
    mock_metrics: List[str] = Field(default_factory=lambda: ["Cross-App Context", "Automated Triage", "Verified Output", "Instant Sync"])
    image_prompt: str = Field(default="")


class SwissPhonesSpec(BaseModel):
    labels: List[str] = Field(default_factory=lambda: ["Capture", "Execute", "Verify"])
    image_prompt: str = Field(default="")


class Swiss3DCtaSpec(BaseModel):
    book_title: str = Field(default="WORKFLOW GUIDE")
    book_subtitle: str = Field(default="2026 EDITION")
    inside_heading: str = Field(default="Key Takeaways")
    inside_points: List[str] = Field(default_factory=lambda: ["Core workflow steps", "Practical examples", "Ready to apply"])
    cta_pill: str = Field(default='Comment "GUIDE"')
    icon: str = Field(default="book")


class SwissScenePlan(BaseModel):
    component_type: Literal[
        "hub_spoke_intro",
        "hub_connector_transition",
        "kinetic_checklist_stage",
        "before_after_wipe_slider",
        "shatter_pricing_card",
        "macos_app_window_demo",
        "multi_phone_showcase",
        "artifact_3d_cta",
    ]
    surface_mode: Literal["primary", "elevated_white", "contrast_slate"] = Field(default="primary")
    phrase_position: Literal["auto", "top", "bottom"] = Field(default="auto")
    kicker: str = Field(default="", description="Short 1-3 word pill badge e.g. 'STEP 01', 'GITHUB PR', 'OPEN SOURCE'")
    headline: str = Field(..., description="Short 2-4 word entity/topic label (NEVER repeat full spoken sentence)")
    highlight_words: List[str] = Field(default_factory=list, description="Exact words in spoken beat to emphasize in bold #111114")
    center_icon: str = Field(default="sparkle")
    orbit_icons: List[str] = Field(default_factory=lambda: ["windows", "apple", "linux", "android", "lock", "zap"])
    item_number: str = Field(default="01")
    checklist_rows: List[SwissChecklistRow] = Field(default_factory=list)
    pricing: Optional[SwissPricingSpec] = None
    slider: Optional[SwissSliderSpec] = None
    window_demo: Optional[SwissWindowSpec] = None
    phones: Optional[SwissPhonesSpec] = None
    cta_3d: Optional[Swiss3DCtaSpec] = None


def _norm_w(txt: str) -> str:
    return re.sub(r"[^a-z0-9$]+", "", txt.lower())


def _token_overlap(a: str, b: str) -> float:
    ta = {t for t in re.findall(r"[a-z0-9]+", a.lower()) if len(t) >= 3}
    tb = {t for t in re.findall(r"[a-z0-9]+", b.lower()) if len(t) >= 3}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


_WEAK_CONNECTOR_WORDS = {
    "maintains", "observes", "executes", "replaces", "runs", "turns", "uses", "works",
    "creates", "builds", "makes", "takes", "gives", "shows", "keeps", "moves", "stops",
    "starts", "becomes", "seems", "looks", "feels", "needs", "wants", "helps", "lets",
}


def _short_entity_title(plan: SwissScenePlan, beat: Dict[str, Any], max_words: int = 3) -> str:
    """Guarantee concise 2-3 word Title-Case noun phrase inside middle nodes (rejects single lowercase verbs)."""
    spoken = beat.get("text", "")
    raw_hl = plan.headline.strip()
    words = [w for w in raw_hl.split() if w]

    is_weak_single = (
        len(words) == 1 and (words[0].islower() or words[0].lower() in _WEAK_CONNECTOR_WORDS)
    )
    if not is_weak_single and 2 <= len(words) <= max_words and _token_overlap(raw_hl, spoken) < 0.75:
        return raw_hl.title() if raw_hl.islower() else raw_hl

    # Extract crisp 2-word noun phrases from beat text / expected keywords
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
        kicker_clean = (plan.kicker or "").strip()
        if kicker_clean and kicker_clean.lower() != kws[0].lower():
            return f"{kws[0].title()} Mode"
        return f"Core {kws[0].title()}"

    # Fallback: take non-verb words from headline or kicker
    good_words = [w.strip(".,!?;:") for w in words if w.lower() not in _WEAK_CONNECTOR_WORDS][:max_words]
    if len(good_words) >= 2:
        return " ".join(w.title() for w in good_words)
    return (plan.kicker or f"Step {plan.item_number or '01'}").strip().title()


def derive_topic_checklist_rows(spoken_text: str, keywords: Optional[List[str]] = None) -> List[SwissChecklistRow]:
    """Generate topic-specific checklist rows directly from beat narration (ZERO hardcoded GitHub/free defaults)."""
    rows: List[SwissChecklistRow] = []
    # Split clauses cleanly
    parts = [p.strip(" .,!?;:-") for p in re.split(r"[,;—]+|\band\b|\bor\b", spoken_text or "") if p.strip()]
    for part in parts:
        toks = [w for w in part.split() if len(w) >= 2]
        if len(toks) >= 2:
            label = " ".join(toks[:4]).strip(".,!?;:").title()
            is_neg = any(n in part.lower() for n in ("no ", "never ", "without ", "zero ", "stop "))
            rows.append(
                SwissChecklistRow(
                    label=label,
                    icon="x_circle" if is_neg else "sparkle",
                    tone="negative" if is_neg else "positive",
                )
            )
        if len(rows) >= 3:
            break

    # Pad cleanly from expected_keywords if needed (never hardcoded unrelated phrases)
    for kw in (keywords or []):
        if len(rows) >= 3:
            break
        clean_kw = kw.strip(".,!?;:").title()
        if len(clean_kw) >= 3 and not any(clean_kw.lower() in r.label.lower() for r in rows):
            rows.append(SwissChecklistRow(label=f"{clean_kw} Ready", icon="check_circle", tone="positive"))

    while len(rows) < 3:
        idx_n = len(rows) + 1
        rows.append(SwissChecklistRow(label=f"Key Step 0{idx_n}", icon="sparkle", tone="positive"))
    return rows[:4]


def _find_word_cue_time(
    beat_words: List[Dict[str, Any]],
    keyword: str,
    fallback_t: float,
) -> float:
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
) -> Tuple[str, str]:
    """
    Build borderless word-synced kinetic typography HTML + GSAP script (replaces BOTH captions and static headline).
    Renders cleanly on #F5F5F7 canvas transitioning #9CA3AF (500) -> #111114 (800) on word timestamps.
    """
    tokens = beat_words if beat_words else [{"w": tok, "t": st + i * 0.22} for i, tok in enumerate(spoken_text.split())]
    if len(tokens) > 16:
        tokens = tokens[:16]

    hi_set = {_norm_w(hw) for hw in (highlight_words or []) if _norm_w(hw)}
    spans: List[str] = []
    js_lines: List[str] = []

    for wi, tok in enumerate(tokens):
        word_str = str(tok.get("w", "")).strip()
        if not word_str:
            continue
        wn = _norm_w(word_str)
        is_power = bool(
            wn in hi_set
            or re.search(r"[\d$₹%]", word_str)
            or (len(word_str) >= 4 and word_str[0].isupper() and wi > 0)
        )
        cls = "swiss-kword is-power" if is_power else "swiss-kword"
        spans.append(f'<span id="{sid}-kw-{wi}" class="{cls}">{html.escape(word_str)}</span>')

        raw_t = float(tok.get("t", st))
        t_word = round(st + 0.02 if wi == 0 else max(st + 0.06, min(en - 0.16, raw_t)), 2)
        if wi > 1 and t_word > st + 0.05:
            js_lines.append(f'    tl.set("#{sid}-kw-{wi}", {{ autoAlpha: 0, y: 18, color: "#9CA3AF", fontWeight: 500 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{sid}-kw-{wi}", {{ y: 18, autoAlpha: 0, color: "#9CA3AF", fontWeight: 500 }}, '
            f'{{ y: 0, autoAlpha: 1, color: "{"#111114" if is_power else "#4B5563"}", '
            f'fontWeight: {800 if is_power else 600}, scale: {1.03 if is_power else 1.0}, '
            f'duration: 0.18, ease: "power3.out" }}, {t_word:.2f});'
        )
        if not is_power:
            lit_t = round(min(en - 0.10, t_word + 0.08), 2)
            js_lines.append(
                f'    tl.to("#{sid}-kw-{wi}", {{ color: "#111114", fontWeight: 700, duration: 0.12 }}, {lit_t:.2f});'
            )

    phrase_html = (
        f'<div id="{sid}-kphrase" class="{sid}-head headline-main swiss-kphrase" style="font-size: {font_size}px;">'
        + " ".join(spans)
        + "</div>"
    )
    return phrase_html, "\n".join(js_lines)


def _render_hub_spoke_intro(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    orb_icons = (plan.orbit_icons or ["windows", "apple", "linux", "android", "lock", "zap"])[:6]
    cx, cy = 470, 360
    sat_coords = [
        (470, 92),    # top
        (710, 226),   # top-right
        (710, 494),   # bot-right
        (470, 628),   # bottom
        (230, 494),   # bot-left
        (230, 226),   # top-left
    ][: len(orb_icons)]

    lines_svg: List[str] = []
    sats_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []

    span = max(1.0, en - st)
    for idx, (icon_key, (sx, sy)) in enumerate(zip(orb_icons, sat_coords)):
        line_id = f"{sid}-spoke-{idx}"
        sat_id = f"{sid}-sat-{idx}"
        pop_t = round(st + 0.18 + idx * min(0.32, (span * 0.65) / max(1, len(orb_icons))), 2)
        clicks.append(pop_t)
        lines_svg.append(
            f'<line id="{line_id}" x1="{cx}" y1="{cy}" x2="{sx}" y2="{sy}" '
            f'stroke="#CBD5E1" stroke-width="3" stroke-dasharray="9 9" stroke-linecap="round" />'
        )
        sats_html.append(
            f'<div id="{sat_id}" class="swiss-sat-medallion" style="left: {sx - 53}px; top: {sy - 53}px; width: 106px; height: 106px;">'
            f'{get_swiss_icon(icon_key, 44, "#111114")}</div>'
        )
        js_lines.append(f'    tl.set("#{sat_id}", {{ autoAlpha: 0, scale: 0.4 }}, st);')
        js_lines.append(
            f'    HFMotion.addDrawSVGLine(tl, "#{line_id}", {max(st + 0.08, pop_t - 0.10):.2f}, 0.24, "power2.out", st);'
        )
        js_lines.append(
            f'    tl.fromTo("#{sat_id}", {{ autoAlpha: 0, scale: 0.4 }}, {{ autoAlpha: 1, scale: 1, duration: 0.28, ease: "back.out(1.6)" }}, {pop_t:.2f});'
        )

    hub_pill_text = plan.headline.strip()[:28] if len(plan.headline.split()) <= 4 else (plan.kicker or "CORE ENGINE")
    body_html = f"""
    <div class="swiss-hub-stage" style="position: relative; width: 940px; height: 720px; align-self: center;">
      <svg width="940" height="720" viewBox="0 0 940 720" style="position: absolute; inset: 0; pointer-events: none;">
        {"".join(lines_svg)}
      </svg>
      {"".join(sats_html)}
      <div id="{sid}-hub-center" class="swiss-hub-medallion" style="left: {cx - 103}px; top: {cy - 103}px; width: 206px; height: 206px;">
        {get_swiss_icon(plan.center_icon, 72, "#111114")}
      </div>
      <div id="{sid}-hub-pill" style="position: absolute; left: 50%; top: {cy + 84}px; transform: translateX(-50%); z-index: 6;">
        <div class="swiss-pill-3d">{html.escape(hub_pill_text)}</div>
      </div>
    </div>"""

    js_lines.append(
        f'    tl.fromTo("#{sid}-hub-center", {{ scale: 0.84, autoAlpha: 0.9 }}, {{ scale: 1.0, autoAlpha: 1, duration: 0.34, ease: "back.out(1.6)" }}, st + 0.02);'
    )
    js_lines.append(
        f'    tl.fromTo("#{sid}-hub-pill", {{ y: 16, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.24, ease: "power3.out" }}, st + 0.14);'
    )
    return body_html, "\n".join(js_lines), clicks


def _render_hub_connector_transition(
    sid: str, plan: SwissScenePlan, beat: Dict[str, Any], st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    num_txt = plan.kicker or f"Number {plan.item_number or '01'}"
    short_title = _short_entity_title(plan, beat, max_words=3)
    clicks = [round(cues.get("c2", st + 0.45), 2)]

    body_html = f"""
    <div style="position: relative; width: 940px; height: 680px; align-self: center; display: flex; flex-direction: column; align-items: center; justify-content: center;">
      <svg width="940" height="680" viewBox="0 0 940 680" style="position: absolute; inset: 0; pointer-events: none;">
        <line id="{sid}-vstem" x1="470" y1="560" x2="470" y2="230" stroke="#111114" stroke-width="3.5" stroke-dasharray="11 9" stroke-linecap="round" />
      </svg>
      <div id="{sid}-pop-node" style="position: relative; z-index: 5; display: flex; flex-direction: column; align-items: center; gap: 24px; margin-bottom: 120px;">
        <div class="swiss-pill-3d">{html.escape(num_txt)}</div>
        <div class="swiss-hub-medallion" style="position: relative; width: 196px; height: 196px;">
          {get_swiss_icon(plan.center_icon, 74, "#111114")}
        </div>
        <div class="swiss-card swiss-connector-title" style="padding: 20px 44px; font-size: 42px; font-weight: 800; letter-spacing: -0.025em; color: #111114;">
          {html.escape(short_title)}
        </div>
      </div>
      <div id="{sid}-base-hub" class="swiss-sat-medallion" style="position: absolute; left: 418px; top: 545px; width: 104px; height: 104px;">
        {get_swiss_icon("sparkle", 38, "#111114")}
      </div>
    </div>"""

    c2 = clicks[0]
    js_lines = [
        f'    tl.fromTo("#{sid}-base-hub", {{ y: -230, scale: 1.22 }}, {{ y: 0, scale: 1.0, duration: 0.36, ease: "power3.inOut" }}, st + 0.04);',
        f'    HFMotion.addDrawSVGLine(tl, "#{sid}-vstem", {st + 0.16:.2f}, 0.28, "power2.out", st);',
        f'    tl.set("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.6, y: 40 }}, st);',
        f'    tl.fromTo("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.6, y: 40 }}, {{ autoAlpha: 1, scale: 1.0, y: 0, duration: 0.34, ease: "back.out(1.6)" }}, {max(st + 0.24, c2 - 0.10):.2f});',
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
        round(max(st + 0.08, float(cues.get("c1", st)) + 0.08), 2),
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

        # Keep concise max 5 words per checklist row
        concise_label = " ".join(row.label.strip().split()[:5])
        is_neg = (row.tone == "negative")
        badge_bg = "#FEE2E2" if is_neg else "#EEF2FF"
        badge_fg = "#DC2626" if is_neg else "#111114"
        icon_name = "x_circle" if is_neg else (row.icon or "sparkle")

        rows_html.append(
            f'<div id="{row_id}" class="swiss-checklist-row{" is-negative" if is_neg else ""}">'
            f'  <div id="{badge_id}" class="swiss-row-badge" style="background: {badge_bg}; color: {badge_fg};">'
            f'    {get_swiss_icon(icon_name, 34, badge_fg)}'
            f'  </div>'
            f'  <span class="swiss-row-text">{html.escape(concise_label)}</span>'
            f'</div>'
        )
        if ri > 0:
            js_lines.append(f'    tl.set("#{row_id}", {{ autoAlpha: 0, y: 28 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{row_id}", {{ autoAlpha: 0, y: 28, scale: 0.96 }}, '
            f'{{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.26, ease: "power3.out" }}, {enter_t:.2f});'
        )
        js_lines.append(
            f'    tl.fromTo("#{badge_id}", {{ scale: 0.6 }}, {{ scale: 1.0, duration: 0.28, ease: "back.out(1.7)" }}, {enter_t:.2f});'
        )

    body_html = f'<div class="swiss-checklist-wrap">{"".join(rows_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_before_after_wipe_slider(
    sid: str, plan: SwissScenePlan, img_filename: str, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    sl = plan.slider or SwissSliderSpec()
    before_lbl = html.escape(sl.before_label or "BEFORE")
    after_lbl = html.escape(sl.after_label or "AFTER")
    use_ui_comparison = (sl.after_mode == "ui_comparison" or not img_filename)

    if not use_ui_comparison and img_filename:
        img_src = f"./assets/{html.escape(img_filename)}"
        before_layer = (
            f'<img id="{sid}-before-img" class="swiss-slider-img" src="{img_src}" alt="" '
            f'style="filter: blur(8px) contrast(0.85) saturate(0.6); transform: scale(1.03);" />'
        )
        after_layer = f'<img id="{sid}-after-img" class="swiss-slider-img" src="{img_src}" alt="" />'
    else:
        rows = (sl.comparison_rows or ["Autonomous Execution", "Zero Manual Copy-Paste", "Instant Verification"])[:3]
        before_bg = (
            f'<img class="swiss-slider-img" src="./assets/{html.escape(img_filename)}" alt="" '
            f'style="filter: blur(10px) brightness(0.72) saturate(0.5); transform: scale(1.04);" />'
            if img_filename
            else '<div style="position:absolute;inset:0;background:linear-gradient(145deg,#FEE2E2,#F3F4F6);'
                 'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;padding:44px;filter:blur(2px);">'
                 '<div style="font-size:32px;font-weight:800;color:#991B1B;">Fragmented Tabs & Manual Steps</div>'
                 '<div style="width:76%;height:26px;border-radius:10px;background:#FCA5A5;"></div>'
                 '<div style="width:62%;height:26px;border-radius:10px;background:#FECACA;"></div></div>'
        )
        before_layer = before_bg
        comp_rows_html = "".join(
            f'<div style="display:flex;align-items:center;justify-content:space-between;padding:22px 28px;'
            f'border-radius:18px;background:#F8FAFC;border:1px solid rgba(17,17,20,0.08);">'
            f'<span style="font-size:28px;font-weight:800;color:#111114;">{html.escape(r)}</span>'
            f'{get_swiss_icon("check_circle", 30, "#10B981")}</div>'
            for r in rows
        )
        after_layer = f"""
        <div style="width:100%;height:100%;background:#FFFFFF;padding:54px 44px;display:flex;flex-direction:column;justify-content:center;gap:22px;">
          <div style="font-size:34px;font-weight:900;color:#111114;letter-spacing:-0.025em;">Verified Outcome</div>
          {comp_rows_html}
        </div>"""

    body_html = f"""
    <div id="{sid}-slider-card" class="swiss-showcase-card" style="width: 940px; height: 640px; align-self: center; position: relative;">
      {before_layer}
      <div id="{sid}-after-wrap" style="position: absolute; inset: 0; overflow: hidden; clip-path: inset(0 0 0 50%); will-change: clip-path;">
        {after_layer}
      </div>
      <div class="swiss-slider-pill" style="left: 26px; top: 26px; background: rgba(17, 17, 20, 0.78); color: #FFFFFF;">{before_lbl}</div>
      <div class="swiss-slider-pill" style="right: 26px; top: 26px; background: #111114; color: #FFFFFF;">{after_lbl}</div>
      <div id="{sid}-handle" class="swiss-wipe-handle" style="left: 50%; top: 0;">
        <div class="swiss-wipe-line"></div>
        <div class="swiss-wipe-knob">
          {get_swiss_icon("arrow_right", 24, "#111114")}
        </div>
      </div>
    </div>"""

    js_lines = [
        f'    tl.fromTo("#{sid}-slider-card", {{ y: 24, scale: 0.96, autoAlpha: 0.92 }}, {{ y: 0, scale: 1.0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, st);',
        f'    HFMotion.addWipeSlider(tl, "#{sid}-after-wrap", "#{sid}-handle", {st + 0.12:.2f}, {en - 0.15:.2f});',
    ]
    return body_html, "\n".join(js_lines), []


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
    trigger_t = _find_word_cue_time(beat_words, pr.shatter_trigger_keyword, cues.get("c3", st + span * 0.55))
    trigger_t = round(max(st + 0.55, min(en - 0.65, trigger_t)), 2)

    card_bg = "#141519" if pr.dark_card else "#FFFFFF"
    card_ink = "#FFFFFF" if pr.dark_card else "#111114"
    sub_ink = "#9CA3AF" if pr.dark_card else "#6B7280"
    border_css = "rgba(255,255,255,0.12)" if pr.dark_card else "rgba(17,17,20,0.10)"

    feat_html = "".join(
        f'<div style="display:flex;align-items:center;gap:14px;font-size:28px;font-weight:600;color:{sub_ink};">'
        f'{get_swiss_icon("check_circle", 26, "#60A5FA" if pr.dark_card else "#2563EB")}'
        f'<span>{html.escape(f)}</span></div>'
        for f in pr.features[:3]
    )
    inner_card = f"""
      <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
        <span style="font-size:28px;font-weight:800;letter-spacing:-0.02em;color:{card_ink};">{html.escape(pr.plan_name)}</span>
        <span style="background:rgba(239,68,68,0.16);color:#EF4444;padding:8px 16px;border-radius:999px;font-size:19px;font-weight:800;">PAID TIER</span>
      </div>
      <div id="{sid}-price-badge" style="font-size:82px;font-weight:900;letter-spacing:-0.04em;color:{card_ink};line-height:1.04;margin:10px 0;">
        {html.escape(pr.price)}
      </div>
      <div style="display:flex;flex-direction:column;gap:14px;width:100%;">{feat_html}</div>
      <div style="margin-top:14px;width:100%;padding:18px;border-radius:18px;background:#2563EB;color:#FFFFFF;font-size:26px;font-weight:800;text-align:center;">
        {html.escape(pr.cta_label)}
      </div>"""

    card_box_style = (
        f"width: 680px; padding: 44px 46px; border-radius: 32px; background: {card_bg}; "
        f"border: 1.5px solid {border_css}; box-shadow: 0 28px 64px rgba(0,0,0,0.18); "
        f"display: flex; flex-direction: column; align-items: flex-start; gap: 18px;"
    )

    if pr.effect_mode == "zoom_punch":
        body_html = f"""
        <div style="position: relative; width: 940px; height: 660px; align-self: center; display: flex; align-items: center; justify-content: center;">
          <div id="{sid}-price-intact" style="{card_box_style} transform-origin: 50% 34%; will-change: transform;">
            {inner_card}
          </div>
        </div>"""
        js_lines = [
            f'    tl.fromTo("#{sid}-price-intact", {{ scale: 0.92, y: 24, autoAlpha: 0.9 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, st);',
            f'    tl.to("#{sid}-price-intact", {{ scale: 1.30, duration: 0.42, ease: "power3.inOut" }}, {trigger_t:.2f});',
        ]
        return body_html, "\n".join(js_lines), [], []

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
        f'    tl.fromTo("#{sid}-price-intact", {{ scale: 0.92, y: 20, autoAlpha: 0.92 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.26, ease: "power3.out" }}, st);',
        f'    tl.set("#{sid}-price-intact", {{ autoAlpha: 0 }}, {trigger_t:.2f});',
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
    <div style="position: relative; width: 940px; height: 660px; align-self: center; display: flex; align-items: center; justify-content: center;">
      <div data-layout-ignore="true" style="position: relative; width: 680px;">
        <div id="{sid}-price-intact" style="{card_box_style}">
          {inner_card}
        </div>
        {"".join(shards_html)}
      </div>
      <div id="{sid}-replacement-pill" class="swiss-pill-3d" style="position: absolute; font-size: 44px; padding: 24px 48px; z-index: 12;">
        {get_swiss_icon("sparkle", 38, "#60A5FA")}
        <span>{html.escape(pr.replacement_pill or "FREE & OPEN SOURCE")}</span>
      </div>
    </div>"""
    return body_html, "\n".join(js_lines), [round(trigger_t + 0.14, 2)], [trigger_t]


def _infer_mockup_type(wd: SwissWindowSpec, spoken_text: str) -> str:
    if wd.mockup_type and wd.mockup_type != "auto":
        return wd.mockup_type
    low = f"{wd.window_title} {wd.mock_heading} {spoken_text}".lower()
    if any(k in low for k in ("approve", "approval", "permission", "security", "guardrail", "confirm", "tap", "pause", "verify")):
        return "approval_modal"
    if any(k in low for k in ("ambient", "always-on", "always on", "every app", "across apps", "engine", "dot ")):
        return "ambient_workspace_hud"
    if any(k in low for k in ("github", "pull request", "pr ", "bug", "test", "code", "devops", "merge")):
        return "github_pr_diff"
    if any(k in low for k in ("email", "inbox", "calendar", "meeting", "triage", "schedule")):
        return "inbox_triage"
    if any(k in low for k in ("crm", "ticket", "salesforce", "support", "escalat", "customer", "pipeline")):
        return "crm_pipeline"
    return "comparison_table"


def _render_native_macos_mockup(
    sid: str,
    wd: SwissWindowSpec,
    plan: SwissScenePlan,
    spoken_text: str,
    st: float,
    en: float,
    cues: Dict[str, float],
) -> Tuple[str, str, str, List[float]]:
    """Render one of 5 rich GSAP-animated native HTML UI mockups (zero broken webpages / zero CAPTCHA)."""
    mtype = _infer_mockup_type(wd, spoken_text)
    c2 = round(float(cues.get("c2", st + 0.30 * (en - st))), 2)
    c3 = round(float(cues.get("c3", st + 0.58 * (en - st))), 2)
    clicks: List[float] = [c2, c3]

    if mtype == "inbox_triage":
        url_label = "workspace.local/inbox-triage"
        rows = [
            ("Urgent Client Renewal", "Draft Ready", "#DCFCE7", "#15803D"),
            ("Q4 Vendor Quote", "Scheduled 2:00 PM", "#DBEAFE", "#1D4ED8"),
            ("Board Deck Notes", "Synced to Notion", "#EEF2FF", "#4338CA"),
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
            <span style="font-size:30px;font-weight:900;color:#111114;">Autonomous Inbox Triage</span>
            <span style="font-size:18px;font-weight:800;color:#10B981;">3 HANDLED</span>
          </div>
          {rows_html}
          <div id="{sid}-cal-slot" style="margin-top:auto;padding:18px 24px;border-radius:16px;background:#111114;color:#FFFFFF;display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:22px;font-weight:700;">Calendar Slot Locked • Tue 2:00 PM</span>
            {get_swiss_icon("check_circle", 26, "#34D399")}
          </div>
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-mi-0, #{sid}-mi-1, #{sid}-mi-2", {{ x: -24, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.24, ease: "power3.out" }}, st + 0.12);',
            f'    tl.fromTo("#{sid}-mb-0, #{sid}-mb-1, #{sid}-mb-2", {{ scale: 0.7 }}, {{ scale: 1.0, stagger: 0.14, duration: 0.24, ease: "back.out(1.7)" }}, {c2:.2f});',
            f'    tl.fromTo("#{sid}-cal-slot", {{ y: 18, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.26, ease: "power3.out" }}, {c3:.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    if mtype == "github_pr_diff":
        url_label = "github.com/agent/autofix/pull/142"
        if wd.url and not any(b in wd.url.lower() for b in ("/login", "/issues", "/pulls", "openai.com/dot", "github.com/openai/dot")):
            url_label = wd.url.replace("https://", "")[:46]
        inner = f"""
        <div style="padding:30px;display:flex;flex-direction:column;gap:16px;height:100%;background:#0F172A;color:#F8FAFC;font-family:'JetBrains Mono',monospace;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:24px;font-weight:800;">PR #142 • Overnight Fix</span>
            <span style="font-size:20px;font-weight:800;color:#4ADE80;">+14 <span style="color:#F87171;">-3</span></span>
          </div>
          <div id="{sid}-diff-1" style="padding:14px 18px;border-radius:12px;background:rgba(248,113,113,0.14);border-left:4px solid #F87171;font-size:20px;">- tokenCache.readSync(staleId)</div>
          <div id="{sid}-diff-2" style="padding:14px 18px;border-radius:12px;background:rgba(74,222,128,0.14);border-left:4px solid #4ADE80;font-size:20px;">+ await verifyAuthScope(session)</div>
          <div id="{sid}-diff-3" style="padding:14px 18px;border-radius:12px;background:rgba(74,222,128,0.14);border-left:4px solid #4ADE80;font-size:20px;">+ assert(unitTests.passed === true)</div>
          <div id="{sid}-pr-pass" style="margin-top:auto;display:flex;gap:14px;align-items:center;">
            <span style="background:#16A34A;color:#FFFFFF;padding:12px 24px;border-radius:999px;font-size:22px;font-weight:800;">Tests Passed ✓</span>
            <span style="background:#7C3AED;color:#FFFFFF;padding:12px 24px;border-radius:999px;font-size:22px;font-weight:800;">Ready to Merge</span>
          </div>
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-diff-1, #{sid}-diff-2, #{sid}-diff-3", {{ x: -20, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.24, ease: "power2.out" }}, st + 0.12);',
            f'    tl.set("#{sid}-pr-pass", {{ autoAlpha: 0, y: 18 }}, st);',
            f'    tl.fromTo("#{sid}-pr-pass", {{ autoAlpha: 0, y: 18, scale: 0.9 }}, {{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.30, ease: "back.out(1.6)" }}, {c3:.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    if mtype == "crm_pipeline":
        url_label = "ops.workspace.local/crm-pipeline"
        tickets = ["Ticket #804 • Billing Sync", "Ticket #811 • Account Upgrade", "Ticket #819 • Escalation Note"]
        cards_html = "".join(
            f'<div id="{sid}-crm-{ci}" style="display:flex;align-items:center;justify-content:space-between;'
            f'padding:20px 24px;border-radius:16px;background:#FFFFFF;border:1px solid rgba(17,17,20,0.08);box-shadow:0 8px 20px rgba(0,0,0,0.04);">'
            f'<span style="font-size:25px;font-weight:800;color:#111114;">{t}</span>'
            f'<span id="{sid}-crm-st-{ci}" style="background:#DCFCE7;color:#15803D;padding:8px 16px;border-radius:999px;font-size:18px;font-weight:800;">Auto-Synced ✓</span></div>'
            for ci, t in enumerate(tickets)
        )
        inner = f"""
        <div style="padding:32px;display:flex;flex-direction:column;gap:18px;height:100%;background:#F8FAFC;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:30px;font-weight:900;color:#111114;">CRM & Support Sync</span>
            <span style="background:#111114;color:#FFFFFF;padding:8px 16px;border-radius:999px;font-size:17px;font-weight:800;">LIVE PIPELINE</span>
          </div>
          {cards_html}
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-crm-0, #{sid}-crm-1, #{sid}-crm-2", {{ x: -60, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, stagger: 0.16, duration: 0.30, ease: "power3.out" }}, st + 0.12);',
            f'    tl.fromTo("#{sid}-crm-st-0, #{sid}-crm-st-1, #{sid}-crm-st-2", {{ scale: 0.7 }}, {{ scale: 1.0, stagger: 0.14, duration: 0.25, ease: "back.out(1.7)" }}, {c3:.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    if mtype == "approval_modal":
        url_label = "guardrails.workspace.local/confirm"
        inner = f"""
        <div style="padding:36px;display:flex;align-items:center;justify-content:center;height:100%;background:linear-gradient(160deg,#F8FAFC,#EEF2FF);">
          <div id="{sid}-modal-box" style="width:760px;background:#FFFFFF;border-radius:26px;padding:34px;border:1px solid rgba(17,17,20,0.10);box-shadow:0 24px 60px rgba(0,0,0,0.10);display:flex;flex-direction:column;gap:22px;">
            <div style="display:flex;align-items:center;gap:14px;">
              {get_swiss_icon("shield", 34, "#2563EB")}
              <span style="font-size:32px;font-weight:900;color:#111114;">{html.escape(wd.mock_heading or "Human-in-the-Loop Guardrail")}</span>
            </div>
            <div style="font-size:24px;font-weight:600;color:#4B5563;line-height:1.35;">
              High-stakes external action paused for instant 1-tap verification before execution.
            </div>
            <div style="display:flex;gap:16px;margin-top:8px;">
              <div style="flex:1;padding:18px;border-radius:16px;background:#F3F4F6;color:#4B5563;font-size:24px;font-weight:800;text-align:center;">Review Diff</div>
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

    if mtype == "ambient_workspace_hud":
        url_label = "ambient.workspace.local/active"
        tiles = [
            ("Mail", "3 Drafted", "document", "#DBEAFE", "#1D4ED8"),
            ("Calendar", "2 Booked", "zap", "#DCFCE7", "#15803D"),
            ("Code", "Tests Green", "github", "#F3E8FF", "#6D28D9"),
            ("Browser", "Tabs Synced", "globe", "#FEF3C7", "#B45309"),
        ]
        tiles_html = "".join(
            f'<div id="{sid}-tile-{ti}" style="padding:22px 24px;border-radius:20px;background:#FFFFFF;'
            f'border:1px solid rgba(17,17,20,0.08);box-shadow:0 12px 28px rgba(0,0,0,0.05);'
            f'display:flex;align-items:center;justify-content:space-between;">'
            f'<div style="display:flex;align-items:center;gap:14px;">{get_swiss_icon(ico, 28, "#111114")}'
            f'<span style="font-size:25px;font-weight:800;color:#111114;">{name}</span></div>'
            f'<span style="background:{bg};color:{fg};padding:7px 14px;border-radius:999px;font-size:17px;font-weight:800;">{status}</span></div>'
            for ti, (name, status, ico, bg, fg) in enumerate(tiles)
        )
        inner = f"""
        <div style="padding:30px 34px;display:flex;flex-direction:column;justify-content:space-between;height:100%;background:linear-gradient(160deg,#F8FAFC,#EEF2FF);">
          <div style="display:flex;align-items:center;justify-content:space-between;">
            <span style="font-size:28px;font-weight:900;color:#111114;">{html.escape(wd.mock_heading or "Ambient Workspace")}</span>
            <div id="{sid}-dot-orb" style="display:flex;align-items:center;gap:10px;background:#111114;color:#FFFFFF;padding:8px 18px;border-radius:999px;font-size:17px;font-weight:800;">
              <span style="width:12px;height:12px;border-radius:999px;background:#34D399;box-shadow:0 0 12px #34D399;display:inline-block;"></span>
              <span>ACTIVE ENGINE</span>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:auto 0;">
            {tiles_html}
          </div>
        </div>"""
        js = [
            f'    tl.fromTo("#{sid}-tile-0, #{sid}-tile-1, #{sid}-tile-2, #{sid}-tile-3", {{ y: 20, autoAlpha: 0, scale: 0.94 }}, {{ y: 0, autoAlpha: 1, scale: 1.0, stagger: 0.14, duration: 0.28, ease: "back.out(1.5)" }}, st + 0.10);',
            f'    tl.fromTo("#{sid}-dot-orb", {{ scale: 0.92 }}, {{ scale: 1.06, duration: 0.45, yoyo: true, repeat: 2, ease: "sine.inOut" }}, {c2:.2f});',
        ]
        return url_label, inner, "\n".join(js), clicks

    # comparison_table default — always 4 concrete topic-specific rows (never sparse 2-row gap)
    url_label = "compare.workspace.local/matrix"
    fallback_rows = ["Cross-App Context", "Automated Triage", "Verified Guardrails", "Zero Manual Copy-Paste"]
    metrics = list(wd.mock_metrics or [])
    for fb in fallback_rows:
        if len(metrics) >= 4:
            break
        if fb not in metrics:
            metrics.append(fb)
    metrics = metrics[:4]
    rows_html = "".join(
        f'<div id="{sid}-cmp-{ri}" style="display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:12px;align-items:center;'
        f'padding:20px 24px;border-radius:16px;background:#F9FAFB;border:1px solid rgba(17,17,20,0.06);">'
        f'<span style="font-size:24px;font-weight:800;color:#111114;">{html.escape(m)}</span>'
        f'<span style="text-align:center;font-size:22px;font-weight:700;color:#EF4444;">Manual</span>'
        f'<span style="text-align:center;font-size:22px;font-weight:800;color:#16A34A;">Included ✓</span></div>'
        for ri, m in enumerate(metrics)
    )
    inner = f"""
    <div style="padding:30px 32px;display:flex;flex-direction:column;justify-content:center;gap:16px;height:100%;background:#FFFFFF;">
      <div style="display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:12px;padding:0 24px;font-size:18px;font-weight:800;color:#6B7280;text-transform:uppercase;">
        <span>Capability</span><span style="text-align:center;">Old Way</span><span style="text-align:center;color:#111114;">Active Tool</span>
      </div>
      {rows_html}
    </div>"""
    js = [
        f'    tl.fromTo("#{sid}-cmp-0, #{sid}-cmp-1, #{sid}-cmp-2, #{sid}-cmp-3", {{ y: 20, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, stagger: 0.14, duration: 0.25, ease: "power3.out" }}, st + 0.12);',
    ]
    return url_label, inner, "\n".join(js), clicks


def _render_macos_app_window_demo(
    sid: str,
    plan: SwissScenePlan,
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
        display_url = html.escape((wd.url or wd.window_title or "github.com/open-source").replace("https://", "")[:46])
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
            sid, wd, plan, spoken_text, st, en, cues
        )
        display_url = html.escape(raw_url)
        extra_js = [mockup_js]
        click_t = clicks[-1] if clicks else round(st + span * 0.55, 2)

    body_html = f"""
    <div id="{sid}-mac-wrap" class="swiss-macos-frame" style="width: 940px; height: 660px; align-self: center;">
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
    sid: str, plan: SwissScenePlan, img_filename: str, st: float, en: float
) -> Tuple[str, str, List[float]]:
    ph = plan.phones or SwissPhonesSpec()
    labels = (ph.labels + ["Fast", "Private", "Free"])[:3]
    configs = [
        (-280, 32, -8, 0.86, 0.08, labels[0]),
        (0, 0, 0, 1.0, 0.22, labels[1]),
        (280, 32, 8, 0.86, 0.36, labels[2]),
    ]
    phones_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []

    for pi, (ox, oy, rot, sc, delay, lbl) in enumerate(configs):
        pid = f"{sid}-phone-{pi}"
        enter_t = round(min(en - 0.5, st + delay), 2)
        clicks.append(enter_t)
        img_strip = (
            f'<img src="./assets/{html.escape(img_filename)}" alt="" style="width:100%;height:100%;object-fit:cover;" />'
            if img_filename
            else f'<div style="width:100%;height:100%;background:linear-gradient(160deg,#F8FAFC,#E0E7FF);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:22px;">'
                 f'{get_swiss_icon(plan.center_icon, 52, "#111114")}'
                 f'<span style="font-size:25px;font-weight:800;color:#111114;text-align:center;">{html.escape(lbl)}</span></div>'
        )
        phones_html.append(
            f'<div id="{pid}" class="swiss-iphone-frame" style="left: 50%; margin-left: -148px; width: 296px; height: 580px; z-index: {10 if pi == 1 else 6};">'
            f'  <div class="swiss-iphone-notch"></div>'
            f'  <div class="swiss-iphone-screen">{img_strip}</div>'
            f'</div>'
        )
        js_lines.append(
            f'    tl.fromTo("#{pid}", {{ x: {ox}, y: {oy + 70}, rotation: 0, scale: {sc * 0.78}, autoAlpha: 0 }}, '
            f'{{ x: {ox}, y: {oy}, rotation: {rot}, scale: {sc}, autoAlpha: 1, duration: 0.38, ease: "back.out(1.6)" }}, {enter_t:.2f});'
        )

    body_html = f'<div style="position: relative; width: 950px; height: 680px; align-self: center;">{"".join(phones_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_artifact_3d_cta(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    cta = plan.cta_3d or Swiss3DCtaSpec()
    c2 = round(min(cues.get("c2", st + 0.5), max(st + 0.35, en - 1.25)), 2)
    pts_html = "".join(
        f'<div style="display:flex;align-items:center;gap:12px;font-size:25px;font-weight:700;color:#111114;">'
        f'{get_swiss_icon("check_circle", 24, "#2563EB")}<span>{html.escape(p)}</span></div>'
        for p in cta.inside_points[:3]
    )

    body_html = f"""
    <div style="width:920px;height:660px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:38px;align-self:center;">
      <div style="perspective: 1400px; width: 470px; height: 430px; position: relative;">
        <div class="swiss-book-page">
          <div style="font-size:30px;font-weight:900;color:#111114;letter-spacing:-0.02em;">{html.escape(cta.inside_heading)}</div>
          <div style="display:flex;flex-direction:column;gap:14px;">{pts_html}</div>
        </div>
        <div id="{sid}-book-cover" class="swiss-book-cover">
          {get_swiss_icon(cta.icon or "book", 62, "#FFFFFF")}
          <div style="font-size:36px;font-weight:900;color:#FFFFFF;letter-spacing:-0.02em;text-align:center;">{html.escape(cta.book_title)}</div>
          <div style="font-size:18px;font-weight:700;color:#9CA3AF;letter-spacing:0.12em;">{html.escape(cta.book_subtitle)}</div>
        </div>
      </div>
      <div id="{sid}-cta-pill" class="swiss-pill-3d" style="font-size: 34px; padding: 22px 46px;">
        {get_swiss_icon(cta.icon or "arrow_right", 30, "#FFFFFF")}
        <span>{html.escape(cta.cta_pill)}</span>
      </div>
    </div>"""

    js_lines = [
        f'    tl.fromTo("#{sid}-book-cover", {{ rotateY: 0 }}, {{ rotateY: -135, duration: 0.55, ease: "power2.inOut" }}, {c2:.2f});',
        f'    tl.fromTo("#{sid}-cta-pill", {{ y: 20, scale: 0.9, autoAlpha: 0.8 }}, {{ y: 0, scale: 1.0, autoAlpha: 1, duration: 0.30, ease: "back.out(1.6)" }}, {c2:.2f});',
        f'    HFMotion.addBeatPunch(tl, "#{sid}-cta-pill", {min(en - 0.35, c2 + 0.55):.2f});',
    ]
    return body_html, "\n".join(js_lines), [c2]


def compile_swiss_scene(
    sid: str,
    idx: int,
    plan: SwissScenePlan,
    beat: Dict[str, Any],
    img_filename: str = "",
    web_img_filename: str = "",
) -> Dict[str, Any]:
    """Deterministically compile a structured SwissScenePlan into After-Effects-grade HTML + GSAP."""
    st = float(beat["start"])
    en = float(beat["end"])
    cues = beat.get("cues") or {"c1": st, "c2": st + 0.3 * (en - st), "c3": st + 0.58 * (en - st), "c4": max(st + 0.7, en - 0.6)}
    beat_words = beat.get("words") or []
    spoken_text = beat.get("text", "")

    kicker_txt = " ".join((plan.kicker or f"STEP {plan.item_number or f'{idx:02d}'}").strip().split()[:3])
    kicker_badge = f'<div class="{sid}-pill swiss-top-pill">{html.escape(kicker_txt)}</div>'

    phrase_html, phrase_js = render_kinetic_phrase_block(
        sid=sid,
        beat_words=beat_words,
        spoken_text=spoken_text,
        highlight_words=plan.highlight_words,
        st=st,
        en=en,
        font_size=58 if len(spoken_text.split()) <= 11 else 52,
    )

    clicks: List[float] = []
    shatters: List[float] = []

    comp = plan.component_type
    if comp == "hub_spoke_intro":
        comp_html, comp_js, clicks = _render_hub_spoke_intro(sid, plan, st, en, cues)
    elif comp == "hub_connector_transition":
        comp_html, comp_js, clicks = _render_hub_connector_transition(sid, plan, beat, st, en, cues)
    elif comp == "kinetic_checklist_stage":
        comp_html, comp_js, clicks = _render_kinetic_checklist_stage(sid, plan, beat, st, en, cues)
    elif comp == "before_after_wipe_slider":
        comp_html, comp_js, clicks = _render_before_after_wipe_slider(sid, plan, img_filename, st, en, cues)
    elif comp == "shatter_pricing_card":
        comp_html, comp_js, clicks, shatters = _render_shatter_pricing_card(sid, plan, beat_words, st, en, cues)
    elif comp == "macos_app_window_demo":
        comp_html, comp_js, clicks = _render_macos_app_window_demo(
            sid, plan, img_filename, web_img_filename, spoken_text, st, en, cues
        )
    elif comp == "multi_phone_showcase":
        comp_html, comp_js, clicks = _render_multi_phone_showcase(sid, plan, img_filename, st, en)
    else:
        comp_html, comp_js, clicks = _render_artifact_3d_cta(sid, plan, st, en, cues)

    pos = plan.phrase_position
    if pos == "auto":
        pos = "top" if (idx % 2 == 0 and comp != "artifact_3d_cta") else "bottom"

    if pos == "top":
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

    full_html = f"""
      <div class="scene-backdrop" data-layout-ignore="true"></div>
      <div class="scene-camera-wrap">
{stage_blocks}
      </div>"""

    gsap_script = f"""
    tl.fromTo(".{sid}-pill, .{sid}-head", {{ y: 12 }}, {{ y: 0, autoAlpha: 1, opacity: 1, duration: 0.14, ease: "power3.out" }}, st);
{phrase_js}
{comp_js}
"""
    return {
        "html_content": full_html,
        "gsap_script": gsap_script,
        "sfx_click_times": clicks,
        "sfx_shatter_times": shatters,
    }
