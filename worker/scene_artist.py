"""
Bespoke Full-Frame Motion Scene Generator (`worker/scene_artist.py`).
Acts as a Senior Motion Designer calling Gemini per beat to generate 5 genuinely
distinct full-stage 1080x1920 compositions across 3 act-break color contrast modes
(`primary`, `dramatic_dark`, `bold_accent`).

Zero dummy fallbacks, zero repetitive 3-box slide decks, instant 0.0-0.35s entry,
2-beat choreography + continuous camera push, deduplicated scene concepts, and exact math.
"""

from __future__ import annotations

import html
import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, ValidationError

from config import get_fast_model, get_primary_model
from engine.themes import VisualTheme

# 6 distinct zero-gap GPU scene transitions
TRANSITION_TYPES = [
    "whip_slide",
    "clip_wipe",
    "zoom_portal",
    "card_toss",
    "split_curtain",
    "snap_pop",
]

# 5 genuinely distinct full-stage 1080x1920 layout compositions (NO back-to-back repeats)
LAYOUT_MODES = [
    "full_bleed_monument",
    "split_screen_clash",
    "editorial_artifact_stage",
    "kinetic_data_canvas",
    "cinematic_quote_spotlight",
]

SURFACE_MODES = ["primary", "dramatic_dark", "bold_accent"]

DANGLING_HEADLINE_WORDS = {
    "a", "an", "the", "and", "but", "or", "nor", "for", "so", "yet",
    "from", "to", "of", "in", "on", "at", "by", "with", "into", "over",
    "what", "who", "which", "that", "this", "as", "is", "was", "are", "were",
    "if", "when", "while", "because", "until", "than", "you",
}

BANNED_PLACEHOLDERS = (
    "completely rigged",
    "soccer-agent",
    "efficiency delta",
    "core thesis 2026",
    "48 hours",
    "12 seconds",
    "1,420,000",
    "compile bespoke vector geometry",
)

STOPWORDS = {
    "about", "after", "again", "against", "almost", "already", "also", "always",
    "another", "around", "because", "became", "before", "being", "between",
    "could", "didn", "doesn", "every", "first", "found", "going", "great",
    "having", "inside", "instead", "later", "never", "other", "really",
    "right", "since", "still", "their", "there", "these", "thing", "think",
    "those", "through", "today", "until", "using", "where", "which", "while",
    "world", "would", "years", "nearly", "worth", "single", "called",
}


class BespokeScene(BaseModel):
    scene_id: str = Field(..., description="Unique ID, e.g. scene1, scene2")
    headline: str = Field(..., max_length=90, description="Punchy 2-5 word editorial title")
    eyebrow: str = Field(..., max_length=40, description="Short uppercase category or date eyebrow")
    visual_grammar: str = Field(..., description="Full-frame composition mode used for this scene")
    surface_mode: str = Field(default="primary", description="Act-break contrast mode: primary | dramatic_dark | bold_accent")
    start_keyword: str = Field(..., description="Verbatim opening phrase from aligned timestamps")
    end_keyword: str = Field(..., description="Verbatim closing phrase from aligned timestamps")
    start_sec: float = Field(default=0.0)
    end_sec: float = Field(default=5.0)
    mid_sec: float = Field(default=2.5)
    pop_sec: float = Field(default=2.5)
    spoken_text: str = Field(default="")
    expected_keywords: List[str] = Field(default_factory=list)
    transition_type: str = Field(default="whip_slide")
    html_content: str = Field(..., description="Full-stage inner HTML inside #scene-N")
    gsap_script: str = Field(..., description="GSAP animation lines for #scene-N")


class BespokeStoryboard(BaseModel):
    title: str = Field(..., max_length=120)
    theme_id: str
    watermark: str = Field(default="SoccerShit")
    scenes: List[BespokeScene] = Field(..., min_length=3, max_length=18)


class _SingleSceneGeminiPayload(BaseModel):
    eyebrow: str = Field(..., description="2-4 word uppercase eyebrow tag relevant to this exact beat")
    headline: str = Field(..., description="2-5 word punchy complete editorial headline (never a truncated sentence)")
    visual_concept: str = Field(..., description="Brief 1-line summary of the visual metaphor depicted (used for anti-duplication)")
    stage_html: str = Field(
        ...,
        description=(
            "Complete full-stage HTML (width 100%, height 100%, display flex column justify-content space-between) "
            "following the assigned layout_mode cleanly inside a 952x1440px safe area. Prefix ALL IDs/classes with scene_id. NO script tags."
        ),
    )
    gsap_script: str = Field(
        ...,
        description=(
            "GSAP animation lines using tl, HFMotion, st, mid, en. Beat 1 enters immediately at st..st+0.30; "
            "Beat 2 pops/draws/counts at mid. GPU properties only. NEVER delay main hero visibility past st+0.35."
        ),
    )


_PREFERRED_MODEL_BOX: Dict[str, Optional[str]] = {"healthy": None}


def extract_expected_keywords(spoken_text: str) -> List[str]:
    """Extract distinctive numbers, currency values, years, and salient entities from a beat."""
    keywords: List[str] = []
    for m in re.findall(r"\$?\d[\d,\.]*[kmbKMB¢%]?", spoken_text):
        tok = m.strip(".,!?;:")
        if tok and tok not in keywords:
            keywords.append(tok)
    for raw in re.findall(r"[A-Za-z0-9'-]+", spoken_text):
        clean = raw.strip("'-")
        low = clean.lower()
        if len(clean) >= 4 and low not in STOPWORDS and low not in DANGLING_HEADLINE_WORDS:
            if clean[0].isupper() or len(clean) >= 5:
                if clean not in keywords:
                    keywords.append(clean)
    return keywords[:12]


def segment_narration_into_beats(
    timestamps_data: Dict[str, Any],
    min_sec: float = 4.2,
    max_sec: float = 6.8,
) -> List[Dict[str, Any]]:
    """
    Split ground-truth-aligned word timestamps into crisp 4.2s - 6.8s beats.
    Prevents multi-second frozen holds while keeping narrative sentences intact.
    """
    words: List[Dict[str, Any]] = []
    if timestamps_data.get("words"):
        words = [
            {
                "word": str(w["word"]).strip(),
                "start": round(float(w["start"]), 2),
                "end": round(float(w["end"]), 2),
            }
            for w in timestamps_data["words"]
            if str(w.get("word", "")).strip()
        ]
    elif timestamps_data.get("segments"):
        for seg in timestamps_data["segments"]:
            for w in seg.get("words", []):
                if str(w.get("word", "")).strip():
                    words.append({
                        "word": str(w["word"]).strip(),
                        "start": round(float(w["start"]), 2),
                        "end": round(float(w["end"]), 2),
                    })

    if not words:
        raise ValueError("timestamps_data contains zero aligned words; cannot direct scenes.")

    total_duration = round(float(timestamps_data.get("duration") or words[-1]["end"]), 2)

    beats: List[Dict[str, Any]] = []
    buf: List[Dict[str, Any]] = []
    beat_start = 0.0

    for i, w in enumerate(words):
        if not buf:
            beat_start = 0.0 if not beats else beats[-1]["end"]
        buf.append(w)
        elapsed = w["end"] - beat_start
        remaining = total_duration - w["end"]

        is_sentence_end = w["word"].endswith((".", "!", "?"))
        is_clause_break = w["word"].endswith((",", ";", "—", ":"))

        should_split = False
        if remaining >= 2.6:
            if elapsed >= min_sec and is_sentence_end:
                should_split = True
            elif elapsed >= 5.2 and is_clause_break:
                should_split = True
            elif elapsed >= max_sec:
                should_split = True

        if should_split:
            beat_end = round(w["end"] + 0.05, 2)
            if i + 1 < len(words) and words[i + 1]["start"] > w["end"]:
                beat_end = round((w["end"] + words[i + 1]["start"]) / 2.0, 2)
            text = " ".join(x["word"] for x in buf)
            beats.append({
                "start": round(beat_start, 2),
                "end": beat_end,
                "mid": round(beat_start + 0.45 * (beat_end - beat_start), 2),
                "text": text,
                "start_kw": " ".join(x["word"] for x in buf[:3]),
                "end_kw": " ".join(x["word"] for x in buf[-3:]),
                "expected_keywords": extract_expected_keywords(text),
            })
            buf = []

    if buf:
        beat_end = round(max(total_duration, buf[-1]["end"] + 0.30), 2)
        text = " ".join(x["word"] for x in buf)
        beats.append({
            "start": round(beat_start, 2),
            "end": beat_end,
            "mid": round(beat_start + 0.45 * (beat_end - beat_start), 2),
            "text": text,
            "start_kw": " ".join(x["word"] for x in buf[:3]),
            "end_kw": " ".join(x["word"] for x in buf[-3:]),
            "expected_keywords": extract_expected_keywords(text),
        })

    return beats


def _choose_act_surface_mode(
    beat_idx: int,
    total_beats: int,
    beat_text: str,
    layout_mode: str,
    prev_modes: List[str],
) -> str:
    """
    Assign act-break contrast mode (`primary`, `dramatic_dark`, `bold_accent`) based on
    emotional beat intensity while guaranteeing <= 2 consecutive scenes share a mode.
    """
    low = beat_text.lower()
    is_quote_close = (layout_mode == "cinematic_quote_spotlight") or (beat_idx == total_beats)
    is_turning_point = any(k in low for k in (
        "furious", "took over", "mistake", "crash", "lost", "disaster", "bankrupt",
        "12.5 cent", "12.5¢", "never", "secret", "warning", "collapse", "killed"
    ))
    is_climax_payoff = any(k in low for k in (
        "$160", "6,000,000", "6 million", "$450", "trillion", "empire", "empires", "compounded"
    ))

    if beat_idx == 1:
        desired = "primary"
    elif is_quote_close:
        desired = "dramatic_dark"
    elif is_turning_point:
        desired = "bold_accent"
    elif is_climax_payoff:
        desired = "dramatic_dark" if (prev_modes and prev_modes[-1] == "primary") else "bold_accent"
    else:
        # Cycle smoothly to create stark act-break shifts across the reel
        if prev_modes and prev_modes[-1] == "primary":
            desired = "dramatic_dark" if beat_idx % 2 == 0 else "bold_accent"
        else:
            desired = "primary"

    # Enforce strict rule: NEVER allow > 2 consecutive scenes on same surface_mode
    if len(prev_modes) >= 2 and prev_modes[-1] == desired and prev_modes[-2] == desired:
        for alt in ("dramatic_dark", "bold_accent", "primary"):
            if alt != desired:
                desired = alt
                break
    # Even better: avoid 2 dark/bold acts in a row when contrast with primary is available
    if len(prev_modes) >= 1 and prev_modes[-1] == desired and desired != "primary":
        desired = "primary"

    return desired


def _select_layout_schedule(beats: List[Dict[str, Any]]) -> List[str]:
    """
    Assign one of the 5 genuinely distinct full-stage compositions to each beat:
    - Never repeats any layout_mode back-to-back.
    - Chooses optimal layout for comparisons, numeric hooks, curves, artifacts, and final quotes.
    """
    chosen: List[str] = []
    n = len(beats)
    for i, b in enumerate(beats):
        low = b["text"].lower()
        prev = chosen[-1] if chosen else None

        if i == n - 1 and prev != "cinematic_quote_spotlight":
            pick = "cinematic_quote_spotlight"
        elif any(k in low for k in ("compounded", "percent", "%", "turned $", "into $", "$450", "million", "growth", "decade", "curve")) and prev != "kinetic_data_canvas":
            pick = "kinetic_data_canvas"
        elif any(k in low for k in ("vs", "instead", "while", "yet ", "compared", "super yacht", "same $31", "started with")) and prev != "split_screen_clash":
            pick = "split_screen_clash"
        elif any(k in low for k in ("1958", "1965", "house", "bottle", "coke", "farmland", "mill", "textile", "newspaper", "receipt", "12.5")) and prev != "editorial_artifact_stage":
            pick = "editorial_artifact_stage"
        elif any(k in low for k in ("$160", "billion", "trillion", "number", "worth")) and prev != "full_bleed_monument":
            pick = "full_bleed_monument"
        else:
            non_quote = [m for m in LAYOUT_MODES if m != prev and m != "cinematic_quote_spotlight"]
            pick = non_quote[i % len(non_quote)]

        chosen.append(pick)
    return chosen


def _strip_json_fences(raw: str) -> str:
    txt = raw.strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    return txt


def _simplify_schema(node: Any, is_properties_map: bool = False) -> Any:
    constraint_keys = {
        "maxLength", "minLength", "minimum", "maximum",
        "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems", "discriminator",
    }
    if isinstance(node, dict):
        if is_properties_map:
            return {k: _simplify_schema(v, False) for k, v in node.items()}
        out: Dict[str, Any] = {}
        for k, v in node.items():
            if k in constraint_keys:
                continue
            out[k] = _simplify_schema(v, k in ("properties", "$defs"))
        return out
    if isinstance(node, list):
        return [_simplify_schema(x, False) for x in node]
    return node


def _check_numeric_unit_fidelity(spoken_text: str, html_text: str) -> None:
    """Catch decimal/cents conversion bugs like 12.5 cents -> $12.50."""
    low_sp = spoken_text.lower()
    low_html = html_text.lower()
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*cents?\b", low_sp):
        val = m.group(1)
        if f"${val}" in low_html or f"${val}0" in low_html:
            raise ValueError(
                f"Numeric unit error: spoken '{val} cents' was corrupted into '${val}' in HTML. Use '{val}¢' or '$0.{val.replace('.', '')}'."
            )


def _validate_generated_scene(
    sid: str,
    payload: _SingleSceneGeminiPayload,
    beat: Dict[str, Any],
    prior_headlines: List[str],
) -> None:
    headline = payload.headline.strip()
    words = [w for w in re.split(r"\s+", headline) if w]
    if len(words) < 2 or len(words) > 7:
        raise ValueError(f"Headline '{headline}' must be 2-7 punchy words (got {len(words)}).")

    last_word = re.sub(r"[^a-zA-Z0-9]+", "", words[-1]).lower()
    if last_word in DANGLING_HEADLINE_WORDS or headline.endswith((",", "-", "—", ":")):
        raise ValueError(f"Headline '{headline}' ends in dangling word '{words[-1]}'.")

    # Anti-duplication check against prior scene headlines in this video
    curr_tokens = {re.sub(r"[^a-z0-9]+", "", w.lower()) for w in words} - STOPWORDS - DANGLING_HEADLINE_WORDS
    for prev_h in prior_headlines:
        prev_tokens = {re.sub(r"[^a-z0-9]+", "", w.lower()) for w in prev_h.split()} - STOPWORDS - DANGLING_HEADLINE_WORDS
        if curr_tokens and prev_tokens:
            overlap = len(curr_tokens & prev_tokens) / min(len(curr_tokens), len(prev_tokens))
            if overlap >= 0.65:
                raise ValueError(
                    f"Duplicate scene concept: headline '{headline}' duplicates prior scene '{prev_h}'."
                )

    combined_html = f"{payload.eyebrow} {headline} {payload.stage_html}"
    combined_low = combined_html.lower()

    if "<script" in combined_low or "javascript:" in combined_low:
        raise ValueError("Generated HTML must not contain <script> tags or javascript: handlers.")

    for bad in BANNED_PLACEHOLDERS:
        if bad in combined_low:
            raise ValueError(f"Generated scene contains banned placeholder string: '{bad}'.")

    if len(payload.stage_html.strip()) < 160:
        raise ValueError("stage_html is too short to form a complete full-stage composition.")

    _check_numeric_unit_fidelity(beat.get("text", ""), combined_html)

    # Topic relevance check
    expected = beat.get("expected_keywords") or []
    if expected:
        plain_text = re.sub(r"<[^>]+>", " ", combined_html).lower()
        matched = any(kw.lower().strip("$%,.¢") in plain_text for kw in expected if len(kw.strip("$%,.¢")) >= 2)
        if not matched:
            raise ValueError(
                f"Scene '{sid}' lacks script-specific keywords. Expected one of {expected[:6]} in stage_html."
            )

    # GSAP rules
    js_low = payload.gsap_script.lower()
    if "tl." not in js_low and "hfmotion." not in js_low:
        raise ValueError("gsap_script must animate via `tl.` or `HFMotion.`")
    if re.search(r"\bgsap\.(set|from|to|fromTo)\s*\(", payload.gsap_script):
        raise ValueError(
            "gsap_script must NEVER call global gsap.set/from/to/fromTo(...) — always schedule animations on `tl` using `tl.fromTo(..., st)` or `tl.to(..., mid)`."
        )
    if re.search(r"\.add\s*\(\s*(?:function|\()", payload.gsap_script) or ".call(" in payload.gsap_script:
        raise ValueError(
            "gsap_script must NEVER nest tweens or HFMotion inside `.add(function(){...})` or `.call(...)` — call `HFMotion.addNumericCounter(tl, ...)` and `HFMotion.addDrawSVGLine(tl, ...)` directly!"
        )
    if "tl.selector(" in payload.gsap_script:
        raise ValueError(
            "gsap_script must NEVER call `tl.selector(...)` (invalid GSAP method). Pass selector strings like `'.my-class'` directly to `tl.to(...)` with `stagger`."
        )
    if re.search(r"\{\s*[^}]*\b(width|height|top|left)\s*:", payload.gsap_script):
        raise ValueError("gsap_script must animate GPU-only properties (no width/height/top/left).")


def _wrap_full_stage_html(
    sid: str,
    surface_mode: str,
    payload: _SingleSceneGeminiPayload,
) -> str:
    """Wrap generated full-frame composition inside per-scene backdrop + camera push container."""
    return f"""
        <div class="scene-backdrop" data-layout-ignore="true"></div>
        <div id="{sid}-camera" class="scene-camera-wrap">
{payload.stage_html.strip()}
        </div>"""


def _wrap_gsap_safety(sid: str, raw_gsap: str) -> str:
    """
    Guarantee instant 0.0-0.35s entry, continuous subtle camera push, and safe Beat 2 execution.
    """
    return f"""
    HFMotion.addCameraPush(tl, "#{sid}-camera", st, en, 1.045);
    tl.fromTo("#{sid}-camera", {{ autoAlpha: 0, y: 18 }}, {{ autoAlpha: 1, y: 0, duration: 0.24, ease: "power3.out" }}, st);
    try {{
{raw_gsap.strip()}
    }} catch (sceneAnimErr) {{
      console.warn("[SceneAnimWarning:{sid}]", sceneAnimErr);
    }}
"""


_LAYOUT_SPECS = {
    "full_bleed_monument": (
        "FULL-BLEED MONUMENT (NO outer white card box and NO huge background ghost text!).\n"
        "- Top: centered `.category-pill` + crisp 2-5 word `.headline-main`.\n"
        "- Subtle ambient radial glow circle behind the center stat (using `data-layout-ignore='true'`, NO text/letters inside!).\n"
        "- Center hero (flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center;): "
        "Giant oversized stat number (`140px-190px`, `font-family: var(--font-display)`, color `var(--accent-primary)`) + sharp accent underline bar BELOW the number (NEVER crossing behind/through text!) + 1-line descriptor.\n"
        "- Bottom: bold contrasting banner bar (`width: 100%; background: var(--accent-primary); color: #fff; border-radius: 20px; padding: 24px 32px;`) summarizing the takeaway."
    ),
    "split_screen_clash": (
        "FULL-BLEED 50/50 VERTICAL SPLIT CLASH.\n"
        "- Top zone: `.category-pill` + `.headline-main`.\n"
        "- Main area (`flex: 1; display: flex; flex-direction: column; justify-content: space-between; gap: 14px; margin: 16px 0;` — NEVER use negative margins!):\n"
        "  * Top Panel (`flex: 1; background: #141920; color: #F9FAFB; border-radius: 24px; border: 2px solid var(--card-border); padding: 32px; display: flex; flex-direction: column; justify-content: center; align-items: center;`): Contrast A with bold stat + icon SVG.\n"
        "  * Center Divider Pill (`background: var(--accent-primary); color: #FFFFFF; padding: 10px 32px; font-weight: 900; border-radius: 999px; align-self: center;`): e.g. `VS` or `→` (clean flex child, `margin: 0;`).\n"
        "  * Bottom Panel (`flex: 1; background: var(--card-bg); color: var(--ink-primary); border-radius: 24px; border: 2px solid var(--card-border); padding: 32px; display: flex; flex-direction: column; justify-content: center; align-items: center;`): Contrast B with stat + proof line."
    ),
    "editorial_artifact_stage": (
        "EDITORIAL REAL-WORLD ARTIFACT STAGE.\n"
        "- Top: `.category-pill` + `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; align-items: center; justify-content: center;`): A single richly detailed, slightly tilted (`transform: rotate(-1.4deg)`) physical document/prop rendered in HTML/CSS + multi-path custom `<svg>` illustration (e.g., vintage newspaper front page with masthead & dateline, serrated-edge paper receipt, stock certificate, illustrated suburban house or Coca-Cola crate — NEVER an empty generic box!) with realistic depth shadow (`0 28px 60px rgba(0,0,0,0.22)`).\n"
        "- Bottom (`width: 100%;`): Full-width editorial annotation strip (`display: flex; justify-content: space-between; align-items: center; padding: 24px 32px; border-top: 2px solid var(--card-border);`) + crisp stamp badge."
    ),
    "kinetic_data_canvas": (
        "FULL-WIDTH KINETIC DATA CANVAS (unboxed open visualization).\n"
        "- Top: `.category-pill` + `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; flex-direction: column; justify-content: center;`): Full-width SVG data visualization (`viewBox='0 0 880 460'`, smooth thick `stroke-width='7'` exponential curve / bar race / circular dial with glowing `<circle>` endpoint + clear axis year/dollar labels — NO decorative lines crossing text!).\n"
        "- Bottom (`width: 100%; display: flex; justify-content: space-between; align-items: center; padding: 28px 34px; background: var(--card-bg); border-radius: 24px; border: 2px solid var(--card-border);`): Live animated metric readout (`font-size: 64px` with element id `{sid}-odometer`) + concise benchmark subtitle."
    ),
    "cinematic_quote_spotlight": (
        "CINEMATIC EDITORIAL QUOTE SPOTLIGHT.\n"
        "- Top: `.category-pill` + short `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; flex-direction: column; justify-content: center; padding: 24px 20px;`): Large oversized editorial quotation mark (`font-size: 140px; line-height: 0.6; color: var(--accent-primary);`) + large crisp thesis quote (`font-family: var(--font-display); font-size: 54px; line-height: 1.22; font-weight: 800;`) broken into individual `<span>` phrase chunks (`class='{sid}-qphrase'`, starting at `opacity: 0.45` and animating via `tl.to('.{sid}-qphrase', {autoAlpha: 1, y: 0, duration: 0.25, stagger: 0.14}, st + 0.15)` so ALL words reach crisp full 1.0 contrast well before `mid`!).\n"
        "- Bottom: Minimalist attribution rule + publication/year stamp (`padding: 20px 0; border-top: 2px solid var(--accent-primary);`)."
    ),
}


def _build_scene_prompt(
    sid: str,
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    layout_mode: str,
    surface_mode: str,
    theme: VisualTheme,
    full_script: str,
    prior_scenes: List[Dict[str, str]],
    qa_feedback: Optional[str] = None,
) -> Tuple[str, str]:
    c = theme.get_mode(surface_mode)
    layout_guide = _LAYOUT_SPECS.get(layout_mode, _LAYOUT_SPECS["full_bleed_monument"])

    system_prompt = (
        "You are an elite YouTube Shorts Motion Art Director (Vox / Johnny Harris / MagnatesMedia level).\n"
        "You NEVER produce repetitive white card templates or empty boxes.\n"
        "Strict rules:\n"
        "1. Follow the EXACT assigned `layout_mode` geometry — DO NOT wrap everything in the same [1 Big Card + 2 Bottom Cards] template.\n"
        "2. Full vertical stage (`952x1440px` usable space, `y=140px..1580px`): fill >= 65% vertically with strong visual hierarchy.\n"
        "3. INSTANT ENTRY (`st` to `st+0.30s`): All primary visuals enter immediately in the first 0.30s! NEVER delay hero content with `autoAlpha: 0` past `st + 0.35s`.\n"
        "4. BEAT 2 CHOREOGRAPHY (`mid`): Trigger `HFMotion.addNumericCounter(tl, 'id', st + 0.12, 0.85, 0, 100, (v) => '$' + Math.round(v))` near entry (and initialize HTML text with real target values, NEVER placeholder `0`!), and at `mid` trigger `HFMotion.addDrawSVGLine(tl, '.cls', mid, 0.9)`, badge/stamp scale pop, or phrase highlight. NEVER wrap `HFMotion.*` inside `.add(function(){...})` or `.call(...)` and NEVER call `tl.selector(...)`!\n"
        "5. EXACT NUMERIC FIDELITY: Preserve exact currency/units (`12.5 cents` = `12.5¢` or `$0.125`, NEVER `$12.50`; `$2.95`, `$160B`, `$31,000`, `6,000,000%`).\n"
        "6. ZERO LINE-THROUGH-TEXT: Decorative divider lines or SVG strokes must NEVER cross behind or through primary headline or giant stat text.\n"
        "7. ZERO DUPLICATE CONCEPTS: Never reuse the same headline or visual metaphor as any prior scene in this video.\n"
        "8. TIMELINE-BOUND GPU-ONLY GSAP: Animate ONLY `x`, `y`, `scale`, `rotation`, `clipPath`, `strokeDashoffset`, `autoAlpha` via `tl.fromTo(..., st)` / `tl.to(..., mid)` (NEVER call global `gsap.set/from/to/fromTo(...)`!). Prefix ALL custom IDs/classes with `" + sid + "-`.\n"
        "9. Return ONLY raw valid JSON matching the schema."
    )

    prior_txt = json.dumps(prior_scenes, indent=2) if prior_scenes else "[]"
    repair_txt = f"\nQA ISSUES TO FIX IMMEDIATELY:\n{qa_feedback}\n" if qa_feedback else ""

    user_prompt = (
        f"Direct Scene {beat_idx}/{total_beats} (`{sid}`)\n"
        f"Theme: {theme.name} ({theme.id}) | Surface Contrast Act Mode: `{surface_mode}`\n"
        f"Active Palette for `{surface_mode}`: bg={c.canvas_bg}, card={c.card_bg}, ink={c.ink_primary}, muted={c.ink_secondary}, accent1={c.accent_primary}, accent2={c.accent_secondary}, highlight={c.accent_highlight}\n"
        f"MANDATORY LAYOUT MODE: `{layout_mode}`\n"
        f"{layout_guide}\n\n"
        f"GSAP Timing Variables: `st={beat['start']:.2f}`, `mid={beat['mid']:.2f}`, `en={beat['end']:.2f}`\n\n"
        f"EXACT SPOKEN BEAT:\n\"{beat['text']}\"\n\n"
        f"KEY ENTITIES & EXACT NUMBERS TO VISUALIZE:\n{json.dumps(beat.get('expected_keywords', []))}\n\n"
        f"PRIOR SCENES ALREADY IN THIS VIDEO (DO NOT DUPLICATE HEADLINES OR METAPHORS):\n{prior_txt}\n\n"
        f"FULL SCRIPT CONTEXT:\n{full_script}\n"
        f"{repair_txt}\n"
        "Important:\n"
        "- Put your HTML inside `stage_html` filling `width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: space-between; box-sizing: border-box;`.\n"
        "- Ensure every text element has high contrast against `" + surface_mode + "` colors (`var(--ink-primary)`, `var(--accent-primary)`).\n"
        "- In `gsap_script`, enter Beat 1 at `st + 0.04..0.28` and fire Beat 2 at `mid` (never hiding main cards until `mid`)."
    )
    return system_prompt, user_prompt


def _call_gemini_for_scene(
    client: Any,
    model_candidates: List[str],
    system_prompt: str,
    user_prompt: str,
    sid: str,
    beat: Dict[str, Any],
    prior_headlines: List[str],
    preferred_model_box: Dict[str, Optional[str]],
) -> _SingleSceneGeminiPayload:
    schema_dict = _SingleSceneGeminiPayload.model_json_schema()
    gemini_schema = _simplify_schema(schema_dict)

    ordered_models: List[str] = []
    if preferred_model_box.get("healthy"):
        ordered_models.append(preferred_model_box["healthy"])  # type: ignore[arg-type]
    for m in model_candidates:
        if m and m not in ordered_models:
            ordered_models.append(m)

    errors_log: List[str] = []
    max_attempts_per_model = 2

    for candidate in ordered_models:
        for attempt in range(max_attempts_per_model + 1):
            prompt_to_send = user_prompt
            if attempt > 0 and errors_log:
                prompt_to_send = (
                    f"{user_prompt}\n\nPREVIOUS ATTEMPT FAILED VALIDATION:\n{errors_log[-1]}\n"
                    f"Return ONLY valid JSON matching keys: eyebrow, headline, visual_concept, stage_html, gsap_script."
                )
            try:
                raw_text = ""
                try:
                    interaction = client.interactions.create(
                        model=candidate,
                        system_instruction=system_prompt,
                        input=prompt_to_send,
                        response_format=gemini_schema,
                        timeout=26.0,
                    )
                    raw_text = _strip_json_fences(interaction.output_text or "")
                except Exception as inter_exc:
                    if "404" in str(inter_exc) or "NOT_FOUND" in str(inter_exc):
                        raise
                    resp = client.models.generate_content(
                        model=candidate,
                        contents=(
                            f"{system_prompt}\n\n{prompt_to_send}\n\n"
                            "Respond with ONLY raw valid JSON matching keys: eyebrow, headline, visual_concept, stage_html, gsap_script."
                        ),
                    )
                    raw_text = _strip_json_fences(resp.text or "")

                parsed = _SingleSceneGeminiPayload.model_validate_json(raw_text)
                _validate_generated_scene(sid, parsed, beat, prior_headlines)
                preferred_model_box["healthy"] = candidate
                return parsed

            except (ValidationError, ValueError, json.JSONDecodeError) as val_err:
                msg = f"[{candidate} attempt {attempt + 1}] Validation/JSON error: {type(val_err).__name__}: {str(val_err)[:260]}"
                errors_log.append(msg)
                print(f"[SceneArtist:{sid}] {msg}")
                if attempt < max_attempts_per_model:
                    time.sleep(1.0 * (2 ** attempt))
            except Exception as api_exc:
                status_code = getattr(api_exc, "status_code", None) or getattr(api_exc, "code", None)
                msg = f"[{candidate} attempt {attempt + 1}] API error (status={status_code}): {type(api_exc).__name__}: {str(api_exc)[:220]}"
                errors_log.append(msg)
                print(f"[SceneArtist:{sid}] {msg}")
                err_low = str(api_exc).lower()
                # Immediate skip only on permanent 404 or 429 quota exhaustion; retry transient 503/504 with backoff!
                if any(tok in err_low for tok in ("404", "not_found", "429", "resource_exhausted", "quota")):
                    break
                if attempt < max_attempts_per_model:
                    time.sleep(2.0 * (2 ** attempt))

    raise RuntimeError(
        f"Gemini scene generation failed for '{sid}' across models {ordered_models}. "
        f"Errors: {' | '.join(errors_log[-4:])}"
    )


def regenerate_single_scene_with_gemini(
    client: Any,
    scene_dict: Dict[str, Any],
    theme: VisualTheme,
    full_script: str,
    qa_feedback: str,
    prior_scenes: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    if client is None:
        raise RuntimeError("Cannot repair scene without an active Gemini client.")

    sid = scene_dict["scene_id"]
    beat = {
        "start": float(scene_dict.get("start_sec", 0.0)),
        "mid": float(scene_dict.get("mid_sec", 2.5)),
        "end": float(scene_dict.get("end_sec", 5.0)),
        "text": scene_dict.get("spoken_text", scene_dict.get("headline", "")),
        "expected_keywords": scene_dict.get("expected_keywords", []),
    }
    layout_mode = scene_dict.get("visual_grammar", "full_bleed_monument")
    surface_mode = scene_dict.get("surface_mode", "primary")
    model_candidates = [get_primary_model(), "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", get_fast_model()]

    prior_list = prior_scenes or []
    prior_headlines = [p["headline"] for p in prior_list if p.get("scene_id") != sid and p.get("headline")]

    sys_p, usr_p = _build_scene_prompt(
        sid=sid,
        beat_idx=int(re.sub(r"\D+", "", sid) or "1"),
        total_beats=1,
        beat=beat,
        layout_mode=layout_mode,
        surface_mode=surface_mode,
        theme=theme,
        full_script=full_script,
        prior_scenes=prior_list,
        qa_feedback=qa_feedback,
    )
    payload = _call_gemini_for_scene(
        client, model_candidates, sys_p, usr_p, sid, beat, prior_headlines, _PREFERRED_MODEL_BOX
    )

    repaired = dict(scene_dict)
    repaired["eyebrow"] = payload.eyebrow.strip()
    repaired["headline"] = payload.headline.strip()
    repaired["html_content"] = _wrap_full_stage_html(sid, surface_mode, payload)
    repaired["gsap_script"] = _wrap_gsap_safety(sid, payload.gsap_script)
    return repaired


def generate_bespoke_scenes(
    client: Any,
    script_text: str,
    timestamps_data: Dict[str, Any],
    theme: VisualTheme,
    watermark: str = "SoccerShit",
    recent_signatures: Optional[List[Dict[str, Any]]] = None,
    title: str = "",
) -> BespokeStoryboard:
    if client is None:
        raise RuntimeError("Gemini client is required for bespoke scene generation.")

    beats = segment_narration_into_beats(timestamps_data, min_sec=4.2, max_sec=6.8)
    layout_schedule = _select_layout_schedule(beats)
    model_candidates = [get_primary_model(), "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", get_fast_model()]

    scenes: List[BespokeScene] = []
    prior_scenes_summary: List[Dict[str, str]] = []
    prior_headlines: List[str] = []
    prev_surface_modes: List[str] = []

    for idx, (beat, layout_mode) in enumerate(zip(beats, layout_schedule), start=1):
        sid = f"scene{idx}"
        surface_mode = _choose_act_surface_mode(
            beat_idx=idx,
            total_beats=len(beats),
            beat_text=beat["text"],
            layout_mode=layout_mode,
            prev_modes=prev_surface_modes,
        )
        prev_surface_modes.append(surface_mode)
        trans_type = TRANSITION_TYPES[(idx - 1) % len(TRANSITION_TYPES)]

        sys_p, usr_p = _build_scene_prompt(
            sid=sid,
            beat_idx=idx,
            total_beats=len(beats),
            beat=beat,
            layout_mode=layout_mode,
            surface_mode=surface_mode,
            theme=theme,
            full_script=script_text,
            prior_scenes=prior_scenes_summary,
        )

        print(
            f"[SceneArtist] Generating {idx}/{len(beats)} ({layout_mode} | mode={surface_mode} | "
            f"{beat['start']:.2f}s->{beat['end']:.2f}s)..."
        )
        payload = _call_gemini_for_scene(
            client=client,
            model_candidates=model_candidates,
            system_prompt=sys_p,
            user_prompt=usr_p,
            sid=sid,
            beat=beat,
            prior_headlines=prior_headlines,
            preferred_model_box=_PREFERRED_MODEL_BOX,
        )

        prior_headlines.append(payload.headline.strip())
        prior_scenes_summary.append({
            "scene_id": sid,
            "headline": payload.headline.strip(),
            "layout_mode": layout_mode,
            "visual_concept": payload.visual_concept.strip(),
        })

        scenes.append(
            BespokeScene(
                scene_id=sid,
                headline=payload.headline.strip(),
                eyebrow=payload.eyebrow.strip(),
                visual_grammar=layout_mode,
                surface_mode=surface_mode,
                start_keyword=beat["start_kw"],
                end_keyword=beat["end_kw"],
                start_sec=beat["start"],
                end_sec=beat["end"],
                mid_sec=beat["mid"],
                pop_sec=beat["mid"],
                spoken_text=beat["text"],
                expected_keywords=beat.get("expected_keywords", []),
                transition_type=trans_type,
                html_content=_wrap_full_stage_html(sid, surface_mode, payload),
                gsap_script=_wrap_gsap_safety(sid, payload.gsap_script),
            )
        )

    return BespokeStoryboard(
        title=title or f"Viral Storyboard ({theme.name})",
        theme_id=theme.id,
        watermark=watermark,
        scenes=scenes,
    )
