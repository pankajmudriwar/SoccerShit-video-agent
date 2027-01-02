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


TRANSITIONS = (
    "circle_reveal",
    "diagonal_wipe",
    "slide_left",
    "slide_up",
    "zoom_through",
    "shutter",
    "iris",
    "wipe_right",
)
_VALID_PRIMITIVES = {
    "reveal_element",
    "camera_punch",
    "highlight_sweep",
    "path_pulse",
    "stat_pop",
}


def _pick_transition(s, prev_transition=None, attempt=0):
    existing = s.get("transition")
    if existing in TRANSITIONS and (not prev_transition or existing != prev_transition):
        return existing
    arch = s.get("archetype", "")
    idx = int(s.get("scene_index") or 0)
    act = int(s.get("act_index") or 0)
    offset = sum(ord(c) for c in str(arch)) + idx * 3 + act * 5 + int(attempt or 0)
    for k in range(len(TRANSITIONS)):
        cand = TRANSITIONS[(offset + k) % len(TRANSITIONS)]
        if cand != prev_transition:
            return cand
    return TRANSITIONS[0]


def direct_scene(s, fps, words, attempt=0, prev_transition=None):
    start = s["startFrame"]
    span = s["durationInFrames"] - s["transitionOutFrames"]
    arch = s["archetype"]
    s["purpose"] = PURPOSE[arch]
    if "surface" not in s and "contrastInvert" not in s:
        s["autoSurface"]=True
        s["surface"] = (
        "obsidian" if s.get("act_index") in (3, 4) else "cream"
    )
    s["transition"] = _pick_transition(s, prev_transition=prev_transition, attempt=attempt)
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
    old = s.get("micro_beats") or []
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
        prev_beat = old[i] if i < len(old) and isinstance(old[i], dict) else {}
        prev_prim = prev_beat.get("primitive")
        primitive = prev_prim if prev_prim in _VALID_PRIMITIVES else ("reveal_element" if i == 0 else "highlight_sweep")
        prev_cam = prev_beat.get("camera")
        if (
            isinstance(prev_cam, dict)
            and isinstance(prev_cam.get("x"), (int, float))
            and isinstance(prev_cam.get("y"), (int, float))
            and isinstance(prev_cam.get("scale"), (int, float))
        ):
            camera = dict(x=float(prev_cam["x"]), y=float(prev_cam["y"]), scale=float(prev_cam["scale"]))
        else:
            camera = dict(x=0, y=0, scale=1)
        prev_intensity = prev_beat.get("intensity")
        intensity = prev_intensity if prev_intensity in ("punch", "breathe") else ("breathe" if i % 2 and i < n - 1 else "punch")
        if i > 0 and beats[-1]["intensity"] == "breathe" and intensity == "breathe":
            intensity = "punch"
        sfx = prev_beat.get("sfx") if prev_beat else None
        beats.append(
            dict(
                frame=start + t,
                t_sec=round((start + t) / fps, 4),
                target_index=i,
                primitive=primitive,
                intensity=intensity,
                camera=camera,
                sfx=sfx,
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
        or s.get("transition") not in TRANSITIONS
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
