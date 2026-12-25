"""
Bounded LLM Auto-Repair & Deterministic Full-Canvas Fallback (`worker/longform_resilience.py`).
Isolated strictly to `long_16x9` so transient LLM formatting, repetition, or scene validation
glitches recover cleanly in <= 2 retries instead of crashing a 6-minute render, while real
corruption (empty script/props, missing audio, broken frames, `"Preview only"`) fails closed.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from worker.llm_router import call_with_fallback
    from worker.longform_director import DEFAULT_EDITORIAL_SVG
    from worker.longform_illustrations import repeated_lines
except ImportError:
    from llm_router import call_with_fallback
    from longform_director import DEFAULT_EDITORIAL_SVG
    from longform_illustrations import repeated_lines


def assert_no_prop_corruption(props: Dict[str, Any]) -> None:
    """Fail closed if compiled longform props are missing scenes or contain placeholder leaks."""
    scenes = props.get("scenes") if isinstance(props, dict) else None
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Corrupt longform props: scenes list is empty.")
    serialized = json.dumps(props, ensure_ascii=False)
    if re.search(r"\bPreview\s+only\b", serialized, re.IGNORECASE):
        raise ValueError("Corrupt longform props: leaked placeholder string 'Preview only'.")
    if not any(str(sc.get("spoken_text") or "").strip() for sc in scenes):
        raise ValueError("Corrupt longform props: all scenes have empty spoken_text.")


def _find_duplicate_beat_positions(storyboard: Dict[str, Any]) -> List[Tuple[int, int, str]]:
    """Locate beats whose narration triggers `repeated_lines` or exact sentence duplication."""
    chapters = storyboard.get("chapters") or []
    all_beats: List[Tuple[int, int, Dict[str, Any]]] = []
    seen_sentences: set[str] = set()
    flagged: List[Tuple[int, int, str]] = []

    for c_i, ch in enumerate(chapters):
        for b_i, beat in enumerate(ch.get("beats") or []):
            all_beats.append((c_i, b_i, beat))
            text = str(beat.get("spoken_text") or "").strip()
            for sent in re.split(r"(?<=[.!?])\s+", text):
                norm = re.sub(r"[^a-z0-9 ]+", "", sent.lower()).strip()
                if len(norm) >= 24:
                    if norm in seen_sentences:
                        flagged.append((c_i, b_i, sent))
                        break
                    seen_sentences.add(norm)

    if not flagged and repeated_lines([b for _, _, b in all_beats], []):
        if len(all_beats) > 1:
            last_c, last_b, last_beat = all_beats[-1]
            flagged.append((last_c, last_b, str(last_beat.get("spoken_text") or "")[:140]))
    return flagged


def repair_repeated_chapters(
    storyboard: Dict[str, Any],
    max_retries: int = 2,
) -> Dict[str, Any]:
    """
    Detect repeated narration across beats and repair ONLY offending beats via bounded LLM calls
    (max `max_retries` passes). Never discards intact chapters; applies minimal lexical cleanup
    only after retries are exhausted so a minor overlap never crashes synthesis.
    """
    chapters = storyboard.get("chapters") or []
    all_beats = [b for ch in chapters for b in (ch.get("beats") or [])]
    if not all_beats:
        raise ValueError("Corrupt storyboard: zero narrative beats generated.")

    if not repeated_lines(all_beats, []):
        return storyboard

    from pydantic import BaseModel, Field

    class BeatRewriteItem(BaseModel):
        chapter_idx: int
        beat_idx: int
        spoken_text: str
        headline: str = ""

    class BeatRewriteResponse(BaseModel):
        rewrites: List[BeatRewriteItem] = Field(default_factory=list)

    for attempt in range(1, max(1, max_retries) + 1):
        flagged = _find_duplicate_beat_positions(storyboard)
        if not flagged:
            break
        targets_payload = []
        for c_i, b_i, dup_snippet in flagged[:6]:
            beat = chapters[c_i]["beats"][b_i]
            targets_payload.append({
                "chapter_idx": c_i,
                "beat_idx": b_i,
                "chapter_title": chapters[c_i].get("chapter_title") or "",
                "headline": beat.get("headline") or "",
                "duplicate_fragment": dup_snippet,
                "current_spoken_text": beat.get("spoken_text") or "",
            })

        try:
            resp = call_with_fallback(
                role="story_writer",
                schema_cls=BeatRewriteResponse,
                timeout_sec=45.0,
                system_instruction=(
                    "Rewrite ONLY the flagged beats so zero phrases or sentences repeat across the script. "
                    "Keep exact factual numbers/claims intact, keep conversational English with natural contractions, "
                    "and preserve ~25-40 words per beat."
                ),
                user_input=json.dumps(targets_payload, ensure_ascii=False),
            )
            for rw in resp.rewrites:
                if 0 <= rw.chapter_idx < len(chapters):
                    beats = chapters[rw.chapter_idx].get("beats") or []
                    if 0 <= rw.beat_idx < len(beats) and rw.spoken_text.strip():
                        beats[rw.beat_idx]["spoken_text"] = rw.spoken_text.strip()
                        if rw.headline.strip():
                            beats[rw.beat_idx]["headline"] = rw.headline.strip()
        except Exception as exc:
            print(f"[LongformResilience] Repeated-line LLM repair attempt {attempt} warning: {str(exc)[:160]}")

        all_beats = [b for ch in chapters for b in (ch.get("beats") or [])]
        if not repeated_lines(all_beats, []):
            return storyboard

    # Bounded lexical fallback after LLM retries: trim duplicated trailing clause on second occurrence
    seen_clauses: set[str] = set()
    for ch in chapters:
        act_title = str(ch.get("chapter_title") or "the mechanism").strip()
        for beat in ch.get("beats") or []:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(beat.get("spoken_text") or "")) if s.strip()]
            unique_sents: List[str] = []
            for s in sents:
                norm = re.sub(r"[^a-z0-9 ]+", "", s.lower()).strip()
                if len(norm) >= 20 and norm in seen_clauses:
                    continue
                seen_clauses.add(norm)
                unique_sents.append(s)
            if not unique_sents:
                headline = str(beat.get("headline") or act_title).strip()
                unique_sents = [f"Inside {headline}, the underlying constraint forces teams to redesign how this layer behaves."]
            beat["spoken_text"] = " ".join(unique_sents)

    return storyboard


def build_full_canvas_scene_fallback(scene: Dict[str, Any], idx: int) -> Dict[str, Any]:
    """
    Swap a broken/invalid scene visual into a clean, valid full-canvas `story_metaphor_stage`
    scene backed by the scene's own verified spoken text and headline (NEVER `"Preview only"`).
    """
    out = copy.deepcopy(scene)
    for bad_key in ("visual", "geometry_evidence", "totalCount", "idleCount", "before", "after", "tracks", "items", "variant"):
        out.pop(bad_key, None)

    headline = str(out.get("headline") or f"Key Mechanism {idx + 1}").strip()
    if re.search(r"preview\s+only", headline, re.IGNORECASE):
        headline = f"Key Shift {idx + 1}"
    spoken = str(out.get("spoken_text") or "").strip() or f"{headline} changes the cost and reliability curve."

    out["archetype"] = "story_metaphor_stage"
    out["headline"] = headline[:64]
    out["sublabel"] = str(out.get("sublabel") or "System Mechanism")[:56]
    out["surface"] = out.get("surface") if out.get("surface") in ("cream", "obsidian") else "cream"
    out["svg_markup"] = DEFAULT_EDITORIAL_SVG
    out["metaphor_caption"] = " ".join(spoken.split()[:10])
    out["fallback_swapped"] = True
    return out


def validate_and_repair_scene_visuals(
    props: Dict[str, Any],
    repair_fn: Optional[Callable[[Dict[str, Any]], None]] = None,
    validate_fn: Optional[Callable[[Dict[str, Any]], None]] = None,
    max_retries: int = 2,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Validate compiled `props`; on non-breaking scene errors, retry `repair_fn` up to `max_retries`
    or swap offending scenes to a clean full-canvas fallback instead of crashing the whole job.
    """
    assert_no_prop_corruption(props)
    warnings: List[str] = []

    if validate_fn is None:
        return props, warnings

    for attempt in range(max_retries + 1):
        try:
            validate_fn(props)
            return props, warnings
        except Exception as exc:
            err_msg = str(exc)[:220]
            if attempt < max_retries and repair_fn is not None:
                try:
                    repair_fn(props)
                    warnings.append(f"scene_repaired_attempt_{attempt + 1}: {err_msg}")
                    continue
                except Exception as rep_exc:
                    warnings.append(f"scene_repair_failed_{attempt + 1}: {str(rep_exc)[:140]}")

            # Identify scene index if mentioned in exception, else sanitize non-core visuals across scenes
            m = re.search(r"Scene\s+(\d+)", err_msg, re.IGNORECASE)
            scenes = props.get("scenes") or []
            if m:
                s_idx = max(0, min(len(scenes) - 1, int(m.group(1))))
                scenes[s_idx] = build_full_canvas_scene_fallback(scenes[s_idx], s_idx)
                warnings.append(f"swapped_scene_{s_idx}_to_full_canvas: {err_msg}")
            else:
                for idx, sc in enumerate(scenes):
                    if "visual" in sc or sc.get("archetype") in ("waffle_grid", "icon_array_analogy", "parallel_track", "isometric_stack"):
                        scenes[idx] = build_full_canvas_scene_fallback(sc, idx)
                warnings.append(f"swapped_incompatible_visuals_to_full_canvas: {err_msg}")

            # Re-verify core timeline contract still passes after swap
            validate_fn(props)
            return props, warnings

    return props, warnings
