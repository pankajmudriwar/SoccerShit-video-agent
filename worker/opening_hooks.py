"""Opening-line and first-seconds checks for Shorts and long-form videos."""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

WEAK_OPENING_RE = re.compile(
    r"^\s*(?:"
    r"hey(?:\s+guys|\s+everyone|\s+there)?|hi(?:\s+guys|\s+everyone)?|hello(?:\s+everyone)?|"
    r"welcome(?:\s+back)?|welcome to|in this (?:video|short|guide)|today(?:\s+we|\s+i)|"
    r"don't skip|do not skip|wait till the end|wait until the end|stop scrolling|"
    r"you won't believe|listen carefully|this is important|before we (?:start|begin)|"
    r"let me (?:show|tell)|smash (?:that )?like"
    r")\b",
    re.I,
)
GENERIC_WARNING_RE = re.compile(
    r"^\s*(?:warning|caution|alert|attention|important)\s*[:!\-]",
    re.I,
)
EXACT_OPENING_PATTERNS = (
    re.compile(
        r"(?:exact\s+)?(?:opening|first)\s+line\s*[:\-]\s*[\"“]?(.+?)[\"”]?\s*$",
        re.I | re.M,
    ),
    re.compile(
        r"(?:open|start|begin)\s+(?:the\s+)?(?:video|short|script|film)?\s*with\s*[:\-]?\s*[\"“](.+?)[\"”]",
        re.I,
    ),
    re.compile(r"^\s*OPENING\s*[:\-]\s*(.+)$", re.I | re.M),
)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
WORD_RE = re.compile(r"[A-Za-z0-9$%+./'-]+")
MAX_OPENING_REPAIR_TRIES = 2
HOOK_INTERVAL_SEC = 1.5
OPENING_WINDOW_SEC = 5.0
FOCUS_SKIP = {
    "the", "and", "for", "you", "your", "just", "yet", "with", "from", "that", "this",
    "don't", "dont", "not", "are", "was", "were", "have", "has", "had", "will", "can",
    "hit", "onto", "into", "about", "then", "than", "they", "them", "their",
}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def first_sentence(text: str) -> str:
    cleaned = _clean(text)
    if not cleaned:
        return ""
    return SENTENCE_RE.split(cleaned, 1)[0].strip()


def extract_exact_opening(instructions: str = "", source_text: str = "") -> str:
    """Return a user-specified opening line, used as written when present."""
    for blob in (instructions or "", source_text or ""):
        for pattern in EXACT_OPENING_PATTERNS:
            match = pattern.search(blob)
            if match:
                line = match.group(1).strip().strip("\"“”'")
                if line:
                    return line
    return ""


def is_weak_opening(line: str) -> bool:
    text = _clean(line)
    if not text:
        return True
    if WEAK_OPENING_RE.search(text) or GENERIC_WARNING_RE.search(text):
        return True
    words = WORD_RE.findall(text)
    if len(words) <= 2 and text.lower() in {"hello", "hi", "hey", "welcome", "stop"}:
        return True
    return False


def source_backed_hook(source_text: str, fallback: str = "") -> str:
    """Pick a short source sentence that names a problem, surprise, or result."""
    candidates: List[str] = []
    for raw in re.split(r"[\n\r]+", source_text or ""):
        for sentence in SENTENCE_RE.split(_clean(raw)):
            sentence = sentence.strip(" -•\t")
            if not sentence or is_weak_opening(sentence):
                continue
            words = WORD_RE.findall(sentence)
            if 4 <= len(words) <= 14:
                candidates.append(sentence.rstrip())
    if candidates:
        ranked = sorted(
            candidates,
            key=lambda s: (
                0 if re.search(r"\b(fail|broke|missing|stop|before|after|instead|without|error|lost|wrong)\b", s, re.I) else 1,
                abs(len(WORD_RE.findall(s)) - 8),
            ),
        )
        return ranked[0]
    words = WORD_RE.findall(source_text or fallback or "")
    if len(words) >= 4:
        return " ".join(words[:10]).rstrip(".,;:") + "."
    return _clean(fallback)


def replace_first_sentence(text: str, opening: str) -> str:
    cleaned = _clean(text)
    opening = opening.strip()
    if not opening:
        return cleaned
    if not cleaned:
        return opening
    parts = SENTENCE_RE.split(cleaned, 1)
    rest = parts[1].strip() if len(parts) > 1 else ""
    if rest:
        joiner = "" if opening[-1:] in ".!?" else "."
        return f"{opening}{joiner} {rest}".strip()
    return opening


def resolve_opening_line(
    current_text: str,
    source_text: str = "",
    instructions: str = "",
) -> Tuple[str, str]:
    """Return (opening_line, reason). Exact user lines win and stay unchanged."""
    exact = extract_exact_opening(instructions, source_text)
    if exact:
        return exact, "exact"
    current = first_sentence(current_text)
    if current and not is_weak_opening(current):
        return current, "kept"
    replacement = source_backed_hook(source_text, current)
    if replacement:
        return replacement, "repaired"
    return current, "kept"


def apply_opening_to_short_script(script: Any, source_text: str = "", instructions: str = "") -> Any:
    spoken = getattr(script, "spoken_narration", "") or ""
    opening, reason = resolve_opening_line(spoken, source_text, instructions)
    if reason == "kept" or not opening:
        return script
    script.spoken_narration = replace_first_sentence(spoken, opening)
    beats = list(getattr(script, "narration_beats", None) or [])
    if beats:
        beats[0].text = replace_first_sentence(beats[0].text, opening)
        script.narration_beats = beats
        joined = _clean(" ".join(b.text for b in beats if getattr(b, "text", "")))
        if joined:
            script.spoken_narration = joined
    return script


def apply_opening_to_longform(storyboard: Dict[str, Any], source_text: str = "", instructions: str = "") -> Dict[str, Any]:
    chapters = storyboard.get("chapters") or []
    if not chapters or not (chapters[0].get("beats") or []):
        return storyboard
    beat = chapters[0]["beats"][0]
    spoken = str(beat.get("spoken_text") or "")
    opening, reason = resolve_opening_line(spoken, source_text, instructions)
    if reason != "kept" and opening:
        beat["spoken_text"] = replace_first_sentence(spoken, opening)
        if reason == "exact" or is_weak_opening(str(beat.get("headline") or "")):
            beat["headline"] = opening[:60]
    return storyboard


def opening_hook_beats(duration: float, words: Optional[Sequence[Dict[str, Any]]] = None, start: float = 0.0) -> Tuple[List[float], List[str]]:
    """Relative beat times and focus labels so the picture can change about every 1.5s."""
    duration = max(0.1, float(duration or 0.1))
    window = min(OPENING_WINDOW_SEC, duration)
    times = [0.0]
    t = HOOK_INTERVAL_SEC
    while t < window - 0.2:
        times.append(round(t / duration, 3))
        t += HOOK_INTERVAL_SEC
    focus: List[str] = []
    tokens = [
        w for w in (words or [])
        if start <= float(w.get("start", w.get("t", 0.0))) < start + window
    ]
    used = set()
    if tokens:
        marks = [0.0, *times[1:]]
        for idx, mark in enumerate(marks):
            abs_t = start + mark * duration
            nxt = start + (marks[idx + 1] * duration if idx + 1 < len(marks) else window)
            window_tokens = [
                str(w.get("word") or w.get("w") or "").strip(".,?!:;")
                for w in tokens
                if abs_t - 0.05 <= float(w.get("start", w.get("t", 0.0))) < nxt + 0.05
            ]
            def usable(tok: str) -> bool:
                return (len(tok) > 2 or any(ch.isdigit() for ch in tok)) and tok.lower() not in FOCUS_SKIP and tok.lower() not in used
            ranked = [tok for tok in window_tokens if usable(tok)]
            if not ranked:
                ranked = [
                    str(w.get("word") or w.get("w") or "").strip(".,?!:;")
                    for w in tokens
                    if usable(str(w.get("word") or w.get("w") or "").strip(".,?!:;"))
                ]
            chosen = max(ranked, key=len) if ranked else next((tok for tok in window_tokens if tok and tok.lower() not in FOCUS_SKIP), "")
            if not chosen:
                continue
            used.add(chosen.lower())
            focus.append(chosen[:14] or "LOOK")
    return times[1:], focus


def prepare_opening_shot(shot: Dict[str, Any], words: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    shot["open"] = True
    shot["transition"] = "cut"
    start = float(shot.get("start") or 0.0)
    duration = float(shot.get("duration") or OPENING_WINDOW_SEC)
    beats, focus = opening_hook_beats(duration, words, start)
    if beats:
        shot["hookBeats"] = beats
    if focus:
        shot["hookFocus"] = focus
        labels = list(shot.get("labels") or [])
        merged = []
        for item in [*focus, *labels]:
            token = str(item or "")[:14]
            if token and token not in merged:
                merged.append(token)
        shot["labels"] = (merged + [w for w in str(shot.get("headline") or "").split() if w])[:3]
        while len(shot["labels"]) < 3:
            shot["labels"].append(shot["labels"][-1] if shot["labels"] else "Next")
    return shot


def prepare_opening_board(board: Dict[str, Any], words: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    plan = board.get("motion_plan") or {}
    shots = plan.get("shots") or []
    if shots:
        prepare_opening_shot(shots[0], words)
        if plan.get("transitions"):
            plan["transitions"][0] = "cut"
        plan["opening"] = plan.get("layout", [shots[0].get("component")])[0]
    scenes = board.get("scenes") or []
    if scenes:
        scenes[0]["transition_type"] = "cut"
    return board


def repair_weak_opening(board: Dict[str, Any], attempt: int = 0, words: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Limited visual repair: complete first frame, caption-safe layout, spoken-matched changes."""
    prepare_opening_board(board, words)
    plan = board.get("motion_plan") or {}
    shots = plan.get("shots") or []
    if not shots:
        return board
    shot = shots[0]
    shot["camera"] = "snap" if attempt else shot.get("camera") or "push"
    if attempt >= 1 and str(shot.get("component") or "").startswith("type/"):
        shot["component"] = "type/strip"
        if plan.get("layout"):
            plan["layout"][0] = shot["component"]
        scenes = board.get("scenes") or []
        if scenes:
            scenes[0]["visual_grammar"] = "fetchup_type_strip"
    shot["captionSafe"] = True
    plan["openingRepair"] = int(attempt) + 1
    return board


def frame_delta(a, b) -> float:
    from PIL import ImageChops, ImageStat

    diff = ImageChops.difference(a.convert("L"), b.convert("L"))
    return float(ImageStat.Stat(diff).mean[0])


def inspect_opening_images(frames: Sequence[Any], times: Optional[Sequence[float]] = None) -> List[Dict[str, str]]:
    """Flag a blank/partial first frame or a static opening from sampled pictures."""
    issues: List[Dict[str, str]] = []
    if not frames:
        return [{"code": "blank_opening_frame", "message": "No opening frames were sampled"}]
    first = frames[0].convert("L")
    extrema = first.getextrema()
    if extrema[1] - extrema[0] < 12:
        issues.append({"code": "blank_opening_frame", "message": "First frame is blank or nearly uniform"})
    # A half-wiped frame leaves a large empty field on one side.
    w, h = first.size
    left = first.crop((0, 0, max(1, w // 3), h))
    right = first.crop((w - max(1, w // 3), 0, w, h))
    left_span = left.getextrema()[1] - left.getextrema()[0]
    right_span = right.getextrema()[1] - right.getextrema()[0]
    if left_span >= 18 and right_span < 10:
        issues.append({"code": "partial_opening_frame", "message": "First frame is half drawn or half wiped"})
    sample_times = list(times or [i * HOOK_INTERVAL_SEC for i in range(len(frames))])
    for i in range(1, len(frames)):
        gap = sample_times[i] - sample_times[i - 1] if i < len(sample_times) else HOOK_INTERVAL_SEC
        if gap + 1e-6 < 1.2:
            continue
        if frame_delta(frames[i - 1], frames[i]) < 3.2:
            issues.append({
                "code": "static_opening",
                "message": f"Opening picture barely changes between {sample_times[i-1]:.1f}s and {sample_times[i]:.1f}s",
            })
            break
    return issues


def boxes_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], pad: float = 4.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])
