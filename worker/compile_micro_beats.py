"""
Deterministic Post-Whisper Micro-Beat Compiler & Transition-Safe Chunk Planner (`worker/compile_micro_beats.py`).
Isolated strictly to the 16:9 Long-Form Remotion v4 pipeline (`long_16x9`).
"""

from __future__ import annotations

from worker.longform_preflight import compact_word_boundary, validate_screenshot_sanity
from worker.longform_progression import direct_scene, validate_scene, validate_geometry
import copy
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


_ZERO_COUNTDOWN_TEXT_RE = re.compile(
    r"(?i)^\s*(?:\$?\s*0(?:\.0+)?\s*(?:%|percent|verified)?|0\s+verified|0\s+percent)\s*$"
)
_ZERO_VERIFIED_INLINE_RE = re.compile(r"(?i)\b0(?:\.0+)?\s*(?:%|percent|verified)\b")
_BANNED_VISUAL_PLACEHOLDER_RE = re.compile(
    r"(?i)\b(?:preview\s+only|lorem\s+ipsum|sample\s+text|placeholder|tbd|todo)\b"
)
_ABSTRACT_SHAPE_TAG_RE = re.compile(r"<(?:rect|circle|ellipse|polygon|line)\b", re.IGNORECASE)
_SVG_TEXT_TAG_RE = re.compile(r"<text\b[^>]*>\s*([^<]+?)\s*</text>", re.IGNORECASE)
_UNLABELED_DARK_BOX_RE = re.compile(
    r'fill\s*=\s*["\'](?:#000000|#000|#111|#222|#333|#444|#555|#666|#777|#808080|#888|black|gr[ae]y)["\']',
    re.IGNORECASE,
)


def compact_chapter_header(text: str, max_chars: int = 28) -> str:
    """Compact act/stinger headers strictly on word boundaries (never 'Hidden Mechanis')."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    if len(clean) <= max_chars and len(clean.encode("utf-16-le")) <= max_chars * 2:
        return clean
    return compact_word_boundary(clean, max_chars, strip_trailing_stopwords=True)


def _is_numeric_zero(val: Any) -> bool:
    raw = re.sub(r"[^0-9.\-]", "", str(val if val is not None else ""))
    if not raw or raw in (".", "-", "-."):
        return False
    try:
        return float(raw) == 0.0
    except ValueError:
        return False


def _is_positive_numeric(val: Any) -> bool:
    raw = re.sub(r"[^0-9.\-]", "", str(val if val is not None else ""))
    if not raw or raw in (".", "-", "-."):
        return False
    try:
        return float(raw) > 0.0
    except ValueError:
        return False


def sanitize_no_countdown_zero(scene: Dict[str, Any]) -> List[str]:
    """Strip banned countdown-to-0 / '0 percent' / '0 VERIFIED' opener animations."""
    notes: List[str] = []
    if scene.get("archetype") == "editorial_headline_hook" or ("start_num" in scene or "end_num" in scene):
        has_end_zero = _is_numeric_zero(scene.get("end_num"))
        has_start_pos = _is_positive_numeric(scene.get("start_num"))
        unit_s = str(scene.get("unit") or "")
        badge_s = str(scene.get("badge_text") or "")
        emph_s = str(scene.get("emphasis_text") or "")
        if has_end_zero and (has_start_pos or not str(scene.get("start_num") or "").strip()):
            scene.pop("start_num", None)
            scene.pop("end_num", None)
            if "%" in unit_s or "percent" in unit_s.lower() or "$/mo" in unit_s.lower():
                scene.pop("unit", None)
            notes.append("stripped_countdown_to_zero")
        if _ZERO_COUNTDOWN_TEXT_RE.match(badge_s) or _ZERO_VERIFIED_INLINE_RE.search(badge_s):
            scene.pop("badge_text", None)
            notes.append("stripped_zero_verified_badge")
        if _ZERO_COUNTDOWN_TEXT_RE.match(emph_s) or _ZERO_VERIFIED_INLINE_RE.search(emph_s):
            scene.pop("emphasis_text", None)
            notes.append("stripped_zero_percent_emphasis")

    for field in ("peak_value", "metric_after", "callout_label"):
        val = str(scene.get(field) or "")
        if val and (_ZERO_COUNTDOWN_TEXT_RE.match(val) or re.search(r"(?i)\b0(?:\.0+)?\s*(?:percent|verified)\b", val)):
            scene.pop(field, None)
            notes.append(f"stripped_zero_{field}")

    if isinstance(scene.get("badge_text"), str) and re.search(r"(?i)\b0\s*verified\b", scene["badge_text"]):
        scene.pop("badge_text", None)
        notes.append("stripped_zero_verified_badge")

    return notes


def _is_placeholder_svg_markup(svg: str) -> bool:
    """Detect unlabeled abstract shape placeholders or banned placeholder strings in custom SVG."""
    if not svg or not isinstance(svg, str):
        return False
    if _BANNED_VISUAL_PLACEHOLDER_RE.search(svg):
        return True
    labels = [m.group(1).strip() for m in _SVG_TEXT_TAG_RE.finditer(svg) if m.group(1).strip()]
    shape_count = len(_ABSTRACT_SHAPE_TAG_RE.findall(svg))
    if not labels and shape_count >= 1:
        # Unlabeled yellow/red/purple primitive collage or plain black/grey box placeholder
        low = svg.lower()
        has_primary_collage = sum(
            1
            for token in (
                ("yellow", "#ff0", "#ffff00", "#facc15", "#eab308"),
                ("red", "#f00", "#ff0000", "#ef4444", "#dc2626"),
                ("purple", "#800080", "#a855f7", "#9333ea", "#b7adff", "#7c3aed"),
            )
            if any(c in low for c in token)
        ) >= 2
        if has_primary_collage:
            return True
        if len(labels) == 0 and _UNLABELED_DARK_BOX_RE.search(svg) and "<path" not in low:
            return True
    return False


def sanitize_scene_visual_and_screenshots(scene: Dict[str, Any]) -> List[str]:
    """Enforce no countdown-to-0, clean word-boundary headers, screenshot sanity, and grounded visuals."""
    notes = sanitize_no_countdown_zero(scene)

    if isinstance(scene.get("act_title"), str) and scene["act_title"].strip():
        scene["act_title"] = compact_chapter_header(scene["act_title"], 48)
    stinger = scene.get("stinger")
    if isinstance(stinger, dict) and isinstance(stinger.get("title"), str):
        stinger["title"] = compact_chapter_header(stinger["title"], 28)

    # Screenshot sanity filter on web_capture scenes
    has_capture = bool(
        scene.get("evidence_mode") == "web_capture"
        or scene.get("captured_image_path")
        or scene.get("captured_image_uri")
    )
    if has_capture:
        ok, reasons = validate_screenshot_sanity(
            url=str(scene.get("captured_url") or scene.get("source_url") or ""),
            title=str(scene.get("publication_name") or scene.get("headline") or ""),
            ocr_text=str(scene.get("ocr_text") or scene.get("quote_text") or ""),
            filename=str(scene.get("captured_image_path") or ""),
            cited_source_url=str(scene.get("cited_source_url") or scene.get("source_url") or ""),
        )
        if not ok:
            scene["evidence_mode"] = "press_quote"
            scene.pop("captured_image_path", None)
            scene.pop("captured_image_uri", None)
            scene["focus_box"] = None
            notes.append("rejected_screenshot:" + ",".join(reasons))

    # Reject abstract unlabeled placeholder SVGs on story_metaphor_stage
    if scene.get("svg_markup") and _is_placeholder_svg_markup(str(scene["svg_markup"])):
        scene.pop("svg_markup", None)
        notes.append("stripped_placeholder_svg")

    # Enforce strict beat-to-visual binding on visual payloads
    visual = scene.get("visual")
    if isinstance(visual, dict):
        rows = visual.get("rows")
        if isinstance(rows, list):
            clean_rows = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                lbl = str(row.get("label") or "").strip()
                det = str(row.get("detail") or "").strip()
                if not lbl or not det:
                    continue
                if _BANNED_VISUAL_PLACEHOLDER_RE.search(lbl) or _BANNED_VISUAL_PLACEHOLDER_RE.search(det):
                    continue
                clean_rows.append(row)
            if len(clean_rows) >= 2:
                visual["rows"] = clean_rows
            elif visual.get("kind") in ("terminal", "code", "comparison", "architecture"):
                # Cannot keep an ungrounded/placeholder structured diagram; drop visual cleanly.
                scene.pop("visual", None)
                notes.append("dropped_ungrounded_visual")
        if isinstance(scene.get("visual"), dict) and isinstance(scene["visual"].get("concept"), str):
            scene["visual"]["concept"] = compact_chapter_header(scene["visual"]["concept"], 46)

    return notes


ALLOWED_PRIMITIVES: Tuple[str, ...] = (
    "reveal_element",
    "camera_punch",
    "highlight_sweep",
    "path_pulse",
    "stat_pop",
)

ALLOWED_INTENSITIES: Tuple[str, ...] = ("punch", "breathe")

_CONTRADICTION_WORDS = {
    "but", "yet", "actually", "never", "broken", "instead", "stop", "wrong",
    "zero", "not", "trap", "catch", "until", "without", "while", "however",
    "losing", "hidden", "tax", "wait", "actually", "except", "actually",
}

_ARCHETYPE_CYCLE: Tuple[str, ...] = (
    "mechanism_flow",
    "clash_scorecard",
    "evidence_press_card",
    "economics_chart",
    "timeline_escalation",
)

_CAMERA_PRESETS: Tuple[Dict[str, float], ...] = (
    {"x": 0.0, "y": 0.0, "scale": 1.0},
    {"x": -110.0, "y": -18.0, "scale": 1.13},
    {"x": 95.0, "y": 14.0, "scale": 1.10},
    {"x": -65.0, "y": 24.0, "scale": 1.16},
    {"x": 70.0, "y": -24.0, "scale": 1.08},
)

_ACTION_TO_PRIMITIVE: Dict[str, str] = {
    "slash": "highlight_sweep",
    "morph": "stat_pop",
    "highlight_quote": "highlight_sweep",
    "pulse_path": "path_pulse",
    "draw_chart": "stat_pop",
    "highlight_row": "reveal_element",
    "pop_milestone": "reveal_element",
    "pop_badge": "stat_pop",
    "reveal_cue": "reveal_element",
}

_PRIMITIVE_TO_SFX: Dict[str, str] = {
    "reveal_element": "wood_tick",
    "camera_punch": "soft_thud",
    "highlight_sweep": "airy_whoosh",
    "path_pulse": "wood_tick",
    "stat_pop": "alert_chime",
}


def _flatten_words(storyboard: Dict[str, Any], words: Optional[Sequence[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    raw = list(words or storyboard.get("words") or [])
    if not raw:
        for grp in storyboard.get("caption_groups") or []:
            for w in grp.get("words") or []:
                raw.append(w)
    cleaned: List[Dict[str, Any]] = []
    for w in raw:
        txt = str(w.get("w") or w.get("word") or "").strip()
        if not txt:
            continue
        st = float(w.get("start") or 0.0)
        en = max(st + 0.04, float(w.get("end") or (st + 0.12)))
        cleaned.append({"w": txt, "start": round(st, 3), "end": round(en, 3)})
    cleaned.sort(key=lambda item: item["start"])
    return cleaned


def _nearest_word_boundary(
    words: Sequence[Dict[str, Any]],
    target_t: float,
    lo: float,
    hi: float,
    prefer_punctuation: bool = False,
) -> float:
    """Snap `target_t` to the nearest Whisper word start strictly within `[lo, hi]`."""
    cands: List[Tuple[float, float]] = []
    for idx, w in enumerate(words):
        t = float(w["start"])
        if lo <= t <= hi:
            score = abs(t - target_t)
            if prefer_punctuation and idx > 0:
                prev_w = str(words[idx - 1].get("w") or "").strip()
                if prev_w.endswith((".", "!", "?", ";", ",")):
                    score -= 0.25
            cands.append((score, t))
    if not cands:
        return round(max(lo, min(hi, target_t)), 3)
    cands.sort(key=lambda x: x[0])
    return round(cands[0][1], 3)


def _words_in_window(words: Sequence[Dict[str, Any]], start_sec: float, end_sec: float) -> str:
    picked = [
        str(w["w"]).strip()
        for w in words
        if float(w["start"]) >= start_sec - 0.05 and float(w["start"]) < end_sec - 0.05
    ]
    return " ".join(picked).strip()


_ARCHETYPE_OWNED_FIELDS: Dict[str, Tuple[str, ...]] = {
    "mechanism_flow": ("nodes", "flow_mode", "metric_before", "metric_after"),
    "clash_scorecard": ("rows", "left_title", "right_title", "verdict_text"),
    "economics_chart": ("series", "y_unit", "y_max", "y_min", "x_labels", "peak_label", "peak_value", "alert_callout"),
    "timeline_escalation": ("milestones",),
    "story_metaphor_stage": ("svg_markup", "metaphor_caption"),
    "evidence_press_card": ("source_url", "focus_box", "captured_image_path", "captured_image_uri", "publication_name", "quote_text", "highlight_phrase", "callout_label"),
    "editorial_headline_hook": ("start_num", "end_num", "unit", "emphasis_text", "badge_text"),
    "waffle_grid": ("totalCount", "before", "after", "geometry_evidence"),
    "icon_array_analogy": ("totalCount", "idleCount", "icon", "iconType", "beforeLabel", "afterLabel", "geometry_evidence"),
    "parallel_track": ("tracks", "unit", "geometry_evidence"),
    "isometric_stack": ("items", "variant", "geometry_evidence"),
    "radial_map": ("entries",),
    "ranked_pillars": ("entries",),
    "live_code_tdd": ("entries",),
    "scrubbing_timeline_ruler": ("entries",),
    "animated_cta_card": ("entries", "cta"),
}
_ALL_ARCHETYPE_SPECIFIC_FIELDS: Tuple[str, ...] = tuple(
    dict.fromkeys(f for fields in _ARCHETYPE_OWNED_FIELDS.values() for f in fields)
)


def _clear_stale_archetype_payloads(scene: Dict[str, Any], new_arch: str) -> None:
    """Remove payloads belonging to another archetype when splitting or swapping scenes."""
    keep = set(_ARCHETYPE_OWNED_FIELDS.get(new_arch, ()))
    for field in _ALL_ARCHETYPE_SPECIFIC_FIELDS:
        if field not in keep:
            scene.pop(field, None)
    scene.pop("visual", None)
    if new_arch != "evidence_press_card":
        scene["source_url"] = ""
        scene["focus_box"] = None


def _split_scenes_to_four_to_six_seconds(
    chapters: Sequence[Dict[str, Any]],
    words: Sequence[Dict[str, Any]],
    total_speech_sec: float,
) -> Tuple[List[Dict[str, Any]], List[List[float]], List[Dict[str, Any]]]:
    """
    Break act beats into tightly paced 4.0s-6.0s scenes (hard cap <= 6.5s) aligned to Whisper word boundaries,
    producing act_bounds[] for Acts 1-6 and preventing consecutive duplicate archetypes.
    """
    scenes: List[Dict[str, Any]] = []
    act_bounds: List[List[float]] = []
    acts_meta: List[Dict[str, Any]] = []

    for ch_idx, ch in enumerate(chapters):
        act_num = int(ch.get("chapter_index") or (ch_idx + 1))
        act_title = compact_chapter_header(str(ch.get("chapter_title") or ch.get("act_title") or f"Act {act_num}"), 48)
        stinger_title = compact_chapter_header(str(ch.get("short_stinger_title") or act_title), 28)
        beats = list(ch.get("beats") or [])
        if not beats:
            continue

        ch_start = float(ch.get("start_sec") if ch.get("start_sec") is not None else beats[0].get("start_sec") or 0.0)
        ch_end = float(ch.get("end_sec") if ch.get("end_sec") is not None else beats[-1].get("end_sec") or (ch_start + 5.0))
        act_bounds.append([round(ch_start, 3), round(ch_end, 3)])
        acts_meta.append({
            "act_index": act_num,
            "title": act_title,
            "short_stinger_title": stinger_title,
            "start_sec": round(ch_start, 3),
            "end_sec": round(ch_end, 3),
        })

        # Split any beat > 5.8s into 4.0s-5.7s segments snapped to Whisper word boundaries
        raw_segments: List[Dict[str, Any]] = []
        for b_idx, beat in enumerate(beats):
            b_start = float(beat.get("start_sec") or ch_start)
            b_end = float(beat.get("end_sec") or ch_end)
            if b_idx == len(beats) - 1 and ch_idx < len(chapters) - 1:
                next_ch_start = float(chapters[ch_idx + 1].get("start_sec") or b_end)
                if next_ch_start > b_end and next_ch_start - b_end <= 0.6:
                    b_end = next_ch_start
            dur = max(1.0, b_end - b_start)
            if dur <= 5.8:
                seg = copy.deepcopy(beat)
                seg["start_sec"] = round(b_start, 3)
                seg["end_sec"] = round(b_end, 3)
                seg["act_index"] = act_num
                seg["act_title"] = act_title
                seg["stinger"] = beat.get("stinger") if b_idx == 0 and act_num >= 2 else None
                raw_segments.append(seg)
                continue

            # Determine number of sub-segments in 4.0s-5.6s each
            n_parts = max(2, int((dur + 4.8) // 5.0))
            step = dur / n_parts
            while step > 5.6:
                n_parts += 1
                step = dur / n_parts

            cuts: List[float] = [b_start]
            for k in range(1, n_parts):
                prev_c = cuts[-1]
                remaining = n_parts - k
                ideal = min(prev_c + 5.1, b_end - remaining * 3.9)
                lo = max(prev_c + 3.8, b_end - remaining * 5.7)
                hi = min(prev_c + 5.7, b_end - remaining * 3.8)
                if lo > hi:
                    split_t = round((prev_c + b_end - remaining * 4.0) * 0.5, 3)
                else:
                    split_t = _nearest_word_boundary(words, ideal, lo, hi, prefer_punctuation=True)
                cuts.append(split_t)
            cuts.append(b_end)

            base_arch = str(beat.get("archetype") or "mechanism_flow")
            for p_i in range(len(cuts) - 1):
                seg = copy.deepcopy(beat)
                seg["start_sec"] = round(cuts[p_i], 3)
                seg["end_sec"] = round(cuts[p_i + 1], 3)
                seg["act_index"] = act_num
                seg["act_title"] = act_title
                seg["stinger"] = beat.get("stinger") if (b_idx == 0 and p_i == 0 and act_num >= 2) else None
                if p_i > 0:
                    prev_seg_arch = raw_segments[-1].get("archetype") if raw_segments else base_arch
                    alt_arch = next((a for a in _ARCHETYPE_CYCLE if a != prev_seg_arch and a != base_arch), _ARCHETYPE_CYCLE[p_i % len(_ARCHETYPE_CYCLE)])
                    seg["archetype"] = alt_arch
                    _clear_stale_archetype_payloads(seg, alt_arch)
                    seg["evidence_mode"] = "press_quote" if alt_arch == "evidence_press_card" else seg.get("evidence_mode", "press_quote")
                    w_slice = _words_in_window(words, seg["start_sec"], seg["end_sec"])
                    if w_slice:
                        seg["spoken_text"] = w_slice
                    seg["cue_events"] = []
                else:
                    seg["cue_events"] = [
                        ev for ev in (beat.get("cue_events") or [])
                        if float(ev.get("abs_sec") or (b_start + float(ev.get("t_sec") or 0.0))) < seg["end_sec"] - 0.1
                    ]
                raw_segments.append(seg)

        # Merge any undersized < 3.6s sliver inside an act if combined <= 5.9s
        merged: List[Dict[str, Any]] = []
        for seg in raw_segments:
            seg_dur = seg["end_sec"] - seg["start_sec"]
            if merged and seg_dur < 3.6 and (seg["end_sec"] - merged[-1]["start_sec"]) <= 5.9:
                merged[-1]["end_sec"] = seg["end_sec"]
                merged[-1]["spoken_text"] = f"{merged[-1].get('spoken_text', '')} {seg.get('spoken_text', '')}".strip()
                merged[-1]["cue_events"] = list(merged[-1].get("cue_events") or []) + list(seg.get("cue_events") or [])
            else:
                merged.append(seg)

        scenes.extend(merged)

    if not scenes:
        raise ValueError("Storyboard contains no scenes/beats to compile.")

    # Enforce consecutive non-repeating archetypes across all scenes
    for i in range(1, len(scenes)):
        if scenes[i].get("archetype") == scenes[i - 1].get("archetype"):
            prev_a = scenes[i - 1].get("archetype")
            next_a = scenes[i + 1].get("archetype") if i + 1 < len(scenes) else None
            alt = next((a for a in _ARCHETYPE_CYCLE if a != prev_a and a != next_a), _ARCHETYPE_CYCLE[i % len(_ARCHETYPE_CYCLE)])
            scenes[i]["archetype"] = alt
            _clear_stale_archetype_payloads(scenes[i], alt)

    # Ensure Act 1 Scene 0 stays editorial_headline_hook
    if scenes[0].get("archetype") != "editorial_headline_hook":
        scenes[0]["archetype"] = "editorial_headline_hook"
        _clear_stale_archetype_payloads(scenes[0], "editorial_headline_hook")
    return scenes, act_bounds, acts_meta


def _find_contradiction_time(words: Sequence[Dict[str, Any]], fps: int) -> float:
    lo_t = int(1.5 * fps) / float(fps)
    hi_t = int(2.85 * fps) / float(fps)
    for w in words:
        t = float(w["start"])
        if t < lo_t:
            continue
        if t > hi_t:
            break
        tok = re.sub(r"[^a-z0-9]", "", str(w["w"]).lower())
        if tok in _CONTRADICTION_WORDS:
            return t
    # Otherwise pick nearest spoken word around 1.85s (well inside [1.5s, 2.00s])
    return _nearest_word_boundary(words, 1.85, lo_t, min(hi_t, 1.98), prefer_punctuation=False)


def _pick_distinct_primitive_and_target(
    candidate_primitive: str,
    candidate_target: int,
    prev_pair: Optional[Tuple[str, int]],
    step_seed: int,
) -> Tuple[str, int]:
    prim = candidate_primitive if candidate_primitive in ALLOWED_PRIMITIVES else "reveal_element"
    tgt = max(0, int(candidate_target)) % 4
    if prev_pair is not None and (prim, tgt) == prev_pair:
        # Advance target_index first, then cycle primitive
        tgt = (tgt + 1) % 3
        if (prim, tgt) == prev_pair:
            prim = ALLOWED_PRIMITIVES[(ALLOWED_PRIMITIVES.index(prim) + 1 + step_seed) % len(ALLOWED_PRIMITIVES)]
    return prim, tgt


def _camera_for_step(
    primitive: str,
    intensity: str,
    prev_camera: Dict[str, float],
    step_idx: int,
) -> Dict[str, float]:
    if intensity == "breathe":
        # Subtle slow focal push
        scale = 1.07 if prev_camera.get("scale", 1.0) <= 1.04 else 1.04
        return {"x": 0.0, "y": -10.0, "scale": scale}
    if primitive == "camera_punch":
        # Guarantee |dx| >= 50 or |dscale| >= 0.09 vs previous camera
        cands = (
            {"x": -115.0, "y": -20.0, "scale": 1.14},
            {"x": 105.0, "y": 16.0, "scale": 1.12},
            {"x": -65.0, "y": 22.0, "scale": 1.17},
            {"x": 75.0, "y": -22.0, "scale": 1.09},
        )
        for offset in range(len(cands)):
            cand = cands[(step_idx + offset) % len(cands)]
            if abs(cand["x"] - prev_camera.get("x", 0.0)) >= 50.0 or abs(cand["scale"] - prev_camera.get("scale", 1.0)) >= 0.09:
                return dict(cand)
    preset = _CAMERA_PRESETS[step_idx % len(_CAMERA_PRESETS)]
    return dict(preset)


def compile_micro_beats(
    storyboard: Dict[str, Any],
    words: Optional[Sequence[Dict[str, Any]]] = None,
    fps: Optional[int] = None,
    finale_hold_sec: float = 0.65,
    evidence_bundle: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Compile deterministic Remotion v4 `props.json` with transition-safe frame geometry,
    <= 2.00s micro-beats, FPS-relative 0-3s hook locking, and fail-fast validation.
    """
    resolved_fps = max(12, min(60, int(fps or os.getenv("LONGFORM_FPS", "24") or "24")))
    clean_words = _flatten_words(storyboard, words=words)
    chapters = copy.deepcopy(storyboard.get("chapters") or [])

    base_speech_dur = float(
        storyboard.get("total_duration_sec")
        or (chapters[-1].get("end_sec") if chapters else 0.0)
        or (clean_words[-1]["end"] if clean_words else 6.0)
    )
    total_dur_sec = round(base_speech_dur + max(0.0, float(finale_hold_sec)), 3)
    duration_in_frames = max(24, int(round(total_dur_sec * resolved_fps)))
    total_dur_sec = round(duration_in_frames / float(resolved_fps), 3)

    scenes, act_bounds, acts_meta = _split_scenes_to_four_to_six_seconds(chapters, clean_words, base_speech_dur)
    if act_bounds:
        act_bounds[-1][1] = total_dur_sec
    if acts_meta:
        acts_meta[-1]["end_sec"] = total_dur_sec

    # Ensure last scene stays <= 6.5s even after finale_hold_sec
    last_s = scenes[-1]
    last_s["end_sec"] = total_dur_sec
    if (last_s["end_sec"] - last_s["start_sec"]) > 6.3 and (last_s["end_sec"] - last_s["start_sec"]) <= 12.0:
        mid_lo = last_s["start_sec"] + 3.8
        mid_hi = min(last_s["start_sec"] + 5.5, total_dur_sec - 3.6)
        if mid_lo <= mid_hi:
            split_t = _nearest_word_boundary(clean_words, last_s["start_sec"] + 4.8, mid_lo, mid_hi, prefer_punctuation=True)
            clone = copy.deepcopy(last_s)
            last_s["end_sec"] = split_t
            clone["start_sec"] = split_t
            clone["end_sec"] = total_dur_sec
            clone["stinger"] = None
            prev_a = str(last_s.get("archetype") or "timeline_escalation")
            new_arch = next((a for a in _ARCHETYPE_CYCLE if a != prev_a), "clash_scorecard")
            clone["archetype"] = new_arch
            _clear_stale_archetype_payloads(clone, new_arch)
            clone["cue_events"] = []
            w_slice = _words_in_window(clean_words, clone["start_sec"], clone["end_sec"])
            if w_slice:
                clone["spoken_text"] = w_slice
            scenes.append(clone)

    # Clear & mark final scene
    for sc in scenes:
        sc.pop("is_final_beat", None)
    scenes[-1]["is_final_beat"] = True

    # Frame geometry matching Remotion <TransitionSeries> with exact transition overlap
    t_frames = max(1, min(12, int(os.getenv("LONGFORM_TRANSITION_FRAMES", "8"))))
    n_scenes = len(scenes)
    start_frames: List[int] = [0]
    for i in range(1, n_scenes):
        rem_scenes = n_scenes - i
        min_start = start_frames[-1] + max(16, t_frames + 8)
        max_start = duration_in_frames - rem_scenes * max(16, t_frames + 8)
        raw_sf = int(round(float(scenes[i]["start_sec"]) * resolved_fps))
        sf = max(min_start, min(max_start, raw_sf))
        start_frames.append(sf)

    transition_windows: List[List[int]] = []
    for i, sc in enumerate(scenes):
        sf = start_frames[i]
        ef = start_frames[i + 1] if i + 1 < n_scenes else duration_in_frames
        span = ef - sf
        t_out = t_frames if i < n_scenes - 1 else 0
        sc["scene_index"] = i
        sc["startFrame"] = sf
        sc["durationInFrames"] = span + t_out
        sc["transitionOutFrames"] = t_out
        sc["start_sec"] = round(sf / float(resolved_fps), 3)
        sc["end_sec"] = round(ef / float(resolved_fps), 3)
        if t_out > 0:
            transition_windows.append([ef, ef + t_out - 1])

    # Build micro-beats scene by scene + Dead-Gap Injector (2.00s threshold)
    prev_pair: Optional[Tuple[str, int]] = None
    prev_intensity = "breathe"
    prev_camera: Dict[str, float] = {"x": 0.0, "y": 0.0, "scale": 1.0}
    last_global_t = 0.0
    step_counter = 0
    evidence_issues: List[str] = []
    hook_contradiction_t = _find_contradiction_time(clean_words, resolved_fps)

    min_b2_f = int(1.5 * resolved_fps)
    max_b2_f = int(2.85 * resolved_fps)
    max_b1_f = min(int(0.25 * resolved_fps), int(0.4 * resolved_fps))

    for s_idx, sc in enumerate(scenes):
        s_start = float(sc["start_sec"])
        s_end = float(sc["end_sec"])
        seed_mbs: List[Dict[str, Any]] = []

        if s_idx == 0:
            # Beat 1 locked inside 0 <= frame <= min(0.25*fps, 0.4*fps), full contrast at frame 0
            b1_frame = max(0, min(max_b1_f, 0))
            b1_t = round(b1_frame / float(resolved_fps), 3)
            seed_mbs.append({
                "t_sec": b1_t,
                "frame": b1_frame,
                "primitive": "reveal_element",
                "target_index": 0,
                "intensity": "punch",
                "camera": {"x": 0.0, "y": 0.0, "scale": 1.0},
                "sfx": "soft_thud",
            })

            # Beat 2 clamped strictly inside [int(1.5*fps), int(2.85*fps)]
            raw_b2_f = int(round(hook_contradiction_t * resolved_fps))
            b2_frame = max(min_b2_f, min(max_b2_f, raw_b2_f))
            # Avoid pushing past s_end if a tiny synthetic scene ends early
            b2_frame = min(b2_frame, max(min_b2_f, int((s_end - 0.3) * resolved_fps)))
            b2_t = round(b2_frame / float(resolved_fps), 3)
            hook_contradiction_t = b2_t
            seed_mbs.append({
                "t_sec": b2_t,
                "frame": b2_frame,
                "primitive": "highlight_sweep",
                "target_index": 1,
                "intensity": "punch",
                "camera": {"x": -110.0, "y": -18.0, "scale": 1.13},
                "sfx": "soft_thud",
            })
        else:
            # Convert cue_events inside [s_start, s_end) into initial anchors
            for c_i, ev in enumerate(sc.get("cue_events") or []):
                abs_t = float(ev.get("abs_sec") or (s_start + float(ev.get("t_sec") or 0.0)))
                if s_start + 0.05 <= abs_t <= s_end - 0.25:
                    act_name = str(ev.get("action") or "reveal_cue")
                    prim = _ACTION_TO_PRIMITIVE.get(act_name, "reveal_element")
                    seed_mbs.append({
                        "t_sec": round(abs_t, 3),
                        "frame": int(round(abs_t * resolved_fps)),
                        "primitive": prim,
                        "target_index": int(ev.get("target_index") if ev.get("target_index") is not None else c_i),
                        "intensity": "punch",
                        "sfx": str(ev.get("sfx") or _PRIMITIVE_TO_SFX.get(prim, "wood_tick")),
                    })

        # Ensure first anchor of scene s_idx > 0 is soon enough after s_start & last_global_t (<= 1.95s gap)
        if s_idx > 0:
            first_limit = min(s_start + 0.35, last_global_t + 1.92, s_end - 0.4)
            if not seed_mbs or seed_mbs[0]["t_sec"] > first_limit + 0.01:
                init_t = _nearest_word_boundary(
                    clean_words,
                    min(s_start + 0.15, first_limit),
                    max(s_start + 0.04, last_global_t + 0.4),
                    max(s_start + 0.08, first_limit),
                )
                seed_mbs.insert(0, {
                    "t_sec": init_t,
                    "frame": int(round(init_t * resolved_fps)),
                    "primitive": "reveal_element",
                    "target_index": 0,
                    "intensity": "punch",
                    "sfx": "airy_whoosh",
                })

        # Deduplicate anchors closer than 0.65s (keeping Hook Beat 1 & Beat 2)
        seed_mbs.sort(key=lambda m: m["t_sec"])
        deduped: List[Dict[str, Any]] = []
        for m in seed_mbs:
            if not deduped or (m["t_sec"] - deduped[-1]["t_sec"]) >= 0.65 or (s_idx == 0 and len(deduped) < 2):
                deduped.append(m)

        # Dead-Gap Injector (2.00s threshold): walk from s_start (and prev micro-beat) through s_end
        injected: List[Dict[str, Any]] = []
        cycle_idx = 0
        seq_primitives = ("reveal_element", "highlight_sweep", "camera_punch", "stat_pop", "path_pulse")
        cursor_t = s_start if s_idx == 0 else min(last_global_t, s_start)

        for anchor in deduped:
            a_t = float(anchor["t_sec"])
            while (a_t - cursor_t) > 2.00:
                target_t = cursor_t + 1.85
                lo = cursor_t + 1.25
                hi = min(cursor_t + 1.97, a_t - 0.35)
                if lo > hi:
                    snap_t = round((cursor_t + a_t) * 0.5, 3)
                else:
                    snap_t = _nearest_word_boundary(clean_words, target_t, lo, hi)
                inj_f = int(round(snap_t * resolved_fps))
                if s_idx == 0 and snap_t <= 2.85:
                    inj_f = min(inj_f, max_b2_f)
                snap_t = round(inj_f / float(resolved_fps), 3)
                prim_c = seq_primitives[cycle_idx % len(seq_primitives)]
                injected.append({
                    "t_sec": snap_t,
                    "frame": inj_f,
                    "primitive": prim_c,
                    "target_index": cycle_idx % 3,
                    "intensity": "breathe" if cycle_idx % 3 == 2 else "punch",
                    "sfx": _PRIMITIVE_TO_SFX.get(prim_c, "wood_tick"),
                })
                cursor_t = snap_t
                cycle_idx += 1
            injected.append(anchor)
            cursor_t = a_t

        # Also cover tail of this scene up to s_end (for final scene max 2.0s tail; for middle scenes max 1.85s before s_end)
        tail_ceiling = 2.00 if sc.get("is_final_beat") else 1.75
        while (s_end - cursor_t) > tail_ceiling:
            target_t = cursor_t + 1.75
            lo = cursor_t + 1.20
            hi = min(cursor_t + 1.96, s_end - 0.25)
            if lo > hi:
                break
            snap_t = _nearest_word_boundary(clean_words, target_t, lo, hi)
            inj_f = int(round(snap_t * resolved_fps))
            snap_t = round(inj_f / float(resolved_fps), 3)
            prim_c = seq_primitives[cycle_idx % len(seq_primitives)]
            injected.append({
                "t_sec": snap_t,
                "frame": inj_f,
                "primitive": prim_c,
                "target_index": (cycle_idx + len(injected)) % 3,
                "intensity": "breathe" if (len(injected) % 3 == 2 and not sc.get("is_final_beat")) else "punch",
                "sfx": _PRIMITIVE_TO_SFX.get(prim_c, "wood_tick"),
            })
            cursor_t = snap_t
            cycle_idx += 1

        # Guarantee at least 2 micro-beats per scene
        if len(injected) < 2 and (s_end - s_start) >= 1.5:
            extra_t = _nearest_word_boundary(clean_words, s_start + (s_end - s_start) * 0.55, s_start + 0.7, s_end - 0.25)
            injected.append({
                "t_sec": extra_t,
                "frame": int(round(extra_t * resolved_fps)),
                "primitive": "camera_punch",
                "target_index": 1,
                "intensity": "punch",
                "sfx": "wood_tick",
            })
            injected.sort(key=lambda m: m["t_sec"])

        # Normalize primitives, sequential target_index anti-repeat, alternating intensity, and camera coordinates
        final_mbs: List[Dict[str, Any]] = []
        for m_i, mb in enumerate(injected):
            t_val = round(float(mb["t_sec"]), 3)
            f_val = int(round(t_val * resolved_fps))
            if s_idx == 0 and m_i == 0:
                f_val = max(0, min(max_b1_f, f_val))
                t_val = round(f_val / float(resolved_fps), 3)
            elif s_idx == 0 and mb.get("sfx") == "soft_thud" and min_b2_f <= f_val <= max_b2_f:
                f_val = max(min_b2_f, min(max_b2_f, f_val))
                t_val = round(f_val / float(resolved_fps), 3)

            cand_prim = str(mb.get("primitive") or "reveal_element")
            cand_tgt = int(mb.get("target_index") if mb.get("target_index") is not None else m_i % 3)
            prim, tgt = _pick_distinct_primitive_and_target(cand_prim, cand_tgt, prev_pair, step_counter)
            if s_idx == 0 and m_i == 0:
                prim, tgt = "reveal_element", 0

            intensity = str(mb.get("intensity") or "punch")
            if intensity not in ALLOWED_INTENSITIES or (intensity == "breathe" and prev_intensity == "breathe") or (s_idx == 0 and m_i <= 1):
                intensity = "punch"

            cam = _camera_for_step(prim, intensity, prev_camera, step_counter)
            if s_idx == 0 and m_i == 0:
                cam = {"x": 0.0, "y": 0.0, "scale": 1.0}

            sfx_val = mb.get("sfx") or _PRIMITIVE_TO_SFX.get(prim, "wood_tick")
            normalized = {
                "t_sec": t_val,
                "frame": f_val,
                "primitive": prim,
                "target_index": tgt,
                "intensity": intensity,
                "camera": cam,
                "sfx": sfx_val,
            }
            final_mbs.append(normalized)
            prev_pair = (prim, tgt)
            prev_intensity = intensity
            prev_camera = cam
            last_global_t = t_val
            step_counter += 1

        sc["micro_beats"] = final_mbs
        for key in ("totalCount","before","after","idleCount","icon","iconType","surface","contrastInvert","kicker","beforeLabel","afterLabel","tracks","items","variant"):
            if sc.get(key) is None:
                sc.pop(key,None)
        if sc.get("reading_hold") and sc["archetype"] in ("clash_scorecard","evidence_press_card"):
            sc["readingHoldFrames"]=min(round(.65*resolved_fps),(sc["durationInFrames"]-sc["transitionOutFrames"])//4)
        sanitize_scene_visual_and_screenshots(sc)
        if evidence_bundle is not None:
            ev_notes = _enforce_scene_evidence_gate(sc, s_idx, evidence_bundle)
            if ev_notes:
                evidence_issues.extend(ev_notes)
        prev_trans = scenes[s_idx - 1].get("transition") if s_idx > 0 else None
        direct_scene(sc, resolved_fps, clean_words, prev_transition=prev_trans)

    _fallback_invalid_geometry_scenes(scenes, resolved_fps, clean_words)

    # Collect audio dynamic cue timestamps
    act5_start = act_bounds[4][0] if len(act_bounds) >= 5 else round(total_dur_sec * 0.68, 3)
    act3_start = act_bounds[2][0] if len(act_bounds) >= 3 else round(total_dur_sec * 0.34, 3)

    props: Dict[str, Any] = {
        "fps": resolved_fps,
        "width": 1920,
        "height": 1080,
        "durationInFrames": duration_in_frames,
        "total_duration_sec": total_dur_sec,
        "finale_hold_sec": round(float(finale_hold_sec), 3),
        "title": storyboard.get("title") or "",
        "hero_tool_name": storyboard.get("hero_tool_name") or "",
        "hero_domain": storyboard.get("hero_domain") or "github.com",
        "scenes": scenes,
        "act_bounds": act_bounds,
        "acts_meta": acts_meta,
        "transition_windows": transition_windows,
        "caption_groups": storyboard.get("caption_groups") or [],
        "audio_cues": {
            "tension_riser_targets": [act3_start, act5_start],
            "bgm_drop_times": [hook_contradiction_t, round(act5_start + 0.35, 3)],
        },
    }
    if evidence_issues:
        props["evidence_validation_issues"] = evidence_issues

    # Keep the final subtitle visible during the existing silent outro; no word is retimed.
    if props["caption_groups"] and 0 < total_dur_sec-props["caption_groups"][-1]["end_sec"] <= 1.2:
        props["caption_groups"] = copy.deepcopy(props["caption_groups"])
        props["caption_groups"][-1]["end_sec"]=total_dur_sec
    validate_micro_beats(props)
    return props


def _enforce_scene_evidence_gate(scene: Dict[str, Any], s_idx: int, evidence_bundle: Any) -> List[str]:
    """Pre-render evidence gate: log and strip/downgrade ungrounded visual payloads cleanly."""
    from worker.verified_evidence import validate_visual_matches_evidence

    issues = validate_visual_matches_evidence(scene, evidence_bundle)
    if not issues:
        return []
    print(f"[CompileMicroBeats] Scene {s_idx} failed evidence gate ({len(issues)} issues): {issues[:4]}")
    joined = " ".join(issues)
    # Repair first, then fail closed if the scene still contradicts verified evidence.
    if "visual." in joined:
        scene.pop("visual", None)
    if "nodes[" in joined:
        scene.pop("nodes", None)
    if "rows[" in joined or "duplicate_row_comparison" in joined:
        scene.pop("rows", None)
    if "series[" in joined or "chart_" in joined:
        scene.pop("series", None)
    if "milestones[" in joined:
        scene.pop("milestones", None)
    if "svg_markup" in joined:
        scene.pop("svg_markup", None)
    if "start_num" in joined or "end_num" in joined:
        scene.pop("start_num", None)
        scene.pop("end_num", None)
    if "metric_before" in joined or "metric_after" in joined:
        scene.pop("metric_before", None)
        scene.pop("metric_after", None)
    if "peak_value" in joined:
        scene.pop("peak_value", None)
    if ":code" in joined or "unverified_code_or_command:code" in joined:
        scene.pop("code", None)
    if "entries[" in joined:
        scene.pop("entries", None)
    if any(k in joined for k in ("items[", "tracks[", "duplicate_before_after")):
        arch = "story_metaphor_stage"
        scene["archetype"] = arch
        _clear_stale_archetype_payloads(scene, arch)
    scene["evidence_stripped"] = True
    scene["evidence_violations"] = issues[:12]
    remaining = validate_visual_matches_evidence(scene, evidence_bundle)
    if remaining:
        raise ValueError(
            f"Scene {s_idx} failed evidence gate after repair: {remaining[:4]}"
        )
    print(f"[CompileMicroBeats] Scene {s_idx} evidence gate repaired by stripping ungrounded payloads.")
    return [f"scene[{s_idx}]:{iss}" for iss in issues]


def compute_visual_fingerprint(props_or_storyboard: Dict[str, Any]) -> Dict[str, Any]:
    """Delegate canonical visual fingerprint calculation to `worker.fetchup_motion`."""
    from worker.fetchup_motion import build_visual_fingerprint
    return build_visual_fingerprint(props_or_storyboard)


def compute_structural_similarity(fp_a: Dict[str, Any], fp_b: Dict[str, Any]) -> float:
    """Delegate structural fingerprint similarity scoring to `worker.fetchup_motion`."""
    from worker.fetchup_motion import compare_visual_fingerprints
    report = compare_visual_fingerprints(fp_a, [fp_b])
    return float(report.get("max_similarity") or 0.0)


def _fallback_invalid_geometry_scenes(
    scenes: List[Dict[str, Any]],
    fps: int,
    words: Sequence[Dict[str, Any]],
) -> None:
    """Keep compile from aborting on one broken geometry scene by swapping to story_metaphor_stage."""
    timeline_keys = (
        "startFrame", "durationInFrames", "transitionOutFrames", "start_sec", "end_sec",
        "scene_index", "act_index", "act_title", "stinger", "is_final_beat", "micro_beats",
    )
    for idx, scene in enumerate(scenes):
        try:
            validate_geometry(scene)
        except ValueError as exc:
            from worker.longform_resilience import build_full_canvas_scene_fallback
            print(
                f"[CompileMicroBeats] Scene {idx} failed {scene.get('archetype')} geometry ({str(exc)[:140]}); "
                "swapping to story_metaphor_stage."
            )
            fallback = build_full_canvas_scene_fallback(scene, idx)
            for key in timeline_keys:
                if key in scene:
                    fallback[key] = scene[key]
            fallback["purpose"] = "explain"
            scenes[idx] = fallback
            direct_scene(fallback, fps, words)


def validate_micro_beats(props: Dict[str, Any]) -> None:
    """
    Fail-fast micro-beat validator raising `ValueError` on any violation:
      1. First micro-beat > 0.25s, or fewer than 2 micro-beats inside <= int(2.85 * fps)
      2. Any consecutive micro-beat gap > 2.05s (50ms word-snap slack over 2.00s injector)
      3. Any consecutive identical (primitive, target_index) pair, or consecutive "breathe"
      4. Ending tail after final micro-beat > 2.4s
      5. Any scene exceeding 6.5s effective span
    """
    fps = int(props.get("fps") or 0)
    if fps <= 0:
        raise ValueError("Invalid fps in props.")
    duration_frames = int(props.get("durationInFrames") or 0)
    if duration_frames <= 0:
        raise ValueError("Invalid durationInFrames in props.")
    total_dur = float(props.get("total_duration_sec") or (duration_frames / float(fps)))
    scenes = props.get("scenes") or []
    if not scenes:
        raise ValueError("props.scenes must not be empty.")

    all_mbs: List[Dict[str, Any]] = []
    for s_idx, sc in enumerate(scenes):
        s_start = float(sc.get("start_sec") or 0.0)
        s_end = float(sc.get("end_sec") or s_start)
        if (s_end - s_start) > 6.5:
            raise ValueError(f"Scene {s_idx} span {s_end - s_start:.2f}s exceeds 6.5s cap.")
        next_frame=scenes[s_idx+1]["startFrame"] if s_idx+1<len(scenes) else duration_frames
        if ((s_idx==0 and sc["startFrame"]!=0) or sc["startFrame"]+sc["durationInFrames"]-sc["transitionOutFrames"]!=next_frame
            or sc["transitionOutFrames"]<0 or sc["transitionOutFrames"]>=sc["durationInFrames"]
            or (s_idx+1==len(scenes) and sc["transitionOutFrames"])):
            raise ValueError("Transition overlap does not match speech timeline")
        validate_geometry(sc)
        validate_scene(sc, fps)
        mbs = sc.get("micro_beats") or []
        if not mbs:
            raise ValueError(f"Scene {s_idx} has zero micro_beats.")
        if float(mbs[0]["t_sec"]) - s_start > 2.05:
            raise ValueError(f"Scene {s_idx} opening delay {float(mbs[0]['t_sec']) - s_start:.2f}s > 2.05s.")
        for mb in mbs:
            if mb.get("primitive") not in ALLOWED_PRIMITIVES:
                raise ValueError(f"Invalid micro-beat primitive: {mb.get('primitive')}")
            if mb.get("intensity") not in ALLOWED_INTENSITIES:
                raise ValueError(f"Invalid micro-beat intensity: {mb.get('intensity')}")
            all_mbs.append(mb)

    if float(all_mbs[0]["t_sec"]) > 0.25:
        raise ValueError(f"First micro-beat at {all_mbs[0]['t_sec']}s > 0.25s.")

    early_cutoff_frame = int(2.85 * fps)
    early_count = sum(1 for mb in all_mbs if int(mb["frame"]) <= early_cutoff_frame)
    if early_count < 2:
        raise ValueError(
            f"Only {early_count} micro-beats inside <= {early_cutoff_frame} frames (<= int(2.85*fps)); need >= 2."
        )

    for i in range(1, len(all_mbs)):
        prev_mb = all_mbs[i - 1]
        cur_mb = all_mbs[i]
        gap = float(cur_mb["t_sec"]) - float(prev_mb["t_sec"])
        if gap > 2.05:
            raise ValueError(
                f"Micro-beat gap {gap:.3f}s between {prev_mb['t_sec']}s and {cur_mb['t_sec']}s exceeds 2.05s."
            )
        if cur_mb["target_index"] != 0 and (prev_mb["primitive"], prev_mb["target_index"]) == (cur_mb["primitive"], cur_mb["target_index"]):
            raise ValueError(
                f"Consecutive identical (primitive, target_index) = {(cur_mb['primitive'], cur_mb['target_index'])} at {cur_mb['t_sec']}s."
            )
        if prev_mb["intensity"] == "breathe" and cur_mb["intensity"] == "breathe":
            raise ValueError(f"Consecutive 'breathe' micro-beats at {cur_mb['t_sec']}s.")

    tail = total_dur - float(all_mbs[-1]["t_sec"])
    if tail > 2.4:
        raise ValueError(f"Ending tail {tail:.3f}s after final micro-beat exceeds 2.4s.")


def plan_transition_safe_chunks(
    duration_in_frames: int,
    total_chunks: int,
    transition_windows: Sequence[Sequence[int]],
) -> List[Tuple[int, int]]:
    """
    Divide `[0, duration_in_frames - 1]` into `total_chunks` contiguous, non-overlapping ranges
    where EVERY interior boundary snaps strictly outside all `transition_windows[]`.
    """
    total_frames = int(duration_in_frames)
    n_chunks = max(1, int(total_chunks))
    if total_frames <= 0:
        raise ValueError("duration_in_frames must be positive.")
    if n_chunks == 1 or total_frames <= n_chunks:
        return [(0, total_frames - 1)]

    norm_windows: List[Tuple[int, int]] = [
        (int(w[0]), int(w[1])) for w in (transition_windows or []) if len(w) >= 2
    ]

    def _is_safe_boundary(b: int) -> bool:
        for ts, te in norm_windows:
            # Chunk A ends at b-1, Chunk B starts at b: neither frame may sit inside [ts, te]
            if ts < b <= te + 1:
                return False
        return True

    boundaries: List[int] = [0]
    for k in range(1, n_chunks):
        ideal = round(k * total_frames / float(n_chunks))
        min_b = boundaries[-1] + 1
        max_b = total_frames - (n_chunks - k)
        chosen: Optional[int] = None
        max_radius = max(total_frames, 1)
        for radius in range(0, max_radius + 1):
            for cand in (ideal - radius, ideal + radius):
                if min_b <= cand <= max_b and _is_safe_boundary(cand):
                    chosen = cand
                    break
            if chosen is not None:
                break
        if chosen is None:
            chosen = max(min_b, min(max_b, ideal))
        boundaries.append(chosen)
    boundaries.append(total_frames)

    chunks: List[Tuple[int, int]] = []
    for i in range(n_chunks):
        chunks.append((boundaries[i], boundaries[i + 1] - 1))
    return chunks
