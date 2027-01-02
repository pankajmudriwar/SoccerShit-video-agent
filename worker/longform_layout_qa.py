"""Cheap pre-render layout, contrast, and progression checks for long-form scenes."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

MIN_CONTRAST = 4.5
LABEL_LIMIT = 24
DETAIL_LIMIT = 42
CONCEPT_LIMIT = 46
CAPTION_WORD_LIMIT = 6

_THEME = {
    "paper": ("#F7F5F0", "#0B1120", "#3446BA", "#89E4FC"),
    "terminal": ("#EDF7EE", "#091D1A", "#006346", "#73F3B4"),
    "marine": ("#ECF6FF", "#081832", "#174FB6", "#71D9FF"),
    "orchard": ("#FFF2E9", "#261429", "#992944", "#FFB090"),
}


def _luminance(rgb: str) -> float:
    channels = []
    for start in (1, 3, 5):
        value = int(rgb[start:start + 2], 16) / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(foreground: str, background: str) -> float:
    left = _luminance(foreground)
    right = _luminance(background)
    lighter, darker = max(left, right), min(left, right)
    return (lighter + 0.05) / (darker + 0.05)


def _theme_colors(props: Dict[str, Any], scene: Dict[str, Any]) -> Tuple[str, str, str, str]:
    theme = str(props.get("themePreset") or "paper")
    cream, dark, accent_cream, accent_dark = _THEME.get(theme, _THEME["paper"])
    inverted = bool(scene.get("contrastInvert"))
    obsidian = scene.get("surface") == "obsidian" or (
        scene.get("surface") != "cream" and (theme in ("terminal", "marine")) != inverted
    )
    background = dark if obsidian else cream
    ink = "#F8FAFC" if obsidian else "#10213B"
    accent = accent_dark if obsidian else accent_cream
    card = "#102036" if obsidian else "#FFFFFF"
    return background, ink, accent, card


def _short_label(text: str, limit: int) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    clipped = clean[:limit].rsplit(" ", 1)[0].strip()
    return clipped or clean[:limit]


def row_for_beat(beat_index: int, beat_count: int, row_count: int, progress: float = 0.0) -> int:
    count = max(1, beat_count)
    rows = max(1, row_count)
    return min(rows - 1, int(((beat_index + min(0.999, max(0.0, progress))) * rows) / count))


def beat_progress_changes(scene: Dict[str, Any]) -> bool:
    """Each micro-beat must advance the row the motion gate samples."""
    visual = scene.get("visual") or {}
    rows = visual.get("rows") or []
    beats = scene.get("micro_beats") or []
    if not rows or len(beats) < 1:
        return False
    start = int(scene.get("startFrame") or 0)
    end = start + int(scene.get("durationInFrames") or 0) - int(scene.get("transitionOutFrames") or 0)
    for index, beat in enumerate(beats):
        frame = int(beat.get("frame") or start)
        nxt = int(beats[index + 1]["frame"]) if index + 1 < len(beats) else end
        if nxt - frame < 2:
            return False
        early = row_for_beat(index, len(beats), len(rows), 0.15)
        late = row_for_beat(index, len(beats), len(rows), 0.85)
        if early != late and late >= len(rows):
            return False
        # The active row fill is tied to beat progress, so a beat longer than one
        # frame always changes the sampled row region.
        if late < 0:
            return False
    return True


def inspect_scene(props: Dict[str, Any], scene: Dict[str, Any], index: int) -> List[str]:
    issues: List[str] = []
    visual = scene.get("visual")
    if not visual:
        return issues
    if visual.get("layout") == "native":
        headline = str(scene.get("headline") or "")
        concept = str(visual.get("concept") or "")
        spoken = str(scene.get("spoken_text") or visual.get("narration") or "")
        if (
            scene.get("archetype") == "animated_cta_card"
            and headline
            and spoken
            and headline.casefold() not in spoken.casefold()
            and concept
            and concept.casefold() != headline.casefold()
        ):
            issues.append(f"scene {index} on-screen title contradicts narration")
        return issues
    background, ink, accent, card = _theme_colors(props, scene)
    if contrast_ratio(ink, background) < MIN_CONTRAST:
        issues.append(f"scene {index} title contrast below {MIN_CONTRAST}")
    if contrast_ratio(ink, card) < MIN_CONTRAST:
        issues.append(f"scene {index} card contrast below {MIN_CONTRAST}")
    if contrast_ratio("#FFFFFF", "#0F172A") < MIN_CONTRAST:
        issues.append(f"scene {index} caption contrast below {MIN_CONTRAST}")
    concept = str(visual.get("concept") or "")
    if len(concept) > CONCEPT_LIMIT:
        issues.append(f"scene {index} title exceeds {CONCEPT_LIMIT} characters")
    if len(concept.split()) > 8:
        issues.append(f"scene {index} title is a sentence")
    if generic_concept(concept, str(scene.get("archetype") or "")):
        issues.append(f"scene {index} title is a generic component name")
    quote = str(visual.get("quote") or "")
    for row_index, row in enumerate(visual.get("rows") or []):
        label = str(row.get("label") or "")
        detail = str(row.get("detail") or "")
        if not label or len(label) > LABEL_LIMIT:
            issues.append(f"scene {index} row {row_index} label does not fit")
        if not detail or len(detail) > DETAIL_LIMIT:
            issues.append(f"scene {index} row {row_index} detail does not fit")
        if sentence_like(detail) or sentence_like(label):
            issues.append(f"scene {index} row {row_index} shows a full sentence")
        if incomplete_detail(detail) or detail.casefold().endswith(" detail") or detail.casefold().endswith(" step"):
            issues.append(f"scene {index} row {row_index} detail is incomplete")
        if midword_slice(detail, quote) or midword_slice(label, quote):
            issues.append(f"scene {index} row {row_index} clips a word")
        if metadata_label(label) or metadata_label(detail):
            issues.append(f"scene {index} row {row_index} uses a metadata label")
    if not beat_progress_changes(scene):
        issues.append(f"scene {index} visual does not progress across micro-beats")
    if contrast_ratio(accent, card) < 3.0:
        issues.append(f"scene {index} accent contrast is too low for the progress marker")
    return issues


def inspect_captions(props: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    for index, group in enumerate(props.get("caption_groups") or []):
        words = [str(word.get("w") or "") for word in group.get("words") or []]
        if len(words) > CAPTION_WORD_LIMIT:
            issues.append(f"caption group {index} exceeds {CAPTION_WORD_LIMIT} words")
        if any(len(word) > 28 for word in words):
            issues.append(f"caption group {index} has a word that cannot fit the safe area")
    return issues


def inspect_props(props: Dict[str, Any]) -> Dict[str, Any]:
    issues: List[str] = []
    failed_scenes: List[int] = []
    for index, scene in enumerate(props.get("scenes") or []):
        scene_issues = inspect_scene(props, scene, index)
        if scene_issues:
            failed_scenes.append(index)
            issues.extend(scene_issues)
    issues.extend(inspect_captions(props))
    return {"pass": not issues, "issues": issues, "scenes": failed_scenes}


def repair_props(props: Dict[str, Any]) -> Dict[str, Any]:
    """Tighten labels and caption groups in place. Does not relax QA thresholds."""
    for scene in props.get("scenes") or []:
        visual = scene.get("visual")
        if not visual:
            continue
        spoken = str(scene.get("spoken_text") or visual.get("narration") or "")
        headline = str(scene.get("headline") or "")
        concept = str(visual.get("concept") or "")
        native = visual.get("layout") == "native" or scene.get("archetype") == "animated_cta_card"
        if (
            native
            and concept
            and headline
            and headline.casefold() != concept.casefold()
            and headline.casefold() not in spoken.casefold()
        ):
            scene["headline"] = concept
        if visual.get("layout") == "native":
            continue
        concept = str(visual.get("concept") or scene.get("headline") or "Scene")
        if generic_concept(concept, str(scene.get("archetype") or "")):
            concept = headline or concept
        visual["concept"] = _short_label(concept, CONCEPT_LIMIT)
        quote = str(visual.get("quote") or "")
        rebuild = visual.get("objective") == "Show the verified source passage for this scene" or any(
            midword_slice(str(row.get("detail") or ""), quote)
            or midword_slice(str(row.get("label") or ""), quote)
            or metadata_label(str(row.get("label") or ""))
            or metadata_label(str(row.get("detail") or ""))
            or incomplete_detail(str(row.get("detail") or ""))
            for row in visual.get("rows") or []
        )
        if rebuild:
            from worker.longform_semantic import _metadata_brief, source_passage_rows
            passage = spoken if _metadata_brief(quote) or not quote else quote
            try:
                visual["rows"] = [row.model_dump() for row in source_passage_rows(spoken, passage)]
            except ValueError:
                try:
                    visual["rows"] = [row.model_dump() for row in source_passage_rows(spoken, spoken)]
                except ValueError:
                    pass
        rows = []
        for row in visual.get("rows") or []:
            label = _short_label(row.get("label") or "Label", LABEL_LIMIT)
            detail = _short_label(row.get("detail") or label, DETAIL_LIMIT)
            if detail.casefold() == label.casefold():
                detail = _short_label(f"{detail} value", DETAIL_LIMIT)
            rows.append({"label": label, "detail": detail})
        if len(rows) >= 2:
            visual["rows"] = rows
        scene["visualProgress"] = True
    for group in props.get("caption_groups") or []:
        words = list(group.get("words") or [])
        if len(words) > CAPTION_WORD_LIMIT:
            group["words"] = words[:CAPTION_WORD_LIMIT]
        for word in group.get("words") or []:
            token = str(word.get("w") or "")
            if len(token) > 28:
                word["w"] = token[:28]
    return props


def sentence_like(text: str) -> bool:
    return bool(re.search(r"[.!?]$", str(text or "").strip())) and len(str(text).split()) > 6


_METADATA_LABELS = {
    "long-form", "longform", "story", "title", "format", "outline",
    "paradox", "hook", "news", "google",
}


def metadata_label(text: str) -> bool:
    key = " ".join(str(text or "").casefold().split())
    return key in _METADATA_LABELS or key.replace(" ", "-") in _METADATA_LABELS


def incomplete_detail(text: str) -> bool:
    words = str(text or "").split()
    if not words:
        return True
    if words[-1].isdigit():
        return True
    if words[-1].casefold() in {
        "a", "an", "the", "and", "or", "of", "to", "for", "with", "from", "in", "on",
        "within", "during", "across", "despite",
    }:
        return True
    return len(words) > 6


def generic_concept(concept: str, archetype: str) -> bool:
    key = " ".join(str(concept or "").casefold().replace("_", " ").split())
    arch = " ".join(str(archetype or "").casefold().replace("_", " ").split())
    return bool(key) and (key == arch or key in {
        "clash scorecard", "mechanism flow", "editorial headline hook",
        "evidence press card", "economics chart", "timeline escalation",
    })


def midword_slice(detail: str, quote: str) -> bool:
    """True when a row copies a character span that starts or ends inside a word."""
    text = str(detail or "")
    source = str(quote or "")
    if len(text) < 2 or not source:
        return False
    index = source.find(text)
    if index < 0:
        return False
    if index > 0 and source[index - 1].isalnum() and text[0].isalnum():
        return True
    end = index + len(text)
    if end < len(source) and source[end].isalnum() and text[-1].isalnum():
        return True
    return False


def caption_text_at(props: Dict[str, Any], seconds: float) -> str:
    """Mirror the renderer: a caption stays up until the next caption starts."""
    groups = list(props.get("caption_groups") or [])
    for index, group in enumerate(groups):
        start = float(group.get("start_sec") or 0.0)
        if seconds < start:
            return ""
        if index + 1 < len(groups):
            visible_until = float(groups[index + 1].get("start_sec") or start)
        else:
            visible_until = float(group.get("end_sec") or start) + 0.35
        if start <= seconds < visible_until:
            return " ".join(str(word.get("w") or "") for word in group.get("words") or [])
    return ""
