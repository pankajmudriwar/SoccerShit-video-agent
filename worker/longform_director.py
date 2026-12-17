"""
Long-Form Motion Graphics Director V4 (`worker/longform_director.py`).
Completely isolated from 9:16 Shorts (`scene_artist.py`).
Features:
  - 2-stage LLM generation (Blueprint + Per-Chapter Beats) with word-count gate
  - Conversational spoken-English linter (contractions, banned essay phrases, rich TTS cues)
  - 6 structured motion archetypes (kinetic_hook, live_pipeline, versus_battle,
    live_terminal, telemetry_graph, spotlight_browser) + 1.4s corner stingers
  - Exact Whisper word-timestamp beat anchoring, cue_events[] & 4-6 word caption_groups[]
"""

from __future__ import annotations

import difflib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

try:
    from worker.llm_router import call_with_fallback
    from worker.director_agent import extract_word_timestamps, synthesize_and_clean_audio
except ImportError:
    from llm_router import call_with_fallback
    from director_agent import extract_word_timestamps, synthesize_and_clean_audio


ArchetypeV4 = Literal[
    "kinetic_hook",
    "live_pipeline",
    "versus_battle",
    "live_terminal",
    "telemetry_graph",
    "spotlight_browser",
]

CueActionV4 = Literal[
    "reveal_node",
    "slash",
    "morph",
    "type_cmd",
    "focus_line",
    "draw_alert",
    "highlight_row",
    "pulse_packet",
    "pop_badge",
]

_ALL_ARCHETYPES: Tuple[ArchetypeV4, ...] = (
    "kinetic_hook",
    "live_pipeline",
    "versus_battle",
    "live_terminal",
    "telemetry_graph",
    "spotlight_browser",
)

_RAW_URL_RE = re.compile(r"https?://[^\s<>\"'`\)\]]+", re.IGNORECASE)
_FETCHUP_URL_RE = re.compile(r"https?://(?:www\.)?fetchup\.xyz[^\s<>\"'`\)\]]*", re.IGNORECASE)
_DRAFT_HEADING_RE = re.compile(
    r"(?:^\s*\d+\.\s+|^\s*[A-Z][A-Z0-9\s/-]{4,}:\s*|\bVERIFIED\s+[A-Z0-9\s/-]+:\s*|\bUX Breakthroughs:\s*)",
    re.MULTILINE,
)

_BANNED_ESSAY_PHRASES = (
    "let us ",
    "we do not",
    "you do not",
    "welcome to chapter",
    "we have finally reached",
    "furthermore",
    "moreover",
    "additionally",
    "in conclusion",
    "the link in the description",
)

_CONTRACTIONS_RE = re.compile(
    r"\b(?:you're|don't|it's|here's|that's|let's|we'll|won't|can't|isn't|they're|we're|doesn't|didn't|wouldn't|aren't|haven't|hasn't|shouldn't|couldn't|what's|who's|there's)\b",
    re.IGNORECASE,
)

_ACTION_TO_SFX: Dict[str, str] = {
    "slash": "soft_thud",
    "morph": "soft_thud",
    "reveal_node": "wood_tick",
    "highlight_row": "wood_tick",
    "pop_badge": "wood_tick",
    "pulse_packet": "wood_tick",
    "type_cmd": "soft_keys",
    "focus_line": "soft_keys",
    "draw_alert": "alert_chime",
}

ARCHETYPE_ALLOWED_ACTIONS: Dict[str, List[str]] = {
    "kinetic_hook": ["slash", "morph", "pop_badge"],
    "live_pipeline": ["reveal_node", "pulse_packet"],
    "versus_battle": ["highlight_row", "pop_badge"],
    "live_terminal": ["type_cmd", "focus_line"],
    "telemetry_graph": ["draw_alert", "pop_badge"],
    "spotlight_browser": ["pop_badge", "focus_line"],
}

HIGH_CONTRAST_SERIES_COLORS: Tuple[str, ...] = ("#DC2626", "#4F46E5", "#059669", "#D95D39")

_TOKEN_LIKE_PATTERNS = (
    (re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{10,}\b"), "YOUR_TELEGRAM_BOT_TOKEN"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{10,}\b"), "YOUR_API_TOKEN"),
    (re.compile(r"\bghp_[A-Za-z0-9]{10,}\b"), "YOUR_GITHUB_TOKEN"),
)

_OVERCLAIM_PRIVACY_RE = re.compile(
    r"\b(?:absolutely private|zero third-party data|100% private end-to-end)\b",
    re.IGNORECASE,
)


def _sanitize_security_and_accuracy(text: str) -> str:
    """Mask real-shaped API/bot tokens and qualify overbroad privacy claims."""
    out = text or ""
    for pat, mask in _TOKEN_LIKE_PATTERNS:
        out = pat.sub(mask, out)
    out = _OVERCLAIM_PRIVACY_RE.sub(
        "local inference (while messaging relays still carry messages and metadata)",
        out,
    )
    return out


def _clean_phrase_limit(text: str, max_chars: int = 34) -> str:
    """Truncate cleanly at word boundaries without cutting words mid-syllable."""
    s = sanitize_spoken_and_title(text)
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars].rsplit(" ", 1)[0].strip()
    return cut if len(cut) >= 8 else s[:max_chars].strip()


class CuePhraseSchema(BaseModel):
    phrase: str
    action: CueActionV4 = "reveal_node"
    target_index: int = 0


class PipelineNodeSchema(BaseModel):
    label: str
    sub: str = ""
    tone: Literal["neutral", "danger", "accent", "success"] = "neutral"


class VersusRowSchema(BaseModel):
    label: str
    left_val: str
    right_val: str
    winner: Literal["left", "right", "tie"] = "tie"
    bar_left_pct: int = Field(default=60, ge=0, le=100)
    bar_right_pct: int = Field(default=60, ge=0, le=100)


class TerminalCommandSchema(BaseModel):
    cmd: str
    output_lines: List[str] = Field(default_factory=list)
    focus_note: str = ""
    status: Literal["ok", "warn", "err"] = "ok"


class TelemetrySeriesSchema(BaseModel):
    label: str
    color: str = "#4F46E5"
    points: List[int] = Field(default_factory=lambda: [18, 34, 52, 74, 88])
    threshold_pct: int = Field(default=75, ge=0, le=100)
    threshold_label: str = ""


class FocusBoxSchema(BaseModel):
    x_pct: int = Field(default=12, ge=0, le=95)
    y_pct: int = Field(default=18, ge=0, le=95)
    w_pct: int = Field(default=72, ge=5, le=100)
    h_pct: int = Field(default=48, ge=5, le=100)


class LongformBeatV4Schema(BaseModel):
    archetype: ArchetypeV4
    headline: str
    sublabel: str = ""
    spoken_text: str
    delivery_style: str = "intrigued, leaning in with quiet disbelief, brisk conversational pacing"
    cue_phrases: List[CuePhraseSchema] = Field(default_factory=list, min_length=1, max_length=6)

    # kinetic_hook
    start_metric: str = ""
    end_metric: str = ""
    metric_unit: str = ""
    strikethrough_text: str = ""
    badge_text: str = ""

    # live_pipeline
    mode: Literal["compare_bypass", "sequential_flow"] = "sequential_flow"
    nodes: List[PipelineNodeSchema] = Field(default_factory=list)
    bypass_label: str = ""
    packet_label: str = ""
    metric_before: str = ""
    metric_after: str = ""

    # versus_battle
    left_title: str = ""
    right_title: str = ""
    left_badge: str = ""
    right_badge: str = ""
    rows: List[VersusRowSchema] = Field(default_factory=list)
    verdict_text: str = ""

    # live_terminal
    window_title: str = "zsh — workspace"
    shell_prompt: str = "$"
    commands: List[TerminalCommandSchema] = Field(default_factory=list)

    # telemetry_graph
    y_unit: str = "%"
    x_labels: List[str] = Field(default_factory=list)
    series: List[TelemetrySeriesSchema] = Field(default_factory=list)
    alert_callout: str = ""
    gauge_label: str = ""
    gauge_pct: int = Field(default=0, ge=0, le=100)

    # spotlight_browser
    source_url: str = ""
    callout_label: str = ""
    focus_box: Optional[FocusBoxSchema] = None


class LongformBlueprintChapter(BaseModel):
    chapter_title: str
    short_stinger_title: str = ""
    topic_focus: str
    assigned_source_url: str = ""
    takeaway_rule: str = ""


class LongformBlueprintSchema(BaseModel):
    title: str
    hero_tool_name: str
    hero_domain: str = "github.com"
    thumbnail_metric: str
    thumbnail_circled_word: str
    thumbnail_category: str = "ARCHITECTURE"
    yt_title: str
    yt_description: str
    yt_tags: List[str] = Field(default_factory=list)
    chapters: List[LongformBlueprintChapter] = Field(min_length=7, max_length=8)


class LongformChapterBeatsV4Schema(BaseModel):
    beats: List[LongformBeatV4Schema] = Field(min_length=3, max_length=5)


def extract_clean_urls(text: str) -> List[str]:
    """Extract http/https URLs with trailing punctuation, backticks, and quotes stripped."""
    urls: List[str] = []
    for raw in _RAW_URL_RE.findall(text or ""):
        clean = raw.rstrip(".,;:!?)\"'`]")
        if clean and clean not in urls:
            urls.append(clean)
    return urls


def sanitize_spoken_and_title(text: str) -> str:
    """Strip raw URLs, trailing backticks, and draft headings from spoken/title text."""
    if not text:
        return ""
    cleaned = _FETCHUP_URL_RE.sub("FetchUp", text)
    cleaned = _RAW_URL_RE.sub("", cleaned)
    cleaned = _DRAFT_HEADING_RE.sub("", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \t\n-")
    return cleaned


def _ensure_complete_sentence(text: str) -> str:
    txt = sanitize_spoken_and_title(text)
    if not txt:
        return ""
    if txt[-1] not in ".!?":
        txt += "."
    return txt


def format_chapter_timestamp(seconds: float) -> str:
    """Format seconds into YouTube chapter `MM:SS` (always `00:00` for chapter 1)."""
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def build_youtube_chapters_text(chapters: List[Dict[str, Any]]) -> str:
    """Build YouTube description `00:00 Chapter Title` block from timed chapters."""
    lines: List[str] = []
    for idx, ch in enumerate(chapters):
        ts = "00:00" if idx == 0 else format_chapter_timestamp(float(ch.get("start_sec") or 0.0))
        title = str(ch.get("chapter_title") or f"Chapter {idx + 1}").strip()
        lines.append(f"{ts} {title}")
    return "\n".join(lines)


def lint_conversational_chapter(beats: List[Dict[str, Any]]) -> List[str]:
    """Return list of conversational/style violations for a chapter's beats."""
    issues: List[str] = []
    full_text = " ".join(str(b.get("spoken_text") or "") for b in beats)
    low = full_text.lower()

    for phrase in _BANNED_ESSAY_PHRASES:
        if phrase in low:
            issues.append(f"banned_phrase:{phrase.strip()}")
    if re.search(r"https?://", low):
        issues.append("raw_url_in_spoken_text")

    words = full_text.split()
    contractions = _CONTRACTIONS_RE.findall(full_text)
    required_contractions = max(1, len(words) // 48)
    if len(words) >= 40 and len(contractions) < required_contractions:
        issues.append(f"low_contractions:{len(contractions)}<{required_contractions}")

    for b in beats:
        style = str(b.get("delivery_style") or "").strip()
        if len(style.split()) < 4:
            issues.append(f"flat_delivery_style:{style}")
        for node in b.get("nodes") or []:
            lbl = str(node.get("label") or "")
            if lbl.endswith("Outcome"):
                issues.append(f"truncated_outcome_label:{lbl}")
    return issues


def _deterministic_conversational_polish(beat: Dict[str, Any]) -> None:
    """Apply deterministic cleanup for banned essay openers & flat delivery styles."""
    spoken = sanitize_spoken_and_title(str(beat.get("spoken_text") or ""))
    replacements = [
        (r"\bLet us\b", "Let's"),
        (r"\blet us\b", "let's"),
        (r"\bWe do not\b", "We don't"),
        (r"\bwe do not\b", "we don't"),
        (r"\bYou do not\b", "You don't"),
        (r"\byou do not\b", "you don't"),
        (r"\bIt is\b", "It's"),
        (r"\bit is\b", "it's"),
        (r"\bFurthermore,?\s*", ""),
        (r"\bMoreover,?\s*", ""),
        (r"\bAdditionally,?\s*", ""),
        (r"\bIn conclusion,?\s*", ""),
        (r"\bWelcome to chapter\s+\w+[.:,]?\s*", ""),
        (r"\bWe have finally reached[^.!?]*[.!?]\s*", ""),
    ]
    for pat, rep in replacements:
        spoken = re.sub(pat, rep, spoken)
    beat["spoken_text"] = _ensure_complete_sentence(spoken)

    style = str(beat.get("delivery_style") or "").strip()
    if len(style.split()) < 4:
        beat["delivery_style"] = "candid, practical friend-to-friend tone, crisp emphasis on numbers"


def _call_llm_with_retry(
    system_instruction: str,
    user_input: str,
    schema_cls: Any,
    attempts: int = 2,
) -> Any:
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            res = call_with_fallback(
                role="story_writer",
                system_instruction=system_instruction,
                user_input=user_input,
                schema_cls=schema_cls,
                timeout_sec=55.0,
            )
            if res is not None:
                return res
        except Exception as exc:
            last_exc = exc
            print(f"[LongformDirector] LLM attempt {attempt}/{attempts} failed ({schema_cls.__name__}): {type(exc).__name__}: {exc}")
    raise RuntimeError(f"Long-form LLM generation failed for {schema_cls.__name__}: {last_exc}") from last_exc


def _convert_beat_to_alternate_archetype(beat: Dict[str, Any], target_arch: ArchetypeV4) -> None:
    """Transform a beat into `target_arch` using its own grounded headline/clauses (zero generic placeholders)."""
    headline = sanitize_spoken_and_title(str(beat.get("headline") or "Architecture Step"))
    sublabel = sanitize_spoken_and_title(str(beat.get("sublabel") or ""))
    spoken = sanitize_spoken_and_title(str(beat.get("spoken_text") or headline))
    clauses = [c.strip(" .,:;-") for c in re.split(r"[.;!?]+|,\s+", spoken) if len(c.strip().split()) >= 3]

    beat["archetype"] = target_arch
    beat["source_url"] = ""
    beat["focus_box"] = None

    if target_arch == "live_pipeline" and not beat.get("nodes"):
        beat["mode"] = "sequential_flow"
        c0 = _clean_phrase_limit(clauses[0] if len(clauses) > 0 else headline, 30)
        c1 = _clean_phrase_limit(clauses[1] if len(clauses) > 1 else (sublabel or headline), 30)
        c2 = _clean_phrase_limit(clauses[2] if len(clauses) > 2 else f"{headline} Result", 30)
        beat["nodes"] = [
            {"label": c0, "sub": _clean_phrase_limit(sublabel or "Stage 1", 24), "tone": "neutral"},
            {"label": c1, "sub": _clean_phrase_limit(headline, 24), "tone": "accent"},
            {"label": c2, "sub": "Verified Stage", "tone": "success"},
        ]
        beat["packet_label"] = "flow"
    elif target_arch == "versus_battle" and not beat.get("rows"):
        beat["left_title"] = beat.get("left_title") or "Baseline"
        beat["right_title"] = beat.get("right_title") or _clean_phrase_limit(headline, 22)
        beat["left_badge"] = "Before"
        beat["right_badge"] = "After"
        r1 = _clean_phrase_limit(clauses[0] if clauses else headline, 24)
        r2 = _clean_phrase_limit(clauses[1] if len(clauses) > 1 else (sublabel or "Execution Path"), 24)
        beat["rows"] = [
            {"label": r1, "left_val": "Manual", "right_val": "Automated", "winner": "right", "bar_left_pct": 35, "bar_right_pct": 88},
            {"label": r2, "left_val": "Unbounded", "right_val": "Scoped", "winner": "right", "bar_left_pct": 40, "bar_right_pct": 90},
        ]
        beat["verdict_text"] = beat.get("verdict_text") or _clean_phrase_limit(clauses[-1] if clauses else headline, 44)
    elif target_arch == "live_terminal" and not beat.get("commands"):
        slug = re.sub(r"[^a-z0-9-]+", "-", headline.lower()).strip("-")[:24] or "verify"
        beat["commands"] = [
            {
                "cmd": f"python -m {slug.replace('-', '_')} --check",
                "output_lines": [_clean_phrase_limit(clauses[0] if clauses else f"{headline} ready", 48)],
                "focus_note": _clean_phrase_limit(sublabel or headline, 32),
                "status": "ok",
            }
        ]
    elif target_arch == "telemetry_graph" and not beat.get("series"):
        beat["y_unit"] = "%"
        beat["x_labels"] = ["S1", "S2", "S3", "S4", "S5"]
        beat["series"] = [{"label": _clean_phrase_limit(headline, 22), "color": "#4F46E5", "points": [24, 41, 63, 79, 91], "threshold_pct": 75, "threshold_label": "Target"}]
        beat["gauge_label"] = _clean_phrase_limit(sublabel or "Efficiency", 18)
        beat["gauge_pct"] = 88


def _normalize_telemetry_series(beat: Dict[str, Any]) -> None:
    """Clamp series colors to high-contrast Light Studio hues and normalize points to [0..100]."""
    y_unit = str(beat.get("y_unit") or "%").strip()
    series_list = beat.get("series") or []
    for s_idx, ser in enumerate(series_list):
        color = str(ser.get("color") or "").upper()
        if color not in HIGH_CONTRAST_SERIES_COLORS:
            ser["color"] = HIGH_CONTRAST_SERIES_COLORS[s_idx % len(HIGH_CONTRAST_SERIES_COLORS)]
        pts = [float(p) for p in (ser.get("points") or [20, 45, 70, 88])]
        thresh = float(ser.get("threshold_pct") or 75)
        if y_unit != "%" and pts:
            max_scale = max(max(pts), thresh, 1.0)
            if max_scale > 100.0 or max(pts) <= 64.0:
                ser["raw_points"] = [round(p, 2) for p in pts]
                ser["points"] = [max(0, min(100, int(round((p / max_scale) * 100.0)))) for p in pts]
                ser["threshold_pct"] = max(0, min(100, int(round((thresh / max_scale) * 100.0))))


def _sanitize_beat_cue_actions(beat: Dict[str, Any]) -> None:
    """Enforce allowed cue_phrases[].action values strictly per archetype."""
    arch = str(beat.get("archetype") or "live_pipeline")
    allowed = ARCHETYPE_ALLOWED_ACTIONS.get(arch, ["reveal_node"])
    for cp in beat.get("cue_phrases") or []:
        act = str(cp.get("action") or "")
        if act not in allowed:
            cp["action"] = allowed[0]


def _enforce_v4_structure_and_sanitization(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Enforce all V4 structural rules:
      - Cold open Ch1 Beat 1 = kinetic_hook
      - No standalone chapter_card beats; attach 1.4s stinger metadata to Beat 1 of Ch2..N
      - Max 2 spotlight_browser beats total, max 1 per unique URL
      - No two consecutive beats share the same archetype
      - At least 5 distinct archetypes across 7+ chapter storyboards
      - Clean spoken text (no raw URLs, no banned essay phrases, rich delivery_style)
    """
    sb_dict["title"] = sanitize_spoken_and_title(str(sb_dict.get("title") or ""))
    sb_dict["yt_title"] = sanitize_spoken_and_title(str(sb_dict.get("yt_title") or sb_dict["title"]))[:100]

    used_urls: set[str] = set()
    spotlight_count = 0
    seen_spoken: set[str] = set()
    flat_beats: List[Tuple[int, int, Dict[str, Any]]] = []

    chapters = sb_dict.get("chapters") or []
    for ch_idx, ch in enumerate(chapters):
        ch_title = sanitize_spoken_and_title(str(ch.get("chapter_title") or f"Chapter {ch_idx + 1}"))
        ch["chapter_title"] = ch_title
        short_stinger = sanitize_spoken_and_title(str(ch.get("short_stinger_title") or "")) or " ".join(ch_title.split()[:4])

        beats = [b for b in (ch.get("beats") or []) if str(b.get("archetype") or "") != "chapter_card"]
        if not beats:
            beats = list(ch.get("beats") or [])
        ch["beats"] = beats

        for b_idx, beat in enumerate(beats):
            beat["headline"] = _sanitize_security_and_accuracy(sanitize_spoken_and_title(str(beat.get("headline") or ch_title)))
            beat["sublabel"] = _sanitize_security_and_accuracy(sanitize_spoken_and_title(str(beat.get("sublabel") or "")))
            beat["spoken_text"] = _sanitize_security_and_accuracy(str(beat.get("spoken_text") or ""))
            _deterministic_conversational_polish(beat)
            for cmd_obj in beat.get("commands") or []:
                cmd_obj["cmd"] = _sanitize_security_and_accuracy(str(cmd_obj.get("cmd") or ""))
                cmd_obj["output_lines"] = [_sanitize_security_and_accuracy(str(ln)) for ln in (cmd_obj.get("output_lines") or [])]

            spoken = beat["spoken_text"]
            norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm and norm in seen_spoken:
                spoken = _ensure_complete_sentence(f"{spoken.rstrip('.')} That shift changes how {beat['headline']} scales in practice.")
                norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm:
                seen_spoken.add(norm)
            beat["spoken_text"] = spoken

            # Stinger metadata on Beat 1 of Chapters 2..N
            if ch_idx >= 1 and b_idx == 0:
                beat["stinger"] = {
                    "badge": f"CH {ch_idx + 1:02d}",
                    "title": short_stinger,
                    "duration_sec": 1.4,
                }
            else:
                beat.pop("stinger", None)

            # Enforce spotlight_browser caps & clean focus_box isolation
            arch = str(beat.get("archetype") or "live_pipeline")
            if arch == "spotlight_browser":
                raw_url = str(beat.get("source_url") or ch.get("assigned_source_url") or "").strip().rstrip(".,;:!?)\"'`]")
                if (not raw_url.startswith("http")) or (raw_url in used_urls) or (spotlight_count >= 2):
                    _convert_beat_to_alternate_archetype(beat, "live_pipeline" if b_idx % 2 == 0 else "versus_battle")
                else:
                    beat["source_url"] = raw_url
                    used_urls.add(raw_url)
                    spotlight_count += 1
                    if not beat.get("focus_box"):
                        beat["focus_box"] = {"x_pct": 12, "y_pct": 18, "w_pct": 76, "h_pct": 64}
            else:
                beat["source_url"] = ""
                beat["focus_box"] = None

            if beat.get("archetype") == "telemetry_graph":
                _normalize_telemetry_series(beat)

            # Ensure cue_phrases exist & actions strictly match archetype
            if not beat.get("cue_phrases"):
                w_tokens = beat["spoken_text"].split()
                p1 = " ".join(w_tokens[:3]) if len(w_tokens) >= 3 else beat["spoken_text"]
                p2 = " ".join(w_tokens[len(w_tokens) // 2 : len(w_tokens) // 2 + 3]) if len(w_tokens) >= 6 else p1
                allowed = ARCHETYPE_ALLOWED_ACTIONS.get(str(beat.get("archetype") or "live_pipeline"), ["reveal_node"])
                beat["cue_phrases"] = [
                    {"phrase": p1, "action": allowed[0], "target_index": 0},
                    {"phrase": p2, "action": allowed[-1], "target_index": 1},
                ]
            _sanitize_beat_cue_actions(beat)

            flat_beats.append((ch_idx, b_idx, beat))

    # Cold open Ch1 Beat 1 MUST be kinetic_hook with populated metrics & strikethrough
    if flat_beats:
        first_beat = flat_beats[0][2]
        if first_beat.get("archetype") != "kinetic_hook":
            first_beat["archetype"] = "kinetic_hook"
        first_beat["focus_box"] = None
        first_beat["start_metric"] = str(first_beat.get("start_metric") or "1").strip()
        first_beat["end_metric"] = str(first_beat.get("end_metric") or sb_dict.get("thumbnail_metric") or "10x").strip()
        first_beat["metric_unit"] = str(first_beat.get("metric_unit") or "MEASURED SHIFT").strip()
        first_beat["strikethrough_text"] = str(first_beat.get("strikethrough_text") or "Cloud Wrappers").strip()
        first_beat["badge_text"] = str(first_beat.get("badge_text") or sb_dict.get("hero_tool_name") or "DEEP DIVE").strip()
        _sanitize_beat_cue_actions(first_beat)

    # Enforce no consecutive duplicate archetypes and >= 5 distinct archetypes across 7+ chapters
    non_spotlight_pool: Tuple[ArchetypeV4, ...] = ("live_pipeline", "versus_battle", "live_terminal", "telemetry_graph")
    prev_arch: Optional[str] = None
    for idx_flat, (_, _, beat) in enumerate(flat_beats):
        arch = str(beat.get("archetype") or "live_pipeline")
        if idx_flat > 0 and arch == prev_arch:
            alt = next((a for a in non_spotlight_pool if a != prev_arch), "live_pipeline")
            _convert_beat_to_alternate_archetype(beat, alt)
            arch = alt
        prev_arch = arch

    if len(chapters) >= 7:
        used_archs = {b.get("archetype") for _, _, b in flat_beats}
        missing = [a for a in non_spotlight_pool if a not in used_archs]
        for m_idx, m_arch in enumerate(missing):
            target_pos = min(len(flat_beats) - 1, 2 + m_idx * 3)
            cand = flat_beats[target_pos][2]
            prev_a = flat_beats[target_pos - 1][2].get("archetype") if target_pos > 0 else None
            next_a = flat_beats[target_pos + 1][2].get("archetype") if target_pos + 1 < len(flat_beats) else None
            if cand.get("archetype") not in ("kinetic_hook", "spotlight_browser") and m_arch not in (prev_a, next_a):
                _convert_beat_to_alternate_archetype(cand, m_arch)

    return sb_dict


def _finalize_timing_estimates(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Assign initial proportional start_sec/end_sec per chapter and beat."""
    cursor = 0.0
    chapters = sb_dict.get("chapters") or []
    total_words = 0
    for idx, ch in enumerate(chapters):
        ch["chapter_index"] = idx + 1
        ch_start = cursor
        for beat in ch.get("beats") or []:
            words = len(str(beat.get("spoken_text") or "").split())
            total_words += words
            dur = max(5.5, min(22.0, round(max(words, 14) / 2.5, 2)))
            beat["start_sec"] = round(cursor, 2)
            cursor = round(cursor + dur, 2)
            beat["end_sec"] = cursor
        ch["start_sec"] = round(ch_start, 2)
        ch["end_sec"] = round(cursor, 2)
        ch["spoken_text"] = " ".join(str(b.get("spoken_text") or "").strip() for b in (ch.get("beats") or [])).strip()
        cursor = round(cursor + 0.35, 2)

    sb_dict["format_mode"] = "long_16x9"
    sb_dict["engine_version"] = "longform_v4"
    sb_dict["total_words"] = total_words
    sb_dict["total_duration_sec"] = round(cursor, 2)
    sb_dict["chapter_timestamps_text"] = build_youtube_chapters_text(chapters)
    return sb_dict


def _norm_tok(token: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (token or "").lower())


def _match_phrase_in_words(
    phrase: str,
    words: List[Dict[str, Any]],
    search_from_idx: int,
) -> Optional[int]:
    """Monotonic fuzzy window match of `phrase` inside `words[search_from_idx:]`."""
    p_toks = [_norm_tok(t) for t in (phrase or "").split() if _norm_tok(t)]
    if not p_toks or search_from_idx >= len(words):
        return None
    w_norms = [_norm_tok(str(w.get("w") or w.get("word") or "")) for w in words]
    n_p = len(p_toks)

    # Exact / prefix fast scan
    for i in range(search_from_idx, len(w_norms)):
        if w_norms[i] == p_toks[0]:
            matched = sum(
                1 for k in range(n_p)
                if i + k < len(w_norms) and w_norms[i + k] == p_toks[k]
            )
            if matched >= max(1, min(2, n_p)):
                return i

    # Fuzzy SequenceMatcher fallback
    target_str = " ".join(p_toks)
    best_idx: Optional[int] = None
    best_ratio = 0.0
    for i in range(search_from_idx, len(w_norms)):
        win = " ".join(w_norms[i : i + n_p])
        ratio = difflib.SequenceMatcher(None, target_str, win).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_idx = i
    return best_idx if best_ratio >= 0.58 else None


def build_caption_groups(
    words: List[Dict[str, Any]],
    chapter_offset_sec: float = 0.0,
    max_words: int = 6,
    max_chars: int = 34,
) -> List[Dict[str, Any]]:
    """Group Whisper word timestamps into crisp 4-6 word karaoke caption chunks."""
    if not words:
        return []
    groups: List[Dict[str, Any]] = []
    cur: List[Dict[str, Any]] = []

    def _flush() -> None:
        if not cur:
            return
        groups.append({
            "start_sec": cur[0]["start"],
            "end_sec": cur[-1]["end"],
            "words": list(cur),
        })
        cur.clear()

    for w_obj in words:
        raw_w = str(w_obj.get("w") or w_obj.get("word") or "").strip()
        if not raw_w:
            continue
        w_start = round(chapter_offset_sec + float(w_obj.get("start") or 0.0), 3)
        w_end = round(chapter_offset_sec + float(w_obj.get("end") or w_start + 0.12), 3)
        if cur:
            pause = w_start - cur[-1]["end"]
            cur_chars = sum(len(x["w"]) + 1 for x in cur) + len(raw_w)
            if pause > 0.32 or len(cur) >= max_words or cur_chars > max_chars:
                _flush()
        cur.append({"w": raw_w, "start": w_start, "end": w_end})
        if raw_w[-1] in ".!?;:" and len(cur) >= 3:
            _flush()
    _flush()
    return groups


def align_beats_and_cues_to_whisper(
    chapters: List[Dict[str, Any]],
    chapter_words_list: List[List[Dict[str, Any]]],
    chapter_durations: Optional[List[float]] = None,
    pause_between_chapters_sec: float = 0.35,
) -> Dict[str, Any]:
    """
    Anchor every beat's `start_sec` / `end_sec` and `cue_events[]` directly to real
    Whisper word timestamps, plus emit `caption_groups[]` and `chapter_timestamps_text`.
    """
    abs_cursor = 0.0
    all_caption_groups: List[Dict[str, Any]] = []

    for ch_idx, ch in enumerate(chapters):
        words = chapter_words_list[ch_idx] if ch_idx < len(chapter_words_list) else []
        beats = ch.get("beats") or []
        ch_dur = (
            float(chapter_durations[ch_idx])
            if chapter_durations and ch_idx < len(chapter_durations)
            else (float(words[-1].get("end") or 0.0) if words else max(4.0, len(str(ch.get("spoken_text") or "").split()) / 2.5))
        )

        ch_start = round(abs_cursor, 3)
        ch["start_sec"] = ch_start

        # 1. Anchor each beat's opening 3-5 words sequentially in `words`
        search_idx = 0
        beat_word_starts: List[Optional[int]] = []
        for b_idx, beat in enumerate(beats):
            if b_idx == 0:
                beat_word_starts.append(0 if words else None)
                continue
            opening = " ".join(str(beat.get("spoken_text") or "").split()[:4])
            m_idx = _match_phrase_in_words(opening, words, search_idx)
            if m_idx is not None:
                search_idx = m_idx + 1
            beat_word_starts.append(m_idx)

        # Resolve beat local start/end seconds
        local_starts: List[float] = []
        for b_idx, w_idx in enumerate(beat_word_starts):
            if b_idx == 0:
                local_starts.append(0.0)
            elif w_idx is not None and w_idx < len(words):
                t = float(words[w_idx].get("start") or 0.0)
                local_starts.append(max(local_starts[-1] + 0.5, t))
            else:
                # Interpolate gracefully between previous and chapter end
                rem = max(1, len(beats) - b_idx)
                prev_t = local_starts[-1]
                local_starts.append(round(prev_t + max(1.0, (ch_dur - prev_t) / (rem + 1)), 3))

        for b_idx, beat in enumerate(beats):
            b_local_start = local_starts[b_idx]
            b_local_end = local_starts[b_idx + 1] if (b_idx + 1 < len(local_starts)) else ch_dur
            beat["start_sec"] = round(ch_start + b_local_start, 3)
            beat["end_sec"] = round(ch_start + max(b_local_start + 0.5, b_local_end), 3)

            # 2. Resolve cue_phrases[] -> cue_events[]
            w_lo = beat_word_starts[b_idx] if beat_word_starts[b_idx] is not None else 0
            w_hi = beat_word_starts[b_idx + 1] if (b_idx + 1 < len(beat_word_starts) and beat_word_starts[b_idx + 1] is not None) else len(words)
            beat_words = words[w_lo:w_hi]
            cue_search = 0
            cue_events: List[Dict[str, Any]] = []
            beat_dur = max(0.5, b_local_end - b_local_start)
            allowed_actions = ARCHETYPE_ALLOWED_ACTIONS.get(str(beat.get("archetype") or "live_pipeline"), ["reveal_node"])
            for cp in beat.get("cue_phrases") or []:
                phrase = str(cp.get("phrase") or "").strip()
                action = str(cp.get("action") or allowed_actions[0])
                if action not in allowed_actions:
                    action = allowed_actions[0]
                target_idx = int(cp.get("target_index") or 0)
                cm = _match_phrase_in_words(phrase, beat_words, cue_search)
                if cm is not None and cm < len(beat_words):
                    cue_search = cm + 1
                    w_t = float(beat_words[cm].get("start") or b_local_start)
                    t_local = max(0.0, round(w_t - b_local_start, 3))
                else:
                    pos_frac = (len(cue_events) + 1) / max(2, len(beat.get("cue_phrases") or []) + 1)
                    t_local = round(max(0.2, beat_dur * pos_frac), 3)
                if beat.get("archetype") == "telemetry_graph" and action == "draw_alert":
                    t_local = max(t_local, round(beat_dur * 0.25, 3))
                cue_events.append({
                    "t_sec": t_local,
                    "abs_sec": round(beat["start_sec"] + t_local, 3),
                    "action": action,
                    "target_index": target_idx,
                    "sfx": _ACTION_TO_SFX.get(action, "wood_tick"),
                })
            beat["cue_events"] = cue_events

        # Split any mega-beat (> 18.0s) into 2 distinct alternating beats so visuals stay dynamic
        split_beats: List[Dict[str, Any]] = []
        alt_cycle: Tuple[ArchetypeV4, ...] = ("live_pipeline", "versus_battle", "live_terminal", "telemetry_graph")
        for b_idx, beat in enumerate(beats):
            dur = float(beat.get("end_sec") or 0.0) - float(beat.get("start_sec") or 0.0)
            if dur <= 18.0:
                split_beats.append(beat)
                continue
            b_start = float(beat["start_sec"])
            b_end = float(beat["end_sec"])
            mid_t = round((b_start + b_end) / 2.0, 3)
            spoken = str(beat.get("spoken_text") or "")
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", spoken) if s.strip()]
            mid_s = max(1, len(sents) // 2)
            part1_txt = " ".join(sents[:mid_s]) if len(sents) >= 2 else spoken
            part2_txt = " ".join(sents[mid_s:]) if len(sents) >= 2 else spoken

            b1 = dict(beat)
            b1["end_sec"] = mid_t
            b1["spoken_text"] = part1_txt
            b1["cue_events"] = [ev for ev in (beat.get("cue_events") or []) if float(ev.get("abs_sec") or 0.0) < mid_t]

            prev_a = str(beat.get("archetype") or "live_pipeline")
            next_a = next((a for a in alt_cycle if a != prev_a), "versus_battle")
            b2: Dict[str, Any] = {
                "archetype": next_a,
                "headline": f"{beat.get('headline', ch.get('chapter_title', 'Deep Dive'))} — Trade-Offs",
                "sublabel": beat.get("sublabel") or ch.get("chapter_title") or "",
                "spoken_text": part2_txt,
                "delivery_style": beat.get("delivery_style") or "crisp engineering analysis",
                "start_sec": mid_t,
                "end_sec": b_end,
                "focus_box": None,
                "cue_events": [
                    {
                        **ev,
                        "t_sec": round(max(0.1, float(ev.get("abs_sec") or mid_t) - mid_t), 3),
                        "action": ARCHETYPE_ALLOWED_ACTIONS[next_a][0],
                    }
                    for ev in (beat.get("cue_events") or [])
                    if float(ev.get("abs_sec") or 0.0) >= mid_t
                ],
            }
            _convert_beat_to_alternate_archetype(b2, next_a)
            split_beats.extend([b1, b2])
        ch["beats"] = split_beats

        ch["end_sec"] = round(ch_start + ch_dur, 3)
        ch_groups = build_caption_groups(words, chapter_offset_sec=ch_start)
        all_caption_groups.extend(ch_groups)
        abs_cursor = ch["end_sec"] + (pause_between_chapters_sec if ch_idx < len(chapters) - 1 else 0.0)

    return {
        "chapters": chapters,
        "caption_groups": all_caption_groups,
        "total_duration_sec": round(abs_cursor, 3),
        "chapter_timestamps_text": build_youtube_chapters_text(chapters),
    }


def direct_longform_storyboard(
    genai_client: Any,
    source_text: str,
    instructions: str = "",
    pitch: Optional[Dict[str, Any]] = None,
    target_duration_min: int = 8,
    voice_preset: str = "fenrir_investigative",
) -> Dict[str, Any]:
    """
    V4.1 2-stage LLM long-form director:
      Stage A: Blueprint + 7-8 chapters + matched source URLs.
      Stage B: Per-chapter 6-archetype motion beats + conversational linter + voice-aware word budget.
    Raises RuntimeError if all LLM attempts fail (no silent garbage fallback).
    """
    target_mins = int((pitch or {}).get("target_duration_min") or target_duration_min or 8)
    target_mins = max(2, min(12, target_mins))
    wpm_target = 180 if (voice_preset or "").strip() == "puck_energetic" else 150
    wpm_min = 160 if (voice_preset or "").strip() == "puck_energetic" else 135
    target_words = target_mins * wpm_target
    min_words = int(target_mins * wpm_min)
    clean_urls = extract_clean_urls(f"{source_text}\n{instructions}")

    bp_sys = (
        "You are a Top-1% YouTube Long-Form Tech Educator & Motion Director. "
        "Output strict JSON matching the blueprint schema."
    )
    bp_user = (
        f"Plan a {target_mins}-minute 16:9 Motion Graphics video grounded strictly in the user's source brief.\n"
        "RULES:\n"
        "- Produce 7-8 chapters (~150-185 spoken words per chapter later).\n"
        "- Chapter 1 = Paradox Hook + Open Loop; Chapters 2-N-1 = Escalating deep dives; Final Chapter = Synthesis + FetchUp CTA.\n"
        "- Match each chapter's `assigned_source_url` strictly to that chapter's exact tool/repo from the Verified URLs below.\n"
        "- Provide a punchy 3-4 word `short_stinger_title` for Chapters 2..N.\n"
        "- NEVER include raw URLs or draft section numbers in `title` or `chapter_title`.\n\n"
        f"Verified source URLs:\n{json.dumps(clean_urls)}\n\n"
        f"Source brief:\n{source_text[:5500]}\n\n"
        f"Director instructions:\n{instructions[:1000] or '(none)'}\n"
    )
    bp: LongformBlueprintSchema = _call_llm_with_retry(bp_sys, bp_user, LongformBlueprintSchema, attempts=2)

    ch_sys = (
        "You write spoken-cadence YouTube 16:9 engineering narration with structured motion graphics beats. "
        "Use natural contractions (you're, don't, it's, here's, that's, let's — at least 1 per ~45 words). "
        "BAN robotic phrases ('Let us', 'We do not', 'You do not', 'Welcome to chapter', 'Furthermore', 'Moreover', 'In conclusion'). "
        "Every beat MUST include a rich 5-10 word `delivery_style` for Gemini TTS and 2-5 verbatim `cue_phrases` from `spoken_text`."
    )
    chapters_out: List[Dict[str, Any]] = []
    total_ch = len(bp.chapters)
    words_per_ch = max(150, min(195, round(target_words / max(1, total_ch))))

    for idx, ch_bp in enumerate(bp.chapters):
        hook_note = "Beat 1 MUST use archetype='kinetic_hook'. " if idx == 0 else "Do NOT use 'chapter_card'. "
        url_note = (
            f"You MAY use 1 'spotlight_browser' beat with source_url='{ch_bp.assigned_source_url}' if relevant."
            if ch_bp.assigned_source_url
            else "Do NOT use 'spotlight_browser' in this chapter."
        )
        ch_user = (
            f"Video Title: {bp.title}\n"
            f"Chapter {idx + 1} of {total_ch}: {ch_bp.chapter_title}\n"
            f"Topic Focus: {ch_bp.topic_focus}\n"
            f"Takeaway Rule: {ch_bp.takeaway_rule}\n"
            f"{hook_note}{url_note}\n"
            f"Write 3-4 tightly paced beats totaling {words_per_ch - 10} to {words_per_ch + 20} spoken words.\n"
            "Available archetypes: kinetic_hook, live_pipeline, versus_battle, live_terminal, telemetry_graph, spotlight_browser.\n"
            "SECURITY & ACCURACY: NEVER emit real-shaped API/bot tokens (always use YOUR_TELEGRAM_BOT_TOKEN). "
            "For messaging bots, clarify local inference vs relay metadata. Prefix estimated numbers with 'Illustrative' or 'Example', "
            "keep hardware RAM limits consistent, and keep Python process tooling consistent (systemd or supervisord). "
            "NEVER use consecutive identical archetypes. NEVER include http:// or https:// in spoken_text, headline, or sublabel.\n\n"
            f"Source brief:\n{source_text[:3800]}"
        )
        ch_beats: LongformChapterBeatsV4Schema = _call_llm_with_retry(ch_sys, ch_user, LongformChapterBeatsV4Schema, attempts=2)
        beats_dicts = [b.model_dump() for b in ch_beats.beats]

        # Conversational linter -> 1-pass rewrite if needed
        issues = lint_conversational_chapter(beats_dicts)
        if issues:
            try:
                rw_user = (
                    f"Rewrite these beats to sound like a sharp human YouTuber talking to a friend "
                    f"(fix: {', '.join(issues)}). Keep all technical facts and the same word count ({words_per_ch} words).\n"
                    f"Beats:\n{json.dumps(beats_dicts, ensure_ascii=False)}"
                )
                rw: LongformChapterBeatsV4Schema = _call_llm_with_retry(ch_sys, rw_user, LongformChapterBeatsV4Schema, attempts=1)
                beats_dicts = [b.model_dump() for b in rw.beats]
            except Exception as rw_exc:
                print(f"[LongformDirector] Non-fatal chapter {idx + 1} rewrite warning: {rw_exc}")

        chapters_out.append({
            "chapter_index": idx + 1,
            "chapter_title": ch_bp.chapter_title,
            "short_stinger_title": ch_bp.short_stinger_title,
            "assigned_source_url": ch_bp.assigned_source_url,
            "takeaway_rule": ch_bp.takeaway_rule,
            "beats": beats_dicts,
        })

    # Mandatory word-count gate before TTS
    cur_words = sum(len(str(b.get("spoken_text") or "").split()) for c in chapters_out for b in c["beats"])
    if cur_words < min_words:
        short_indices = sorted(
            range(len(chapters_out)),
            key=lambda i: sum(len(str(b.get("spoken_text") or "").split()) for b in chapters_out[i]["beats"]),
        )[:3]
        for s_idx in short_indices:
            if cur_words >= min_words:
                break
            ch_cur = chapters_out[s_idx]
            before_w = sum(len(str(b.get("spoken_text") or "").split()) for b in ch_cur["beats"])
            exp_user = (
                f"Expand Chapter {s_idx + 1} ('{ch_cur['chapter_title']}') to 185-220 spoken words with concrete "
                f"technical trade-offs, benchmarks, or CLI flags from the source brief. Maintain natural contractions.\n"
                f"Current beats:\n{json.dumps(ch_cur['beats'], ensure_ascii=False)}\n\n"
                f"Source brief:\n{source_text[:3500]}"
            )
            try:
                expanded: LongformChapterBeatsV4Schema = _call_llm_with_retry(ch_sys, exp_user, LongformChapterBeatsV4Schema, attempts=1)
                ch_cur["beats"] = [b.model_dump() for b in expanded.beats]
                after_w = sum(len(str(b.get("spoken_text") or "").split()) for b in ch_cur["beats"])
                cur_words += (after_w - before_w)
            except Exception as exp_exc:
                print(f"[LongformDirector] Non-fatal chapter {s_idx + 1} expansion warning: {exp_exc}")

    sb_dict: Dict[str, Any] = {
        "title": bp.title,
        "format_mode": "long_16x9",
        "engine_version": "longform_v4",
        "target_duration_min": target_mins,
        "hero_tool_name": bp.hero_tool_name,
        "hero_domain": bp.hero_domain,
        "thumbnail_metric": bp.thumbnail_metric,
        "thumbnail_circled_word": bp.thumbnail_circled_word,
        "thumbnail_category": bp.thumbnail_category,
        "yt_title": bp.yt_title,
        "yt_description": bp.yt_description,
        "yt_tags": bp.yt_tags,
        "chapters": chapters_out,
    }
    return _finalize_timing_estimates(_enforce_v4_structure_and_sanitization(sb_dict))


def synthesize_longform_chapters_audio(
    storyboard: Dict[str, Any],
    work_dir: Path,
    voice_preset: str = "fenrir_investigative",
) -> Dict[str, Any]:
    """
    Synthesize each chapter sequentially with Gemini 3.8 TTS (falling back to Kokoro/Edge),
    align words via faster-whisper, anchor beat & cue_event timestamps to real audio,
    and concatenate chapters with 0.35s breathing pauses.
    """
    chapters_dir = work_dir / "chapters_audio"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    chapters = storyboard.get("chapters") or []
    pause_wav = chapters_dir / "pause_350ms.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "0.35", str(pause_wav),
        ],
        capture_output=True, text=True,
    )

    concat_inputs: List[Path] = []
    chapter_words_list: List[List[Dict[str, Any]]] = []
    chapter_durations: List[float] = []

    for idx, ch in enumerate(chapters):
        ch_dir = chapters_dir / f"ch_{idx + 1:02d}"
        ch_dir.mkdir(parents=True, exist_ok=True)
        beats = ch.get("beats") or []
        ch_text = " ".join(str(b.get("spoken_text") or "").strip() for b in beats).strip()
        narration_beats = [
            {
                "text": str(b.get("spoken_text") or "").strip(),
                "style": str(b.get("delivery_style") or "candid, practical friend-to-friend tone, crisp emphasis on numbers"),
            }
            for b in beats
            if str(b.get("spoken_text") or "").strip()
        ]

        ch_mp3 = synthesize_and_clean_audio(
            ch_text or ch.get("chapter_title") or f"Chapter {idx + 1}",
            ch_dir,
            narration_beats=narration_beats,
            voice_preset=voice_preset,
        )
        ts_data = extract_word_timestamps(ch_mp3, ch_dir / "timestamps.json", canonical_script=ch_text)
        ch_dur = float(ts_data.get("duration") or 0.0)
        if ch_dur <= 0.5:
            ch_dur = max(4.0, len(ch_text.split()) / 2.5)

        ch_wav = ch_dir / "chapter.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(ch_mp3), "-ar", "44100", "-ac", "2", str(ch_wav)],
            capture_output=True, text=True,
        )
        ch["audio_path"] = str(ch_wav if ch_wav.exists() else ch_mp3)
        concat_inputs.append(ch_wav if ch_wav.exists() else ch_mp3)
        if idx < len(chapters) - 1 and pause_wav.exists():
            concat_inputs.append(pause_wav)

        raw_words = [
            {"w": str(w.get("word") or w.get("w") or ""), "start": float(w.get("start") or 0.0), "end": float(w.get("end") or 0.0)}
            for w in (ts_data.get("words") or [])
        ]
        chapter_words_list.append(raw_words)
        chapter_durations.append(ch_dur)

    aligned = align_beats_and_cues_to_whisper(
        chapters=chapters,
        chapter_words_list=chapter_words_list,
        chapter_durations=chapter_durations,
        pause_between_chapters_sec=0.35,
    )

    concat_list = chapters_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in concat_inputs),
        encoding="utf-8",
    )
    full_mp3 = work_dir / "longform_voiceover.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:a", "libmp3lame", "-b:a", "192k", str(full_mp3),
        ],
        capture_output=True, text=True,
    )

    storyboard["chapters"] = aligned["chapters"]
    storyboard["caption_groups"] = aligned["caption_groups"]
    storyboard["total_duration_sec"] = aligned["total_duration_sec"]
    storyboard["chapter_timestamps_text"] = aligned["chapter_timestamps_text"]

    ts_master = work_dir / "longform_timestamps.json"
    ts_master.write_text(
        json.dumps({"duration": aligned["total_duration_sec"], "caption_groups": aligned["caption_groups"]}, indent=2),
        encoding="utf-8",
    )

    return {
        "audio_path": full_mp3,
        "timestamps_path": ts_master,
        "duration_sec": aligned["total_duration_sec"],
        "storyboard": storyboard,
    }
