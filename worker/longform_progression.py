"""Frame-locked long-form direction. No shared motion-library mutations."""

import math
import re
from worker.longform_toolkit import PRO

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
        focus = max((w for w in tokens if w and w not in labels), key=len, default="")
        candidates = [
            cue["phrase"]
            for cue in s.get("cue_phrases", [])
            if cue.get("phrase")
            and cue["phrase"].lower() in " ".join(tokens).lower()
            and len(cue["phrase"]) <= 28
        ]
        labels.append(max(candidates, key=len, default=focus))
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


_LABEL_STOP = {
    "the", "and", "for", "that", "this", "with", "from", "are", "you", "how", "why",
    "what", "can", "has", "have", "into", "not", "but", "its", "was", "will", "use",
    "your", "our", "out", "their", "now", "then", "when", "than", "which", "they",
}


def clamp_graphic_label(text, max_len=24):
    """Keep a short on-screen label. Never cut a word in half or leave a dangling fragment."""
    words = [w for w in str(text or "").replace("…", " ").replace("...", " ").split() if w]
    kept = []
    for word in words:
        candidate = " ".join(kept + [word])
        if len(candidate) > max_len:
            break
        kept.append(word)
    while kept and kept[-1].lower().strip(".,:;!?") in {
        "a", "an", "the", "and", "but", "or", "for", "so", "yet", "from", "to", "of",
        "in", "on", "at", "by", "with", "into", "over", "if", "when", "while",
    }:
        kept.pop()
    label = " ".join(kept).strip(" ,;:—-")
    if not label or len(label) > max_len:
        return ""
    return label


def _distinct_short_labels(values, max_len=24):
    out = []
    seen = set()
    for value in values or []:
        label = clamp_graphic_label(value, max_len)
        key = label.casefold()
        if not label or key in seen:
            continue
        seen.add(key)
        out.append(label)
    return out


def _spoken_label_candidates(scene, max_len=24):
    blob = " ".join(
        str(scene.get(field) or "")
        for field in ("headline", "spoken_text", "sublabel", "kicker")
    )
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9+./%-]{0,23}", blob)
    labels = []
    for token in tokens:
        if token.casefold() in _LABEL_STOP or len(token) < 2:
            continue
        labels.append(token[:max_len])
    return _distinct_short_labels(labels, max_len)


def validate_pro_scene(s):
    """Count and length rules for toolkit archetypes rendered by Remotion."""
    arch = s.get("archetype")
    if arch not in PRO:
        return
    entries = s.get("entries")
    if entries is None:
        return
    if not isinstance(entries, list):
        raise ValueError(f"{arch}.entries expected a list of labelled rows")
    if arch != "animated_cta_card" and not (3 <= len(entries) <= (11 if arch == "radial_map" else 4)):
        raise ValueError(f"{arch}.entries={len(entries)!r} expected 3–{11 if arch == 'radial_map' else 4} rows")
    prev_value = None
    prev_year = None
    saw_forecast = False
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"{arch}.entries expected labelled rows")
        label = str(entry.get("label") or "")
        limit = 12 if arch in ("radial_map", "ranked_pillars") else (32 if arch == "scrubbing_timeline_ruler" else 38)
        if not label.strip() or len(label) > limit:
            raise ValueError(f"{arch}.entries label={label[:40]!r} expected 1–{limit} characters")
        if arch == "ranked_pillars":
            value = entry.get("value")
            if not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{arch}.entries value expected a positive number")
            if prev_value is not None and value > prev_value:
                raise ValueError(f"{arch}.entries expected descending values")
            prev_value = value
        if arch == "scrubbing_timeline_ruler":
            year = entry.get("year")
            if type(year) is not int:
                raise ValueError(f"{arch}.entries year expected an integer")
            if prev_year is not None and year < prev_year:
                raise ValueError(f"{arch}.entries expected years in order")
            if saw_forecast and not entry.get("forecast"):
                raise ValueError(f"{arch}.entries forecast order is invalid")
            saw_forecast = bool(entry.get("forecast"))
            prev_year = year


def scene_contract_error(scene):
    """Return the first geometry/toolkit contract error, or None when the scene is valid."""
    try:
        if scene.get("archetype") in GEOMETRY:
            headline = scene.get("headline")
            if not (isinstance(headline, str) and 0 < len(headline.strip()) <= 60):
                raise ValueError(
                    f"{scene.get('archetype')}.headline={str(headline)[:120]!r} expected 1–60 characters"
                )
        validate_geometry(scene)
        validate_pro_scene(scene)
    except ValueError as exc:
        return str(exc)
    return None


def repair_scene_contract(scene):
    """Repair count/length issues in place when labels can stay short graphics. Return True if valid."""
    arch = scene.get("archetype")
    if isinstance(scene.get("headline"), str) and len(scene["headline"]) > 60:
        scene["headline"] = clamp_graphic_label(scene["headline"], 60) or scene["headline"][:60]
    if arch == "isometric_stack":
        if scene.get("variant") not in ("layers", "radar_rings"):
            scene["variant"] = "layers"
        items = _distinct_short_labels(scene.get("items") or [], 24)
        if len(items) < 3:
            for label in _spoken_label_candidates(scene, 24):
                if label.casefold() not in {item.casefold() for item in items}:
                    items.append(label)
                if len(items) >= 3:
                    break
        scene["items"] = items[:4]
    elif arch == "parallel_track":
        tracks = []
        for track in scene.get("tracks") or []:
            if not isinstance(track, dict):
                continue
            label = clamp_graphic_label(track.get("label"), 24)
            segments = [
                v for v in (track.get("segments") or [])
                if isinstance(v, (int, float)) and v > 0
            ][:8]
            if label and segments:
                tracks.append({"label": label, "segments": segments})
        scene["tracks"] = tracks[:4]
        unit = clamp_graphic_label(scene.get("unit"), 24)
        if unit:
            scene["unit"] = unit
    elif arch == "icon_array_analogy":
        for field in ("kicker", "beforeLabel", "afterLabel"):
            if scene.get(field):
                scene[field] = clamp_graphic_label(scene.get(field), 24) or None
    elif arch in PRO and isinstance(scene.get("entries"), list):
        limit = 12 if arch in ("radial_map", "ranked_pillars") else (32 if arch == "scrubbing_timeline_ruler" else 38)
        repaired = []
        for entry in scene["entries"]:
            if not isinstance(entry, dict):
                continue
            label = clamp_graphic_label(entry.get("label"), limit)
            if not label:
                continue
            row = dict(entry)
            row["label"] = label
            repaired.append(row)
        max_rows = 11 if arch == "radial_map" else 4
        scene["entries"] = repaired[:max_rows]
    return scene_contract_error(scene) is None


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
        excerpt = s.get("geometry_evidence", "").strip()
        require(len(excerpt) >= 10 and excerpt in source, "geometry_evidence", "verbatim source passage of at least 10 characters")
        recorded = {float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", excerpt)}
        require(all(x in recorded for x in values), "geometry_evidence", f"source containing all values {values}")
