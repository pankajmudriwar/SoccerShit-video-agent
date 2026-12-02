"""
Bespoke Scene Generator (`worker/scene_artist.py`).
Acts as a Senior Motion Designer calling Gemini per beat to generate custom,
topic-matched 3-zone vertical HTML + inline SVG + GSAP choreography.

Zero hardcoded placeholder templates. If Gemini fails after retries + backoff,
raises a detailed RuntimeError so the job fails loudly with full diagnostics.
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

# 6 distinct GPU-accelerated scene transitions (never repeat consecutively)
TRANSITION_TYPES = [
    "whip_slide",
    "clip_wipe",
    "zoom_portal",
    "card_toss",
    "split_curtain",
    "snap_pop",
]

# 8 distinct visual grammar archetypes (never repeat consecutively)
VISUAL_GRAMMARS = [
    "kinetic_stat_monument",
    "compounding_curve_svg",
    "split_era_comparison",
    "illustrated_artifact_card",
    "timeline_milestone_strip",
    "portfolio_emblem_grid",
    "stylized_editorial_quote",
    "newspaper_headline_clipping",
]

# Dangling words that indicate a truncated transcript fragment rather than a real editorial headline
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
    visual_grammar: str = Field(..., description="Visual layout grammar used for this scene")
    start_keyword: str = Field(..., description="Verbatim opening phrase from Whisper")
    end_keyword: str = Field(..., description="Verbatim closing phrase from Whisper")
    start_sec: float = Field(default=0.0)
    end_sec: float = Field(default=5.0)
    mid_sec: float = Field(default=2.5)
    spoken_text: str = Field(default="")
    expected_keywords: List[str] = Field(default_factory=list)
    transition_type: str = Field(default="whip_slide")
    html_content: str = Field(..., description="Full 3-zone inner HTML inside #scene-N")
    gsap_script: str = Field(..., description="GSAP animation lines for #scene-N")


class BespokeStoryboard(BaseModel):
    title: str = Field(..., max_length=120)
    theme_id: str
    watermark: str = Field(default="SoccerShit")
    scenes: List[BespokeScene] = Field(..., min_length=3, max_length=16)


class _SingleSceneGeminiPayload(BaseModel):
    eyebrow: str = Field(..., description="2-4 word uppercase eyebrow tag relevant to this exact beat")
    headline: str = Field(..., description="2-5 word punchy rewritten headline (never truncated sentence fragment)")
    hero_html: str = Field(
        ...,
        description="Rich Zone 2 hero HTML + custom inline SVG (min-height 520px, width 100%) using theme CSS vars and prefixing all IDs/classes with the scene ID",
    )
    context_html: str = Field(
        ...,
        description="Zone 3 lower synced context strip HTML (220-280px tall, e.g. 2-column stat pills or timeline bar) positioned cleanly above captions",
    )
    gsap_script: str = Field(
        ...,
        description="GSAP animation code using tl, HFMotion, st, mid, en. Must animate entrance at st+0.08 AND lower Zone 3 reveal at mid. GPU properties only.",
    )


def extract_expected_keywords(spoken_text: str) -> List[str]:
    """Extract distinctive numbers, dollar figures, years, and salient entities from a beat."""
    keywords: List[str] = []
    # 1. Currency / percentages / numbers / years
    for m in re.findall(r"\$?\d[\d,\.]*%?", spoken_text):
        tok = m.strip(".,!?;:")
        if tok and tok not in keywords:
            keywords.append(tok)
    # 2. Capitalized / proper words & long content nouns
    for raw in re.findall(r"[A-Za-z0-9'-]+", spoken_text):
        clean = raw.strip("'-")
        low = clean.lower()
        if len(clean) >= 4 and low not in STOPWORDS and low not in DANGLING_HEADLINE_WORDS:
            if clean[0].isupper() or len(clean) >= 6:
                if clean not in keywords:
                    keywords.append(clean)
    return keywords[:12]


def segment_narration_into_beats(
    timestamps_data: Dict[str, Any],
    min_sec: float = 4.5,
    max_sec: float = 7.5,
) -> List[Dict[str, Any]]:
    """
    Split Whisper word timestamps into tightly paced 4.5s - 7.5s beats.
    Never produces 12-second frozen holds.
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

    total_duration = round(float(timestamps_data.get("duration") or (words[-1]["end"] if words else 45.0)), 2)

    if not words:
        raise ValueError("timestamps_data contains zero aligned words; cannot direct scenes.")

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
        # Avoid creating a tiny <2.5s tail beat at the very end
        if remaining >= 2.8:
            if elapsed >= min_sec and is_sentence_end:
                should_split = True
            elif elapsed >= 5.8 and is_clause_break:
                should_split = True
            elif elapsed >= max_sec:
                should_split = True

        if should_split:
            beat_end = round(w["end"] + 0.06, 2)
            if i + 1 < len(words) and words[i + 1]["start"] > w["end"]:
                beat_end = round((w["end"] + words[i + 1]["start"]) / 2.0, 2)
            text = " ".join(x["word"] for x in buf)
            beats.append({
                "start": round(beat_start, 2),
                "end": beat_end,
                "mid": round((beat_start + beat_end) / 2.0, 2),
                "text": text,
                "start_kw": " ".join(x["word"] for x in buf[:3]),
                "end_kw": " ".join(x["word"] for x in buf[-3:]),
                "expected_keywords": extract_expected_keywords(text),
            })
            buf = []

    if buf:
        beat_end = round(max(total_duration, buf[-1]["end"] + 0.35), 2)
        text = " ".join(x["word"] for x in buf)
        beats.append({
            "start": round(beat_start, 2),
            "end": beat_end,
            "mid": round((beat_start + beat_end) / 2.0, 2),
            "text": text,
            "start_kw": " ".join(x["word"] for x in buf[:3]),
            "end_kw": " ".join(x["word"] for x in buf[-3:]),
            "expected_keywords": extract_expected_keywords(text),
        })

    return beats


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


def _validate_generated_scene(
    sid: str,
    payload: _SingleSceneGeminiPayload,
    beat: Dict[str, Any],
) -> None:
    """Validate script relevance, headline completeness, 3-zone structure, and GPU-safe GSAP."""
    headline = payload.headline.strip()
    words = [w for w in re.split(r"\s+", headline) if w]
    if len(words) < 2 or len(words) > 7:
        raise ValueError(f"Headline '{headline}' must be 2-7 punchy words (got {len(words)}).")

    last_word = re.sub(r"[^a-zA-Z0-9]+", "", words[-1]).lower()
    if last_word in DANGLING_HEADLINE_WORDS or headline.endswith((",", "-", "—", ":")):
        raise ValueError(f"Headline '{headline}' is a truncated/dangling fragment ending in '{words[-1]}'.")

    combined_html = f"{payload.eyebrow} {headline} {payload.hero_html} {payload.context_html}"
    combined_low = combined_html.lower()

    if "<script" in combined_low or "javascript:" in combined_low:
        raise ValueError("Generated HTML must not contain <script> tags or javascript: handlers.")

    for bad in BANNED_PLACEHOLDERS:
        if bad in combined_low:
            raise ValueError(f"Generated scene contains banned placeholder string: '{bad}'.")

    if len(payload.hero_html.strip()) < 100:
        raise ValueError("hero_html is too short to form a 540px+ visual centerpiece.")
    if len(payload.context_html.strip()) < 60:
        raise ValueError("context_html is too short to form a 220px+ lower synced strip.")

    # Topic relevance check: require at least one expected keyword/number/entity from the beat
    expected = beat.get("expected_keywords") or []
    if expected:
        plain_text = re.sub(r"<[^>]+>", " ", combined_html).lower()
        matched = False
        for kw in expected:
            norm_kw = kw.lower().strip("$%,.")
            if len(norm_kw) >= 2 and norm_kw in plain_text:
                matched = True
                break
        if not matched:
            raise ValueError(
                f"Scene '{sid}' lacks script-specific relevance. Expected one of {expected[:6]} in scene HTML."
            )

    # Ensure GSAP uses timeline + entrance/mid cues and GPU-safe properties
    js_low = payload.gsap_script.lower()
    if "tl." not in js_low and "hfmotion." not in js_low:
        raise ValueError("gsap_script must animate via `tl.` or `HFMotion.`")
    if re.search(r"\{\s*[^}]*\b(width|height|top|left)\s*:", payload.gsap_script):
        raise ValueError("gsap_script must animate GPU-only properties (no width/height/top/left).")


def _wrap_3zone_html(sid: str, payload: _SingleSceneGeminiPayload) -> str:
    """Assemble deterministic 3-zone vertical layout wrapping Gemini's bespoke HTML/SVG."""
    return f"""
        <div id="{sid}-header" class="scene-zone-header">
          <div class="category-pill"><span class="pulse-dot"></span> {html.escape(payload.eyebrow.strip())}</div>
          <div class="headline-main">{html.escape(payload.headline.strip())}</div>
        </div>
        <div id="{sid}-hero" class="scene-zone-hero">
{payload.hero_html.strip()}
        </div>
        <div id="{sid}-context" class="scene-zone-context">
{payload.context_html.strip()}
        </div>"""


def _wrap_gsap_safety(sid: str, raw_gsap: str) -> str:
    """Ensure Zone 1 header, Zone 2 hero, and Zone 3 context always animate cleanly with full vertical presence."""
    return f"""
    tl.fromTo("#{sid}-header", {{ y: 24, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.34, ease: "power3.out" }}, st + 0.04);
    tl.fromTo("#{sid}-hero", {{ y: 28, autoAlpha: 0, scale: 0.96 }}, {{ y: 0, autoAlpha: 1, scale: 1, duration: 0.42, ease: "power3.out" }}, st + 0.12);
    HFMotion.addHeroFloat(tl, "#{sid}-hero", st + 0.45, Math.max(st + 0.65, en - 0.30), 6, 2.5);
    tl.fromTo("#{sid}-context", {{ y: 26, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.38, ease: "power3.out" }}, st + 0.22);
    tl.to("#{sid}-context", {{ scale: 1.015, duration: 0.26, yoyo: true, repeat: 1, ease: "power2.inOut" }}, Math.min(mid, Math.max(st + 0.6, en - 0.7)));
    try {{
{raw_gsap.strip()}
    }} catch (sceneAnimErr) {{
      console.warn("[SceneAnimWarning:{sid}]", sceneAnimErr);
    }}
"""


def _build_scene_prompt(
    sid: str,
    beat_idx: int,
    total_beats: int,
    beat: Dict[str, Any],
    grammar: str,
    theme: VisualTheme,
    full_script: str,
    qa_feedback: Optional[str] = None,
) -> Tuple[str, str]:
    c = theme.colors
    system_prompt = (
        "You are a World-Class Senior Motion Graphics Designer & Visual Storyteller for 9:16 vertical short-form video.\n"
        "You design bespoke, custom-illustrated HTML + inline SVG + GSAP scenes tailored to the EXACT spoken words, numbers, and entities.\n"
        "Strict rules:\n"
        "1. NEVER use generic tech/AI placeholders or raw sliced transcript sentences for headlines.\n"
        "2. Rewrite the beat's core idea into a punchy 2-5 word complete headline (no dangling words like BUT, THE, FROM, TO).\n"
        "3. Every scene uses a mandatory 3-ZONE VERTICAL ARCHITECTURE filling the 1080x1920 safe stage (y=140px to 1580px):\n"
        "   - Zone 1 (.scene-zone-header): supplied from your `eyebrow` and `headline`.\n"
        "   - Zone 2 (`hero_html`): A LARGE 520px-680px tall visual centerpiece (`width: 100%`) with custom inline SVG artwork, diagrams, charts, cards, timelines, or giant stat monuments directly depicting the spoken facts/numbers.\n"
        "   - Zone 3 (`context_html`): A 220px-280px lower synced context strip (`width: 100%`) positioned cleanly above captions (e.g., 2-column comparison pills, timeline bar, or secondary proof stat cards).\n"
        "4. Use theme CSS variables: var(--card-bg), var(--card-border), var(--ink-primary), var(--ink-secondary), var(--accent-primary), var(--accent-secondary), var(--accent-highlight), var(--font-display), var(--font-body), var(--font-mono).\n"
        "5. Prefix ALL custom element IDs and CSS classes with `" + sid + "-`.\n"
        "6. In `gsap_script`, ONLY animate GPU properties (`x`, `y`, `scale`, `rotation`, `clipPath`, `strokeDashoffset`, `autoAlpha`). NEVER animate `width`, `height`, `top`, or `left`. Enter Zone 2 & Zone 3 cards between `st + 0.08` and `st + 0.50` so all 3 zones are visible by `mid`, and trigger a highlight pulse, SVG stroke draw, or metric emphasis at `mid` (NEVER hide Zone 3 cards with `autoAlpha: 0` up to `mid`).\n"
        "7. Return ONLY valid JSON matching the schema."
    )

    repair_block = f"\nPREVIOUS QA ISSUES TO FIX IMMEDIATELY:\n{qa_feedback}\n" if qa_feedback else ""

    user_prompt = (
        f"Design Scene {beat_idx}/{total_beats} (`{sid}`)\n"
        f"Active Visual World: {theme.name} ({theme.id}) — {theme.description}\n"
        f"Theme Colors: bg={c.canvas_bg}, card={c.card_bg}, ink={c.ink_primary}, accent1={c.accent_primary}, accent2={c.accent_secondary}, highlight={c.accent_highlight}\n"
        f"Assigned Visual Grammar (do NOT repeat other layouts): `{grammar}`\n"
        f"Timing variables available in GSAP scope: `st={beat['start']:.2f}`, `mid={beat['mid']:.2f}`, `en={beat['end']:.2f}`\n\n"
        f"EXACT SPOKEN BEAT NARRATION:\n\"{beat['text']}\"\n\n"
        f"KEY ENTITIES / NUMBERS YOU MUST VISUALLY FEATURE:\n{json.dumps(beat.get('expected_keywords', []))}\n\n"
        f"FULL VIDEO CONTEXT (for continuity only):\n{full_script}\n"
        f"{repair_block}\n"
        "Requirements:\n"
        "- `hero_html`: Must be a single full-width `.studio-card` (`width: 100%; min-height: 540px; background: var(--card-bg); border: 2px solid var(--card-border); border-radius: 28px; padding: 36px; box-sizing: border-box;`) containing rich custom inline `<svg>` artwork (viewBox='0 0 760 320', width='100%', generous >=32px vertical spacing between SVG text lines) + big typography directly illustrating the beat's exact numbers/events.\n"
        "- `context_html`: Must be a full-width 2-column grid (`width: 100%; min-height: 220px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px;`) of two `.studio-card` stat/fact boxes (`background: var(--card-bg); border: 2px solid var(--card-border); border-radius: 24px; padding: 24px;`) that visually fill the lower third above captions.\n"
        "- Ensure zero text overflow and zero tiny SVG icons without surrounding cards."
    )
    return system_prompt, user_prompt


def _call_gemini_for_scene(
    client: Any,
    model_candidates: List[str],
    system_prompt: str,
    user_prompt: str,
    sid: str,
    beat: Dict[str, Any],
    preferred_model_box: Dict[str, Optional[str]],
) -> _SingleSceneGeminiPayload:
    """Call Gemini with 2 retries + exponential backoff across model candidates; never falls back to fake content."""
    schema_dict = _SingleSceneGeminiPayload.model_json_schema()
    gemini_schema = _simplify_schema(schema_dict)

    # Prioritize last known healthy model first to prevent repeated 30s timeouts across scenes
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
                    f"Return valid JSON strictly matching schema:\n{json.dumps(schema_dict)}"
                )
            try:
                raw_text = ""
                # Try Interactions API first, fall back to models.generate_content if needed
                try:
                    interaction = client.interactions.create(
                        model=candidate,
                        system_instruction=system_prompt,
                        input=prompt_to_send,
                        response_format=gemini_schema,
                        timeout=28.0,
                    )
                    raw_text = _strip_json_fences(interaction.output_text or "")
                except Exception as inter_exc:
                    # Try standard generate_content with explicit JSON instruction if Interactions failed on schema/endpoint
                    inter_str = str(inter_exc)
                    if "404" in inter_str or "NOT_FOUND" in inter_str:
                        raise
                    resp = client.models.generate_content(
                        model=candidate,
                        contents=f"{system_prompt}\n\n{prompt_to_send}\n\nRespond with ONLY raw valid JSON matching keys: eyebrow, headline, hero_html, context_html, gsap_script.",
                    )
                    raw_text = _strip_json_fences(resp.text or "")

                parsed = _SingleSceneGeminiPayload.model_validate_json(raw_text)
                _validate_generated_scene(sid, parsed, beat)
                preferred_model_box["healthy"] = candidate
                return parsed

            except (ValidationError, ValueError, json.JSONDecodeError) as val_err:
                msg = f"[{candidate} attempt {attempt + 1}] Validation/JSON error: {type(val_err).__name__}: {str(val_err)[:260]}"
                errors_log.append(msg)
                print(f"[SceneArtist:{sid}] {msg}")
                if attempt < max_attempts_per_model:
                    time.sleep(1.2 * (2 ** attempt))
            except Exception as api_exc:
                status_code = getattr(api_exc, "status_code", None) or getattr(api_exc, "code", None)
                msg = f"[{candidate} attempt {attempt + 1}] API error (status={status_code}): {type(api_exc).__name__}: {str(api_exc)[:240]}"
                errors_log.append(msg)
                print(f"[SceneArtist:{sid}] {msg}")
                err_low = str(api_exc).lower()
                # Immediate break to next model on 404/503/429/timeout so we don't stall on unavailable models
                if any(tok in err_low for tok in ("404", "503", "unavailable", "quota", "429", "timed out", "timeout")):
                    break
                if attempt < max_attempts_per_model:
                    time.sleep(1.5 * (2 ** attempt))

    raise RuntimeError(
        f"Gemini scene generation failed for '{sid}' after retries across models {ordered_models}. "
        f"Errors: {' | '.join(errors_log[-4:])}"
    )


_PREFERRED_MODEL_BOX: Dict[str, Optional[str]] = {"healthy": None}


def regenerate_single_scene_with_gemini(
    client: Any,
    scene_dict: Dict[str, Any],
    theme: VisualTheme,
    full_script: str,
    qa_feedback: str,
) -> Dict[str, Any]:
    """Self-healing repair pass for ONLY one failing #scene-N."""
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
    grammar = scene_dict.get("visual_grammar", "kinetic_stat_monument")
    model_candidates = [get_primary_model(), "gemini-3.8-flash", "gemini-3.6-flash", get_fast_model()]

    sys_p, usr_p = _build_scene_prompt(
        sid=sid,
        beat_idx=int(re.sub(r"\D+", "", sid) or "1"),
        total_beats=1,
        beat=beat,
        grammar=grammar,
        theme=theme,
        full_script=full_script,
        qa_feedback=qa_feedback,
    )
    payload = _call_gemini_for_scene(client, model_candidates, sys_p, usr_p, sid, beat, _PREFERRED_MODEL_BOX)

    repaired = dict(scene_dict)
    repaired["eyebrow"] = payload.eyebrow.strip()
    repaired["headline"] = payload.headline.strip()
    repaired["html_content"] = _wrap_3zone_html(sid, payload)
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
    """
    Main Senior Motion Designer pass: splits narration into 4.5s-7.5s beats and invokes Gemini
    per scene to author custom 3-zone vertical HTML + inline SVG + GSAP motion.
    Never falls back to dummy placeholders.
    """
    if client is None:
        raise RuntimeError("Gemini client is required for bespoke scene generation (hardcoded fallbacks disabled).")

    beats = segment_narration_into_beats(timestamps_data, min_sec=4.5, max_sec=7.5)
    model_candidates = [get_primary_model(), "gemini-3.8-flash", "gemini-3.6-flash", get_fast_model()]
    preferred_model_box = _PREFERRED_MODEL_BOX

    # Avoid opening with the exact same visual grammar as the most recent video
    recent_opening_grammar = None
    if recent_signatures:
        sig0 = recent_signatures[0].get("scene_signature")
        if isinstance(sig0, list) and sig0:
            recent_opening_grammar = sig0[0]

    scenes: List[BespokeScene] = []
    prev_grammar: Optional[str] = None
    prev_trans: Optional[str] = None

    for idx, beat in enumerate(beats, start=1):
        sid = f"scene{idx}"
        avail_grammars = [
            g for g in VISUAL_GRAMMARS
            if g != prev_grammar and not (idx == 1 and g == recent_opening_grammar)
        ]
        chosen_grammar = avail_grammars[(idx - 1) % len(avail_grammars)]
        prev_grammar = chosen_grammar

        avail_trans = [t for t in TRANSITION_TYPES if t != prev_trans]
        chosen_trans = avail_trans[(idx - 1) % len(avail_trans)]
        prev_trans = chosen_trans

        sys_p, usr_p = _build_scene_prompt(
            sid=sid,
            beat_idx=idx,
            total_beats=len(beats),
            beat=beat,
            grammar=chosen_grammar,
            theme=theme,
            full_script=script_text,
        )

        print(f"[SceneArtist] Generating bespoke 3-zone scene {idx}/{len(beats)} ({chosen_grammar}, {beat['start']:.2f}s->{beat['end']:.2f}s)...")
        payload = _call_gemini_for_scene(
            client=client,
            model_candidates=model_candidates,
            system_prompt=sys_p,
            user_prompt=usr_p,
            sid=sid,
            beat=beat,
            preferred_model_box=preferred_model_box,
        )

        scenes.append(
            BespokeScene(
                scene_id=sid,
                headline=payload.headline.strip(),
                eyebrow=payload.eyebrow.strip(),
                visual_grammar=chosen_grammar,
                start_keyword=beat["start_kw"],
                end_keyword=beat["end_kw"],
                start_sec=beat["start"],
                end_sec=beat["end"],
                mid_sec=beat["mid"],
                spoken_text=beat["text"],
                expected_keywords=beat.get("expected_keywords", []),
                transition_type=chosen_trans,
                html_content=_wrap_3zone_html(sid, payload),
                gsap_script=_wrap_gsap_safety(sid, payload.gsap_script),
            )
        )

    return BespokeStoryboard(
        title=title or f"Viral Storyboard ({theme.name})",
        theme_id=theme.id,
        watermark=watermark,
        scenes=scenes,
    )
