"""
Bespoke Word-Synced Motion Scene Generator (`worker/scene_artist.py`).
Acts as a Senior Motion Designer calling Gemini per sentence-locked beat to generate
5 genuinely distinct full-stage 1080x1920 compositions across 3 contrast surface modes:
- Light-primary themes: `primary`, `dramatic_dark`, `bold_accent`
- Dark-primary themes:  `primary`, `high_contrast_light`, `bold_accent`

Zero mid-sentence cuts, word-synced sub-beat cues (`c1..c4`), monotonic counters,
continuous inline SVG telemetry/circuit motion (`addPulseNodes`, `addDataFlowDash`,
`addBarGrow`, `addKineticTicker`), and persistent quote/CTA highlights.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, ValidationError

from config import get_fast_model, get_primary_model
from engine.themes import VisualTheme

CURRENT_YEAR = 2026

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
    headline: str = Field(..., max_length=90, description="Punchy 2-6 word editorial title")
    eyebrow: str = Field(..., max_length=45, description="Short uppercase category or metric eyebrow")
    visual_grammar: str = Field(..., description="Full-frame composition mode used for this scene")
    surface_mode: str = Field(default="primary", description="Act-break contrast mode: primary | dramatic_dark | high_contrast_light | bold_accent")
    start_keyword: str = Field(..., description="Verbatim opening phrase from aligned timestamps")
    end_keyword: str = Field(..., description="Verbatim closing phrase from aligned timestamps")
    start_sec: float = Field(default=0.0)
    end_sec: float = Field(default=5.0)
    cut_sec: float = Field(default=5.0)
    mid_sec: float = Field(default=2.5)
    pop_sec: float = Field(default=2.5)
    cues: Dict[str, float] = Field(default_factory=dict)
    spoken_text: str = Field(default="")
    expected_keywords: List[str] = Field(default_factory=list)
    transition_type: str = Field(default="whip_slide")
    html_content: str = Field(..., description="Full-stage inner HTML inside #scene-N")
    gsap_script: str = Field(..., description="GSAP animation lines for #scene-N")


class BespokeStoryboard(BaseModel):
    title: str = Field(..., max_length=120)
    theme_id: str
    watermark: str = Field(default="SoccerShit")
    scenes: List[BespokeScene] = Field(..., min_length=3, max_length=22)


class _SingleSceneGeminiPayload(BaseModel):
    eyebrow: str = Field(..., description="2-4 word uppercase eyebrow tag relevant to this exact beat")
    headline: str = Field(..., description="2-6 word punchy complete editorial headline (never a truncated sentence)")
    visual_concept: str = Field(..., description="Brief 1-line summary of the bespoke animated SVG metaphor depicted")
    stage_html: str = Field(
        ...,
        description=(
            "Complete full-stage HTML (width 100%, height 100%, display flex column justify-content space-between) "
            "with bespoke animated inline SVG visual geometry (neural/chip/gauge/bars/shield/etc.) cleanly filling 952x1440px. "
            "Counter elements MUST show starting `fromVal` (e.g. '0', '$0.00', '0%'), NEVER final `toVal`. Prefix ALL IDs/classes with scene_id."
        ),
    )
    gsap_script: str = Field(
        ...,
        description=(
            "Word-synced GSAP timeline lines using `tl`, `HFMotion`, `st`, `c1`, `c2`, `c3`, `c4`, `mid`, `en`. "
            "Progressive 4-beat reveals synchronized to c1->c2->c3->c4 plus continuous living SVG loops "
            "(`addPulseNodes`/`addDataFlowDash`/`addKineticTicker`). Never use global gsap.set/from/to/fromTo, `.add(fn)`, or `tl.selector()`."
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


def _is_sentence_terminal(word_str: str) -> bool:
    stripped = word_str.strip().rstrip("\"'”’)")
    return stripped.endswith((".", "!", "?"))


def _is_clause_terminal(word_str: str) -> bool:
    stripped = word_str.strip().rstrip("\"'”’)")
    return stripped.endswith((".", "!", "?", ";", "—", ":", ","))


def _split_long_sentence_at_clause(
    sent_words: List[Dict[str, Any]],
    max_sec: float = 6.5,
) -> List[List[Dict[str, Any]]]:
    """Split only oversized sentences exceeding `max_sec` strictly at punctuated clause breaks (`. ? ! ; — : ,`)."""
    if not sent_words:
        return []
    dur = sent_words[-1]["end"] - sent_words[0]["start"]
    if dur <= max_sec or len(sent_words) < 8:
        return [sent_words]

    midpoint_t = sent_words[0]["start"] + dur * 0.5
    best_idx: Optional[int] = None
    best_score = 9999.0

    for i in range(2, len(sent_words) - 3):
        w = sent_words[i]["word"]
        left_dur = sent_words[i]["end"] - sent_words[0]["start"]
        right_dur = sent_words[-1]["end"] - sent_words[i + 1]["start"]
        if left_dur < 2.2 or right_dur < 2.2:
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
    return [sent_words]


def _compute_beat_cues(buf: List[Dict[str, Any]], st: float, en: float, is_first: bool) -> Dict[str, float]:
    """
    Compute 4 strictly monotonic spoken word-anchored micro-beat cues (`c1`, `c2`, `c3`, `c4`)
    spaced ~1.0s-1.8s apart so visuals reveal progressively WITH spoken phrases (never early spoilers).
    """
    first_spoken = round(buf[0]["start"], 2)
    c1 = round(0.0 if is_first else first_spoken, 2)
    span = max(1.6, en - c1)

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

    c2 = _pick_salient_time(0.20, 0.45, 0.30, c1 + max(0.55, span * 0.22))
    c2 = min(c2, round(en - 1.35, 2)) if en - c1 > 2.2 else min(c2, round(c1 + span * 0.32, 2))
    c2 = round(max(c1 + 0.45, c2), 2)

    c3 = _pick_salient_time(0.48, 0.72, 0.60, c2 + max(0.55, span * 0.24))
    c3 = min(c3, round(en - 0.85, 2)) if en - c2 > 1.5 else min(c3, round(c2 + span * 0.30, 2))
    c3 = round(max(c2 + 0.45, c3), 2)

    c4 = _pick_salient_time(0.74, 0.94, 0.84, c3 + max(0.45, span * 0.20))
    c4 = round(min(max(c3 + 0.40, c4), max(c3 + 0.40, en - 0.38)), 2)

    return {"c1": c1, "c2": c2, "c3": c3, "c4": c4}


def segment_narration_into_beats(
    timestamps_data: Dict[str, Any],
    min_sec: float = 3.5,
    max_sec: float = 6.4,
) -> List[Dict[str, Any]]:
    """
    Strictly lock scene boundaries onto sentence terminals (`. ? !`), never cutting mid-sentence
    or mid-clause unless a single giant sentence exceeds `max_sec` (in which case it splits at `;` / `,`).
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

    # 1. Group words cleanly into raw sentences
    raw_sentences: List[List[Dict[str, Any]]] = []
    curr_sent: List[Dict[str, Any]] = []
    for w in words:
        curr_sent.append(w)
        if _is_sentence_terminal(w["word"]):
            raw_sentences.extend(_split_long_sentence_at_clause(curr_sent, max_sec=max_sec))
            curr_sent = []
    if curr_sent:
        raw_sentences.extend(_split_long_sentence_at_clause(curr_sent, max_sec=max_sec))

    # 2. Pack short adjacent sentences into crisp 3.5s - 6.2s scenes without breaking sentences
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

        # Give CTA outro its own dramatic spotlight when preceding scene already >= 2.8s
        if is_cta_outro and curr_dur >= 2.8:
            packed_groups.append(acc)
            acc = list(sent)
            continue

        if curr_dur < min_sec and combined_dur <= max_sec + 0.3:
            acc.extend(sent)
        elif combined_dur <= 5.6:
            acc.extend(sent)
        else:
            packed_groups.append(acc)
            acc = list(sent)

    if acc:
        if packed_groups and (acc[-1]["end"] - acc[0]["start"]) < 2.2:
            last_combined = acc[-1]["end"] - packed_groups[-1][0]["start"]
            acc_low = " ".join(w["word"] for w in acc).lower()
            if last_combined <= 6.8 and not any(k in acc_low for k in cta_tokens):
                packed_groups[-1].extend(acc)
            else:
                packed_groups.append(acc)
        else:
            packed_groups.append(acc)

    # 3. Build beat metadata anchored to exact first/last word timestamps + next sentence `cut_sec`
    beats: List[Dict[str, Any]] = []
    for idx, buf in enumerate(packed_groups):
        is_first = (idx == 0)
        is_last = (idx == len(packed_groups) - 1)

        beat_start = 0.0 if is_first else round(buf[0]["start"], 2)
        spoken_end = round(buf[-1]["end"], 2)
        beat_end = round(max(total_duration, spoken_end + 0.35), 2) if is_last else spoken_end
        cut_sec = beat_end if is_last else round(max(spoken_end, packed_groups[idx + 1][0]["start"]), 2)

        text = " ".join(x["word"] for x in buf)
        word_cues = [{"w": x["word"], "t": x["start"], "e": x["end"]} for x in buf]
        cues = _compute_beat_cues(buf, beat_start, beat_end, is_first)

        beats.append({
            "start": beat_start,
            "end": beat_end,
            "cut_sec": cut_sec,
            "mid": round(beat_start + 0.48 * max(0.8, beat_end - beat_start), 2),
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
    """
    Assign contrasting full-bleed surface modes:
    - For light themes: `primary` / `dramatic_dark` / `bold_accent`
    - For dark themes:  `primary` (obsidian/navy) / `high_contrast_light` (arctic paper) / `bold_accent` (cobalt/emerald)
    Guarantees pattern-interrupt contrast shifts across every video (never all-dark or all-light).
    """
    low = beat_text.lower()
    contrast_shift_mode = "high_contrast_light" if theme_is_dark else "dramatic_dark"

    is_quote_close = (layout_mode == "cinematic_quote_spotlight") or (beat_idx == total_beats)
    is_shock_or_contrast = any(k in low for k in (
        "vs", "closed", "hoard", "instead", "self-host", "cost", "cents", "1.41",
        "cheaper", "furious", "took over", "mistake", "crash", "lost", "secret",
        "626", "100%", "0%", "12.5"
    ))
    is_climax_payoff = any(k in low for k in (
        "$160", "6,000,000", "2,200", "1.1 trillion", "trillion", "trainium",
        "nitro", "$450", "empire", "compounded", "titan"
    ))

    if beat_idx == 1:
        desired = "primary"
    elif is_quote_close:
        desired = "bold_accent" if (prev_modes and prev_modes[-1] == contrast_shift_mode) else contrast_shift_mode
    elif is_shock_or_contrast:
        desired = contrast_shift_mode
    elif is_climax_payoff:
        desired = "bold_accent"
    else:
        cycle = ["primary", contrast_shift_mode, "bold_accent"]
        desired = cycle[(beat_idx - 1) % len(cycle)]

    # Never repeat the exact same mode back-to-back on contrast/accent acts, and NEVER > 2 consecutive same modes
    if prev_modes and prev_modes[-1] == desired:
        for alt in (contrast_shift_mode, "bold_accent", "primary"):
            if alt != prev_modes[-1]:
                desired = alt
                break

    return desired


def _select_layout_schedule(beats: List[Dict[str, Any]]) -> List[str]:
    """Assign 1 of 5 distinct full-stage compositions per beat with zero back-to-back repeats."""
    chosen: List[str] = []
    n = len(beats)
    for i, b in enumerate(beats):
        low = b["text"].lower()
        prev = chosen[-1] if chosen else None

        if i == n - 1 and prev != "cinematic_quote_spotlight":
            pick = "cinematic_quote_spotlight"
        elif any(k in low for k in ("tokens", "speed", "faster", "compounded", "percent", "%", "cost", "$1.41", "$0.19", "curve", "benchmark", "growth", "$450")) and prev != "kinetic_data_canvas":
            pick = "kinetic_data_canvas"
        elif any(k in low for k in ("vs", "instead", "while", "yet ", "compared", "100%", "0%", "closed", "open", "super yacht", "cherry coke")) and prev != "split_screen_clash":
            pick = "split_screen_clash"
        elif any(k in low for k in ("chip", "nitro", "trainium", "hardware", "download", "626", "1958", "1965", "certificate", "house", "textile", "12.5")) and prev != "editorial_artifact_stage":
            pick = "editorial_artifact_stage"
        elif any(k in low for k in ("1.1", "trillion", "$160", "billion", "2,200", "ergo", "model")) and prev != "full_bleed_monument":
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
    layout_mode: str = "full_bleed_monument",
) -> None:
    headline = payload.headline.strip()
    words = [w for w in re.split(r"\s+", headline) if w]
    if len(words) < 2 or len(words) > 7:
        raise ValueError(f"Headline '{headline}' must be 2-7 punchy words (got {len(words)}).")

    last_word = re.sub(r"[^a-zA-Z0-9]+", "", words[-1]).lower()
    if last_word in DANGLING_HEADLINE_WORDS or headline.endswith((",", "-", "—", ":")):
        raise ValueError(f"Headline '{headline}' ends in dangling word '{words[-1]}'.")

    # Anti-duplication check against prior scene headlines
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
    spoken_low = beat.get("text", "").lower()

    if "<script" in combined_low or "javascript:" in combined_low:
        raise ValueError("Generated HTML must not contain <script> tags or javascript: handlers.")

    for bad in BANNED_PLACEHOLDERS:
        if bad in combined_low:
            raise ValueError(f"Generated scene contains banned placeholder string: '{bad}'.")

    # Reject hallucinated outdated years (e.g. 2023/2024) not in narration
    for old_yr in ("2022", "2023", "2024"):
        if old_yr in combined_low and old_yr not in spoken_low:
            raise ValueError(
                f"Hallucinated stale year '{old_yr}' in scene text; current year is {CURRENT_YEAR}."
            )

    if len(payload.stage_html.strip()) < 180:
        raise ValueError("stage_html is too short to form a complete bespoke composition.")

    # Require inline SVG telemetry/illustration on all non-quote scenes (prevents bare dark number voids)
    if layout_mode != "cinematic_quote_spotlight" and "<svg" not in combined_low:
        raise ValueError(
            f"Scene '{sid}' ({layout_mode}) MUST contain an animated bespoke inline <svg> graphic (never a bare number inside an empty box)."
        )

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

    # Strict GSAP rules
    js = payload.gsap_script
    js_low = js.lower()
    if "tl." not in js_low and "hfmotion." not in js_low:
        raise ValueError("gsap_script must animate via `tl.` or `HFMotion.`")
    if re.search(r"\bgsap\.(set|from|to|fromTo)\s*\(", js):
        raise ValueError(
            "gsap_script must NEVER call global gsap.set/from/to/fromTo(...) — always schedule animations on `tl`."
        )
    if re.search(r"\.add\s*\(\s*(?:function|\()", js) or ".call(" in js:
        raise ValueError(
            "gsap_script must NEVER nest tweens or HFMotion inside `.add(function(){...})` or `.call(...)` — call `HFMotion.*(tl, ...)` directly!"
        )
    if "tl.selector(" in js:
        raise ValueError("gsap_script must NEVER call `tl.selector(...)`.")
    if re.search(r"\{\s*[^}]*\b(width|height|top|left)\s*:", js):
        raise ValueError("gsap_script must animate GPU-only properties (no width/height/top/left).")

    # Enforce multi-beat cue synchronization (`c2`/`c3`/`c4` progressive motion)
    has_progressive_cues = any(tok in js for tok in ("c2", "c3", "c4", "mid"))
    if not has_progressive_cues:
        raise ValueError("gsap_script must progressively animate elements at sub-beat cues (`c2`, `c3`, `c4`).")

    has_living_motion = any(
        fn in js
        for fn in (
            "addPulseNodes",
            "addDataFlowDash",
            "addKineticTicker",
            "addBarGrow",
            "addHeroFloat",
            "addDrawSVGLine",
            "addWordSpotlight",
            "addBeatPunch",
            "addRadarPulse",
        )
    )
    if not has_living_motion:
        raise ValueError(
            "gsap_script must use at least one continuous/kinetic HFMotion helper (`addPulseNodes`, `addDataFlowDash`, `addBarGrow`, `addDrawSVGLine`, `addWordSpotlight`, etc.)."
        )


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
    Guarantee continuous camera push (1.0 -> 1.075, y: 12 -> -12), crisp entry, and word-synced sub-beat motion.
    """
    return f"""
    HFMotion.addCameraPush(tl, "#{sid}-camera", st, en, 1.075);
    tl.fromTo("#{{sid}}-camera", {{ autoAlpha: 0, y: 20 }}, {{ autoAlpha: 1, y: 0, duration: 0.22, ease: "power3.out" }}, st);
    try {{
{raw_gsap.strip()}
    }} catch (sceneAnimErr) {{
      console.warn("[SceneAnimWarning:{sid}]", sceneAnimErr);
    }}
""".replace("{sid}", sid)


_LAYOUT_SPECS = {
    "full_bleed_monument": (
        "FULL-BLEED MONUMENT WITH BESPOKE ANIMATED SVG VISUAL (NO bare number floating alone!).\n"
        "- Top (`c1`): `.category-pill` + crisp 2-6 word `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 18px;`): "
        "Include an animated bespoke inline `<svg viewBox='0 0 840 340'>` technical diagram (e.g., neural cluster nodes + signal traces with classes `{sid}-node` and `{sid}-flow`, pulsing silicon chip traces, or concentric power rings) paired directly above/with an oversized hero metric (`110px-160px`, `id='{sid}-stat'`, initially set to `fromVal` e.g. `0` and counted monotonically at `c2`!). Underline bar goes cleanly BELOW text.\n"
        "- Bottom (`c4`): Full-width high-contrast takeaway banner (`width: 100%; background: var(--accent-primary); color: #fff; border-radius: 20px; padding: 22px 30px;`) revealed with recoil at `c4`!"
    ),
    "split_screen_clash": (
        "FULL-BLEED 50/50 VERTICAL SPLIT CLASH.\n"
        "- Top zone (`c1`): `.category-pill` + `.headline-main`.\n"
        "- Main area (`flex: 1; display: flex; flex-direction: column; justify-content: space-between; gap: 14px; margin: 14px 0;` — NO negative margins!):\n"
        "  * Top Panel (`class='{sid}-panel-top'`, revealed at `c2`): Elevated surface card (`background: var(--card-bg); border: 2px solid var(--card-border); border-radius: 24px; padding: 28px;`) showing Subject A + bold metric (`id='{sid}-stat-a'`) + animated custom inline `<svg>` icon/gauge/lock + GPU progress bar (`scaleX`).\n"
        "  * Center Divider Pill (`class='{sid}-vs'`, popped at `c3`): Vibrant `VS` or `→` badge (`align-self: center;`).\n"
        "  * Bottom Panel (`class='{sid}-panel-bottom'`, hidden `autoAlpha: 0` before `c3`, slamming in right on `c3`!): Contrasting panel showing Subject B + metric (`id='{sid}-stat-b'`) + contrasting animated SVG & bar.\n"
        "- Footer strip (`c4`): Punchy 1-line bottom conclusion pill revealed at `c4`."
    ),
    "editorial_artifact_stage": (
        "BESPOKE ILLUSTRATED HARDWARE / DOCUMENT ARTIFACT STAGE.\n"
        "- Top (`c1`): `.category-pill` + `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; align-items: center; justify-content: center;`): A richly illustrated physical object or schematic rendered cleanly in HTML + multi-path custom `<svg>` (e.g., glowing AWS silicon processor/chip die with `{sid}-flow` trace buses & `{sid}-node` cores, 626 GB weight package download card with GPU progress fill bar, vintage stock certificate, or hardware rack module) on an elevated card with depth shadow — NEVER an empty frame!\n"
        "- Bottom (`c3`/`c4`): Full-width spec strip with stamp/badge impact at `c3` and bottom KPI readout at `c4`."
    ),
    "kinetic_data_canvas": (
        "FULL-WIDTH KINETIC DATA CANVAS (live racing chart / gauges + flowing traces).\n"
        "- Top (`c1`): `.category-pill` + `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 20px;`): Full-width SVG chart or horizontal GPU bar comparison (`viewBox='0 0 880 420'`, thick animated spline/path via `HFMotion.addDrawSVGLine` OR side-by-side bars via `HFMotion.addBarGrow` at `c2` & `c3` + pulsing endpoints `{sid}-node` + flowing dashed grid `{sid}-flow`).\n"
        "- Bottom (`c4`): High-contrast readout bar (`width: 100%; display: flex; justify-content: space-between; align-items: center; padding: 24px 32px; background: var(--card-bg); border-radius: 22px; border: 2px solid var(--card-border);`) with metric counter `id='{sid}-odometer'` counting monotonically from `fromVal` at `c2`/`c3` + delta badge punching in at `c4`."
    ),
    "cinematic_quote_spotlight": (
        "CINEMATIC EDITORIAL QUOTE & CLOSING CTA SPOTLIGHT.\n"
        "- Top (`c1`): `.category-pill` + crisp `.headline-main`.\n"
        "- Center (`flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 24px; padding: 20px;`): Large quotation glyph (`font-size: 120px; line-height: 0.6; color: var(--accent-primary);`) + thesis quote broken into 3-4 progressive `<span>` phrases (`id='{sid}-q-0'`, `id='{sid}-q-1'`, `id='{sid}-q-2'`, `id='{sid}-q-3'`, initially `opacity: 0.40`). Animate via `HFMotion.addWordSpotlight(tl, '#{sid}-q', [{time: c1 + 0.15}, {time: c2, accent: true}, {time: c3}, {time: c4, accent: true}], st)` — illuminated phrases MUST STAY lit at opacity 1 through `en` (never revert to white/dim)!\n"
        "- Bottom (`c4`): If narration asks viewers to comment/subscribe/drop thoughts, render an interactive bottom CTA bar (`💬 Comment Your Take` pill + pulsing `SUBSCRIBE` button punched in at `c4` with `addBeatPunch`); otherwise render a sleek editorial rule + source tag."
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
    cues = beat.get("cues", {})
    c1 = cues.get("c1", beat["start"])
    c2 = cues.get("c2", beat["start"] + 0.30 * (beat["end"] - beat["start"]))
    c3 = cues.get("c3", beat["start"] + 0.58 * (beat["end"] - beat["start"]))
    c4 = cues.get("c4", max(c3 + 0.35, beat["end"] - 0.85))
    word_cues = beat.get("words", [])

    system_prompt = (
        f"You are an elite YouTube Shorts Motion Art Director (Vox / Johnny Harris / MagnatesMedia level). Current year: {CURRENT_YEAR}.\n"
        "You build CONTINUOUSLY LIVING, WORD-SYNCED MOTION GRAPHICS — NEVER static 6-second slides, NEVER empty boxes with floating single numbers, NEVER outdated years like 2024.\n"
        "Strict non-negotiable rules:\n"
        "1. PROGRESSIVE WORD-SYNCED REVEALS (`c1`, `c2`, `c3`, `c4`): Something meaningful MUST animate every 1.2s-1.6s synced to spoken cues (`c1` enters scene/eyebrow/headline/SVG prop; hide secondary reveal groups with `autoAlpha: 0` before their spoken cue `c2`/`c3`/`c4` so stats/punchlines NEVER spoil early!).\n"
        "2. CONTINUOUS LIVING MOTION (`st` -> `en`): Every scene MUST run at least one continuous ambient SVG loop across `[st, en]` (`HFMotion.addDataFlowDash(tl, '.{sid}-flow', st, en)` and/or `HFMotion.addPulseNodes(tl, '.{sid}-node', st, en)` / `HFMotion.addKineticTicker(tl, ...)`), PLUS `HFMotion.addBeatPunch(tl, ...)` or `HFMotion.addBarGrow(tl, ...)` on key numbers.\n"
        "3. MONOTONIC COUNTERS ONLY (ZERO BACKWARDS SNAPS): Whenever animating any number with `HFMotion.addNumericCounter`, use canonical signature:\n"
        "   `HFMotion.addNumericCounter(tl, '#id', 0, targetVal, c2, 0.85, { prefix: '$', suffix: '', decimals: 2, sceneStart: st })`\n"
        "   and set the HTML element's initial text strictly to `fromVal` (e.g. `0`, `$0.00`, `0%`, `0.0T`) — NEVER initialize it with `toVal`!\n"
        "4. COLOR CONTRAST DISCIPLINE: Use the active `surface_mode` palette cleanly (`var(--canvas-bg)`, `var(--card-bg)`, `var(--ink-primary)`, `var(--accent-primary)`). Never draw black cards on a black canvas or enclose the entire 952x1440 stage inside one giant dark outer border.\n"
        "5. EXACT NUMERIC FIDELITY & YEAR: Keep exact spoken values (`12.5 cents` = `12.5¢`, `1.1 trillion` = `1.1T`, `2,200`, `$1.41`, `$0.19`, `626 GB`, `100%`, `0%`). Current year is 2026.\n"
        "6. TIMELINE-BOUND GPU-ONLY GSAP: Animate ONLY `x`, `y`, `scale`, `scaleX`, `scaleY`, `rotation`, `clipPath`, `strokeDashoffset`, `autoAlpha` directly on `tl` / `HFMotion`. NEVER call global `gsap.*`, `.add(function(){...})`, `.call(...)`, or `tl.selector(...)`. Prefix ALL custom IDs/classes with `" + sid + "-`.\n"
        "7. EXACT 1-SHOT `gsap_script` PATTERN (follow this exact style using `tl.set(..., st)`, `tl.fromTo(..., c1/c2/c3/c4)`, and direct `HFMotion.*` calls!):\n"
        "   HFMotion.addDataFlowDash(tl, '." + sid + "-flow', st, en);\n"
        "   HFMotion.addPulseNodes(tl, '." + sid + "-node', st, en);\n"
        "   tl.set('." + sid + "-hero, ." + sid + "-sub, ." + sid + "-footer', { autoAlpha: 0 }, st);\n"
        "   tl.fromTo('." + sid + "-pill, ." + sid + "-head', { y: -18, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.25 }, c1);\n"
        "   tl.fromTo('." + sid + "-hero', { scale: 0.9, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.30 }, c2);\n"
        "   HFMotion.addNumericCounter(tl, '#" + sid + "-stat', 0, 100, c2, 0.80, { suffix: '%', sceneStart: st });\n"
        "   tl.fromTo('." + sid + "-sub', { y: 24, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.28 }, c3);\n"
        "   tl.fromTo('." + sid + "-footer', { y: 20, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.28 }, c4);\n"
        "8. Return ONLY raw valid JSON matching the schema."
    )

    prior_txt = json.dumps(prior_scenes, indent=2) if prior_scenes else "[]"
    word_cues_txt = json.dumps(word_cues[:40])
    repair_txt = f"\nQA ISSUES TO FIX IMMEDIATELY:\n{qa_feedback}\n" if qa_feedback else ""

    user_prompt = (
        f"Direct Scene {beat_idx}/{total_beats} (`{sid}`)\n"
        f"Theme: {theme.name} ({theme.id}) | Surface Mode: `{surface_mode}` | Current Year: {CURRENT_YEAR}\n"
        f"Palette for `{surface_mode}`: bg={c.canvas_bg}, card={c.card_bg}, ink={c.ink_primary}, muted={c.ink_secondary}, accent1={c.accent_primary}, accent2={c.accent_secondary}, highlight={c.accent_highlight}\n"
        f"MANDATORY LAYOUT MODE: `{layout_mode}`\n"
        f"{layout_guide}\n\n"
        f"PRE-BOUND TIMING VARIABLES AVAILABLE IN `gsap_script`:\n"
        f"`st={beat['start']:.2f}`, `c1={c1:.2f}`, `c2={c2:.2f}`, `c3={c3:.2f}`, `c4={c4:.2f}`, `mid={beat['mid']:.2f}`, `en={beat['end']:.2f}`\n\n"
        f"EXACT SPOKEN BEAT:\n\"{beat['text']}\"\n\n"
        f"WORD-LEVEL TIMESTAMP CUES (sync animations to when each phrase is actually spoken!):\n{word_cues_txt}\n\n"
        f"KEY ENTITIES & NUMBERS TO VISUALIZE:\n{json.dumps(beat.get('expected_keywords', []))}\n\n"
        f"PRIOR SCENES (DO NOT DUPLICATE HEADLINES OR METAPHORS):\n{prior_txt}\n\n"
        f"FULL SCRIPT CONTEXT:\n{full_script}\n"
        f"{repair_txt}\n"
        "Checklist before outputting:\n"
        f"- `stage_html` root fills `width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: space-between; box-sizing: border-box;`.\n"
        "- Include rich animated inline `<svg>` geometry matched to the topic + counter elements initialized to `0`/`fromVal`.\n"
        "- Schedule animations progressively at `st`/`c1`, `c2`, `c3`, and `c4` so visuals never spoil early or freeze mid-scene.\n"
        "- Include `HFMotion.addPulseNodes` and/or `HFMotion.addDataFlowDash` across `st -> en` so telemetry/traces keep moving every single frame."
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
    layout_mode: str = "full_bleed_monument",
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
    max_attempts_per_model = 3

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
                _validate_generated_scene(sid, parsed, beat, prior_headlines, layout_mode=layout_mode)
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
    st = float(scene_dict.get("start_sec", 0.0))
    en = float(scene_dict.get("end_sec", 5.0))
    mid = float(scene_dict.get("mid_sec", (st + en) / 2.0))
    cues = scene_dict.get("cues") or {
        "c1": st,
        "c2": round(st + 0.30 * (en - st), 2),
        "c3": round(st + 0.58 * (en - st), 2),
        "c4": round(max(st + 0.70 * (en - st), en - 0.85), 2),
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
    repaired["headline"] = payload.headline.strip()
    repaired["cues"] = cues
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

    beats = segment_narration_into_beats(timestamps_data, min_sec=3.5, max_sec=6.4)
    layout_schedule = _select_layout_schedule(beats)
    model_candidates = [get_primary_model(), "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", get_fast_model()]

    scenes: List[BespokeScene] = []
    prior_scenes_summary: List[Dict[str, str]] = []
    prior_headlines: List[str] = []
    prev_surface_modes: List[str] = []
    theme_is_dark = bool(theme.colors.is_dark)

    for idx, (beat, layout_mode) in enumerate(zip(beats, layout_schedule), start=1):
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
            f"{beat['start']:.2f}s->{beat['end']:.2f}s cut@{beat['cut_sec']:.2f}s)..."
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
                cut_sec=beat["cut_sec"],
                mid_sec=beat["mid"],
                pop_sec=beat["cues"].get("c2", beat["mid"]),
                cues=beat["cues"],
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
