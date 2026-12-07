"""
Swiss Studio Minimalist Kinetic UI Component Engine (`engine/swiss_components.py`).

Generates pixel-perfect Apple/Linear-grade 9:16 compositions on `#F5F5F7` canvas from clean
structured JSON plans (ZERO raw HTML/CSS invented by LLMs), pairing nonstop word-synced
kinetic typography with 6 parameterized After-Effects-grade components:
  1. hub_spoke_intro & hub_connector_transition
  2. kinetic_checklist_stage
  3. before_after_wipe_slider
  4. shatter_pricing_card (zoom_punch & 12-shard shatter_break + SFX cue)
  5. macos_app_window_demo (live Playwright web capture or native UI dashboard + animated cursor)
  6. multi_phone_showcase & artifact_3d_cta (CSS 3D opening guide + extruded black CTA pill)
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


class SwissChecklistRow(BaseModel):
    label: str = Field(..., description="Short crisp row label (2-6 words, no hallucinated stats)")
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
    image_prompt: str = Field(default="Crisp portrait macro photograph of classic workspace and sharp detail")


class SwissWindowSpec(BaseModel):
    url: str = Field(default="", description="Optional real HTTPS URL (e.g. GitHub repo or landing page)")
    window_title: str = Field(default="GitHub Repository")
    mock_heading: str = Field(default="Local AI Workspace")
    mock_metrics: List[str] = Field(default_factory=lambda: ["100% Local", "MIT License", "Zero Cloud Fees"])
    image_prompt: str = Field(default="")


class SwissPhonesSpec(BaseModel):
    labels: List[str] = Field(default_factory=lambda: ["Capture", "Organize", "Ship"])
    image_prompt: str = Field(default="")


class Swiss3DCtaSpec(BaseModel):
    book_title: str = Field(default="FREE TOOLKIT")
    book_subtitle: str = Field(default="2026 EDITION")
    inside_heading: str = Field(default="Every link ready below")
    inside_points: List[str] = Field(default_factory=lambda: ["GitHub source links", "Zero-cost setup steps", "All platforms covered"])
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
    kicker: str = Field(default="", description="Compact pill badge e.g. 'FREE TOOLS', 'Number 01', 'OPEN SOURCE'")
    headline: str = Field(..., description="Short 2-6 word crisp headline matching spoken beat")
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
    font_size: int = 54,
) -> Tuple[str, str]:
    """
    Build in-frame word-synced kinetic typography HTML + GSAP script replacing separate bottom captions.
    Every word springs in (`y: 18 -> 0, autoAlpha: 0 -> 1`) on `word.start`, transitioning from muted #9CA3AF
    weight 500 to bold crisp #111114 weight 800 on power words.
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

        # Opening two words land by st+0.08s so frame 1 is immediately readable; remaining track audio exactly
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
        f'<div id="{sid}-kphrase" class="swiss-kphrase" style="font-size: {font_size}px;">'
        + " ".join(spans)
        + "</div>"
    )
    return phrase_html, "\n".join(js_lines)


def _render_hub_spoke_intro(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    orb_icons = (plan.orbit_icons or ["windows", "apple", "linux", "android", "lock", "zap"])[:6]
    cx, cy = 440, 310
    radius = 235
    sat_coords = [
        (440, 75),    # top
        (644, 192),   # top-right
        (644, 428),   # bot-right
        (440, 545),   # bottom
        (236, 428),   # bot-left
        (236, 192),   # top-left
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
            f'stroke="#CBD5E1" stroke-width="2.5" stroke-dasharray="8 8" stroke-linecap="round" />'
        )
        sats_html.append(
            f'<div id="{sat_id}" class="swiss-sat-medallion" style="left: {sx - 46}px; top: {sy - 46}px;">'
            f'{get_swiss_icon(icon_key, 38, "#111114")}</div>'
        )
        js_lines.append(f'    tl.set("#{sat_id}", {{ autoAlpha: 0, scale: 0.4 }}, st);')
        js_lines.append(
            f'    HFMotion.addDrawSVGLine(tl, "#{line_id}", {max(st + 0.08, pop_t - 0.10):.2f}, 0.24, "power2.out", st);'
        )
        js_lines.append(
            f'    tl.fromTo("#{sat_id}", {{ autoAlpha: 0, scale: 0.4 }}, {{ autoAlpha: 1, scale: 1, duration: 0.28, ease: "back.out(1.6)" }}, {pop_t:.2f});'
        )

    center_pill = (
        f'<div class="swiss-pill-3d">{html.escape(plan.kicker or plan.headline[:24])}</div>'
        if (plan.kicker or plan.headline)
        else ""
    )
    body_html = f"""
    <div class="swiss-hub-stage" style="position: relative; width: 880px; height: 620px; align-self: center;">
      <svg width="880" height="620" viewBox="0 0 880 620" style="position: absolute; inset: 0; pointer-events: none;">
        {"".join(lines_svg)}
      </svg>
      {"".join(sats_html)}
      <div id="{sid}-hub-center" class="swiss-hub-medallion" style="left: {cx - 94}px; top: {cy - 94}px;">
        {get_swiss_icon(plan.center_icon, 62, "#111114")}
      </div>
      <div id="{sid}-hub-pill" style="position: absolute; left: 50%; top: {cy + 78}px; transform: translateX(-50%); z-index: 6;">
        {center_pill}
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
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    num_txt = plan.kicker or f"Number {plan.item_number or '01'}"
    title_txt = plan.headline
    clicks = [round(cues.get("c2", st + 0.45), 2)]

    body_html = f"""
    <div style="position: relative; width: 880px; height: 640px; align-self: center; display: flex; flex-direction: column; align-items: center; justify-content: center;">
      <svg width="880" height="640" viewBox="0 0 880 640" style="position: absolute; inset: 0; pointer-events: none;">
        <line id="{sid}-vstem" x1="440" y1="530" x2="440" y2="230" stroke="#111114" stroke-width="3" stroke-dasharray="10 8" stroke-linecap="round" />
      </svg>
      <div id="{sid}-pop-node" style="position: relative; z-index: 5; display: flex; flex-direction: column; align-items: center; gap: 22px; margin-bottom: 120px;">
        <div class="swiss-pill-3d">{html.escape(num_txt)}</div>
        <div class="swiss-hub-medallion" style="position: relative; width: 176px; height: 176px;">
          {get_swiss_icon(plan.center_icon, 66, "#111114")}
        </div>
        <div class="swiss-card" style="padding: 18px 36px; font-size: 40px; font-weight: 800; letter-spacing: -0.025em; color: #111114;">
          {html.escape(title_txt)}
        </div>
      </div>
      <div id="{sid}-base-hub" class="swiss-sat-medallion" style="position: absolute; left: 394px; top: 515px; width: 92px; height: 92px;">
        {get_swiss_icon("sparkle", 34, "#111114")}
      </div>
    </div>"""

    c2 = clicks[0]
    js_lines = [
        f'    tl.fromTo("#{sid}-base-hub", {{ y: -220, scale: 1.25 }}, {{ y: 0, scale: 1.0, duration: 0.36, ease: "power3.inOut" }}, st + 0.04);',
        f'    HFMotion.addDrawSVGLine(tl, "#{sid}-vstem", {st + 0.16:.2f}, 0.28, "power2.out", st);',
        f'    tl.set("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.6, y: 40 }}, st);',
        f'    tl.fromTo("#{sid}-pop-node", {{ autoAlpha: 0, scale: 0.6, y: 40 }}, {{ autoAlpha: 1, scale: 1.0, y: 0, duration: 0.34, ease: "back.out(1.6)" }}, {max(st + 0.24, c2 - 0.10):.2f});',
    ]
    return body_html, "\n".join(js_lines), clicks


def _render_kinetic_checklist_stage(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    rows = plan.checklist_rows[:4] if plan.checklist_rows else [
        SwissChecklistRow(label=plan.headline, icon=plan.center_icon, tone="positive")
    ]
    rows_html: List[str] = []
    js_lines: List[str] = []
    clicks: List[float] = []
    span = max(0.9, en - st)

    for ri, row in enumerate(rows):
        row_id = f"{sid}-row-{ri}"
        enter_t = round(st + 0.16 + ri * min(0.42, (span * 0.68) / max(1, len(rows))), 2)
        clicks.append(enter_t)
        is_neg = (row.tone == "negative")
        badge_bg = "#FEE2E2" if is_neg else "#EEF2FF"
        badge_fg = "#DC2626" if is_neg else "#111114"
        icon_name = "x_circle" if is_neg else (row.icon or "sparkle")
        rows_html.append(
            f'<div id="{row_id}" class="swiss-checklist-row{" is-negative" if is_neg else ""}">'
            f'  <div class="swiss-row-badge" style="background: {badge_bg}; color: {badge_fg};">'
            f'    {get_swiss_icon(icon_name, 30, badge_fg)}'
            f'  </div>'
            f'  <span class="swiss-row-text">{html.escape(row.label)}</span>'
            f'</div>'
        )
        if ri > 0:
            js_lines.append(f'    tl.set("#{row_id}", {{ autoAlpha: 0, x: -32 }}, st);')
        js_lines.append(
            f'    tl.fromTo("#{row_id}", {{ autoAlpha: 0, x: -32, scale: 0.96 }}, '
            f'{{ autoAlpha: 1, x: 0, scale: 1.0, duration: 0.28, ease: "back.out(1.4)" }}, {enter_t:.2f});'
        )

    body_html = f'<div class="swiss-checklist-wrap">{"".join(rows_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_before_after_wipe_slider(
    sid: str, plan: SwissScenePlan, img_filename: str, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    sl = plan.slider or SwissSliderSpec()
    before_lbl = html.escape(sl.before_label or "BEFORE")
    after_lbl = html.escape(sl.after_label or "AFTER")
    img_src = f"./assets/{html.escape(img_filename)}"

    body_html = f"""
    <div id="{sid}-slider-card" class="swiss-showcase-card" style="width: 860px; height: 580px; align-self: center; position: relative;">
      <img id="{sid}-before-img" class="swiss-slider-img" src="{img_src}" alt=""
           style="filter: blur(8px) contrast(0.85) saturate(0.6); transform: scale(1.03);" />
      <div id="{sid}-after-wrap" style="position: absolute; inset: 0; overflow: hidden; clip-path: inset(0 0 0 50%); will-change: clip-path;">
        <img id="{sid}-after-img" class="swiss-slider-img" src="{img_src}" alt="" />
      </div>
      <div class="swiss-slider-pill" style="left: 24px; top: 24px; background: rgba(17, 17, 20, 0.72); color: #FFFFFF;">{before_lbl}</div>
      <div class="swiss-slider-pill" style="right: 24px; top: 24px; background: #FFFFFF; color: #111114;">{after_lbl}</div>
      <div id="{sid}-handle" class="swiss-wipe-handle" style="left: 50%; top: 0;">
        <div class="swiss-wipe-line"></div>
        <div class="swiss-wipe-knob">
          {get_swiss_icon("arrow_right", 22, "#111114")}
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
        f'<div style="display:flex;align-items:center;gap:12px;font-size:26px;font-weight:600;color:{sub_ink};">'
        f'{get_swiss_icon("check_circle", 24, "#60A5FA" if pr.dark_card else "#2563EB")}'
        f'<span>{html.escape(f)}</span></div>'
        for f in pr.features[:3]
    )
    inner_card = f"""
      <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
        <span style="font-size:26px;font-weight:800;letter-spacing:-0.02em;color:{card_ink};">{html.escape(pr.plan_name)}</span>
        <span style="background:rgba(239,68,68,0.16);color:#EF4444;padding:6px 14px;border-radius:999px;font-size:18px;font-weight:800;">PAID TIER</span>
      </div>
      <div id="{sid}-price-badge" style="font-size:74px;font-weight:900;letter-spacing:-0.04em;color:{card_ink};line-height:1.05;margin:10px 0;">
        {html.escape(pr.price)}
      </div>
      <div style="display:flex;flex-direction:column;gap:12px;width:100%;">{feat_html}</div>
      <div style="margin-top:12px;width:100%;padding:16px;border-radius:16px;background:#2563EB;color:#FFFFFF;font-size:24px;font-weight:800;text-align:center;">
        {html.escape(pr.cta_label)}
      </div>"""

    card_box_style = (
        f"width: 600px; padding: 38px 40px; border-radius: 30px; background: {card_bg}; "
        f"border: 1.5px solid {border_css}; box-shadow: 0 28px 64px rgba(0,0,0,0.18); "
        f"display: flex; flex-direction: column; align-items: flex-start; gap: 16px;"
    )

    if pr.effect_mode == "zoom_punch":
        body_html = f"""
        <div style="position: relative; width: 880px; height: 580px; align-self: center; display: flex; align-items: center; justify-content: center;">
          <div id="{sid}-price-intact" style="{card_box_style} width: 560px; transform-origin: 50% 34%; will-change: transform;">
            {inner_card}
          </div>
        </div>"""
        js_lines = [
            f'    tl.fromTo("#{sid}-price-intact", {{ scale: 0.92, y: 24, autoAlpha: 0.9 }}, {{ scale: 1.0, y: 0, autoAlpha: 1, duration: 0.28, ease: "power3.out" }}, st);',
            f'    tl.to("#{sid}-price-intact", {{ scale: 1.46, duration: 0.42, ease: "power3.inOut" }}, {trigger_t:.2f});',
        ]
        return body_html, "\n".join(js_lines), [], []

    # shatter_break mode: 12 pre-sliced irregular 4x3 CSS clip-path shards + extruded black replacement pill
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
    js_lines: List[str] = [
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
    <div style="position: relative; width: 880px; height: 590px; align-self: center; display: flex; align-items: center; justify-content: center;">
      <div data-layout-ignore="true" style="position: relative; width: 600px;">
        <div id="{sid}-price-intact" style="{card_box_style}">
          {inner_card}
        </div>
        {"".join(shards_html)}
      </div>
      <div id="{sid}-replacement-pill" class="swiss-pill-3d" style="position: absolute; font-size: 40px; padding: 22px 44px; z-index: 12;">
        {get_swiss_icon("sparkle", 34, "#60A5FA")}
        <span>{html.escape(pr.replacement_pill or "FREE & OPEN SOURCE")}</span>
      </div>
    </div>"""
    return body_html, "\n".join(js_lines), [round(trigger_t + 0.14, 2)], [trigger_t]


def _render_macos_app_window_demo(
    sid: str,
    plan: SwissScenePlan,
    img_filename: str,
    web_img_filename: str,
    st: float,
    en: float,
) -> Tuple[str, str, List[float]]:
    wd = plan.window_demo or SwissWindowSpec()
    display_url = html.escape((wd.url or wd.window_title or "github.com/open-source").replace("https://", "")[:46])
    chosen_img = web_img_filename or img_filename

    if chosen_img:
        viewport_inner = (
            f'<img id="{sid}-win-scroll" src="./assets/{html.escape(chosen_img)}" alt="" '
            f'style="width: 100%; height: auto; min-height: 100%; object-fit: cover; display: block; will-change: transform;" />'
        )
    else:
        metrics_html = "".join(
            f'<div class="swiss-mock-pill">{get_swiss_icon("check_circle", 20, "#2563EB")}<span>{html.escape(m)}</span></div>'
            for m in wd.mock_metrics[:3]
        )
        viewport_inner = f"""
        <div id="{sid}-win-scroll" style="padding: 36px; display: flex; flex-direction: column; gap: 24px; background: #FFFFFF; min-height: 700px;">
          <div style="display:flex;align-items:center;justify-content:space-between;">
            <div style="font-size:34px;font-weight:800;color:#111114;letter-spacing:-0.025em;">{html.escape(wd.mock_heading or plan.headline)}</div>
            <div class="swiss-pill-3d" style="font-size:18px;padding:10px 22px;">Download Free</div>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:12px;">{metrics_html}</div>
          <div style="height:210px;border-radius:18px;background:linear-gradient(135deg,#EEF2FF,#F8FAFC);border:1px solid rgba(17,17,20,0.08);padding:24px;display:flex;flex-direction:column;justify-content:space-between;">
            <div style="display:flex;gap:10px;align-items:center;color:#2563EB;font-weight:800;font-size:20px;">
              {get_swiss_icon(plan.center_icon, 26, "#2563EB")}
              <span>Local Workspace Ready</span>
            </div>
            <div style="height:14px;width:78%;border-radius:999px;background:#111114;"></div>
            <div style="height:14px;width:52%;border-radius:999px;background:#CBD5E1;"></div>
          </div>
        </div>"""

    body_html = f"""
    <div id="{sid}-mac-wrap" class="swiss-macos-frame" style="width: 880px; height: 610px; align-self: center;">
      <div class="swiss-macos-bar">
        <div class="swiss-traffic-dots">
          <span style="background:#FF5F56;"></span>
          <span style="background:#FFBD2E;"></span>
          <span style="background:#27C93F;"></span>
        </div>
        <div class="swiss-url-pill">{get_swiss_icon("lock", 16, "#6B7280")}<span>{display_url}</span></div>
      </div>
      <div class="swiss-macos-viewport" style="position: relative; width: 100%; height: 552px; overflow: hidden; background: #FFFFFF;">
        {viewport_inner}
        <div id="{sid}-cursor" style="position: absolute; left: 560px; top: 340px; z-index: 15; pointer-events: none; filter: drop-shadow(0 6px 12px rgba(0,0,0,0.22));">
          {get_swiss_icon("cursor", 38, "#111114")}
        </div>
      </div>
    </div>"""

    span = max(1.0, en - st)
    click_t = round(st + span * 0.55, 2)
    js_lines = [
        f'    tl.fromTo("#{sid}-mac-wrap", {{ y: 28, scale: 0.94, rotationX: 4, rotationY: -3 }}, {{ y: 0, scale: 1.0, rotationX: 1.5, rotationY: -1.5, duration: 0.42, ease: "power3.out" }}, st);',
        f'    tl.fromTo("#{sid}-win-scroll", {{ y: 0 }}, {{ y: -110, duration: {max(0.8, span - 0.3):.2f}, ease: "sine.inOut" }}, st + 0.15);',
        f'    tl.fromTo("#{sid}-cursor", {{ x: 140, y: 120 }}, {{ x: -180, y: -140, duration: {max(0.6, span * 0.52):.2f}, ease: "power2.inOut" }}, st + 0.10);',
        f'    HFMotion.addBeatPunch(tl, "#{sid}-cursor", {click_t:.2f}, 0.82);',
    ]
    return body_html, "\n".join(js_lines), [click_t]


def _render_multi_phone_showcase(
    sid: str, plan: SwissScenePlan, img_filename: str, st: float, en: float
) -> Tuple[str, str, List[float]]:
    ph = plan.phones or SwissPhonesSpec()
    labels = (ph.labels + ["Fast", "Private", "Free"])[:3]
    configs = [
        (-250, 26, -8, 0.86, 0.08, labels[0]),
        (0, 0, 0, 1.0, 0.22, labels[1]),
        (250, 26, 8, 0.86, 0.36, labels[2]),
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
            else f'<div style="width:100%;height:100%;background:linear-gradient(160deg,#F8FAFC,#E0E7FF);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;padding:18px;">'
                 f'{get_swiss_icon(plan.center_icon, 44, "#111114")}'
                 f'<span style="font-size:22px;font-weight:800;color:#111114;text-align:center;">{html.escape(lbl)}</span></div>'
        )
        phones_html.append(
            f'<div id="{pid}" class="swiss-iphone-frame" style="left: 50%; margin-left: -135px; z-index: {10 if pi == 1 else 6};">'
            f'  <div class="swiss-iphone-notch"></div>'
            f'  <div class="swiss-iphone-screen">{img_strip}</div>'
            f'</div>'
        )
        js_lines.append(
            f'    tl.fromTo("#{pid}", {{ x: {ox}, y: {oy + 70}, rotation: 0, scale: {sc * 0.78}, autoAlpha: 0 }}, '
            f'{{ x: {ox}, y: {oy}, rotation: {rot}, scale: {sc}, autoAlpha: 1, duration: 0.38, ease: "back.out(1.6)" }}, {enter_t:.2f});'
        )

    body_html = f'<div style="position: relative; width: 880px; height: 590px; align-self: center;">{"".join(phones_html)}</div>'
    return body_html, "\n".join(js_lines), clicks


def _render_artifact_3d_cta(
    sid: str, plan: SwissScenePlan, st: float, en: float, cues: Dict[str, float]
) -> Tuple[str, str, List[float]]:
    cta = plan.cta_3d or Swiss3DCtaSpec()
    c2 = round(min(cues.get("c2", st + 0.5), max(st + 0.35, en - 1.25)), 2)
    pts_html = "".join(
        f'<div style="display:flex;align-items:center;gap:10px;font-size:22px;font-weight:700;color:#111114;">'
        f'{get_swiss_icon("check_circle", 22, "#2563EB")}<span>{html.escape(p)}</span></div>'
        for p in cta.inside_points[:3]
    )

    body_html = f"""
    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;align-self:center;">
      <div style="perspective: 1400px; width: 420px; height: 380px; position: relative;">
        <div class="swiss-book-page">
          <div style="font-size:26px;font-weight:900;color:#111114;letter-spacing:-0.02em;">{html.escape(cta.inside_heading)}</div>
          <div style="display:flex;flex-direction:column;gap:12px;">{pts_html}</div>
        </div>
        <div id="{sid}-book-cover" class="swiss-book-cover">
          {get_swiss_icon(cta.icon or "book", 54, "#FFFFFF")}
          <div style="font-size:32px;font-weight:900;color:#FFFFFF;letter-spacing:-0.02em;text-align:center;">{html.escape(cta.book_title)}</div>
          <div style="font-size:16px;font-weight:700;color:#9CA3AF;letter-spacing:0.12em;">{html.escape(cta.book_subtitle)}</div>
        </div>
      </div>
      <div id="{sid}-cta-pill" class="swiss-pill-3d" style="font-size: 32px; padding: 20px 40px;">
        {get_swiss_icon(cta.icon or "arrow_right", 28, "#FFFFFF")}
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

    kicker_badge = (
        f'<div class="{sid}-pill swiss-top-pill">{html.escape(plan.kicker)}</div>'
        if plan.kicker
        else f'<div class="{sid}-pill swiss-top-pill">STEP {plan.item_number or f"{idx:02d}"}</div>'
    )
    headline_html = f'<h1 class="{sid}-head headline-main swiss-headline">{html.escape(plan.headline)}</h1>'
    phrase_html, phrase_js = render_kinetic_phrase_block(
        sid=sid,
        beat_words=beat_words,
        spoken_text=spoken_text,
        highlight_words=plan.highlight_words,
        st=st,
        en=en,
        font_size=52 if len(spoken_text.split()) <= 11 else 46,
    )

    clicks: List[float] = []
    shatters: List[float] = []

    comp = plan.component_type
    if comp == "hub_spoke_intro":
        comp_html, comp_js, clicks = _render_hub_spoke_intro(sid, plan, st, en, cues)
    elif comp == "hub_connector_transition":
        comp_html, comp_js, clicks = _render_hub_connector_transition(sid, plan, st, en, cues)
    elif comp == "kinetic_checklist_stage":
        comp_html, comp_js, clicks = _render_kinetic_checklist_stage(sid, plan, st, en, cues)
    elif comp == "before_after_wipe_slider":
        comp_html, comp_js, clicks = _render_before_after_wipe_slider(sid, plan, img_filename, st, en, cues)
    elif comp == "shatter_pricing_card":
        comp_html, comp_js, clicks, shatters = _render_shatter_pricing_card(sid, plan, beat_words, st, en, cues)
    elif comp == "macos_app_window_demo":
        comp_html, comp_js, clicks = _render_macos_app_window_demo(sid, plan, img_filename, web_img_filename, st, en)
    elif comp == "multi_phone_showcase":
        comp_html, comp_js, clicks = _render_multi_phone_showcase(sid, plan, img_filename, st, en)
    else:
        comp_html, comp_js, clicks = _render_artifact_3d_cta(sid, plan, st, en, cues)

    full_html = f"""
      <div class="scene-backdrop" data-layout-ignore="true"></div>
      <div class="scene-camera-wrap">
        <div class="swiss-header-zone">
          {kicker_badge}
          {headline_html}
        </div>
        <div class="swiss-center-stage">
          {comp_html}
        </div>
        <div class="swiss-bottom-phrase">
          {phrase_html}
        </div>
      </div>"""

    gsap_script = f"""
    tl.fromTo(".{sid}-pill, .{sid}-head", {{ y: 14 }}, {{ y: 0, autoAlpha: 1, opacity: 1, duration: 0.14, ease: "power3.out" }}, st);
{phrase_js}
{comp_js}
"""
    return {
        "html_content": full_html,
        "gsap_script": gsap_script,
        "sfx_click_times": clicks,
        "sfx_shatter_times": shatters,
    }
