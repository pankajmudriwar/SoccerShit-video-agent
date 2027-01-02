"""Frame-locked long-form direction. No shared motion-library mutations."""

import math
import re
from worker.longform_toolkit import PRO

_NUMBER_WORD_RE = re.compile(
    r"^(?:\d[\d,]*(?:\.\d+)?|"
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million)"
    r"(?:-(?:one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million))*)$",
    re.IGNORECASE,
)
_METRIC_UNIT_WORDS = {
    "k", "m", "gb", "gib", "mb", "mib", "tb", "tib",
    "gig", "gigs", "gigabyte", "gigabytes",
    "token", "tokens", "percent", "%",
    "minute", "minutes", "second", "seconds", "hour", "hours",
}
_BARE_METRIC_WORDS = {"token", "tokens", "thousand", "hundred", "million", "k"}
_METRIC_JOIN_WORDS = {"or", "to", "and", "more", "under", "over"}

GEOMETRY = {"waffle_grid", "icon_array_analogy", "parallel_track", "isometric_stack"}
PURPOSE = dict(
    editorial_headline_hook="hook",
    mechanism_flow="trace",
    clash_scorecard="compare",
    economics_chart="quantify",
    timeline_escalation="sequence",
    evidence_press_card="read",
    story_metaphor_stage="explain",
    waffle_grid="count",
    icon_array_analogy="activity",
    parallel_track="compare durations",
    isometric_stack="build",
    **PRO,
)


def direct_scene(s, fps, words, attempt=0):
    start = s["startFrame"]
    span = s["durationInFrames"] - s["transitionOutFrames"]
    arch = s["archetype"]
    s["purpose"] = PURPOSE[arch]
    if "surface" not in s and "contrastInvert" not in s:
        s["autoSurface"]=True
        s["surface"] = (
        "obsidian" if s.get("act_index") in (3, 4) else "cream"
    )
    s["transition"] = s.get("transition") or (
        "circle_reveal" if arch in GEOMETRY else "diagonal_wipe"
    )
    hold = s.get("readingHoldFrames", 0)
    if not 0 <= hold <= min(fps, span // 4) or (
        hold and arch not in ("evidence_press_card", "clash_scorecard")
    ):
        raise ValueError("Reading hold must be short and attached to evidence")
    # Three conceptual states. An extra checkpoint continues the last reveal on long scenes.
    n = max(math.ceil(span / (2 * fps)), min(3, max(1, span // round(0.76 * fps))))
    if arch in GEOMETRY or arch in PRO:
        n = max(n, 3)
    local = [
        (round(w["start"] * fps) - start, w["w"])
        for w in words
        if start <= round(w["start"] * fps) < start + span
    ]
    times = [0]
    for i in range(1, n):
        goal = round((i / n) ** (1.12 if attempt == 2 else 1) * (span - hold))
        lo = max(times[-1] + 2, span - (n - i) * fps * 2)
        hi = min(times[-1] + fps * 2, span - hold - 2 * (n - i))
        choices = [t for t, _ in local if lo <= t <= hi and abs(t - goal) <= fps * 0.15]
        times.append(
            min(choices, key=lambda t: abs(t - goal))
            if choices and not attempt
            else max(lo, min(hi, goal))
        )
    old = s["micro_beats"]
    beats, labels = [], []
    for i, t in enumerate(times):
        end = times[i + 1] if i + 1 < n else span - hold
        tokens = [w.strip(".,;:?!") for f, w in local if t <= f < end]
        labels.append(pick_metric_aware_focus(tokens, labels, s.get("cue_phrases") or []))
        beats.append(
            dict(
                frame=start + t,
                t_sec=round((start + t) / fps, 4),
                target_index=i,
                primitive="reveal_element" if i == 0 else "highlight_sweep",
                intensity="breathe" if i % 2 and i < n - 1 else "punch",
                camera=dict(x=0, y=0, scale=1),
                sfx=old[i].get("sfx") if i < len(old) else None,
            )
        )
    # At the end of a long four-target diagram the last checkpoint completes
    # the same conceptual reveal instead of adding a nonexistent fifth object.
    s.update(
        micro_beats=beats,
        focusWords=labels,
        repair=attempt,
        progression=["establish", "change", "result", "complete result"][:n],
    )
    sanitize_scene_focus_words(s)


def _clean_token(word: str) -> str:
    return str(word or "").strip(".,;:?!")


def _is_number_word(word: str) -> bool:
    return bool(_NUMBER_WORD_RE.match(_clean_token(word)))


def _is_metric_unit(word: str) -> bool:
    token = _clean_token(word).lower()
    return token in _METRIC_UNIT_WORDS or bool(re.fullmatch(r"\d+k", token))


def is_unitless_metric_label(label: str) -> bool:
    """True when on-screen text is a bare number or number-word with no unit."""
    words = [_clean_token(part) for part in re.findall(r"[A-Za-z0-9%+-]+", str(label or ""))]
    words = [w for w in words if w]
    if not words:
        return True
    has_number = any(_is_number_word(w) or any(ch.isdigit() for ch in w) for w in words)
    has_unit = any(_is_metric_unit(w) for w in words)
    return has_number and not has_unit


_SCALE_WORDS = {"hundred", "thousand", "million"}


def expand_metric_phrase(tokens: list[str], start: int) -> str:
    """Keep a spoken number attached to its scale and unit words."""
    cleaned = [_clean_token(w) for w in tokens if _clean_token(w)]
    if start < 0 or start >= len(cleaned):
        return ""
    while start > 0 and _is_number_word(cleaned[start]) and _is_number_word(cleaned[start - 1]):
        start -= 1
    phrase = [cleaned[start]]
    idx = start + 1
    while idx < len(cleaned):
        nxt = cleaned[idx]
        low = nxt.lower()
        if _is_number_word(nxt) or _is_metric_unit(nxt) or low in _METRIC_JOIN_WORDS:
            phrase.append(nxt)
            idx += 1
            continue
        break
    return " ".join(phrase)


def pick_metric_aware_focus(tokens, used, cue_phrases) -> str:
    """Prefer cue phrases or unit-bearing metric spans over bare number words."""
    cleaned = [_clean_token(w) for w in tokens if _clean_token(w)]
    used_set = {str(item) for item in used if item}
    joined = " ".join(cleaned).lower()
    candidates = [
        str(cue.get("phrase") or "").strip()
        for cue in cue_phrases
        if cue.get("phrase")
        and str(cue.get("phrase")).lower() in joined
        and len(str(cue.get("phrase"))) <= 28
        and not is_unitless_metric_label(str(cue.get("phrase")))
    ]
    if candidates:
        unused = [c for c in candidates if c not in used_set]
        pool = unused or candidates
        return max(pool, key=len)

    phrases: list[str] = []
    idx = 0
    while idx < len(cleaned):
        word = cleaned[idx]
        if _is_number_word(word):
            phrases.append(expand_metric_phrase(cleaned, idx))
            idx += max(1, len(phrases[-1].split()))
            continue
        phrases.append(word)
        idx += 1

    ranked = [
        phrase
        for phrase in phrases
        if phrase
        and phrase not in used_set
        and phrase.lower() not in _METRIC_UNIT_WORDS
        and not is_unitless_metric_label(phrase)
    ]
    if ranked:
        return max(ranked, key=len)
    fallback = [w for w in cleaned if w and w not in used_set]
    return max(fallback, key=len, default="")


def row_focus_labels(scene, count: int) -> list[str] | None:
    rows = [row for row in (scene.get("rows") or []) if isinstance(row, dict)]
    if not rows or count <= 0:
        return None
    labels: list[str] = []
    for i in range(count):
        row = rows[min(i, len(rows) - 1)]
        left = str(row.get("left_val") or "").strip()
        right = str(row.get("right_val") or "").strip()
        label = str(row.get("label") or "").strip()
        text = " ".join(part for part in (left, right) if part) or label
        if text:
            labels.append(text[:28])
    return labels or None


def _needs_metric_repair(label: str) -> bool:
    text = str(label or "").strip()
    if not text:
        return False
    return is_unitless_metric_label(text) or text.lower() in _BARE_METRIC_WORDS


def _compact_label(text: str, limit: int = 42) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0].strip()
    compacted = cut or clean[:limit]
    if _needs_metric_repair(compacted) and not _needs_metric_repair(clean):
        return clean
    return compacted


def _expand_label_from_spoken(label: str, spoken: str) -> str:
    tokens = [_clean_token(w) for w in str(spoken or "").split() if _clean_token(w)]
    needle = _clean_token(label).lower()
    label_words = [_clean_token(part) for part in str(label or "").split() if _clean_token(part)]
    number_in_label = next((part for part in label_words if _is_number_word(part) or any(ch.isdigit() for ch in part)), "")
    for idx, word in enumerate(tokens):
        if word.lower() == needle or (number_in_label and word.lower() == number_in_label.lower()):
            start = idx
            phrase = expand_metric_phrase(tokens, start) if _is_number_word(word) else word
            if number_in_label and label_words and label_words[0].lower() != word.lower():
                phrase = f"{' '.join(label_words[:-1])} {phrase}".strip()
            if phrase and not _needs_metric_repair(phrase):
                return _compact_label(phrase)
        if needle and needle in word.lower() and not number_in_label:
            if word and not _needs_metric_repair(word):
                return _compact_label(word)
    # Bare unit such as "tokens": attach the nearest preceding number phrase.
    if needle in _BARE_METRIC_WORDS or needle.endswith("token") or needle.endswith("tokens"):
        grounded = []
        for idx, word in enumerate(tokens):
            if _is_number_word(word):
                phrase = expand_metric_phrase(tokens, idx)
                if phrase and not _needs_metric_repair(phrase):
                    grounded.append(phrase)
        preferred = [phrase for phrase in grounded if needle.rstrip("s") in phrase.lower() or needle in phrase.lower()]
        pick = (preferred or grounded)
        if pick:
            return _compact_label(pick[-1] if preferred else pick[0])
    return ""


def sanitize_scene_focus_words(scene) -> bool:
    """Repair unitless metric bullets without rewriting already grounded labels."""
    current = [str(item) for item in (scene.get("focusWords") or [])]
    count = len(scene.get("micro_beats") or current)
    if count <= 0:
        return False
    labels = list(current[:count])
    while len(labels) < count:
        labels.append("")
    if not any(_needs_metric_repair(item) for item in labels):
        return False

    spoken = str(scene.get("spoken_text") or "")
    row_labels = row_focus_labels(scene, count) or []
    repaired: list[str] = []
    for idx, label in enumerate(labels):
        if not _needs_metric_repair(label):
            repaired.append(label)
            continue
        expanded = _expand_label_from_spoken(label, spoken)
        if expanded:
            repaired.append(expanded)
            continue
        if idx < len(row_labels) and row_labels[idx] and not _needs_metric_repair(row_labels[idx]):
            repaired.append(_compact_label(row_labels[idx]))
            continue
        repaired.append(label)
    scene["focusWords"] = repaired
    return scene["focusWords"] != current


def sanitize_props_focus_words(props) -> list[int]:
    changed: list[int] = []
    for idx, scene in enumerate(props.get("scenes") or []):
        if sanitize_scene_focus_words(scene):
            changed.append(idx)
    return changed


def chunks_for_scenes(props, scene_indexes, count: int) -> list[int]:
    from worker.compile_micro_beats import plan_transition_safe_chunks

    if not scene_indexes or not count:
        return []
    ranges = plan_transition_safe_chunks(
        props["durationInFrames"], count, props.get("transition_windows") or []
    )
    chunks = set()
    for idx in scene_indexes:
        scene = props["scenes"][idx]
        chunks.update(
            k
            for k, (start, end) in enumerate(ranges)
            if scene["startFrame"] <= end and scene["startFrame"] + scene["durationInFrames"] > start
        )
    return sorted(chunks)


def validate_scene(s, fps):
    start = s["startFrame"]
    end = start + s["durationInFrames"] - s["transitionOutFrames"]
    beats = s["micro_beats"]
    if (
        s["archetype"] not in PURPOSE
        or s.get("surface") not in (None,"cream", "obsidian")
        or s.get("transition") not in ("diagonal_wipe", "circle_reveal")
    ):
        raise ValueError("Invalid direction")
    if not 1 <= len(beats) <= 4 or (s["archetype"] in GEOMETRY | PRO.keys() and len(beats) < 3):
        raise ValueError("Invalid target count")
    for i, b in enumerate(beats):
        frame = b["frame"]
        following = beats[i + 1]["frame"] if i + 1 < len(beats) else end
        if (
            type(frame) != int
            or type(b["target_index"]) != int
            or b["target_index"] != i
            or not start <= frame < end
            or (i == 0 and frame != start)
            or not 0 < following - frame <= 2 * fps
            or round(b["t_sec"] * fps) != frame
            or b["intensity"] not in ("punch", "breathe")
        ):
            raise ValueError(f"Invalid local beat {i} in scene {s['scene_index']}")


def repair_plan(props, result, count, attempt):
    """Re-time the failing scenes only. Re-render every chunk they touch, including overlaps."""
    from worker.compile_micro_beats import plan_transition_safe_chunks

    if (
        not count
        or attempt not in (1, 2)
        or any(
            "truncated" in i or "flash" in i or "blank" in i for i in result["issues"]
        )
    ):
        return []
    spans = [
        (w["from_sec"], w["to_sec"])
        for w in result["deltas"]
        if w["status"] in ("REPAIR REQUIRED", "CRITICAL FAILURE", "MARGINAL")
    ]
    ids = {
        r["scene"] for r in result["samples"] if any(a < r["t"] <= b for a, b in spans)
    }
    ids.update(
        b["scene"] for b in result["beats"] if not b["active"] and b["samples"] >= 2
    )
    words = [w for g in props["caption_groups"] for w in g["words"]]
    ranges = plan_transition_safe_chunks(
        props["durationInFrames"], count, props["transition_windows"]
    )
    chunks = set()
    for j in ids:
        s = props["scenes"][j]
        direct_scene(s, props["fps"], words, attempt)
        chunks.update(
            k
            for k, (a, b) in enumerate(ranges)
            if s["startFrame"] <= b and s["startFrame"] + s["durationInFrames"] > a
        )
    return sorted(chunks)


def validate_geometry(s, source=None):
    """Illustrative tracks never claim a speedup. Check director figures against source text."""
    arch = s["archetype"]
    if arch not in GEOMETRY:
        return

    def require(test, field, expected):
        if not test:
            value = s.get(field)
            raise ValueError(f"{arch}.{field}={str(value)[:120]!r} expected {expected}")

    def label(x):
        return isinstance(x, str) and 0 < len(x.strip()) <= 24

    def number(field, maximum, minimum=1):
        x = s.get(field)
        require(type(x) is int and minimum <= x <= maximum, field, f"integer {minimum}–{maximum}")
        values.append(x)

    values = []
    require(isinstance(s.get("headline"), str) and 0 < len(s["headline"].strip()) <= 60, "headline", "1–60 characters")
    if arch in ("waffle_grid", "icon_array_analogy"):
        total = s.get("totalCount")
        if arch == "waffle_grid":
            number("totalCount", 100)
            number("before", total, 0)
            number("after", total, 0)
            require(s["before"] != s["after"], "after", "different from before")
        else:
            # Previously compiled boards used icon and allowed small grids.
            legacy = source is None and s.get("iconType") is None and s.get("icon") is not None
            low = 2 if legacy else 12
            require(type(total) is int and low <= total <= 40, "totalCount", f"integer {low}–40")
            idle = s.get("idleCount")
            require(type(idle) is int and 0 <= idle <= total, "idleCount", f"integer 0–{total}")
            values.extend([total, idle])
            icon = s.get("iconType") if s.get("iconType") is not None else s.get("icon")
            require(icon in ("chef","chip","node","user","server"), "iconType" if not legacy else "icon", "chef, chip, node, user or server")
            require(s.get("icon") in (None, icon), "icon", "same value as iconType")
            for field in ("kicker","beforeLabel","afterLabel"):
                require(s.get(field) is None or label(s[field]), field, "1–24 characters")
            require(s.get("surface") in (None,"cream","obsidian"), "surface", "cream or obsidian")
            require(s.get("contrastInvert") is None or type(s["contrastInvert"]) is bool, "contrastInvert", "boolean")
    if arch == "parallel_track":
        tracks = s.get("tracks") or []
        require(3 <= len(tracks) <= 4, "tracks", "3–4 tracks")
        require(label(s.get("unit")), "unit", "1–24 characters")
        require(not s.get("speedup"), "speedup", "no unverified speedup")
        for i, track in enumerate(tracks):
            segments = track.get("segments") or []
            require(label(track.get("label")), "tracks", f"track {i} label of 1–24 characters")
            require(1 <= len(segments) <= 8, "tracks", f"track {i} with 1–8 segments")
            for j, v in enumerate(segments):
                require(type(v) in (float, int) and math.isfinite(v) and v > 0,
                        "tracks", f"track {i} segment {j} ({v!r}) must be positive and finite")
                values.append(v)
    if arch == "isometric_stack":
        items = s.get("items") or []
        require(s.get("variant") in ("layers", "radar_rings"), "variant", "layers or radar_rings")
        require(3 <= len(items) <= 4 and all(map(label, items)) and len(set(items)) == len(items),
                "items", "3–4 distinct labels of 1–24 characters")
        if source is not None:
            require(all(item.casefold() in source.casefold() for item in items), "items", "names in source")
    if source is not None and values:
        raw_excerpt = s.get("geometry_evidence") or ""
        norm_excerpt = re.sub(r"\s+", " ", raw_excerpt).strip()
        norm_source = re.sub(r"\s+", " ", source).strip()
        require(len(norm_excerpt) >= 10 and norm_excerpt in norm_source, "geometry_evidence", "verbatim source passage of at least 10 characters")
        recorded = {float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", norm_excerpt)}
        require(all(x in recorded for x in values), "geometry_evidence", f"source containing all values {values}")
