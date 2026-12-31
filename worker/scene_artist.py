"""
Media-First Cinematic Shorts Scene Director & Compositor (`worker/scene_artist.py`).

Generates 3-layer full-bleed 1080x1920 compositions per beat:
- Layer 1: Bespoke Cloudflare FLUX `1080x1920` artwork visible from frame 1 (`st + 0.00s`)
           driven by alternating aggressive GSAP cameras (`crash_zoom_in`, `ken_burns_pan`,
           `tilted_pullback`, `split_image_slide`) + editorial scrim.
- Layer 2: Bold Vox/MagnatesMedia kinetic overlays (highlight tape headlines visible at c1 <= st+0.12s,
           glass HUD stat badges with mandatory 3-5 word context labels, GPU bar races, zero wavy dot SVGs).
- Layer 3: Punchy 0.20s transitions (`whip_pan_left`, `whip_pan_up`, `zoom_punch_cut`, `flash_exposure_cut`, `iris_wipe`)
           synced to 2.8s-4.5s sentence-locked audio cuts.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from pydantic import BaseModel, Field, ValidationError

from config import get_channel_watermark, get_fast_model, get_primary_model
from engine.themes import VisualTheme

CURRENT_YEAR = 2026

# 5 punchy 0.20s editorial cut transitions
TRANSITION_TYPES = [
    "whip_pan_left",
    "zoom_punch_cut",
    "whip_pan_up",
    "flash_exposure_cut",
    "iris_wipe",
]

# Aggressive camera presets rotated per scene (never repeated back-to-back)
CAMERA_PRESETS = [
    "crash_zoom_in",
    "ken_burns_pan",
    "tilted_pullback",
]

# 5 genuinely distinct full-bleed media-first overlay compositions (NO back-to-back repeats)
LAYOUT_MODES = [
    "hero_image_headline",
    "story_cut_banner",
    "kinetic_hud_callout",
    "split_image_clash",
    "closing_cta_spotlight",
]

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
    "preview only",
    "lorem ipsum",
    "sample text",
    "open-source/repo",
    "github.com/open-source",
    "github.com/open-stack",
    "88% zapier",
    "1200ms vs 45ms",
    "4.2s -> 0.04s",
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
    headline: str = Field(..., max_length=90, description="Punchy 2-6 word editorial headline")
    eyebrow: str = Field(..., max_length=45, description="Short uppercase category tag")
    visual_grammar: str = Field(..., description="Full-bleed overlay composition mode")
    surface_mode: str = Field(default="primary", description="Act-break contrast mode")
    camera_preset: str = Field(default="crash_zoom_in", description="Camera motion preset")
    visual_prompt: str = Field(default="", description="Concrete image-generation prompt (9:16 editorial art, zero text)")
    visual_prompt_b: str = Field(default="", description="Optional 2nd visual prompt for split_image_clash")
    image_filename: str = Field(default="", description="Relative JPEG asset name inside assets/")
    image_filename_b: str = Field(default="", description="Optional 2nd JPEG asset name for split_image_clash")
    needs_flux_image: bool = Field(default=True, description="Whether this scene requires a FLUX/stock asset backdrop")
    web_url: str = Field(default="", description="Optional URL for live macos_app_window_demo Playwright capture")
    web_image_filename: str = Field(default="", description="Optional captured desktop screenshot inside assets/")
    sfx_click_times: List[float] = Field(default_factory=list, description="Exact UI click SFX timestamps")
    sfx_shatter_times: List[float] = Field(default_factory=list, description="Exact shatter SFX timestamps")
    sfx_events: List[Dict[str, Any]] = Field(default_factory=list, description="Typed micro-SFX events")
    stat_context_label: str = Field(default="", description="Mandatory 3-5 word plain-English metric descriptor")
    start_keyword: str = Field(..., description="Verbatim opening phrase from aligned timestamps")
    end_keyword: str = Field(..., description="Verbatim closing phrase from aligned timestamps")
    start_sec: float = Field(default=0.0)
    end_sec: float = Field(default=3.8)
    cut_sec: float = Field(default=3.8)
    mid_sec: float = Field(default=1.9)
    pop_sec: float = Field(default=1.4)
    cues: Dict[str, float] = Field(default_factory=dict)
    spoken_text: str = Field(default="")
    expected_keywords: List[str] = Field(default_factory=list)
    transition_type: str = Field(default="whip_pan_left")
    html_content: str = Field(..., description="Full-stage inner HTML inside #scene-N")
    gsap_script: str = Field(..., description="GSAP animation lines for #scene-N")


class BespokeStoryboard(BaseModel):
    title: str = Field(..., max_length=120)
    theme_id: str
    render_style: str = Field(default="cinematic_flux")
    skin_pack: str = Field(default="")
    visual_world: str = Field(default="")
    opening_grammar: str = Field(default="")
    opening_metaphor: str = Field(default="")
    watermark: str = Field(default="")
    resource_bundle: Dict[str, Any] = Field(default_factory=dict)
    gen_motion_report: Dict[str, Any] = Field(default_factory=dict)
    scenes: List[BespokeScene] = Field(..., min_length=3, max_length=28)


class _SingleSceneGeminiPayload(BaseModel):
    eyebrow: str = Field(..., description="2-4 word uppercase category eyebrow tag")
    headline: str = Field(..., description="2-6 word punchy complete editorial headline (NEVER duplicate closing sentence verbatim)")
    visual_prompt: str = Field(
        ...,
        description=(
            "Concrete 18-35 word image generation prompt literally depicting this scene's physical visual metaphor "
            "(e.g., gleaming dark Trojan horse wrapped in cyan fiber cables before a silicon fortress; robotic surgical "
            "arm placing an adhesive band-aid over glowing code; chrome razor blade next to a glowing server blade). "
            "Must describe scenery/lighting/objects ONLY — strictly NO text, NO numbers, NO watermarks in the prompt!"
        ),
    )
    visual_prompt_b: str = Field(
        default="",
        description="Second contrasting 15-25 word image prompt ONLY when layout_mode is split_image_clash (empty string otherwise).",
    )
    stat_context_label: str = Field(
        default="",
        description="Mandatory 3-5 word label explaining what the primary stat/fact represents (e.g. 'Nvidia AI Chip Moat', 'Amazon Open Weight Size').",
    )
    stage_html: str = Field(
        ...,
        description=(
            "Foreground Layer-2 overlay HTML ONLY (no outer opaque dark boxes blocking the background image, NO <svg> charts "
            "or wavy dot diagrams, NO empty HW/SW squares!). Must include bold kinetic typography headline (`{sid}-head` / `.headline-main`), "
            "compact translucent HUD badge / animated bar with 3-5 word context label, filling top/lower thirds cleanly inside 952x1440px. "
            "Counters MUST initialize to `fromVal` (e.g. '0', '$0.00', '0%'). NEVER put doubled suffixes like '100% %'."
        ),
    )
    gsap_script: str = Field(
        ...,
        description=(
            "Timeline-bound GSAP lines using `tl`, `HFMotion`, `st`, `c1`, `c2`, `c3`, `c4`, `mid`, `en`. "
            "Headline/eyebrow MUST become visible (`autoAlpha: 1`) by `st + 0.12` (so frame 1 at `st + 0.15s` NEVER renders empty!). "
            "Secondary badges/bars/counters enter progressively at `c2`, `c3`, `c4`. NEVER call global gsap.*, `.add(fn)`, or `tl.selector()`."
        ),
    )


_PREFERRED_MODEL_BOX: Dict[str, Optional[str]] = {"healthy": None}


def extract_expected_keywords(spoken_text: str) -> List[str]:
    """Extract distinctive numbers, currency values, years, and salient entities from a beat."""
    keywords: List[str] = []
    for m in re.findall(r"\$?\d[\d,\.]*[kmbKMBtT¢%]?", spoken_text):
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


_NUMBER_WORDS: Dict[str, float] = {
    "zero": 0.0, "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0,
    "six": 6.0, "seven": 7.0, "eight": 8.0, "nine": 9.0, "ten": 10.0, "eleven": 11.0,
    "twelve": 12.0, "thirteen": 13.0, "fourteen": 14.0, "fifteen": 15.0, "sixteen": 16.0,
    "seventeen": 17.0, "eighteen": 18.0, "nineteen": 19.0, "twenty": 20.0, "thirty": 30.0,
    "forty": 40.0, "fifty": 50.0, "sixty": 60.0, "seventy": 70.0, "eighty": 80.0,
    "ninety": 90.0, "hundred": 100.0, "thousand": 1000.0, "lakh": 100000.0,
    "million": 1000000.0, "crore": 10000000.0, "billion": 1000000000.0,
    "trillion": 1000000000000.0, "half": 0.5, "quarter": 25.0, "double": 2.0,
    "twice": 2.0, "triple": 3.0, "threefold": 3.0, "tenfold": 10.0,
}

_UNIT_MULTIPLIERS: Dict[str, float] = {
    "k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12,
    "lakh": 1e5, "cr": 1e7, "crore": 1e7,
}

_MAP_REQUEST_RE = re.compile(
    r"\b(?:map of|country map|world map|india map|outline map|map outline|border map|cartography|geopolitical map)\b",
    re.IGNORECASE,
)
_NO_MAP_NEGATION_RE = re.compile(
    r"\b(?:no|without|zero|avoid|never)\s+(?:geographic\s+|country\s+|world\s+|india\s+)?maps?\b",
    re.IGNORECASE,
)


def extract_spoken_numbers(spoken_text: str) -> Set[float]:
    """Extract normalized numeric values (digits, fractions, bps/%, number words) spoken in a beat."""
    nums: Set[float] = set()
    low = spoken_text.lower()

    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(%|percent|bps|basis points|k|m|b|t|lakh|crore|cr|x)?\b", low):
        raw_num = m.group(1).replace(",", "")
        try:
            val = float(raw_num)
        except ValueError:
            continue
        unit = (m.group(2) or "").strip()
        nums.add(val)
        if unit in ("bps", "basis points"):
            nums.add(round(val / 100.0, 4))
        elif unit in ("%", "percent"):
            nums.add(round(val * 100.0, 4))
        elif unit in _UNIT_MULTIPLIERS:
            nums.add(val * _UNIT_MULTIPLIERS[unit])

    # Handle simple hyphenated / spoken words (e.g., "twenty-five", "fifty basis points", "two-thirds")
    tokens = re.findall(r"[a-z]+", low)
    i = 0
    while i < len(tokens):
        w = tokens[i]
        if w in _NUMBER_WORDS:
            val = _NUMBER_WORDS[w]
            if i + 1 < len(tokens) and tokens[i + 1] in _NUMBER_WORDS and val in (20, 30, 40, 50, 60, 70, 80, 90) and _NUMBER_WORDS[tokens[i + 1]] < 10:
                val = val + _NUMBER_WORDS[tokens[i + 1]]
                i += 1
            nums.add(val)
            if i + 2 < len(tokens) and tokens[i + 1] == "basis" and tokens[i + 2] == "points":
                nums.add(round(val / 100.0, 4))
        i += 1

    if "two-thirds" in low or "two thirds" in low:
        nums.update({2.0, 3.0, 66.7, 67.0})
    if "three-quarters" in low or "three quarters" in low:
        nums.update({3.0, 4.0, 75.0})
    if "one-third" in low or "one third" in low:
        nums.update({1.0, 3.0, 33.0, 33.3})
    # Handle word-transcribed decimals like "five point five" -> 5.5
    for pm in re.finditer(r"\b([a-z]+)\s+point\s+([a-z]+)\b", low):
        a = _NUMBER_WORDS.get(pm.group(1))
        b = _NUMBER_WORDS.get(pm.group(2))
        if a is not None and b is not None and 0 <= b < 10:
            dec = a + b / 10.0
            nums.add(dec)
            nums.add(round(dec * 100.0, 4))
    return nums


def _number_matches_spoken(val: float, is_metric_unit: bool, spoken_nums: Set[float]) -> bool:
    if not spoken_nums:
        return False
    for sp in spoken_nums:
        tol = max(0.05, abs(sp) * 0.015)
        if abs(val - sp) <= tol:
            return True
        if is_metric_unit and abs(val * 1000.0 - sp) <= max(0.5, abs(sp) * 0.015):
            return True
        if is_metric_unit and abs(val / 1000.0 - sp) <= 0.05:
            return True
    return False


def find_hallucinated_hud_numbers(html_text: str, gsap_script: str, spoken_text: str) -> List[str]:
    """
    Identify numbers, percentages, bps, multipliers, or currency stats in HUD HTML / counters
    that are NOT grounded in `spoken_text`.
    """
    spoken_nums = extract_spoken_numbers(spoken_text)
    hallucinated: List[str] = []

    # Strip tags (removes inline style CSS px/rgba values and attributes cleanly)
    visible = re.sub(r"<style[^>]*>.*?</style>", " ", html_text, flags=re.IGNORECASE | re.DOTALL)
    visible = re.sub(r"<[^>]+>", " ", visible)
    visible = re.sub(r"\b(?:scene|beat|act|part|step|number|item|tool|rank)\s*#?\s*\d{1,2}\b", " ", visible, flags=re.IGNORECASE)

    metric_pattern = re.compile(
        r"(?:(?<=\s)|^|[+-])([$₹€£]\s*\d[\d,]*(?:\.\d+)?(?:\s*[kmbtKMBT]|cr|crore|lakh)?|"
        r"[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|bps|[xX]|[kmbtKMBT]\b|cr\b|crore\b|lakh\b)|"
        r"\d[\d,]*(?:\.\d+)?)",
        re.IGNORECASE,
    )
    for m in metric_pattern.finditer(visible):
        tok = m.group(0).strip()
        num_m = re.search(r"\d[\d,]*(?:\.\d+)?", tok)
        if not num_m:
            continue
        try:
            val = float(num_m.group(0).replace(",", ""))
        except ValueError:
            continue
        has_unit = bool(re.search(r"[$₹€£%xX]|bps|k\b|m\b|b\b|t\b|cr\b|crore|lakh", tok, re.IGNORECASE))
        # Always allow pre-roll zero placeholders (0, 0%, 0.0%, 0 BPS, $0) animated later by GSAP
        if val == 0.0:
            continue
        # Allow bare 01-10 step/listicle indices and current year references without metric symbols
        if not has_unit and (val in {float(CURRENT_YEAR), float(CURRENT_YEAR - 1), float(CURRENT_YEAR + 1)} or re.fullmatch(r"0?[1-9]|10", tok)):
            continue
        # Apply unit scaling when checking % vs decimal/billion etc.
        scaled = val
        unit_m = re.search(r"([kmbt]|cr|crore|lakh)$", tok, re.IGNORECASE)
        if unit_m:
            scaled = val * _UNIT_MULTIPLIERS.get(unit_m.group(1).lower(), 1.0)
        if not (_number_matches_spoken(val, has_unit, spoken_nums) or _number_matches_spoken(scaled, has_unit, spoken_nums)):
            if tok not in hallucinated:
                hallucinated.append(tok)

    # Also check GSAP HFMotion.addNumericCounter(..., fromVal, toVal, ...) target values!
    for cm in re.finditer(
        r"addNumericCounter\s*\(\s*[^,]+,\s*[^,]+,\s*[-+]?\d+(?:\.\d+)?\s*,\s*([-+]?\d+(?:\.\d+)?)",
        gsap_script,
    ):
        try:
            to_val = float(cm.group(1))
        except ValueError:
            continue
        if to_val == 0.0:
            continue
        if not _number_matches_spoken(to_val, True, spoken_nums):
            tag = f"counter->{cm.group(1)}"
            if tag not in hallucinated:
                hallucinated.append(tag)

    return hallucinated


def _is_sentence_terminal(word_str: str) -> bool:
    stripped = word_str.strip().rstrip("\"'”’)")
    return stripped.endswith((".", "!", "?"))


def _is_clause_terminal(word_str: str) -> bool:
    stripped = word_str.strip().rstrip("\"'”’)")
    return stripped.endswith((".", "!", "?", ";", "—", ":", ","))


def _split_long_sentence_at_clause(
    sent_words: List[Dict[str, Any]],
    max_sec: float = 4.6,
) -> List[List[Dict[str, Any]]]:
    """Split oversized sentences exceeding `max_sec` strictly at punctuated clause breaks (`. ? ! ; — : ,`)."""
    if not sent_words:
        return []
    dur = sent_words[-1]["end"] - sent_words[0]["start"]
    if dur <= max_sec or len(sent_words) < 7:
        return [sent_words]

    midpoint_t = sent_words[0]["start"] + dur * 0.5
    best_idx: Optional[int] = None
    best_score = 9999.0

    for i in range(2, len(sent_words) - 3):
        w = sent_words[i]["word"]
        left_dur = sent_words[i]["end"] - sent_words[0]["start"]
        right_dur = sent_words[-1]["end"] - sent_words[i + 1]["start"]
        if left_dur < 1.7 or right_dur < 1.7:
            continue
        if _is_clause_terminal(w):
            weight = 0.0 if w.rstrip("\"'”’)").endswith((";", "—", ":")) else 0.25
            score = abs(sent_words[i]["end"] - midpoint_t) + weight
            if score < best_score:
                best_score = score
                best_idx = i

    if best_idx is not None:
        left = sent_words[: best_idx + 1]
        right = sent_words[best_idx + 1 :]
        return _split_long_sentence_at_clause(left, max_sec) + _split_long_sentence_at_clause(right, max_sec)
    # Long unpunctuated speech still needs a reveal. Prefer an audible pause near the middle.
    splits = [i for i in range(3, len(sent_words) - 2)
              if sent_words[i]["start"] - sent_words[0]["start"] >= 1.7
              and sent_words[-1]["end"] - sent_words[i]["start"] >= 1.7]
    if not splits:
        return [sent_words]
    split = min(splits, key=lambda i: abs(sent_words[i]["start"] - midpoint_t)
                - min(0.6, sent_words[i]["start"] - sent_words[i-1]["end"]))
    return (_split_long_sentence_at_clause(sent_words[:split], max_sec)
            + _split_long_sentence_at_clause(sent_words[split:], max_sec))


def _compute_beat_cues(buf: List[Dict[str, Any]], st: float, en: float, is_first: bool) -> Dict[str, float]:
    """
    Compute 4 strictly monotonic spoken word-anchored micro-beat cues (`c1`, `c2`, `c3`, `c4`)
    fitting fast 2.8s-4.5s scenes cleanly without delayed openings.
    """
    first_spoken = round(buf[0]["start"], 2)
    c1 = round(0.0 if is_first else first_spoken, 2)
    span = max(1.4, en - c1)

    def _pick_salient_time(lo_frac: float, hi_frac: float, fallback_frac: float, min_after: float) -> float:
        lo_idx = max(1, int(len(buf) * lo_frac))
        hi_idx = min(len(buf) - 1, max(lo_idx, int(len(buf) * hi_frac)))
        best_t: Optional[float] = None
        best_pri = -1
        for k in range(lo_idx, hi_idx + 1):
            wt = buf[k]["word"].strip(".,!?;:\"'")
            pri = 0
            if re.search(r"[\d$%¢]", wt):
                pri = 3
            elif wt and wt[0].isupper() and k > 0:
                pri = 2
            elif len(wt) >= 6:
                pri = 1
            t_cand = round(buf[k]["start"], 2)
            if t_cand >= min_after and pri > best_pri:
                best_pri = pri
                best_t = t_cand
        if best_t is not None:
            return best_t
        fb_idx = min(len(buf) - 1, max(0, int(len(buf) * fallback_frac)))
        return round(max(min_after, buf[fb_idx]["start"]), 2)

    c2 = _pick_salient_time(0.18, 0.42, 0.28, c1 + min(0.75, span * 0.22))
    c2 = round(max(c1 + 0.35, min(c2, en - 0.95)), 2)

    c3 = _pick_salient_time(0.45, 0.72, 0.58, c2 + min(0.75, span * 0.22))
    c3 = round(max(c2 + 0.35, min(c3, en - 0.60)), 2)

    c4 = _pick_salient_time(0.74, 0.94, 0.84, c3 + min(0.65, span * 0.20))
    c4 = round(min(max(c3 + 0.30, c4), max(c3 + 0.30, en - 0.28)), 2)

    return {"c1": c1, "c2": c2, "c3": c3, "c4": c4}


def segment_narration_into_beats(
    timestamps_data: Dict[str, Any],
    min_sec: float = 2.6,
    max_sec: float = 4.6,
) -> List[Dict[str, Any]]:
    """
    Fast 2.8s-4.5s sentence-locked scene segmentation (~12-16 dynamic visual cuts per Short).
    Splits long sentences strictly at punctuated clause breaks, packs ultra-short fragments up to `max_sec`.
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

    # 1. Group into raw sentence / punctuated clause units within 2.6s-4.6s target
    raw_sentences: List[List[Dict[str, Any]]] = []
    curr_sent: List[Dict[str, Any]] = []
    for w in words:
        curr_sent.append(w)
        if _is_sentence_terminal(w["word"]):
            raw_sentences.extend(_split_long_sentence_at_clause(curr_sent, max_sec=max_sec))
            curr_sent = []
    if curr_sent:
        raw_sentences.extend(_split_long_sentence_at_clause(curr_sent, max_sec=max_sec))

    # 2. Pack ultra-short <2.2s fragments cleanly up to 4.5s without cutting sentences
    packed_groups: List[List[Dict[str, Any]]] = []
    acc: List[Dict[str, Any]] = []
    cta_tokens = ("comment", "subscribe", "drop your", "thoughts", "follow", "below")

    for s_idx, sent in enumerate(raw_sentences):
        sent_text_low = " ".join(w["word"] for w in sent).lower()
        is_cta_outro = (s_idx == len(raw_sentences) - 1) and any(k in sent_text_low for k in cta_tokens)

        if not acc:
            acc = list(sent)
            continue

        curr_dur = acc[-1]["end"] - acc[0]["start"]
        combined_dur = sent[-1]["end"] - acc[0]["start"]

        if is_cta_outro and curr_dur >= 2.2:
            packed_groups.append(acc)
            acc = list(sent)
            continue

        if (curr_dur < 1.9 and combined_dur <= 5.4) or (curr_dur < min_sec and combined_dur <= max_sec):
            acc.extend(sent)
        else:
            packed_groups.append(acc)
            acc = list(sent)

    if acc:
        if packed_groups and (acc[-1]["end"] - acc[0]["start"]) < 1.9:
            last_combined = acc[-1]["end"] - packed_groups[-1][0]["start"]
            acc_low = " ".join(w["word"] for w in acc).lower()
            if last_combined <= 5.2 and not any(k in acc_low for k in cta_tokens):
                packed_groups[-1].extend(acc)
            else:
                packed_groups.append(acc)
        else:
            packed_groups.append(acc)

    # 3. Build beats anchored onto exact first/last spoken tokens + seamless `cut_sec`
    beats: List[Dict[str, Any]] = []
    for idx, buf in enumerate(packed_groups):
        is_first = (idx == 0)
        is_last = (idx == len(packed_groups) - 1)

        beat_start = 0.0 if is_first else round(buf[0]["start"], 2)
        spoken_end = round(buf[-1]["end"], 2)
        beat_end = round(max(total_duration + 0.60, spoken_end + 0.60), 2) if is_last else spoken_end
        cut_sec = beat_end if is_last else round(max(spoken_end, packed_groups[idx + 1][0]["start"]), 2)

        text = " ".join(x["word"] for x in buf)
        word_cues = [{"w": x["word"], "t": x["start"], "e": x["end"]} for x in buf]
        cues = _compute_beat_cues(buf, beat_start, beat_end, is_first)
        if is_last and (beat_end - beat_start) >= 1.7:
            cues["c2"] = round(max(cues["c1"] + 0.25, min(cues["c2"], beat_end - 1.35)), 2)
            cues["c3"] = round(max(cues["c2"] + 0.30, min(cues["c3"], beat_end - 0.70)), 2)
            cues["c4"] = round(max(cues["c3"] + 0.25, min(cues["c4"], beat_end - 0.28)), 2)

        # Derive cues only after packing. Keep even tiny final phrases within their window.
        if beat_end <= beat_start:
            raise ValueError("Non-positive aligned scene duration")
        if not (beat_start <= cues["c1"] < cues["c2"] < cues["c3"] < cues["c4"] < beat_end):
            cues = {f"c{i+1}": round(beat_start + (beat_end-beat_start)*f, 4)
                    for i, f in enumerate((0, .25, .52, .78))}
        beats.append({
            "start": beat_start,
            "end": beat_end,
            "cut_sec": cut_sec,
            "mid": round(beat_start + 0.50 * max(0.8, beat_end - beat_start), 2),
            "text": text,
            "words": word_cues,
            "cues": cues,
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
    theme_is_dark: bool = False,
) -> str:
    low = beat_text.lower()
    contrast_shift_mode = "high_contrast_light" if theme_is_dark else "dramatic_dark"

    is_quote_close = (layout_mode == "closing_cta_spotlight") or (beat_idx == total_beats)
    is_shock_or_contrast = any(k in low for k in (
        "vs", "closed", "hoard", "instead", "band-aid", "neurosurgeon", "razor",
        "cost", "1.41", "0.19", "100%", "0%", "95%", "80%"
    ))
    is_climax_payoff = any(k in low for k in (
        "trojan", "trillion", "trainium", "nitro", "2,200", "626", "$1.00t", "moat", "lock-in"
    ))

    if beat_idx == 1:
        desired = "primary"
    elif is_quote_close:
        desired = contrast_shift_mode
    elif is_shock_or_contrast:
        desired = contrast_shift_mode
    elif is_climax_payoff:
        desired = "bold_accent"
    else:
        cycle = ["primary", contrast_shift_mode, "bold_accent"]
        desired = cycle[(beat_idx - 1) % len(cycle)]

    if prev_modes and prev_modes[-1] == desired:
        for alt in (contrast_shift_mode, "bold_accent", "primary"):
            if alt != prev_modes[-1]:
                desired = alt
                break

    return desired


def _select_layout_and_camera_schedule(beats: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    layouts: List[str] = []
    cameras: List[str] = []
    n = len(beats)

    for i, b in enumerate(beats):
        low = b["text"].lower()
        prev_l = layouts[-1] if layouts else None
        prev_c = cameras[-1] if cameras else None

        if i == n - 1 and prev_l != "closing_cta_spotlight":
            pick_l = "closing_cta_spotlight"
        elif any(k in low for k in ("vs", "instead", "while", "hoard", "100%", "0%", "nvidia", "band-aid", "razor")) and prev_l != "split_image_clash":
            pick_l = "split_image_clash"
        elif any(k in low for k in ("%", "$", "2,200", "626", "1.1", "trillion", "billion", "tokens", "cost", "faster")) and prev_l != "kinetic_hud_callout":
            pick_l = "kinetic_hud_callout"
        elif i % 2 == 0 and prev_l != "hero_image_headline":
            pick_l = "hero_image_headline"
        elif prev_l != "story_cut_banner":
            pick_l = "story_cut_banner"
        else:
            pick_l = "hero_image_headline"

        if pick_l == "split_image_clash":
            pick_c = "split_image_slide"
        else:
            avail = [c for c in CAMERA_PRESETS if c != prev_c]
            pick_c = avail[i % len(avail)]

        layouts.append(pick_l)
        cameras.append(pick_c)

    return layouts, cameras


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
    low_sp = spoken_text.lower()
    low_html = html_text.lower()
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*cents?\b", low_sp):
        val = m.group(1)
        if f"${val}" in low_html or f"${val}0" in low_html:
            raise ValueError(
                f"Numeric unit error: spoken '{val} cents' was corrupted into '${val}' in HTML."
            )


def _validate_generated_scene(
    sid: str,
    payload: _SingleSceneGeminiPayload,
    beat: Dict[str, Any],
    prior_headlines: List[str],
    layout_mode: str,
) -> None:
    plain_headline = re.sub(r"<[^>]+>", " ", payload.headline).strip()
    words = [w for w in re.split(r"\s+", plain_headline) if w]
    if len(words) < 2 or len(words) > 8:
        raise ValueError(f"Headline '{plain_headline}' must be 2-8 punchy words (got {len(words)}).")

    last_word = re.sub(r"[^a-zA-Z0-9]+", "", words[-1]).lower()
    if last_word in DANGLING_HEADLINE_WORDS or plain_headline.endswith((",", "-", "—", ":")):
        raise ValueError(f"Headline '{plain_headline}' ends in dangling word '{words[-1]}'.")

    if len(payload.visual_prompt.strip().split()) < 8:
        raise ValueError("visual_prompt must be a rich 18-35 word image description depicting a concrete physical visual.")

    for vp_name, vp_val in (("visual_prompt", payload.visual_prompt), ("visual_prompt_b", payload.visual_prompt_b)):
        if vp_val:
            cleaned_vp = _NO_MAP_NEGATION_RE.sub(" ", vp_val)
            if _MAP_REQUEST_RE.search(cleaned_vp):
                raise ValueError(
                    f"{vp_name} must NOT request geographic/country maps or borders (AI image models distort borders). "
                    "Use institutional architecture, physical currency, or concrete symbolic objects instead."
                )

    if layout_mode == "split_image_clash" and len(payload.visual_prompt_b.strip().split()) < 6:
        raise ValueError("split_image_clash scenes MUST provide visual_prompt_b for the contrasting second image.")

    # Enforce mandatory metric context label whenever the beat mentions digits/metrics
    spoken_has_num = bool(re.search(r"[\d$%¢₹]", beat.get("text", "")))
    if spoken_has_num and len(payload.stat_context_label.strip().split()) < 2:
        raise ValueError("Beat contains metrics/stats and MUST provide a 3-5 word stat_context_label (e.g. 'Nvidia AI Chip Moat').")

    # Prevent duplicate closing text & hardcoded unrelated CTA phrases in final scene
    if layout_mode == "closing_cta_spotlight":
        spoken_norm = re.sub(r"[^a-z0-9]+", " ", beat.get("text", "").lower()).strip()
        head_norm = re.sub(r"[^a-z0-9]+", " ", plain_headline.lower()).strip()
        if head_norm and head_norm == spoken_norm:
            raise ValueError("Closing scene must NOT print the exact closing sentence twice in headline + body.")
        combined_cta_low = f"{plain_headline} {payload.stage_html} {payload.visual_prompt}".lower()
        for stale_phrase in ("own your stack", "the new rule", "server room", "server rack"):
            if stale_phrase in combined_cta_low and stale_phrase not in beat.get("text", "").lower():
                raise ValueError(
                    f"Closing CTA contains unrelated boilerplate '{stale_phrase}'. "
                    "Match the kicker, artwork, and CTA strictly to the actual script topic!"
                )

    # Anti-duplication check against prior scene headlines
    curr_tokens = {re.sub(r"[^a-z0-9]+", "", w.lower()) for w in words} - STOPWORDS - DANGLING_HEADLINE_WORDS
    for prev_h in prior_headlines:
        prev_tokens = {re.sub(r"[^a-z0-9]+", "", w.lower()) for w in prev_h.split()} - STOPWORDS - DANGLING_HEADLINE_WORDS
        if curr_tokens and prev_tokens:
            overlap = len(curr_tokens & prev_tokens) / min(len(curr_tokens), len(prev_tokens))
            if overlap >= 0.72:
                raise ValueError(
                    f"Duplicate scene concept: headline '{plain_headline}' duplicates prior scene '{prev_h}'."
                )

    combined_html = f"{payload.eyebrow} {payload.headline} {payload.stage_html}"
    combined_low = combined_html.lower()
    spoken_low = beat.get("text", "").lower()

    if "<script" in combined_low or "javascript:" in combined_low:
        raise ValueError("Generated HTML must not contain <script> tags or javascript: handlers.")

    for bad in BANNED_PLACEHOLDERS:
        if bad in combined_low:
            raise ValueError(f"Generated scene contains banned placeholder string: '{bad}'.")

    # Reject Unicode emojis in HTML overlays (Linux Chromium renders them as missing tofu boxes)
    for emoji_ch in ("💬", "🔥", "👇", "🚀", "💰", "📈", "📉", "⚡"):
        if emoji_ch in combined_html:
            raise ValueError(
                f"Generated HTML contains Unicode emoji '{emoji_ch}' which renders as tofu ■ on Linux Chromium. "
                "Use an inline crisp 24x24 <svg> icon instead."
            )

    # Strict Factual Grounding: every HUD number / % / bps / X / counter must appear in spoken beat text
    hallucinated_nums = find_hallucinated_hud_numbers(combined_html, payload.gsap_script, beat.get("text", ""))
    if hallucinated_nums:
        raise ValueError(
            f"Strict Factual Grounding Violation in scene '{sid}': HUD contains ungrounded numbers/stats "
            f"{hallucinated_nums} NOT spoken in beat \"{beat.get('text', '')}\". "
            "If the beat states zero numbers, NEVER invent percentages like '+85%' — render a qualitative "
            "impact strip (e.g. 'SQUEEZED: SMEs • Autos' or 'LOANS ↑ FASTER vs DEPOSITS') with zero numbers!"
        )

    # Reject large hand-drawn SVG charts/doodles (real artwork comes from FLUX!)
    if "<svg" in combined_low:
        large_svg = re.search(r"<svg[^>]*(?:viewbox=['\"]0\s+0\s+[3-9]\d{2}|width=['\"]?[3-9]\d{2})", combined_low)
        if large_svg or "dashed" in combined_low:
            raise ValueError(
                "Large hand-coded SVG charts/wavy doodles are banned — real visuals come from the background FLUX image; use CSS bars/badges for stats."
            )

    # Enforce class="headline-main" on main heading so frame-1 opening gate and safe-margin checks always match
    if "headline-main" not in payload.stage_html:
        raise ValueError("stage_html MUST include `class='headline-main'` on the opening headline element.")

    # Reject doubled percentage/unit suffixes in HTML/JS (including cross-tag `<span>0%</span>%`)
    plain_with_tags = f"{combined_html} {payload.gsap_script}"
    plain_no_tags = re.sub(r"<[^>]+>", "", combined_html)
    if re.search(r"%\s*%|(GB|TB|MB|TPS)\s+\1", f"{plain_with_tags} {plain_no_tags}", re.IGNORECASE):
        raise ValueError("Duplicate unit suffix detected (e.g. '100% %' or '0%%'). Output only one unit symbol.")

    for old_yr in ("2022", "2023", "2024"):
        if old_yr in combined_low and old_yr not in spoken_low:
            raise ValueError(f"Hallucinated stale year '{old_yr}' in scene text; current year is {CURRENT_YEAR}.")

    if len(payload.stage_html.strip()) < 140:
        raise ValueError("stage_html is too short to form a complete kinetic overlay.")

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

    # Strict GSAP rules (timeline-bound, GPU-only)
    js = payload.gsap_script
    js_low = js.lower()
    if "tl." not in js_low and "hfmotion." not in js_low:
        raise ValueError("gsap_script must animate via `tl.` or `HFMotion.`")
    if re.search(r"\bgsap\.(set|from|to|fromTo)\s*\(", js):
        raise ValueError("gsap_script must NEVER call global gsap.set/from/to/fromTo(...) — always schedule animations on `tl`.")
    if re.search(r"\.add\s*\(\s*(?:function|\()", js) or ".call(" in js:
        raise ValueError("gsap_script must NEVER nest tweens inside `.add(function(){...})` or `.call(...)` — call `HFMotion.*(tl, ...)` directly.")
    if "tl.selector(" in js:
        raise ValueError("gsap_script must NEVER call `tl.selector(...)`.")
    if re.search(r"\{\s*[^}]*\b(width|height|top|left)\s*:", js):
        raise ValueError("gsap_script must animate GPU-only properties (no width/height/top/left).")


def _wrap_full_stage_html(
    sid: str,
    layout_mode: str,
    image_filename: str,
    image_filename_b: str,
    payload: _SingleSceneGeminiPayload,
) -> str:
    """
    Wrap Layer-2 overlays on top of Layer-1 full-bleed Cloudflare FLUX imagery (`opacity: 1` from st + 0.00s).
    Guarantees <img class='scene-bg-image'> exists & renders instantaneously on frame 1!
    """
    if layout_mode == "split_image_clash" and image_filename_b:
        bg_layer = f"""
        <div class="scene-bg-image-wrap" data-layout-ignore="true" style="inset: 0; display: flex; flex-direction: column; gap: 6px; background: #05070B;">
          <div id="{sid}-split-top" class="scene-split-top" style="flex: 1; position: relative; overflow: hidden;">
            <img id="{sid}-bg" class="scene-bg-image" src="./assets/{image_filename}" alt="" />
          </div>
          <div id="{sid}-split-bottom" class="scene-split-bottom" style="flex: 1; position: relative; overflow: hidden;">
            <img id="{sid}-bg-b" class="scene-bg-image" src="./assets/{image_filename_b}" alt="" />
          </div>
        </div>
        <div class="scene-scrim" data-layout-ignore="true"></div>"""
    else:
        bg_layer = f"""
        <div class="scene-bg-image-wrap" data-layout-ignore="true">
          <img id="{sid}-bg" class="scene-bg-image" src="./assets/{image_filename}" alt="" />
        </div>
        <div class="scene-scrim" data-layout-ignore="true"></div>"""

    return f"""{bg_layer}
        <div id="{sid}-camera" class="scene-camera-wrap">
{payload.stage_html.strip()}
        </div>"""


def _is_shorts_motion_v2_enabled() -> bool:
    return os.getenv("SHORTS_MOTION_V2", "true").strip().lower() in {"1", "true", "yes", "on"}


def _wrap_gsap_safety(sid: str, camera_preset: str, raw_gsap: str, beat_idx: Optional[int] = None) -> str:
    """
    Drive aggressive full-bleed background camera (`crash_zoom_in`, `ken_burns_pan`, `tilted_pullback`, `split_image_slide`),
    keep frame 1 visible cleanly by `st + 0.12s`, and execute overlay micro-beats.
    """
    if _is_shorts_motion_v2_enabled():
        idx_num = beat_idx if beat_idx is not None else int(re.sub(r"\D+", "", sid) or "1")
        cam_call = f'HFMotion.addBeatCamera(tl, "#{sid}-camera", st, en, {max(0, idx_num - 1)});'
    else:
        cam_call = f'HFMotion.addCameraPush(tl, "#{sid}-camera", st, en, 1.045);'
    return f"""
    HFMotion.addCinematicCamera(tl, "#{sid}-bg", st, en, "{camera_preset}");
    {cam_call}
    tl.set("#{sid}-camera", {{ autoAlpha: 1 }}, st);
    try {{
{raw_gsap.strip()}
    }} catch (sceneAnimErr) {{
      console.warn("[SceneAnimWarning:{sid}]", sceneAnimErr);
    }}
"""


_LAYOUT_SPECS = {
    "hero_image_headline": (
        "FULL-BLEED HERO VISUAL + KINETIC WORD-PUNCH HEADLINE + LOWER-THIRD HUD BADGE.\n"
        "- The background 1080x1920 image fills the frame cleanly—keep the CENTER focal area (~y=500..1100) open so viewers admire the artwork!\n"
        "- Top (`c1`, visible by st + 0.12s!): `.category-pill` + giant bold `.headline-main` wrapping key 1-2 words in `<span class='highlight-tape'>KEY PHRASE</span>`.\n"
        "- Bottom (`c2`/`c3` -> `c4`): Compact translucent glass `.studio-card` metric/takeaway bar (`padding: 24px 30px;`) with giant stat counter (`id='{sid}-stat'`, initialized at `0`) + mandatory 3-5 word `{stat_context_label}` caption below it."
    ),
    "story_cut_banner": (
        "DRAMATIC STORYTELLING METAPHOR FRAME (TOP HEADLINE + OPEN CENTER + LOWER CALLOUT STRIP).\n"
        "- Top (`c1`, visible by st + 0.12s!): `.category-pill` + sharp 2-5 word `.headline-main`.\n"
        "- Center (`flex: 1`): KEEP CLEAR & OPEN (`<div></div>`) so the bespoke generated metaphor (Trojan horse / robotic neurosurgeon / razor blade / server vault) shines cleanly!\n"
        "- Bottom (`c2`..`c4`): Bold translucent contrast strip (`display: flex; align-items: center; justify-content: space-between; padding: 24px 30px;` inside `.studio-card`) showing key proof stat + 3-5 word context label + animated accent pill."
    ),
    "kinetic_hud_callout": (
        "KINETIC STAT HUD & GPU COMPARISON BAR RACE OVER CINEMATIC BACKDROP.\n"
        "- Top (`c1`, visible by st + 0.12s!): `.category-pill` + bold `.headline-main`.\n"
        "- Center (`flex: 1`): Open breathing room over background image.\n"
        "- Bottom (`c2`/`c3` -> `c4`): Sleek `.studio-card` (`padding: 28px 32px; display: flex; flex-direction: column; gap: 16px;`) displaying giant rolled counter (`id='{sid}-stat'`, initialized at `0` / `$0.00`), explicit 3-5 word context label (`stat_context_label`), and 1-2 crisp GPU `scaleX` comparison bars (`height: 16px; border-radius: 999px; background: var(--accent-primary);` animated via `HFMotion.addBarGrow`)."
    ),
    "split_image_clash": (
        "DUAL STACKED IMAGE CLASH (TOP ARTWORK VS BOTTOM ARTWORK WITH CENTER `VS` IMPACT).\n"
        "- Background already renders Top Image + Bottom Image sliding in cleanly—DO NOT add large opaque cards hiding the two images!\n"
        "- Top Zone (`c1`, visible by st + 0.12s!): Compact `.headline-main` (`font-size: 56px;`) + small upper corner stat badge (`c2`) with context label.\n"
        "- Dead Center (`c2`/`c3`): Sleek electric `VS` pill (`background: var(--accent-highlight); color: #05070B; padding: 10px 30px; font-weight: 900; border-radius: 999px; align-self: center;`).\n"
        "- Bottom Zone (`c3`/`c4`): Compact contrasting `.studio-card` stat pill (`padding: 18px 26px;`) showing Subject B stat + 3-5 word context label + accent takeaway strip."
    ),
    "closing_cta_spotlight": (
        "FINAL CLIMAX SPOTLIGHT + COMMENT/SUBSCRIBE CTA (NEVER DUPLICATE CLOSING TEXT! MATCH THE TOPIC!).\n"
        "- Top (`c1`, visible by st + 0.12s!): `.category-pill` + ultra-short 2-4 word topic-relevant `.headline-main` kicker "
        "(e.g., `RATE CUT REALITY`, `YOUR EMI CHECK`, `WHAT HAPPENS NEXT?` — NEVER repeat the full closing sentence or generic tech phrases like `OWN YOUR STACK`).\n"
        "- Center (`flex: 1; display: flex; align-items: center; justify-content: center;`): Dark high-contrast scrim box "
        "(`background: rgba(0, 0, 0, 0.68); border: 1px solid rgba(255,255,255,0.18); border-radius: 24px; padding: 28px 34px; backdrop-filter: blur(8px);`) "
        "holding ONE crisp white `#FFFFFF` highlighted thesis sentence (`font-size: 50px; font-weight: 900; color: #FFFFFF; text-align: center; line-height: 1.18;`) "
        "made of 3-4 `<span id='{sid}-q-0..3'>` segments illuminated via `HFMotion.addWordSpotlight` (staying bright through `en`!).\n"
        "- Bottom (`c2`, guaranteed >= 1.2s before `en`!): Interactive-style CTA bar (`padding: 20px 26px; background: rgba(0, 0, 0, 0.78); border: 1px solid rgba(255,255,255,0.22); border-radius: 22px; display: flex; justify-content: space-between; align-items: center; gap: 16px;`) "
        "featuring an inline crisp 24x24 white `<svg>` speech-bubble icon (NEVER Unicode emojis like 💬!) + "
        "`<span style='color:#FFFFFF;font-size:28px;font-weight:800;'>DROP YOUR THOUGHTS</span>` + "
        "a glowing `SUBSCRIBE` pill (`background: #FF2D55; color: #FFFFFF; padding: 12px 26px; border-radius: 999px; font-size: 28px; font-weight: 900;`). "
        "Animate BOTH the CTA bar AND the `SUBSCRIBE` pill cleanly to `autoAlpha: 1` at `c2` (so both stay visible for >= 1.2s before video end), then pulse `SUBSCRIBE` with `HFMotion.addBeatPunch` at `c3`."
    ),
}


def _build_scene_prompt(
    sid: str,
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    layout_mode: str,
    surface_mode: str,
    camera_preset: str,
    theme: VisualTheme,
    full_script: str,
    prior_scenes: List[Dict[str, str]],
    qa_feedback: Optional[str] = None,
) -> Tuple[str, str]:
    c = theme.get_mode(surface_mode)
    layout_guide = _LAYOUT_SPECS.get(layout_mode, _LAYOUT_SPECS["hero_image_headline"])
    cues = beat.get("cues", {})
    c1 = cues.get("c1", beat["start"])
    c2 = cues.get("c2", beat["start"] + 0.28 * (beat["end"] - beat["start"]))
    if layout_mode == "closing_cta_spotlight":
        # Guarantee CTA elements enter at least ~1.3s before en so comment badge & SUBSCRIBE finish entering
        c2 = round(min(c2, max(beat["start"] + 0.25, beat["end"] - 1.35)), 2)
    c3 = cues.get("c3", max(c2 + 0.25, beat["start"] + 0.58 * (beat["end"] - beat["start"])))
    c4 = cues.get("c4", max(c3 + 0.30, beat["end"] - 0.55))
    word_cues = beat.get("words", [])

    system_prompt = (
        f"You are a World-Class YouTube Shorts Director (Vox / MagnatesMedia aesthetic). Current year: {CURRENT_YEAR}.\n"
        "The full-bleed 9:16 artwork is generated separately by Cloudflare FLUX from your `visual_prompt` and renders behind your typography!\n"
        "Therefore your HTML is ONLY sleek Layer-2 foreground kinetic typography & compact HUD stat overlays.\n"
        "Strict rules:\n"
        "1. LAYER-2 OVERLAYS ONLY (NO EMPTY WIREFRAMES / NO SVG DOODLES / NO EMOJIS): NEVER draw wavy 3-dot `<svg>` lines, fake charts, empty `HW`/`SW` squares, or big opaque boxes hiding the image. NEVER use Unicode emojis (`💬`, `🔥`, `🚀`, `👇`) — use inline 24x24 `<svg>` icons instead. Always give the main heading class `headline-main` with crisp `#FFFFFF` text (NEVER dark navy text floating bare over the dark image!).\n"
        "2. INSTANT OPENING PRESENCE (`st`..`st+0.12s`): `.category-pill` and `.headline-main` MUST animate to `autoAlpha: 1` at `c1` within `st .. st + 0.12s`! Never delay `.headline-main` until `c2` or leave opening frames blank!\n"
        "3. STRICT FACTUAL GROUNDING (ZERO HALLUCINATED STATS): Every number, `%`, `bps`, `X`, `$`, or `₹` in headlines, HUD badges, or `addNumericCounter` MUST appear verbatim in `EXACT SPOKEN BEAT`! If the spoken beat contains NO numbers, NEVER invent percentages like `+85%` or `$10M` — render 2-3 qualitative impact pills (`SQUEEZED: SMEs • Autos` or `LOANS ↑ FASTER vs DEPOSITS`) instead! Every spoken statistic MUST include a crisp 3-5 word `stat_context_label`. Never double suffixes like `100% %`.\n"
        "4. RICH TOPIC-MATCHED VISUAL METAPHORS (NO GEOGRAPHIC MAPS): In `visual_prompt`, describe concrete physical cinematic imagery matching the topic (`RBI Reserve Bank facade`, `Indian Rupee paper banknotes`, `smooth unengraved metallic coins`, `surgical arm`, etc.). NEVER request maps, country borders, or coin text/numbers! When Indian finance/RBI/rupee/EMI/Sensex is mentioned, strictly specify Indian Rupee bills + smooth blank unengraved metal coins (zero George Washington/US dollar bills!).\n"
        "5. MONOTONIC COUNTERS: Always initialize counter HTML text to `0` / `fromVal` and animate via:\n"
        "   `HFMotion.addNumericCounter(tl, '#" + sid + "-stat', 0, targetVal, c2, 0.65, { prefix: '', suffix: '%', decimals: 0, sceneStart: st })`\n"
        "6. TIMELINE-BOUND GPU GSAP (1-SHOT PATTERN):\n"
        "   tl.set('." + sid + "-hud, ." + sid + "-bar', { autoAlpha: 0 }, st);\n"
        "   tl.fromTo('." + sid + "-pill, ." + sid + "-head', { y: 18, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.12, ease: 'power3.out' }, c1);\n"
        "   tl.fromTo('." + sid + "-hud', { y: 24, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.25, ease: 'power3.out' }, c2);\n"
        "   HFMotion.addBarGrow(tl, '." + sid + "-bar', 0.9, c3, 0.38, st);\n"
        "   HFMotion.addBeatPunch(tl, '." + sid + "-hud', c4);\n"
        "   NEVER call global `gsap.*`, `.add(fn)`, `.call()`, or `tl.selector()`."
    )

    prior_txt = json.dumps(prior_scenes[-5:], indent=2) if prior_scenes else "[]"
    word_cues_txt = json.dumps(word_cues[:32])
    repair_txt = f"\nQA ISSUES TO FIX IMMEDIATELY:\n{qa_feedback}\n" if qa_feedback else ""

    user_prompt = (
        f"Direct Scene {beat_idx}/{total_beats} (`{sid}`) | Camera preset: `{camera_preset}` | Act mode: `{surface_mode}`\n"
        f"Accents for overlays: primary={c.accent_primary}, secondary={c.accent_secondary}, highlight={c.accent_highlight}\n"
        f"MANDATORY OVERLAY LAYOUT: `{layout_mode}`\n"
        f"{layout_guide}\n\n"
        f"PRE-BOUND TIMING VARIABLES: `st={beat['start']:.2f}`, `c1={c1:.2f}`, `c2={c2:.2f}`, `c3={c3:.2f}`, `c4={c4:.2f}`, `mid={beat['mid']:.2f}`, `en={beat['end']:.2f}`\n\n"
        f"EXACT SPOKEN BEAT:\n\"{beat['text']}\"\n\n"
        f"WORD CUES:\n{word_cues_txt}\n\n"
        f"KEY ENTITIES TO VISUALIZE:\n{json.dumps(beat.get('expected_keywords', []))}\n\n"
        f"PRIOR SCENES (NO DUPLICATE HEADLINES OR METAPHORS):\n{prior_txt}\n\n"
        f"FULL SCRIPT CONTEXT:\n{full_script}\n"
        f"{repair_txt}\n"
        "Checklist:\n"
        f"- `stage_html` wrapper uses `width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: space-between; box-sizing: border-box;`.\n"
        "- Eyebrow + `.headline-main` become visible immediately by `c1 + 0.12s`.\n"
        "- Include 3-5 word `stat_context_label` inside the HUD overlay beside any statistic.\n"
        "- Output valid JSON only."
    )
    return system_prompt, user_prompt


def _is_soft_validation_error(err: Exception) -> bool:
    msg = str(err).lower()
    return any(
        k in msg
        for k in (
            "strict factual grounding",
            "ungrounded",
            "duplicate scene concept",
            "closing cta",
            "unicode emoji",
            "boilerplate",
            "duplicate unit suffix",
        )
    )


def _sanitize_soft_payload(
    sid: str,
    payload: _SingleSceneGeminiPayload,
    beat: Dict[str, Any],
    layout_mode: str,
) -> _SingleSceneGeminiPayload:
    """Gracefully degrade soft validator failures into clean qualitative pills instead of crashing."""
    clean_html = payload.stage_html
    clean_gsap = payload.gsap_script
    clean_head = payload.headline

    for emoji_ch in ("💬", "🔥", "👇", "🚀", "💰", "📈", "📉", "⚡"):
        clean_html = clean_html.replace(emoji_ch, "")
        clean_head = clean_head.replace(emoji_ch, "")

    bad_nums = find_hallucinated_hud_numbers(f"{payload.eyebrow} {clean_head} {clean_html}", clean_gsap, beat.get("text", ""))
    if bad_nums:
        clean_gsap = re.sub(r"HFMotion\.addNumericCounter\s*\([^;]*\)\s*;?", "", clean_gsap)
        qual_label = (payload.stat_context_label or "KEY STRUCTURAL SHIFT").strip().upper()
        for b_tok in bad_nums:
            if not b_tok.startswith("counter->"):
                clean_html = re.sub(re.escape(b_tok), qual_label if len(qual_label) <= 24 else "KEY SHIFT", clean_html)

    if layout_mode == "closing_cta_spotlight":
        for stale in ("own your stack", "the new rule", "OWN YOUR STACK", "THE NEW RULE"):
            clean_head = clean_head.replace(stale, "KEY TAKEAWAY")
            clean_html = clean_html.replace(stale, "KEY TAKEAWAY")

    clean_html = re.sub(r"%\s*%", "%", clean_html)
    if "headline-main" not in clean_html:
        clean_html = f'<div class="headline-main">{clean_head}</div>{clean_html}'

    return payload.model_copy(update={
        "headline": clean_head,
        "stage_html": clean_html,
        "gsap_script": clean_gsap,
    })


def _call_gemini_for_scene(
    client: Any,
    model_candidates: List[str],
    system_prompt: str,
    user_prompt: str,
    sid: str,
    beat: Dict[str, Any],
    prior_headlines: List[str],
    preferred_model_box: Dict[str, Optional[str]],
    layout_mode: str,
) -> _SingleSceneGeminiPayload:
    schema_dict = _SingleSceneGeminiPayload.model_json_schema()
    gemini_schema = _simplify_schema(schema_dict)

    ordered_models: List[str] = []
    from worker.llm_router import call_with_fallback, record_fallback_event

    errors_log: List[str] = []
    last_soft_payload: Optional[_SingleSceneGeminiPayload] = None

    for attempt in range(2):
        prompt_to_send = user_prompt
        if attempt > 0 and errors_log:
            prompt_to_send = (
                f"{user_prompt}\n\nPREVIOUS ATTEMPT FAILED VALIDATION:\n{errors_log[-1]}\n"
                f"Return ONLY valid JSON strictly matching schema keys: eyebrow, headline, visual_prompt, visual_prompt_b, stat_context_label, stage_html, gsap_script."
            )
        parsed: Optional[_SingleSceneGeminiPayload] = None
        try:
            parsed = call_with_fallback(
                role="motion_coder",
                system_instruction=system_prompt,
                user_input=prompt_to_send,
                schema_cls=_SingleSceneGeminiPayload,
                client=client,
                timeout_sec=24.0,
            )
            _validate_generated_scene(sid, parsed, beat, prior_headlines, layout_mode=layout_mode)
            return parsed
        except (ValidationError, ValueError, json.JSONDecodeError) as val_err:
            if parsed is not None and _is_soft_validation_error(val_err):
                last_soft_payload = parsed
            msg = f"[attempt {attempt + 1}] Validation/JSON error: {type(val_err).__name__}: {str(val_err)[:220]}"
            errors_log.append(msg)
            print(f"[SceneArtist:{sid}] {msg}")
        except Exception as api_exc:
            msg = f"[attempt {attempt + 1}] API error: {type(api_exc).__name__}: {str(api_exc)[:200]}"
            errors_log.append(msg)
            print(f"[SceneArtist:{sid}] {msg}")
            break

    if last_soft_payload is not None:
        print(f"[SceneArtist:{sid}] Degrading softly validated payload to qualitative pills instead of failing job.")
        return _sanitize_soft_payload(sid, last_soft_payload, beat, layout_mode)

    record_fallback_event("motion_coder", "local_cinematic_fallback", "503_exhausted_local_cinematic_fallback", scene=sid)
    print(f"[SceneArtist:{sid}] All Gemini models exhausted; using deterministic local cinematic fallback.")
    words = [w.strip(".,!?;:\"'") for w in (beat.get("text") or "").split() if w.strip()]
    fallback_hl = " ".join(words[:4]).upper() or f"KEY BEAT {beat_idx}"
    return _SingleSceneGeminiPayload(
        eyebrow=f"STEP {beat_idx:02d}",
        headline=fallback_hl,
        visual_prompt=f"cinematic editorial 3D visual representing {' '.join(words[:8])}, dramatic rim lighting, no text",
        visual_prompt_b="",
        stat_context_label="KEY INSIGHT",
        stage_html=(
            f'<div class="hud-panel" id="{sid}-panel" style="width:860px;padding:32px;border-radius:24px;background:rgba(15,23,42,0.82);color:#FFFFFF;">'
            f'<div style="font-size:34px;font-weight:800;line-height:1.3;">{" ".join(words[:10])}</div>'
            f'</div>'
        ),
        gsap_script=f'tl.fromTo("#{sid}-panel", {{autoAlpha:0, y:24}}, {{autoAlpha:1, y:0, duration:0.35}}, c2);',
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
    idx_num = int(re.sub(r"\D+", "", sid) or "1")
    st = float(scene_dict.get("start_sec", 0.0))
    en = float(scene_dict.get("end_sec", 4.0))
    mid = float(scene_dict.get("mid_sec", (st + en) / 2.0))
    cues = scene_dict.get("cues") or {
        "c1": st,
        "c2": round(st + 0.28 * (en - st), 2),
        "c3": round(st + 0.58 * (en - st), 2),
        "c4": round(max(st + 0.70 * (en - st), en - 0.55), 2),
    }
    beat = {
        "start": st,
        "mid": mid,
        "end": en,
        "cut_sec": float(scene_dict.get("cut_sec", en)),
        "cues": cues,
        "words": [],
        "text": scene_dict.get("spoken_text", scene_dict.get("headline", "")),
        "expected_keywords": scene_dict.get("expected_keywords", []),
    }
    layout_mode = scene_dict.get("visual_grammar", "hero_image_headline")
    surface_mode = scene_dict.get("surface_mode", "primary")
    camera_preset = scene_dict.get("camera_preset", "crash_zoom_in")
    image_filename = scene_dict.get("image_filename") or f"scene_{idx_num}.jpg"
    image_filename_b = scene_dict.get("image_filename_b") or ""

    from worker.llm_router import get_role_cascade

    model_candidates = get_role_cascade("motion_coder")
    prior_list = prior_scenes or []
    prior_headlines = [p["headline"] for p in prior_list if p.get("scene_id") != sid and p.get("headline")]

    sys_p, usr_p = _build_scene_prompt(
        sid=sid,
        beat_idx=idx_num,
        total_beats=1,
        beat=beat,
        layout_mode=layout_mode,
        surface_mode=surface_mode,
        camera_preset=camera_preset,
        theme=theme,
        full_script=full_script,
        prior_scenes=prior_list,
        qa_feedback=qa_feedback,
    )
    payload = _call_gemini_for_scene(
        client,
        model_candidates,
        sys_p,
        usr_p,
        sid,
        beat,
        prior_headlines,
        _PREFERRED_MODEL_BOX,
        layout_mode=layout_mode,
    )

    repaired = dict(scene_dict)
    repaired["eyebrow"] = payload.eyebrow.strip()
    repaired["headline"] = re.sub(r"<[^>]+>", " ", payload.headline).strip()
    repaired["visual_prompt"] = payload.visual_prompt.strip()
    repaired["visual_prompt_b"] = payload.visual_prompt_b.strip()
    repaired["stat_context_label"] = payload.stat_context_label.strip()
    repaired["cues"] = cues
    repaired["html_content"] = _wrap_full_stage_html(sid, layout_mode, image_filename, image_filename_b, payload)
    repaired["gsap_script"] = _wrap_gsap_safety(sid, camera_preset, payload.gsap_script)
    return repaired


def generate_bespoke_scenes(
    client: Any,
    script_text: str,
    timestamps_data: Dict[str, Any],
    theme: VisualTheme,
    watermark: Optional[str] = None,
    recent_signatures: Optional[List[Dict[str, Any]]] = None,
    title: str = "",
) -> BespokeStoryboard:
    if client is None:
        raise RuntimeError("Gemini client is required for bespoke scene generation.")

    resolved_watermark = get_channel_watermark(watermark)
    beats = segment_narration_into_beats(timestamps_data, min_sec=2.6, max_sec=4.6)
    layout_schedule, camera_schedule = _select_layout_and_camera_schedule(beats)
    from worker.llm_router import get_role_cascade

    model_candidates = get_role_cascade("motion_coder")

    scenes: List[BespokeScene] = []
    prior_scenes_summary: List[Dict[str, str]] = []
    prior_headlines: List[str] = []
    prev_surface_modes: List[str] = []
    theme_is_dark = bool(theme.colors.is_dark)

    for idx, (beat, layout_mode, camera_preset) in enumerate(zip(beats, layout_schedule, camera_schedule), start=1):
        sid = f"scene{idx}"
        surface_mode = _choose_act_surface_mode(
            beat_idx=idx,
            total_beats=len(beats),
            beat_text=beat["text"],
            layout_mode=layout_mode,
            prev_modes=prev_surface_modes,
            theme_is_dark=theme_is_dark,
        )
        prev_surface_modes.append(surface_mode)
        trans_type = TRANSITION_TYPES[(idx - 1) % len(TRANSITION_TYPES)]
        img_name = f"scene_{idx}.jpg"
        img_name_b = f"scene_{idx}_b.jpg" if layout_mode == "split_image_clash" else ""

        sys_p, usr_p = _build_scene_prompt(
            sid=sid,
            beat_idx=idx,
            total_beats=len(beats),
            beat=beat,
            layout_mode=layout_mode,
            surface_mode=surface_mode,
            camera_preset=camera_preset,
            theme=theme,
            full_script=script_text,
            prior_scenes=prior_scenes_summary,
        )

        print(
            f"[SceneArtist] Generating {idx}/{len(beats)} ({layout_mode} | cam={camera_preset} | "
            f"mode={surface_mode} | {beat['start']:.2f}s->{beat['end']:.2f}s cut@{beat['cut_sec']:.2f}s)..."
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
            layout_mode=layout_mode,
        )

        clean_hl = re.sub(r"<[^>]+>", " ", payload.headline).strip()
        prior_headlines.append(clean_hl)
        prior_scenes_summary.append({
            "scene_id": sid,
            "headline": clean_hl,
            "layout_mode": layout_mode,
            "visual_metaphor": payload.visual_prompt.strip()[:120],
        })

        scenes.append(
            BespokeScene(
                scene_id=sid,
                headline=clean_hl,
                eyebrow=payload.eyebrow.strip(),
                visual_grammar=layout_mode,
                surface_mode=surface_mode,
                camera_preset=camera_preset,
                visual_prompt=payload.visual_prompt.strip(),
                visual_prompt_b=payload.visual_prompt_b.strip(),
                image_filename=img_name,
                image_filename_b=img_name_b,
                stat_context_label=payload.stat_context_label.strip(),
                start_keyword=(beat.get("start_kw") or beat.get("start_word") or (beat.get("words", [{}])[0].get("word", "") if beat.get("words") else "")),
                end_keyword=(beat.get("end_kw") or beat.get("end_word") or (beat.get("words", [{}])[-1].get("word", "") if beat.get("words") else "")),
                start_sec=beat["start"],
                end_sec=beat["end"],
                cut_sec=beat["cut_sec"],
                mid_sec=beat["mid"],
                pop_sec=beat["cues"].get("c2", beat["mid"]),
                cues=beat["cues"],
                spoken_text=beat["text"],
                expected_keywords=beat.get("expected_keywords", []),
                transition_type=trans_type,
                html_content=_wrap_full_stage_html(sid, layout_mode, img_name, img_name_b, payload),
                gsap_script=_wrap_gsap_safety(sid, camera_preset, payload.gsap_script),
            )
        )

    return BespokeStoryboard(
        title=title or f"Viral Storyboard ({theme.name})",
        theme_id=theme.id,
        render_style="cinematic_flux",
        watermark=resolved_watermark,
        scenes=scenes,
    )


_PRICING_BEAT_PATTERN = re.compile(
    r"(\$|dollar|dollars|price|pricing|cost|subscription|subscriptions|monthly|yearly|annual|free tier|paid plan|per seat|\bbill\b|\bbills\b)",
    re.IGNORECASE,
)


_PAID_SHATTER_HINT = re.compile(
    r"(\$[1-9]\d*(?:\.\d+)?|paid tier|per seat|per-seat|monthly fee|subscription|paywall|\bbill\b|\bbills\b)",
    re.IGNORECASE,
)


def _fetch_recent_swiss_history(limit: int = 5) -> List[Dict[str, Any]]:
    """Query recent swiss_studio jobs from Supabase to rotate skin_pack, opening_grammar, and grammars."""
    try:
        from worker.config import get_supabase_admin
        sb = get_supabase_admin()
        try:
            res = (
                sb.table("video_jobs")
                .select("id, storyboard_json, scene_signature, theme_id")
                .eq("theme_id", "swiss_studio")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            rows = res.data or []
        except Exception:
            res = (
                sb.table("video_jobs")
                .select("id, storyboard_json")
                .order("created_at", desc=True)
                .limit(limit * 3)
                .execute()
            )
            rows = [
                r for r in (res.data or [])
                if isinstance(r.get("storyboard_json"), dict)
                and (r["storyboard_json"].get("theme_id") == "swiss_studio" or r["storyboard_json"].get("render_style") == "swiss_studio")
            ][:limit]
        history: List[Dict[str, Any]] = []
        for row in rows:
            sb_json = row.get("storyboard_json") or {}
            meta = (sb_json.get("meta") if isinstance(sb_json, dict) else None) or {}
            sigs = row.get("scene_signature") or []
            if not sigs and isinstance(sb_json, dict):
                sigs = [s.get("visual_grammar", "") for s in (sb_json.get("scenes") or []) if isinstance(s, dict)]
            history.append({
                "skin_pack": (sb_json.get("skin_pack") if isinstance(sb_json, dict) else "") or "",
                "visual_world": str((meta.get("visual_world") if isinstance(meta, dict) else "") or (sb_json.get("visual_world") if isinstance(sb_json, dict) else "") or ""),
                "opening_grammar": (sb_json.get("opening_grammar") if isinstance(sb_json, dict) else "") or (sigs[0] if sigs else ""),
                "grammar_sequence": sigs,
            })
        return history
    except Exception:
        return []


def _choose_next_visual_world(recent_history: List[Dict[str, Any]]) -> str:
    """Return the signature InsiderForce Light Studio visual identity (`insiderforce_studio`)."""
    return "insiderforce_studio"


def _choose_next_swiss_dna(
    recent_history: List[Dict[str, Any]],
) -> Tuple[str, str, List[str]]:
    """Pick a fresh skin_pack and opening_grammar not used in the last 2 swiss_studio videos."""
    from engine.swiss_components import SWISS_OPENING_GRAMMARS, SWISS_SKIN_PACKS

    recent_skins = [h.get("skin_pack", "") for h in recent_history[:2] if h.get("skin_pack")]
    recent_openers = [h.get("opening_grammar", "") for h in recent_history[:2] if h.get("opening_grammar")]
    recent_seqs: List[str] = []
    if recent_history and recent_history[0].get("grammar_sequence"):
        recent_seqs = [str(g) for g in recent_history[0]["grammar_sequence"] if g]

    skin_keys = list(SWISS_SKIN_PACKS.keys())
    chosen_skin = next((sk for sk in skin_keys if sk not in recent_skins), skin_keys[len(recent_history) % len(skin_keys)])

    chosen_opener = next(
        (og for og in SWISS_OPENING_GRAMMARS if og not in recent_openers),
        SWISS_OPENING_GRAMMARS[len(recent_history) % len(SWISS_OPENING_GRAMMARS)],
    )
    return chosen_skin, chosen_opener, recent_seqs


def _build_default_spec_for_grammar(
    comp: str,
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    headline: str,
    surface_mode: str,
) -> Any:
    """Build a valid, strictly topic-derived SwissScenePlan for any of the 17 grammars."""
    from engine.swiss_components import (
        Swiss3DCtaSpec,
        SwissBenchmarkSpec,
        SwissBentoSpec,
        SwissCascadeItem,
        SwissChatSpec,
        SwissDebatePollSpec,
        SwissNodeSpec,
        SwissNotificationItem,
        SwissOdometerSpec,
        SwissPhoneCardSpec,
        SwissPhonesSpec,
        SwissPriceZoomSpec,
        SwissPricingSpec,
        SwissScenePlan,
        SwissSliderSpec,
        SwissSpotlightSpec,
        SwissTerminalSpec,
        SwissWindowSpec,
        _extract_topic_phrases,
        derive_topic_checklist_rows,
    )

    text = beat.get("text", "")
    words = [w for w in re.split(r"\s+", text) if w]
    kws = [k.strip(".,!?;:") for k in (beat.get("expected_keywords") or []) if len(k.strip(".,!?;:")) >= 3]
    phrases = _extract_topic_phrases(text, kws, limit=4)
    short_hl = " ".join(kws[:2]).title() if kws else phrases[0]
    kicker = (kws[0].upper()[:14] if kws else f"BEAT {beat_idx:02d}")
    hi = words[:3]

    if comp == "hub_spoke_intro":
        low_txt = text.lower()
        known_entities = ("apple", "iphone", "instagram", "youtube", "safari", "android", "windows", "linux", "github", "openai", "claude", "docker", "notion", "slack", "python", "n8n")
        detected_brands = [b for b in known_entities if b in low_txt]
        mapped_brands = [("apple" if b == "iphone" else b) for b in detected_brands]
        mapped_brands = list(dict.fromkeys(mapped_brands))[:6]
        return SwissScenePlan(
            component_type="hub_spoke_intro",
            surface_mode=surface_mode,
            kicker=kicker,
            headline=short_hl,
            highlight_words=hi,
            center_icon=("apple" if "apple" in mapped_brands else "sparkle"),
            orbit_brands=mapped_brands,
            orbit_icons=(mapped_brands + ["lock", "zap", "shield", "globe", "layers", "sparkle"])[:6],
        )
    if comp == "persistent_hub_chapter":
        return SwissScenePlan(
            component_type="persistent_hub_chapter",
            surface_mode=surface_mode,
            kicker=f"Number {beat_idx:02d}",
            headline=short_hl,
            highlight_words=hi,
            center_icon="sparkle",
            item_number=f"{beat_idx:02d}",
            brand_name=short_hl,
            competitor_name=(kws[1].title() if len(kws) > 1 else ""),
        )
    if comp == "live_media_plus_cascade":
        return SwissScenePlan(
            component_type="live_media_plus_cascade",
            surface_mode=surface_mode,
            kicker=kicker,
            headline=short_hl,
            highlight_words=hi,
            brand_name=short_hl,
            cascade_mode="sparkle",
            cascade_items=[SwissCascadeItem(label=p, icon="sparkle") for p in phrases[:3]],
        )
    if comp == "kinetic_type_breather":
        return SwissScenePlan(
            component_type="kinetic_type_breather",
            surface_mode=surface_mode,
            kicker=kicker,
            headline=short_hl,
            highlight_words=hi,
            breather_emphasis=kws[:2],
        )
    if comp == "price_zoom_highlighter":
        nums = re.findall(r"\$\d+(?:,\d+)?(?:/\w+)?", text)
        return SwissScenePlan(
            component_type="price_zoom_highlighter",
            surface_mode=surface_mode,
            kicker="PRICING",
            headline=short_hl,
            highlight_words=hi,
            brand_name=short_hl,
            price_callout=SwissPriceZoomSpec(
                competitor=short_hl,
                price_text=(nums[0] if nums else ""),
                subtitle=phrases[0],
            ),
        )
    if comp == "github_repo_proof_card":
        return SwissScenePlan(
            component_type="github_repo_proof_card",
            surface_mode=surface_mode,
            kicker="GITHUB PROOF",
            headline=short_hl,
            highlight_words=hi,
            brand_name=short_hl,
            cascade_items=[SwissCascadeItem(label=p, icon_slug="check_circle") for p in phrases[:3]],
        )
    if comp == "hub_connector_transition":
        return SwissScenePlan(
            component_type="hub_connector_transition",
            surface_mode=surface_mode,
            kicker=f"PHASE {beat_idx:02d}",
            headline=short_hl,
            highlight_words=hi,
            center_icon="zap",
            item_number=f"{beat_idx:02d}",
        )
    if comp == "price_odometer_drop":
        nums = re.findall(r"\$\d+(?:,\d+)?(?:/\w+)?", text)
        from_p = nums[0] if nums else phrases[0]
        to_p = nums[1] if len(nums) > 1 else "$0"
        return SwissScenePlan(
            component_type="price_odometer_drop",
            surface_mode=surface_mode,
            kicker="COST SHIFT",
            headline=short_hl,
            highlight_words=hi,
            odometer=SwissOdometerSpec(
                from_price=from_p,
                to_price=to_p,
                label=phrases[0],
                savings_badge="KEY SHIFT",
            ),
        )
    if comp == "shatter_pricing_card":
        nums = re.findall(r"\$\d+(?:,\d+)?(?:/\w+)?", text)
        paid_p = next((n for n in nums if any(ch in n for ch in "123456789")), "")
        if not paid_p:
            comp = "kinetic_type_breather"
        else:
            return SwissScenePlan(
                component_type="shatter_pricing_card",
                surface_mode=surface_mode,
                kicker="COST TRAP",
                headline=short_hl,
                highlight_words=hi,
                pricing=SwissPricingSpec(
                    plan_name=phrases[0],
                    price=paid_p,
                    tier_badge="COST",
                    features=phrases[:3],
                    cta_label="Legacy Cost",
                    effect_mode="shatter_break",
                    replacement_pill="FREE ALTERNATIVE",
                ),
            )
    if comp == "live_node_canvas":
        return SwissScenePlan(
            component_type="live_node_canvas",
            surface_mode=surface_mode,
            kicker="WORKFLOW",
            headline=short_hl,
            highlight_words=hi,
            canvas_nodes=[
                SwissNodeSpec(title=phrases[0], subtitle="Trigger", icon="zap"),
                SwissNodeSpec(title=phrases[1 % len(phrases)], subtitle="Route", icon="cpu"),
                SwissNodeSpec(title=phrases[2 % len(phrases)], subtitle="Execute", icon="check_circle"),
            ],
        )
    if comp == "terminal_command_runner":
        cmd_match = re.search(r"\b(?:git|docker|npm|npx|pip|python3?|kubectl|ollama|cargo|uv)\s+[\w./:@=-]+(?:\s+[\w./:@=-]+){0,4}", text)
        if not cmd_match:
            return SwissScenePlan(
                component_type="kinetic_type_breather",
                surface_mode=surface_mode,
                kicker=kicker,
                headline=short_hl,
                highlight_words=hi,
                breather_emphasis=kws[:2],
            )
        return SwissScenePlan(
            component_type="terminal_command_runner",
            surface_mode=surface_mode,
            kicker="LOCAL CLI",
            headline=short_hl,
            highlight_words=hi,
            terminal=SwissTerminalSpec(command=cmd_match.group(0).strip(), output_line="", status_badge="CLI"),
        )
    if comp == "chat_agent_thread":
        return SwissScenePlan(
            component_type="chat_agent_thread",
            surface_mode=surface_mode,
            kicker="AGENT RUN",
            headline=short_hl,
            highlight_words=hi,
            chat_thread=SwissChatSpec(
                user_prompt=phrases[0],
                tool_pill=phrases[1 % len(phrases)],
                agent_reply=phrases[2 % len(phrases)],
            ),
        )
    if comp == "bento_metric_grid":
        return SwissScenePlan(
            component_type="bento_metric_grid",
            surface_mode=surface_mode,
            kicker="SYSTEM STACK",
            headline=short_hl,
            highlight_words=hi,
            bento=SwissBentoSpec(gauge_pct=0, gauge_label=short_hl, kpi_value="", kpi_label=phrases[0]),
        )
    if comp == "notification_stack_cascade":
        return SwissScenePlan(
            component_type="notification_stack_cascade",
            surface_mode=surface_mode,
            kicker="ALERTS",
            headline=short_hl,
            highlight_words=hi,
            notifications=[
                SwissNotificationItem(app=kws[0].title() if kws else "Runner", message=phrases[0], time_label="now", icon="zap"),
                SwissNotificationItem(app="Security", message=phrases[1 % len(phrases)], time_label="1s ago", icon="shield"),
                SwissNotificationItem(app="Status", message=phrases[2 % len(phrases)], time_label="2s ago", icon="check_circle"),
            ],
        )
    if comp == "spotlight_command_bar":
        return SwissScenePlan(
            component_type="spotlight_command_bar",
            surface_mode=surface_mode,
            kicker="COMMAND",
            headline=short_hl,
            highlight_words=hi,
            spotlight=SwissSpotlightSpec(query=" ".join(kws[:2]) if kws else phrases[0], results=phrases[:3]),
        )
    if comp == "benchmark_bar_race":
        # Strict slot contract: never invent benchmark numbers without verbatim numeric pairs in beat text
        nums = re.findall(r"(?:\$\d[\d,.]*|\d+(?:\.\d+)?\s*(?:ms|s|x|%|gb|mb|kb))", text, flags=re.IGNORECASE)
        if len(nums) < 2:
            return SwissScenePlan(
                component_type="kinetic_type_breather",
                surface_mode=surface_mode,
                kicker=kicker,
                headline=short_hl,
                highlight_words=hi,
                breather_emphasis=kws[:2],
            )
        return SwissScenePlan(
            component_type="benchmark_bar_race",
            surface_mode=surface_mode,
            kicker="MEASURED",
            headline=short_hl,
            highlight_words=hi,
            benchmark=SwissBenchmarkSpec(
                metric_title=phrases[0],
                old_label="Before",
                old_value=nums[0].strip(),
                old_pct=90,
                new_label="After",
                new_value=nums[1].strip(),
                new_pct=28,
            ),
        )
    if comp == "multi_phone_showcase":
        return SwissScenePlan(
            component_type="multi_phone_showcase",
            surface_mode=surface_mode,
            kicker="OVERVIEW",
            headline=short_hl,
            highlight_words=hi,
            phones=SwissPhonesSpec(
                labels=phrases[:3],
                phone_cards=[
                    SwissPhoneCardSpec(title=phrases[0], badge="PART 1", metric=kws[0].title() if kws else "Detail", icon="cpu", accent="#2563EB"),
                    SwissPhoneCardSpec(title=phrases[1 % len(phrases)], badge="PART 2", metric=kws[1].title() if len(kws) > 1 else "Detail", icon="zap", accent="#10B981"),
                    SwissPhoneCardSpec(title=phrases[2 % len(phrases)], badge="PART 3", metric=kws[2].title() if len(kws) > 2 else "Detail", icon="shield", accent="#7C3AED"),
                ],
            ),
        )
    if comp in ("before_after_wipe_slider", "vertical_split_comparison"):
        return SwissScenePlan(
            component_type="vertical_split_comparison",
            surface_mode=surface_mode,
            kicker="SHIFT",
            headline=short_hl,
            highlight_words=hi,
            slider=SwissSliderSpec(
                after_mode="ui_comparison",
                before_items=phrases[:3],
                after_items=(phrases[1:4] or phrases[:3]),
            ),
        )
    if comp == "macos_app_window_demo":
        return SwissScenePlan(
            component_type="macos_app_window_demo",
            surface_mode=surface_mode,
            kicker="WORKSPACE",
            headline=short_hl,
            highlight_words=hi,
            window_demo=SwissWindowSpec(mockup_type="auto", mock_heading=short_hl, mock_metrics=phrases[:4]),
        )
    if comp == "debate_poll_cta":
        from engine.swiss_components import parse_debate_options

        opt_a, opt_b = parse_debate_options(text)
        return SwissScenePlan(
            component_type="debate_poll_cta",
            surface_mode=surface_mode,
            kicker="YOUR PICK",
            headline=short_hl,
            highlight_words=words[-3:],
            debate_poll=SwissDebatePollSpec(
                question=text if len(text) <= 78 else f"{short_hl}: Which Wins?",
                option_a=f"A: {opt_a}",
                option_b=f"B: {opt_b}",
                comment_cta="Compare Options",
            ),
        )
    if comp == "artifact_3d_cta":
        return SwissScenePlan(
            component_type="artifact_3d_cta",
            surface_mode=surface_mode,
            kicker="TAKEAWAY",
            headline=short_hl,
            highlight_words=words[-3:],
            cta_3d=Swiss3DCtaSpec(
                book_title=short_hl.upper(),
                book_subtitle="2026 PLAYBOOK",
                inside_heading="Action Steps",
                inside_points=phrases[:3],
                cta_pill="Key Takeaway",
                icon="book",
            ),
        )
    return SwissScenePlan(
        component_type="kinetic_checklist_stage",
        surface_mode=surface_mode,
        kicker=kicker,
        headline=short_hl,
        highlight_words=hi,
        center_icon="sparkle",
        checklist_rows=derive_topic_checklist_rows(text, kws),
    )


def _pick_unused_grammar(
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    used_grammars: Set[str],
    opening_grammar: str,
    shatter_count: int,
) -> str:
    """Choose the best topic-fit grammar not yet used in this video."""
    low = beat.get("text", "").lower()
    if beat_idx == 1 and opening_grammar not in used_grammars:
        return opening_grammar
    if beat_idx == total_beats:
        for cand in ("debate_poll_cta", "artifact_3d_cta"):
            if cand not in used_grammars:
                return cand

    ordered_prefs: List[str] = []
    if _PAID_SHATTER_HINT.search(low) and shatter_count == 0 and "$0" not in low and "free" not in low:
        ordered_prefs.append("shatter_pricing_card")
    if any(k in low for k in ("github", "stars", "open-source", "open source", "mit", "repo")):
        ordered_prefs.append("github_repo_proof_card")
    if any(k in low for k in ("feature", "app", "website", "dashboard", "windows", "mac", "linux", "android", "ios")):
        ordered_prefs.append("live_media_plus_cascade")
    if any(k in low for k in ("never", "privacy", "local", "always", "secret", "polish", "rule", "truth")):
        ordered_prefs.append("kinetic_type_breather")
    if any(k in low for k in ("$0", "free", "cost", "price", "save", "month", "$")):
        ordered_prefs.extend(["price_zoom_highlighter", "benchmark_bar_race"])
    if any(k in low for k in ("docker", "compose", "command", "terminal", "install", "cli", "ollama", "deploy", "self-host", "local")):
        ordered_prefs.extend(["terminal_command_runner", "bento_metric_grid"])
    if any(k in low for k in ("workflow", "node", "trigger", "agent", "connect", "pipeline", "automate")):
        ordered_prefs.extend(["live_node_canvas", "chat_agent_thread"])
    if any(k in low for k in ("mobile", "phone", "slack", "postgres", "app", "stack", "tools", "database")):
        ordered_prefs.append("multi_phone_showcase")
    if any(k in low for k in ("cli", "terminal", "command", "shortcut", "workflow", "search", "code", "repo", "api")) and "?" not in low and " or " not in low:
        ordered_prefs.append("spotlight_command_bar")
    if any(k in low for k in ("before", "after", "old", "vs", "replace", "compare", "limit")):
        ordered_prefs.extend(["vertical_split_comparison", "benchmark_bar_race"])
    if any(k in low for k in ("alert", "notify", "ping", "message", "reply", "inbox")):
        ordered_prefs.extend(["notification_stack_cascade", "chat_agent_thread"])

    middle_pool = [
        "live_media_plus_cascade",
        "kinetic_type_breather",
        "price_zoom_highlighter",
        "live_node_canvas",
        "bento_metric_grid",
        "terminal_command_runner",
        "chat_agent_thread",
        "multi_phone_showcase",
        "vertical_split_comparison",
        "macos_app_window_demo",
        "spotlight_command_bar",
        "notification_stack_cascade",
        "benchmark_bar_race",
        "kinetic_checklist_stage",
        "hub_connector_transition",
    ]
    start_rot = (beat_idx * 3) % len(middle_pool)
    ordered_prefs.extend(middle_pool[start_rot:] + middle_pool[:start_rot])

    for cand in ordered_prefs:
        if cand not in used_grammars:
            return cand
    return "kinetic_checklist_stage"


def _fallback_swiss_scene_plan(
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    used_grammars: Optional[Set[str]] = None,
    opening_grammar: str = "hub_spoke_intro",
    shatter_count: int = 0,
) -> Any:
    """Clean topic-derived fallback across all 17 Kinetic UI primitives (ZERO placeholders, ZERO repeats)."""
    surface_cycle = ("primary", "elevated_white")
    surface_mode = surface_cycle[(beat_idx - 1) % len(surface_cycle)]
    chosen_comp = _pick_unused_grammar(
        beat_idx=beat_idx,
        total_beats=total_beats,
        beat=beat,
        used_grammars=used_grammars or set(),
        opening_grammar=opening_grammar,
        shatter_count=shatter_count,
    )
    return _build_default_spec_for_grammar(
        comp=chosen_comp,
        beat_idx=beat_idx,
        total_beats=total_beats,
        beat=beat,
        headline="",
        surface_mode=surface_mode,
    )


def _call_gemini_swiss_scene(
    client: Any,
    model_candidates: List[str],
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    full_script: str,
    prior_plans: List[Dict[str, str]],
    used_grammars: Optional[Set[str]] = None,
    opening_grammar: str = "hub_spoke_intro",
    recent_grammar_seq: Optional[List[str]] = None,
) -> Any:
    from engine.swiss_components import SWISS_COMPONENT_TYPES, SwissScenePlan
    from engine.swiss_icons import ALL_ICON_KEYS

    used_set = used_grammars or set()
    available_grammars = [g for g in SWISS_COMPONENT_TYPES if g not in used_set]
    schema_dict = SwissScenePlan.model_json_schema()
    gemini_schema = _simplify_schema(schema_dict)

    opener_rule = (
        f"- THIS IS BEAT 1: You MUST use `component_type = '{opening_grammar}'`!\n"
        if beat_idx == 1
        else ""
    )
    closing_rule = (
        "- THIS IS THE FINAL BEAT: ALWAYS use `debate_poll_cta` (with 2 sharp A/B options tied to the closing debate question) or `artifact_3d_cta`.\n"
        if beat_idx == total_beats
        else "- NEVER use `debate_poll_cta` or `artifact_3d_cta` before the final beat!\n"
    )

    system_prompt = (
        f"You are an Apple / Linear-grade YouTube Shorts Motion Director (Swiss Minimalist Kinetic UI, year {CURRENT_YEAR}).\n"
        "You NEVER write raw HTML, CSS, or GSAP! Choose a UNIQUE `component_type` and supply concrete topic-specific fields.\n"
        f"UNUSED `component_type` allowed for this scene (ZERO REPEATS IN VIDEO): {available_grammars}\n"
        f"Recent video sequence to differentiate from: {recent_grammar_seq or []}\n"
        f"Available monochrome `icon` keys: {ALL_ICON_KEYS}\n\n"
        "STRICT RULES:\n"
        f"{opener_rule}"
        f"{closing_rule}"
        "1. ZERO REPEATS: Never choose a `component_type` already used in prior scenes of this video.\n"
        "2. ZERO DUMMY PLACEHOLDERS: NEVER output generic filler like 'Cross-App Context', 'Automated Triage', 'Verified Output', 'Instant Sync', 'Key Step 03', or 'Stack Ready'. Derive every label directly from this script/beat.\n"
        "3. `shatter_pricing_card`: ONLY allowed ONCE per video on a PAID/expensive cost trap (`price` MUST be > $0 like `$99/mo`, NEVER on `$0` or `free`). For `$0`/free savings beats, use `price_odometer_drop`!\n"
        "4. `multi_phone_showcase`: Populate `phones.phone_cards` with 3 DISTINCT mini-app screens (`title`, `badge`, `metric`, `icon`).\n"
        "5. `before_after_wipe_slider`: Populate `slider.before_items` (3 short pain labels <= 4 words) and `slider.after_items` (3 short benefit labels <= 4 words — NEVER `'X vs Y'`).\n"
        "6. ZERO FABRICATED KPIs & STRICT SLOT CONTRACTS: NEVER invent unverified percentages, fake millisecond timings, or fake comparison numbers (such as '88% Zapier', '1200ms vs 45ms', '4.2s -> 0.04s', or '10k Views'). ONLY display numbers explicitly present in the script/research. Diff panels MUST contain real before/after code, config, or CLI lines only. Node/tree/checklist diagrams MUST contain short noun/label items (NEVER sliced sentences). NEVER say 'look at this command output', 'look at this split screen', or 'look at this simulation' unless verified evidence is bound.\n"
        "7. INSIDERFORCE SIGNATURE PRIMITIVES & RHYTHM: Prefer `hub_spoke_intro` (with `orbit_brands` like `['github','openai','notion','docker']`) -> `persistent_hub_chapter` -> `live_media_plus_cascade` -> `kinetic_type_breather` / `price_zoom_highlighter` / `shatter_pricing_card` -> closing CTA. ONLY use `github_repo_proof_card` when a real verified `owner/repo` exists in the source text—NEVER invent a fake GitHub repo. NEVER split a brand name into single-word bullets (like 'Google', 'Nano', 'Banana').\n"
        "8. MEDIA METADATA FOR REAL LOGOS & SCROLL CAPTURES: Populate `brand_name`, `brand_domain`, `github_repo` (owner/repo), `capture_url` (public homepage/repo URL for `live_media_plus_cascade`), `competitor_name`, `competitor_logo_slug`, `cascade_mode` (`sparkle`|`cross`|`brands`), `cascade_items` (3-5 crisp items <=4 words), `breather_emphasis` (1-3 power words for `kinetic_type_breather`), and `price_callout` (for `price_zoom_highlighter`).\n"
        "9. Keep `headline` crisp 2-3 words Title Case (no dangling stop-words like 'is'/'to'/'for'); keep `surface_mode` alternating (`primary` / `elevated_white` / `contrast_slate`)."
    )

    user_prompt = (
        f"Plan Scene {beat_idx}/{total_beats} | Prior scenes: {json.dumps(prior_plans[-5:])}\n"
        f"SPOKEN BEAT ({beat['start']:.2f}s -> {beat['end']:.2f}s):\n\"{beat['text']}\"\n\n"
        f"FULL SCRIPT CONTEXT:\n{full_script}\n\n"
        "Output clean JSON matching SwissScenePlan schema only."
    )

    from worker.llm_router import call_with_fallback, record_fallback_event

    try:
        return call_with_fallback(
            role="motion_coder",
            system_instruction=system_prompt,
            user_input=user_prompt,
            schema_cls=SwissScenePlan,
            client=client,
            timeout_sec=24.0,
        )
    except Exception as exc:
        print(f"[SwissArtist:scene{beat_idx}] Router exhausted ({type(exc).__name__}: {str(exc)[:140]}); using local Swiss fallback.")
        record_fallback_event("motion_coder", "local_swiss_fallback", "503_exhausted_local_swiss_fallback", scene=f"scene{beat_idx}")

    return _fallback_swiss_scene_plan(
        beat_idx=beat_idx,
        total_beats=total_beats,
        beat=beat,
        used_grammars=used_set,
        opening_grammar=opening_grammar,
    )


def _call_gemini_full_swiss_storyboard(
    client: Any,
    beats: List[Dict[str, Any]],
    full_script: str,
    opening_grammar: str = "hub_spoke_intro",
    recent_grammar_seq: Optional[List[str]] = None,
) -> Optional[List[Any]]:
    """
    Plan ALL scenes (scene1..sceneN) in ONE single batched LLM call via `llm_router.call_with_fallback`
    to slash free-tier RPM usage and 503 exposure. Returns None cleanly on exhaustion.
    """
    from engine.swiss_components import SWISS_COMPONENT_TYPES, SwissScenePlan
    from engine.swiss_icons import ALL_ICON_KEYS
    from worker.llm_router import call_with_fallback, record_fallback_event

    class _SwissStoryboardBatch(BaseModel):
        scenes: List[SwissScenePlan]

    beats_summary = [
        {"scene_idx": idx, "start": round(b["start"], 2), "end": round(b["end"], 2), "spoken_text": b["text"]}
        for idx, b in enumerate(beats, start=1)
    ]

    system_prompt = (
        f"You are an Apple / Linear-grade YouTube Shorts Motion Director (Swiss Minimalist Kinetic UI, year {CURRENT_YEAR}).\n"
        f"Plan ALL {len(beats)} scenes in ONE JSON object `{{\"scenes\": [...]}}` matching `SwissScenePlan` for each beat in order.\n"
        f"Available `component_type` values (choose by relevance): {SWISS_COMPONENT_TYPES}\n"
        f"Recent video sequence to differentiate from: {recent_grammar_seq or []}\n"
        f"Available monochrome `icon` keys: {ALL_ICON_KEYS}\n\n"
        "STRICT RULES:\n"
        f"- Consider {opening_grammar} for beat 1 only if it depicts the opening symptom.\n"
        "- End with the spoken takeaway. Only use a debate poll for an explicit choice between two options.\n"
        "- Continue the same artifact across adjacent beats when it changes state. Prefer relevance over novelty.\n"
        "- ZERO DUMMY PLACEHOLDERS, ZERO FABRICATED KPIs, STRICT SLOT CONTRACTS: Derive every label/number strictly from the script (never invent stats like '88% Zapier', '1200ms vs 45ms', '4.2s -> 0.04s'). Only use verified cited GitHub `owner/repo` URLs. Never output 'Preview only' or placeholder text. Never slice sentences into diagram slots.\n"
        "- `shatter_pricing_card` ONLY once max, strictly on a paid cost (> $0). Use `price_odometer_drop` for $0/free.\n"
        "- Populate `brand_name`, `brand_domain`, `github_repo` (only if verified in script), `capture_url`, and `cascade_items`.\n"
        "- Keep `headline` crisp 2-3 words Title Case and alternate `surface_mode` (`primary` / `elevated_white` / `contrast_slate`)."
    )
    user_prompt = (
        f"BEATS TO PLAN ({len(beats)} total):\n{json.dumps(beats_summary, ensure_ascii=False)}\n\n"
        f"FULL SCRIPT:\n{full_script}\n\n"
        "Return strict JSON `{{\"scenes\": [...]}}` with exact length equal to BEATS TO PLAN."
    )

    try:
        batch = call_with_fallback(
            role="motion_coder",
            system_instruction=system_prompt,
            user_input=user_prompt,
            schema_cls=_SwissStoryboardBatch,
            client=client,
            timeout_sec=35.0,
        )
        if batch and len(batch.scenes) == len(beats):
            return list(batch.scenes)
        print(f"[SwissArtist] Batched call returned {len(batch.scenes) if batch else 0}/{len(beats)} scenes; using local fallback for missing beats.")
        return list(batch.scenes) if batch and batch.scenes else None
    except Exception as exc:
        print(f"[SwissArtist] Batched storyboard call exhausted ({type(exc).__name__}: {str(exc)[:140]}); using deterministic local Swiss fallback.")
        record_fallback_event("motion_coder", "local_swiss_fallback", "503_exhausted_local_swiss_fallback", scene="batch")
        return None


def _assign_distinct_scene_archetypes(
    n_scenes: int,
    llm_picks: Optional[List[str]] = None,
) -> List[str]:
    """Assign strictly distinct scene_archetype values across scenes, with at most 1 terminal scene."""
    from worker.generative_scene_coder import BESPOKE_LAYOUT_SPECS

    valid = list(BESPOKE_LAYOUT_SPECS.keys())
    middle_pool = [
        "svg_architecture_flow",
        "real_media_spotlight",
        "live_execution_or_benchmark",
        "kinetic_metric_explosion",
    ]
    if n_scenes <= 0:
        return []
    if n_scenes == 1:
        return ["kinetic_hook_hero"]

    assigned: List[str] = [""] * n_scenes
    assigned[0] = "kinetic_hook_hero"
    assigned[-1] = "safe_zone_debate_poll"
    used = {"kinetic_hook_hero", "safe_zone_debate_poll"}

    for i in range(1, n_scenes - 1):
        cand = (llm_picks[i] if (llm_picks and i < len(llm_picks)) else "").strip()
        if cand in valid and cand not in used:
            assigned[i] = cand
            used.add(cand)
            continue
        nxt = next((a for a in middle_pool if a not in used), None)
        if nxt is None:
            # If > 6 scenes, never repeat live_execution_or_benchmark (terminal)
            non_term = [a for a in middle_pool if a != "live_execution_or_benchmark" and a != assigned[i - 1]]
            nxt = non_term[i % len(non_term)]
        assigned[i] = nxt
        used.add(nxt)
    return assigned


def _build_canonical_fact_sheet(
    title: str,
    script_text: str,
    resolved_logos: Optional[Dict[str, str]] = None,
    scroll_capture_rel: str = "",
) -> Dict[str, Any]:
    """Extract one consistent fact sheet passed to all 6 scene calls to prevent contradicting prices/versions."""
    prices = re.findall(r"\$[\d,]+(?:\.\d+)?(?:\s*/\s*(?:mo|month|yr|year))?", script_text or "", flags=re.IGNORECASE)
    versions = re.findall(r"\bv\d+\.\d+(?:\.\d+)?\b", script_text or "", flags=re.IGNORECASE)
    return {
        "topic_title": (title or "").strip()[:80],
        "verified_version": versions[0] if versions else "OMIT_VERSION_UNVERIFIED",
        "consistent_script_prices": list(dict.fromkeys(p.strip() for p in prices))[:4],
        "rule": "Use ONLY these verified prices/versions; NEVER invent contradicting dollar amounts across scenes.",
        "logo_paths": list((resolved_logos or {}).values())[:3],
        "capture_path": scroll_capture_rel or "",
    }


def _generate_art_direction_brief(
    client: Any,
    title: str,
    script_text: str,
    beats: List[Dict[str, Any]],
    recent_openings: List[str],
    visual_world_key: str = "insiderforce_studio",
) -> Dict[str, Any]:
    """1-call Art Direction pass on `story_writer` (gemini-4-hydrogen) for InsiderForce Light Studio + persistent hero_anchor."""
    from worker.generative_scene_coder import BESPOKE_LAYOUT_SPECS, get_visual_world_tokens

    tokens = get_visual_world_tokens(visual_world_key)
    default_archetypes = _assign_distinct_scene_archetypes(len(beats))
    prim_cycle = ["syllablePop", "isoStack", "flowPath", "depthBars", "odometer", "maskReveal"]
    default_prims = [prim_cycle[i % len(prim_cycle)] for i in range(len(beats))]
    base_brief = {
        "visual_world_key": "insiderforce_studio",
        "visual_world": "insiderforce_studio",
        "hero_anchor": f"Elevated 2.5D Light Studio anchor for '{(title or 'Tech Stack')[:48]}'",
        "palette": {
            "bg": tokens["bg"],
            "surface": tokens["surface"],
            "ink": tokens["text"],
            "muted": tokens["muted"],
            "accent": tokens["accent"],
        },
        "style_rules": tokens["style_rules"],
        "scene_archetypes": default_archetypes,
        "chapter_primitives": default_prims,
    }
    if client is None:
        return base_brief
    from worker.llm_router import call_with_fallback

    class _ArtDirectionBrief(BaseModel):
        hero_anchor: str = Field(..., description="ONE persistent visual anchor (e.g. 3-layer isometric stack or live engine node) transforming across the Short")
        opening_metaphor: str = Field(..., description="Distinct opening visual metaphor not in recent_openings")
        scene_archetypes: List[str] = Field(
            default_factory=list,
            description=f"Distinct layout archetype per chapter from {list(BESPOKE_LAYOUT_SPECS.keys())}",
        )
        chapter_primitives: List[str] = Field(
            default_factory=list,
            description="Distinct IFPrimitives metaphor per chapter (isoStack, flowPath, odometer, syllablePop, depthBars, maskReveal)",
        )
        chapter_visual_briefs: List[str] = Field(default_factory=list, description="1 concrete literal visual metaphor per chapter (max 2-4 words per label)")

    chapters_txt = [{"chapter": i, "text": b["text"]} for i, b in enumerate(beats, start=1)]
    sys_p = (
        "You are an Art Director for InsiderForce-style Light Studio YouTube Shorts.\n"
        f"Visual Identity: {tokens['label']} ({tokens['style_rules']}).\n"
        "Define ONE persistent `hero_anchor` that introduces the story in Scene 1, transforms/zooms in middle scenes, and pays off in the final scene.\n"
        f"Assign strictly distinct `scene_archetypes` across all {len(beats)} chapters from {list(BESPOKE_LAYOUT_SPECS.keys())} "
        "(use live_execution_or_benchmark at most ONCE; use kinetic_hook_hero on chapter 1 and safe_zone_debate_poll on the final chapter).\n"
        "Pick a distinct `IFPrimitives` metaphor per chapter (`isoStack`, `flowPath`, `odometer`, `syllablePop`, `depthBars`, `maskReveal`). "
        "NEVER put full sentences or 3-bullet feature lists inside cards — max 2-4 words per label."
    )
    usr_p = (
        f"TITLE: {title}\n"
        f"AVOID RECENT OPENING METAPHORS: {json.dumps(recent_openings[-3:])}\n"
        f"CHAPTERS: {json.dumps(chapters_txt, ensure_ascii=False)}\n"
        f"FULL SCRIPT: {script_text}"
    )
    try:
        res = call_with_fallback("story_writer", sys_p, usr_p, schema_cls=_ArtDirectionBrief, client=client, timeout_sec=22.0)
        out = dict(base_brief)
        dumped = res.model_dump()
        dumped["scene_archetypes"] = _assign_distinct_scene_archetypes(len(beats), dumped.get("scene_archetypes"))
        if not dumped.get("chapter_primitives") or len(dumped["chapter_primitives"]) != len(beats):
            dumped["chapter_primitives"] = default_prims
        out.update(dumped)
        out["visual_world"] = "insiderforce_studio"
        out["visual_world_key"] = "insiderforce_studio"
        return out
    except Exception as exc:
        print(f"[SwissArtist] Art-direction pass skipped ({type(exc).__name__}: {str(exc)[:100]})")
        return base_brief


def generate_swiss_storyboard(
    client: Any,
    script_text: str,
    timestamps_data: Dict[str, Any],
    watermark: Optional[str] = None,
    title: str = "",
    instructions: str = "",
    planned_overrides: Optional[List[Any]] = None,
    assets_dir: Optional[Path] = None,
    recent_history: Optional[List[Dict[str, Any]]] = None,
) -> BespokeStoryboard:
    """
    Generate a `swiss_studio` Minimalist Kinetic UI storyboard with:
    - 17 distinct Kinetic UI primitives & STRICT zero-repeat choreography per video
    - Rotating Visual DNA (`skin_pack` + `opening_grammar`) different from previous 2 videos
    - Zero hardcoded placeholders, paid-only shatter guard, and 3 distinct mini-apps on multi-phone
    """
    from pathlib import Path as _Path
    from engine.swiss_components import (
        SwissScenePlan,
        _is_zero_or_free_price,
        compile_swiss_scene,
        sanitize_swiss_plan,
    )
    from worker.asset_harvester import (
        capture_scroll_card,
        extract_github_owner_repo,
        fetch_github_repo_stats,
        harvest_logo,
    )
    from worker.visual_assets import capture_webpage_screenshot, is_blocked_or_invented_url

    cited_repos_context = f"{title} {script_text} {instructions}"
    cited_github_repos: Set[str] = {
        slug
        for m in re.finditer(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)", cited_repos_context, flags=re.IGNORECASE)
        for slug in [extract_github_owner_repo(m.group(0))]
        if slug
    }

    def _verify_cited_github_repo(candidate: str) -> str:
        slug = extract_github_owner_repo(candidate)
        if not slug:
            return ""
        if cited_github_repos:
            return slug if slug in cited_github_repos else ""
        # When no full GitHub URL was cited, require the repo name token to appear in script/title/instructions
        repo_part = slug.split("/", 1)[1]
        if len(repo_part) >= 3 and re.search(rf"\b{re.escape(repo_part)}\b", cited_repos_context, flags=re.IGNORECASE):
            return slug
        return ""

    resolved_watermark = get_channel_watermark(watermark)
    beats = segment_narration_into_beats(
        timestamps_data, min_sec=2.6 if planned_overrides else 4.0,
        max_sec=4.6 if planned_overrides else 6.2,
    )
    if len(beats) < 3:
        beats = segment_narration_into_beats(timestamps_data, min_sec=2.6, max_sec=4.6)
    # A trailing hold or imported timeline can leave an oversized final beat.
    if beats and beats[-1]["end"] - beats[-1]["start"] > 6.5:
        tail = beats[-1]
        tokens = [{"word": w.get("w") or w.get("word"),
                   "start": float(w.get("t", w.get("start"))),
                   "end": float(w.get("e", w.get("end")))} for w in tail["words"]]
        groups = _split_long_sentence_at_clause(tokens, max_sec=5.9)
        if len(groups) > 1:
            parts = []
            for i, group in enumerate(groups):
                st = group[0]["start"]
                en = groups[i+1][0]["start"] if i+1 < len(groups) else tail["end"]
                text = " ".join(w["word"] for w in group)
                parts.append({**tail, "text": text, "start": st, "end": en, "cut_sec": en,
                              "mid": (st+en)/2, "start_kw": group[0]["word"], "end_kw": group[-1]["word"],
                              "cues": _compute_beat_cues(group, st, en, False),
                              "words": [{"w": w["word"], "t": w["start"], "e": w["end"]} for w in group]})
            beats[-1:] = parts
    from worker.llm_router import get_role_cascade

    model_candidates = get_role_cascade("bespoke_coder")

    history = recent_history if recent_history is not None else _fetch_recent_swiss_history(limit=5)
    chosen_skin_pack, chosen_opener, recent_seq = _choose_next_swiss_dna(history)
    chosen_visual_world = _choose_next_visual_world(history)
    print(f"[SwissArtist] Selected Visual DNA: skin_pack='{chosen_skin_pack}' visual_world='{chosen_visual_world}' opening_grammar='{chosen_opener}'")

    scenes: List[BespokeScene] = []
    prior_plans: List[Dict[str, str]] = []
    used_grammars: Set[str] = set()
    shatter_count = 0
    gh_cache: Dict[str, Optional[Dict[str, Any]]] = {}
    resource_items: List[Dict[str, Any]] = []
    seen_res_names: Set[str] = set()
    prior_metaphors: List[str] = []
    from worker.generative_scene_coder import (
        fetch_recent_opening_metaphors,
        generate_bespoke_swiss_scene_result,
        shared_validation_browser,
    )
    recent_openings = fetch_recent_opening_metaphors(limit=3) if client is not None else []
    art_direction = (
        _generate_art_direction_brief(client, title, script_text, beats, recent_openings, visual_world_key=chosen_visual_world)
        if not planned_overrides
        else {}
    )
    use_gen_motion = (client is not None and not planned_overrides and os.getenv("ENABLE_GENERATIVE_MOTION", "true").strip().lower() != "false")
    batched_plans: Optional[List[Any]] = None
    if client is not None and not planned_overrides:
        batched_plans = _call_gemini_full_swiss_storyboard(
            client=client,
            beats=beats,
            full_script=script_text,
            opening_grammar=chosen_opener,
            recent_grammar_seq=recent_seq,
        )
    # Spend the scene-code budget on the opening, evidence and payoff.
    budget = max(1, int(os.getenv("MAX_BESPOKE_SCENES", "8")))
    priority = sorted(range(1, len(beats) + 1), key=lambda i: (
        i not in (1, len(beats)), not bool(re.search(r"\d|because|instead|but ", beats[i-1]["text"], re.I)),
        -(beats[i-1]["end"] - beats[i-1]["start"])))
    hero_bespoke_indices = set(priority[:budget])
    bespoke_calls_made = 0
    bespoke_count = 0
    swiss_count = 0
    emergency_fallback_count = 0
    rejection_reasons: List[str] = []
    scene_timings: Dict[str, float] = {}
    pacing_sec = float(os.getenv("LLM_SCENE_PACING_SEC", "1.0"))
    swiss_transitions = (
        ["whip_pan_left", "zoom_punch_cut", "whip_pan_up", "fade_zoom", "iris_wipe"]
        if _is_shorts_motion_v2_enabled()
        else ["whip_pan_left", "zoom_punch_cut", "whip_pan_up", "iris_wipe"]
    )
    surface_cycle = ("primary", "elevated_white")

    import atexit as _atexit
    _val_browser_ctx = shared_validation_browser() if use_gen_motion else None
    _val_browser = _val_browser_ctx.__enter__() if _val_browser_ctx is not None else None
    if _val_browser_ctx is not None:
        _atexit.register(lambda: _val_browser_ctx.__exit__(None, None, None))

    for idx, beat in enumerate(beats, start=1):
        sid = f"scene{idx}"
        if planned_overrides and idx - 1 < len(planned_overrides):
            raw_ov = planned_overrides[idx - 1]
            plan = raw_ov if isinstance(raw_ov, SwissScenePlan) else SwissScenePlan.model_validate(raw_ov)
        elif batched_plans is not None and idx - 1 < len(batched_plans):
            plan = batched_plans[idx - 1]
        else:
            if client is not None and not planned_overrides:
                emergency_fallback_count += 1
            plan = _fallback_swiss_scene_plan(
                beat_idx=idx,
                total_beats=len(beats),
                beat=beat,
                used_grammars=used_grammars,
                opening_grammar=chosen_opener,
                shatter_count=shatter_count,
            )

        if idx == 1 and not planned_overrides and plan.component_type != chosen_opener:
            plan = _build_default_spec_for_grammar(
                comp=chosen_opener,
                beat_idx=idx,
                total_beats=len(beats),
                beat=beat,
                headline=plan.headline,
                surface_mode="primary",
            )
        elif idx == len(beats) and not planned_overrides and ("?" in beat.get("text", "") or " or " in beat.get("text", "").lower()) and plan.component_type not in ("debate_poll_cta", "artifact_3d_cta"):
            plan = _build_default_spec_for_grammar(
                comp="debate_poll_cta",
                beat_idx=idx,
                total_beats=len(beats),
                beat=beat,
                headline=plan.headline,
                surface_mode=plan.surface_mode,
            )
        elif plan.component_type == "spotlight_command_bar" and ("?" in beat.get("text", "") or " or " in beat.get("text", "").lower()):
            plan = _build_default_spec_for_grammar(
                comp=("debate_poll_cta" if idx == len(beats) else "kinetic_type_breather"),
                beat_idx=idx,
                total_beats=len(beats),
                beat=beat,
                headline=plan.headline,
                surface_mode=plan.surface_mode,
            )

        if plan.component_type == "shatter_pricing_card":
            pr_price = plan.pricing.price if plan.pricing else ""
            if _is_zero_or_free_price(pr_price) and "price_odometer_drop" not in used_grammars:
                plan = sanitize_swiss_plan(plan, beat)
            elif shatter_count >= 1 or _is_zero_or_free_price(pr_price) or not _PAID_SHATTER_HINT.search(beat.get("text", "")):
                replacement_comp = _pick_unused_grammar(idx, len(beats), beat, used_grammars, chosen_opener, shatter_count=1)
                plan = _build_default_spec_for_grammar(replacement_comp, idx, len(beats), beat, plan.headline, plan.surface_mode)

        is_final_beat = (idx == len(beats))
        if not planned_overrides:
            text = beat["text"].lower()
            poll = is_final_beat and "?" in text and " or " in text
            incompatible = (
                (plan.component_type in ("debate_poll_cta", "artifact_3d_cta") and not poll)
                or (plan.component_type in ("price_zoom_highlighter", "price_odometer_drop", "shatter_pricing_card")
                    and not re.search(r"\$\d|\b(?:price|costs?|dollars?|paid|free|subscription)\b", text))
                or (plan.component_type == "terminal_command_runner" and
                    (not plan.terminal or not plan.terminal.command or plan.terminal.command.lower() not in text))
            )
            if incompatible:
                plan = _build_default_spec_for_grammar(
                    "kinetic_type_breather", idx, len(beats), beat, plan.headline, plan.surface_mode)

        if len(scenes) > 0 and plan.surface_mode == scenes[-1].surface_mode:
            prev_m = scenes[-1].surface_mode if scenes[-1].surface_mode in surface_cycle else "primary"
            next_surface = surface_cycle[(surface_cycle.index(prev_m) + 1) % len(surface_cycle)]
            plan = plan.model_copy(update={"surface_mode": next_surface})

        plan = sanitize_swiss_plan(plan, beat)
        used_grammars.add(plan.component_type)
        if plan.component_type == "shatter_pricing_card":
            shatter_count += 1

        prior_plans.append({"scene_id": sid, "component_type": plan.component_type, "headline": plan.headline})

        img_prompt = ""
        web_url = ""
        needs_img = False
        img_name = ""
        web_img_name = ""

        if plan.component_type == "before_after_wipe_slider":
            sl = plan.slider
            if sl and sl.after_mode == "image":
                needs_img = True
                img_name = f"scene_{idx}.jpg"
                img_prompt = sl.image_prompt or beat["text"]
        elif plan.component_type == "macos_app_window_demo":
            cand_url = (plan.window_demo.url.strip() if plan.window_demo and plan.window_demo.url else "")
            cand_gh_slug = extract_github_owner_repo(cand_url) if "github.com" in cand_url.lower() else None
            exp_gh = _verify_cited_github_repo(cand_url) if cand_gh_slug is not None or "github.com" in cand_url.lower() else ""
            if "github.com" in cand_url.lower() and not exp_gh:
                print(f"[SwissArtist:{sid}] Rejected uncited/generic GitHub URL for web capture: {cand_url}")
                cand_url = ""
            if cand_url and not is_blocked_or_invented_url(cand_url):
                if assets_dir is not None:
                    dest_web = _Path(assets_dir) / f"web_scene_{idx}.jpg"
                    cap = capture_webpage_screenshot(
                        cand_url,
                        dest_web,
                        reuse_existing=True,
                        expected_github_repo=exp_gh,
                    )
                    if cap.get("ok"):
                        web_url = cand_url
                        web_img_name = f"web_scene_{idx}.jpg"
                    else:
                        print(f"[SwissArtist:{sid}] Web capture skipped ({cap.get('error')}); rendering native UI mockup.")

        resolved_logos: Dict[str, str] = {}
        scroll_capture_rel = ""
        if assets_dir is not None:
            logos_dir = _Path(assets_dir) / "logos"
            captures_dir = _Path(assets_dir) / "captures"
            if plan.brand_name:
                res_b = harvest_logo(plan.brand_name, logos_dir, domain=plan.brand_domain, github_repo=plan.github_repo)
                if res_b.get("rel_path"):
                    resolved_logos["brand"] = str(res_b["rel_path"])
            comp_target = plan.competitor_logo_slug or plan.competitor_name
            if comp_target:
                res_c = harvest_logo(comp_target, logos_dir)
                if res_c.get("rel_path"):
                    resolved_logos["competitor"] = str(res_c["rel_path"])
            for o_idx, ob in enumerate(plan.orbit_brands or []):
                if ob:
                    res_o = harvest_logo(ob, logos_dir)
                    if res_o.get("rel_path"):
                        resolved_logos[f"orbit:{o_idx}"] = str(res_o["rel_path"])
            if plan.cascade_mode == "brands":
                for c_idx, c_item in enumerate(plan.cascade_items or []):
                    b_key = getattr(c_item, "brand_slug", "") or getattr(c_item, "label", "")
                    if b_key:
                        res_ci = harvest_logo(b_key, logos_dir)
                        if res_ci.get("rel_path"):
                            resolved_logos[f"cascade:{c_idx}"] = str(res_ci["rel_path"])

            if plan.component_type == "live_media_plus_cascade":
                cap_url = (plan.capture_url or "").strip()
                verified_plan_repo = _verify_cited_github_repo(plan.github_repo) if plan.github_repo else ""
                if not cap_url and verified_plan_repo:
                    cap_url = f"https://github.com/{verified_plan_repo}"
                elif not cap_url and plan.brand_domain:
                    cap_url = f"https://{plan.brand_domain.strip('/')}"
                exp_scroll_repo = verified_plan_repo
                if cap_url and "github.com" in cap_url.lower():
                    exp_scroll_repo = _verify_cited_github_repo(cap_url)
                    if not exp_scroll_repo:
                        print(f"[SwissArtist:{sid}] Rejected uncited/generic GitHub URL for scroll capture: {cap_url}")
                        cap_url = ""
                if cap_url and not is_blocked_or_invented_url(cap_url):
                    cap_dest = captures_dir / f"{sid}.jpg"
                    cap_path = capture_scroll_card(
                        cap_url,
                        cap_dest,
                        reuse_existing=True,
                        expected_github_repo=exp_scroll_repo,
                    )
                    if cap_path:
                        scroll_capture_rel = f"./assets/captures/{sid}.jpg"
                    else:
                        print(f"[SwissArtist:{sid}] Scroll capture skipped for {cap_url}; using bespoke brand card.")

        gh_ref_raw = (plan.github_repo or "").strip()
        if not gh_ref_raw and plan.capture_url and "github.com/" in plan.capture_url.lower():
            gh_ref_raw = plan.capture_url.strip()
        gh_ref = _verify_cited_github_repo(gh_ref_raw) if gh_ref_raw else ""
        if gh_ref_raw and not gh_ref:
            print(f"[SwissArtist:{sid}] Ignoring uncited/unrelated GitHub repo: {gh_ref_raw}")
        gh_stats: Optional[Dict[str, Any]] = None
        if gh_ref:
            if gh_ref not in gh_cache:
                gh_cache[gh_ref] = fetch_github_repo_stats(gh_ref)
            gh_stats = gh_cache[gh_ref]

        if plan.brand_name or gh_stats:
            r_name = (plan.brand_name or (gh_stats.get("full_name") if gh_stats else "") or plan.headline).strip()
            r_key = r_name.lower()
            r_url = (
                (gh_stats.get("url") if gh_stats else "")
                or (plan.capture_url or "").strip()
                or (f"https://github.com/{gh_ref.strip('/')}" if gh_ref and "/" in gh_ref else "")
                or (f"https://{plan.brand_domain.strip('/')}" if plan.brand_domain else "")
            )
            if r_name and r_key not in seen_res_names and r_url.startswith(("http://", "https://")) and not is_blocked_or_invented_url(r_url):
                seen_res_names.add(r_key)
                from urllib.parse import urlparse
                parsed_domain = (plan.brand_domain or urlparse(r_url).netloc or "").replace("www.", "").strip()
                gh_repo_clean = (gh_stats.get("full_name") if gh_stats else "") or (gh_ref.strip("/") if gh_ref and "/" in gh_ref else "")
                beat_low = (beat.get("text", "") + " " + (script_text or "")).lower()
                stars_val = gh_stats.get("stars_formatted") if gh_stats else None
                lic_val = gh_stats.get("license") if gh_stats else None
                free_paid = "Free & Open Source" if (lic_val or any(k in beat_low for k in ("open source", "open-source", "free", "self-host", "$0"))) else "Check official site"
                plats = [p for p, kw in (("Windows", "windows"), ("macOS", "mac"), ("Linux", "linux"), ("Android", "android"), ("iOS", "ios"), ("Docker", "docker")) if kw in beat_low]
                platforms_str = ", ".join(plats) if plats else "Web / Cross-platform"
                how_to = f"github.com/{gh_repo_clean}" if gh_repo_clean else (parsed_domain or r_url)
                resource_items.append({
                    "name": r_name,
                    "official_domain": parsed_domain,
                    "url": r_url,
                    "github_repo": gh_repo_clean or None,
                    "description": (gh_stats.get("description") if gh_stats else "") or " ".join(beat.get("text", "").split()[:14]),
                    "github_stars": stars_val,
                    "stars_formatted": stars_val,
                    "license": lic_val,
                    "free_or_paid": free_paid,
                    "platforms": platforms_str,
                    "quick_command": plan.terminal.command if (plan.terminal and plan.terminal.command) else None,
                    "replaces_paid_tool": None,
                    "how_to_get": how_to,
                })

        gen_out: Optional[Dict[str, Any]] = None
        gen_err_label = ""
        if use_gen_motion and idx in hero_bespoke_indices:
            if bespoke_calls_made > 0 and pacing_sec > 0:
                time.sleep(pacing_sec)
            bespoke_calls_made += 1
            beat_role = "hook" if idx == 1 else ("cta" if idx == len(beats) else ("proof" if idx % 2 == 0 else "contrast"))
            ad_archetypes = art_direction.get("scene_archetypes") or _assign_distinct_scene_archetypes(len(beats))
            assigned_arch = ad_archetypes[idx - 1] if idx - 1 < len(ad_archetypes) else "kinetic_metric_explosion"
            fact_sheet = _build_canonical_fact_sheet(title, script_text, resolved_logos=resolved_logos, scroll_capture_rel=scroll_capture_rel)
            t_sc0 = time.monotonic()
            gen_res = generate_bespoke_swiss_scene_result(
                client=client,
                scene_idx=idx,
                beat=beat,
                beat_role=beat_role,
                prior_metaphors=prior_metaphors,
                recent_openings=recent_openings,
                assets_dir=_Path(assets_dir) if assets_dir is not None else None,
                resolved_logos=resolved_logos,
                scroll_capture_rel=scroll_capture_rel,
                github_stats=gh_stats,
                surface_mode=plan.surface_mode,
                art_direction=art_direction,
                visual_world=chosen_visual_world,
                scene_archetype=assigned_arch,
                canonical_fact_sheet=fact_sheet,
                browser=_val_browser,
            )
            scene_timings[f"bespoke_scene_{idx}"] = round(time.monotonic() - t_sc0, 2)
            if gen_res.get("ok") and gen_res.get("scene"):
                gen_out = gen_res["scene"]
            else:
                gen_err_label = f"{sid} [{gen_res.get('error_stage') or 'unknown'}]: {gen_res.get('error_detail') or 'unknown error'}"

        if gen_out is not None:
            bespoke_count += 1
            compiled = {
                "html_content": gen_out["html_content"],
                "gsap_script": gen_out["gsap_script"],
                "sfx_click_times": [float(ev["t"]) for ev in gen_out.get("sfx_events", []) if ev.get("type") == "tick"],
                "sfx_shatter_times": [float(ev["t"]) for ev in gen_out.get("sfx_events", []) if ev.get("type") == "shatter"],
                "sfx_events": gen_out.get("sfx_events", []),
            }
            prior_metaphors.append(gen_out["layout_metaphor"])
        else:
            if use_gen_motion and idx in hero_bespoke_indices:
                rejection_reasons.append(gen_err_label or f"{sid} [unknown]: bespoke coder failed")
            swiss_count += 1
            compiled = compile_swiss_scene(
                sid=sid,
                idx=idx,
                plan=plan,
                beat=beat,
                img_filename=img_name,
                web_img_filename=web_img_name,
                skin_pack=chosen_skin_pack,
                resolved_logos=resolved_logos,
                scroll_capture_rel=scroll_capture_rel,
                github_stats=gh_stats,
            )
            prior_metaphors.append(plan.component_type)

        print(
            f"[SwissArtist] Compiled {idx}/{len(beats)} ({plan.component_type} | mode={plan.surface_mode} | "
            f"{beat['start']:.2f}s->{beat['end']:.2f}s | clicks={len(compiled['sfx_click_times'])} | shatters={len(compiled['sfx_shatter_times'])})"
        )

        scenes.append(
            BespokeScene(
                scene_id=sid,
                headline=plan.headline.strip(),
                eyebrow=(plan.kicker or f"STEP {idx:02d}").strip(),
                visual_grammar=("generative_bespoke" if gen_out is not None else plan.component_type),
                surface_mode=plan.surface_mode,
                camera_preset="swiss_kinetic",
                visual_prompt=img_prompt,
                image_filename=img_name,
                needs_flux_image=needs_img,
                web_url=web_url,
                web_image_filename=web_img_name,
                sfx_click_times=compiled["sfx_click_times"],
                sfx_shatter_times=compiled["sfx_shatter_times"],
                sfx_events=compiled.get("sfx_events", []),
                start_keyword=(beat.get("start_kw") or beat.get("start_word") or (beat.get("words", [{}])[0].get("word", "") if beat.get("words") else "")),
                end_keyword=(beat.get("end_kw") or beat.get("end_word") or (beat.get("words", [{}])[-1].get("word", "") if beat.get("words") else "")),
                start_sec=beat["start"],
                end_sec=beat["end"],
                cut_sec=beat["cut_sec"],
                mid_sec=beat["mid"],
                pop_sec=beat["cues"].get("c2", beat["mid"]),
                cues=beat["cues"],
                spoken_text=beat["text"],
                expected_keywords=beat.get("expected_keywords", []),
                transition_type=("whip_pan_up" if plan.component_type == "persistent_hub_chapter" else swiss_transitions[(idx - 1) % len(swiss_transitions)]),
                html_content=compiled["html_content"],
                gsap_script=compiled["gsap_script"],
            )
        )

    if _val_browser_ctx is not None:
        try:
            _val_browser_ctx.__exit__(None, None, None)
        except Exception:
            pass

    if scene_timings:
        print(f"[SwissArtist] Bespoke scene timings (s): {scene_timings}")

    kw_match = re.search(r'\bcomment\s+["\']?([A-Z]{3,12})["\']?', script_text or "", re.IGNORECASE)
    cta_kw = kw_match.group(1).upper() if kw_match else "STACK"
    if resource_items:
        _sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', (script_text or "").strip()) if s.strip()]
        _recap = " ".join(_sentences[:2])[:280] if _sentences else f"Covers {', '.join(i['name'] for i in resource_items[:3])}."
        _names_str = ", ".join(i["name"] for i in resource_items[:3])
        _first = resource_items[0]
        _common_qa = [
            {
                "q": "Is it really free?",
                "a": f"{_first['name']} is listed as {_first.get('free_or_paid', 'Free & Open Source')}" + (f" ({_first['license']} license)." if _first.get("license") else "."),
            },
            {
                "q": "Where do I download or access it?",
                "a": f"Official source: {_first.get('how_to_get') or _first.get('official_domain') or _first['url']}. All clickable links are in our channel profile bio.",
            },
            {
                "q": "Which platforms are supported?",
                "a": f"Supported platforms mentioned: {_first.get('platforms', 'Web / Cross-platform')} (tools covered: {_names_str}).",
            },
        ]
        resource_bundle = {
            "title": title or "Featured Free Stack",
            "keyword": cta_kw,
            "summary": "Verified tools and repositories mentioned in this Short.",
            "items": resource_items,
            "resource_knowledge": {
                "video_summary": _recap,
                "items": resource_items,
                "common_qa": _common_qa,
            },
        }
    else:
        resource_bundle = {}

    return BespokeStoryboard(
        title=title or "Swiss Studio Kinetic UI",
        theme_id="swiss_studio",
        render_style="swiss_studio",
        skin_pack=chosen_skin_pack,
        visual_world=chosen_visual_world,
        opening_grammar=scenes[0].visual_grammar if scenes else chosen_opener,
        opening_metaphor=prior_metaphors[0] if prior_metaphors else chosen_opener,
        watermark=resolved_watermark,
        resource_bundle=resource_bundle,
        gen_motion_report={
            "bespoke_count": bespoke_count,
            "attempted_count": bespoke_calls_made,
            "swiss_count": swiss_count,
            "emergency_fallback_count": emergency_fallback_count,
            "rejection_reasons": rejection_reasons[:10],
            "scene_timings": scene_timings,
        },
        scenes=scenes,
    )
