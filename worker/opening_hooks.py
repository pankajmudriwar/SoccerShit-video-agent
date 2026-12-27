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
OPENING_HEADLINE_MAX = 43
OPENING_LABEL_MAX = 14
_HEADLINE_TAIL_SKIP = {
    "a", "an", "the", "and", "but", "or", "for", "so", "yet", "from", "to", "of",
    "in", "on", "at", "by", "with", "into", "over", "if", "when", "while", "because",
    "until", "than",
}


def clamp_opening_headline(text: str, max_len: int = OPENING_HEADLINE_MAX) -> str:
    """Choose a short opening headline at a word boundary. Never cut a word or leave a fragment."""
    cleaned = _clean(text).strip(" \"'`")
    if not cleaned:
        return "Watch this"
    clause = re.split(r"[.!?](?:\s|$)|(?:\s+[:;—-]\s+)", cleaned, 1)[0].strip(" ,;:—-")
    source = clause if clause and len(clause) <= max_len else cleaned
    words = source.split()
    kept: List[str] = []
    for word in words:
        candidate = " ".join(kept + [word])
        if len(candidate) > max_len:
            break
        kept.append(word)
    while kept and kept[-1].lower().strip(".,:;!?") in _HEADLINE_TAIL_SKIP:
        kept.pop()
    headline = " ".join(kept).strip(" ,;:—-")
    if headline:
        return headline
    for word in words:
        token = word.strip(".,:;!?\"'")
        if token and len(token) <= max_len:
            return token
    return "Watch this"


def clamp_opening_label(text: str, max_len: int = OPENING_LABEL_MAX) -> str:
    return clamp_opening_headline(text, max_len=max_len)[:max_len] if text else ""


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
            if sentence[-1:] in ".!?" and 4 <= len(words) <= 14:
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
    # Keep a complete source sentence even when it is longer than the short-hook window.
    for raw in re.split(r"[\n\r]+", source_text or ""):
        for sentence in SENTENCE_RE.split(_clean(raw)):
            sentence = sentence.strip(" -•\t")
            if sentence and sentence[-1:] in ".!?" and not is_weak_opening(sentence) and len(WORD_RE.findall(sentence)) >= 4:
                return sentence
    # Never speak a cut-off fragment. Keep the model's own line instead.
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
    if source_text:
        storyboard["source_text"] = source_text
    return storyboard


def _norm_phrase(text: str) -> str:
    return " ".join(tok.strip(".,?!:;\"'") for tok in WORD_RE.findall(str(text or "").lower()) if tok.strip(".,?!:;\"'"))


def phrase_in_text(phrase: str, text: str) -> bool:
    needle = _norm_phrase(phrase)
    hay = f" {_norm_phrase(text)} "
    return bool(needle) and f" {needle} " in hay


def grounded_phrase(candidates: Sequence[str], spoken: str, source: str = "") -> str:
    blob = f"{spoken} {source}"
    for candidate in candidates:
        phrase = _clean(candidate)
        if phrase and phrase_in_text(phrase, blob):
            for hay in (spoken, source):
                match = re.search(re.escape(phrase), hay or "", re.I)
                if match:
                    return match.group(0)
            return phrase
    return ""


def choose_opening_kind(spoken: str, source: str = "") -> str:
    blob = f"{spoken} {source}".lower()
    if re.search(r"\b(half|split|missing|without|only half)\b", blob):
        return "split"
    if re.search(r"\b(fail|failed|broke|broken|crash|error|bug|hid)\b", blob):
        return "break"
    if re.search(r"\b(compar\w*|versus|vs\.?|faster|slower|count|percent)\b", blob) or "%" in blob:
        return "compare"
    if re.search(r"\b(replac\w*|instead|paid|free|before|after)\b", blob):
        return "before_after"
    if re.search(r"\b(hidden|reveal|behind|found|secret)\b", blob):
        return "reveal"
    return "neutral"


def choose_opening_object(spoken: str, source: str = "") -> str:
    blob = f"{spoken} {source}".lower()
    rules = (
        ("terminal", r"terminal|kubectl|command|cli|logs|deploy|bug"),
        ("money", r"paid|price|cost|dollar|\$|subscription|software"),
        ("photos", r"photo|image|immich|picture|gallery"),
        ("database", r"database|postgres|sql|library"),
        ("lock", r"lock|token|password|auth"),
        ("phone", r"phone|mobile|android|iphone"),
        ("chat", r"chat|message"),
        ("server", r"server|cloud|container|pod"),
        ("files", r"file|folder|document"),
    )
    for name, pattern in rules:
        if re.search(pattern, blob):
            return name
    return "files"


def _word_time(words: Sequence[Dict[str, Any]], token: str, start: float, fallback: float) -> float:
    want = token.lower().strip(".,?!:;")
    for word in words or []:
        got = str(word.get("word") or word.get("w") or "").strip(".,?!:;").lower()
        if got == want or want in got:
            return max(0.0, float(word.get("start", word.get("t", start))) - start)
    return fallback


def build_opening_scene(
    spoken: str,
    source: str = "",
    words: Optional[Sequence[Dict[str, Any]]] = None,
    duration: float = 5.0,
    start: float = 0.0,
) -> Dict[str, Any]:
    """Plan a reusable opening scene whose state changes follow spoken words."""
    spoken = _clean(spoken)
    source = _clean(source)
    kind = choose_opening_kind(spoken, source)
    obj = choose_opening_object(spoken, source)
    duration = max(0.1, float(duration or 5.0))
    window = min(OPENING_WINDOW_SEC, duration)
    headline = first_sentence(spoken) or spoken
    product = next((w for w in WORD_RE.findall(spoken + " " + source) if w[:1].isupper() and len(w) > 2), "")
    cues: List[Dict[str, Any]] = []

    def add(at: float, state: str, phrase: str) -> None:
        phrase = _clean(phrase)
        if not phrase:
            return
        supported = phrase_in_text(phrase, spoken) or phrase_in_text(phrase, source) or phrase_in_text(phrase, headline)
        if not supported:
            words_ok = all(phrase_in_text(w, f"{spoken} {source} {headline}") for w in WORD_RE.findall(phrase) if len(w) > 2)
            imperative = bool(re.search(r"\b(update|delete|stop|run|install)\b", phrase, re.I))
            if not words_ok or imperative:
                return
        at = max(0.0, min(window - 0.05, float(at)))
        if cues and abs(cues[-1]["at"] - at) < 0.35 and cues[-1]["state"] == state:
            cues[-1] = {"at": at, "state": state, "phrase": phrase}
            return
        if cues and at <= cues[-1]["at"]:
            at = min(window - 0.05, cues[-1]["at"] + 0.4)
        cues.append({"at": round(at, 3), "state": state, "phrase": phrase})

    if kind == "split":
        add(0.0, "whole", grounded_phrase(
            [f"{product} photos" if product else "", "Immich photos", "backed up", headline],
            spoken, source,
        ) or headline)
        mark_at = _word_time(words or [], "up", start, 1.15)
        if mark_at < 0.7:
            mark_at = _word_time(words or [], "photos", start, 1.2)
        add(min(max(mark_at, 0.9), 1.35), "marked", grounded_phrase(["backed up", "Immich photos", headline], spoken, source) or headline)
        half_at = _word_time(words or [], "half", start, min(3.6, window * 0.72))
        missing = ""
        if re.search(r"database", f"{spoken} {source}", re.I) and re.search(r"missing|half", f"{spoken} {source}", re.I):
            missing = "database missing"
        if not missing:
            missing = grounded_phrase(["only half", "that's only half"], spoken, source)
        if half_at - (cues[-1]["at"] if cues else 0) > 1.45:
            add(min(half_at - 0.15, (cues[-1]["at"] if cues else 0) + 1.3), "paired", grounded_phrase(["Immich photos", "backed up", headline], spoken, source) or headline)
        add(half_at, "split", missing or "only half")
        add(min(window - 0.2, max(half_at, 1.2) + 1.2), "empty", grounded_phrase(["that's only half", "only half", missing], spoken, source) or missing)
    elif kind == "break":
        add(0.0, "working", grounded_phrase(["terminal", "deploy", headline], spoken, source) or headline)
        fail_word = next((w for w in ("failed", "crash", "error", "bug", "broke") if phrase_in_text(w, spoken + " " + source)), "failed")
        fail_at = _word_time(words or [], fail_word, start, min(1.3, window * 0.3))
        add(fail_at, "failed", grounded_phrase(["deploy failed", fail_word, headline], spoken, source) or fail_word)
        trace_phrase = grounded_phrase(["crash log hidden", "the crash", fail_word], spoken, source) or fail_word
        add(min(window - 0.2, fail_at + 1.25), "trace", trace_phrase)
        if fail_at + 2.5 < window - 0.15:
            hidden = grounded_phrase(["hid the crash", "the crash", "hid"], spoken, source) or trace_phrase
            add(min(window - 0.2, fail_at + 2.5), "hidden", hidden)
        if fail_at + 3.7 < window - 0.15:
            held = grounded_phrase(["hid the crash", "the crash", "terminal"], spoken, source) or trace_phrase
            add(min(window - 0.2, fail_at + 3.7), "locked", held)
    elif kind == "before_after":
        add(0.0, "before", grounded_phrase(["paid software", "paid editor", "paid", headline], spoken, source) or headline)
        change_word = next((w for w in ("replaces", "replace", "instead", "free") if phrase_in_text(w, spoken + " " + source)), "replaces")
        change_at = _word_time(words or [], change_word, start, min(1.4, window * 0.35))
        add(change_at, "after", grounded_phrase(["free tool", "replaces", change_word, headline], spoken, source) or change_word)
        add(min(window - 0.2, change_at + 1.25), "replaced", grounded_phrase(["free tool", "paid software", headline], spoken, source) or headline)
        if change_at + 2.45 < window - 0.15:
            add(min(window - 0.2, change_at + 2.45), "kept", grounded_phrase(["free tool", headline], spoken, source) or headline)
    elif kind == "reveal":
        add(0.0, "sealed", grounded_phrase(["lock", "hidden", headline], spoken, source) or headline)
        reveal_word = next((w for w in ("token", "behind", "hidden", "found", "secret") if phrase_in_text(w, spoken + " " + source)), "behind")
        reveal_at = _word_time(words or [], reveal_word, start, min(1.3, window * 0.3))
        shown = grounded_phrase(["token", "secret", reveal_word, headline], spoken, source) or headline
        add(max(reveal_at, 1.0), "shown", shown)
        add(min(window - 0.2, max(reveal_at, 1.0) + 1.25), "opened", shown)
    elif kind == "compare":
        left = grounded_phrase(["paid editor", "paid software", "paid", headline], spoken, source) or headline
        right = grounded_phrase(["free tool", "free", headline], spoken, source) or headline
        mark = grounded_phrase(["faster", "slower", "versus", headline], spoken, source) or headline
        add(0.0, "left", left)
        add(min(1.25, window * 0.28), "both", right)
        add(min(2.5, window * 0.52), "mark", mark)
    else:
        add(0.0, "show", headline)
        add(min(1.3, window * 0.3), "hold", headline)
        add(min(2.6, window * 0.55), "pulse", headline)

    # Keep a visible state change at least every 1.5s, still tied to a spoken word.
    tokens = [
        w for w in (words or [])
        if start <= float(w.get("start", w.get("t", 0.0))) < start + window
    ]
    pulse_states = {
        "whole": "marked", "marked": "paired", "paired": "split",
        "working": "failed", "failed": "trace", "trace": "hidden", "hidden": "locked", "locked": "locked",
        "before": "after", "after": "replaced", "replaced": "kept", "kept": "kept",
        "sealed": "shown", "shown": "opened", "opened": "opened",
        "left": "both", "both": "mark", "mark": "mark",
        "show": "hold", "hold": "pulse", "pulse": "hold",
        "split": "empty", "empty": "empty",
    }

    def spoken_near(at: float) -> str:
        return next(
            (
                str(w.get("word") or w.get("w") or "").strip(".,?!:;")
                for w in tokens
                if float(w.get("start", w.get("t", 0.0))) >= start + at - 0.05
            ),
            "",
        )

    filled: List[Dict[str, Any]] = []
    for cue in cues:
        if filled and cue["at"] - filled[-1]["at"] > 1.45:
            mid = round(filled[-1]["at"] + 1.2, 3)
            mid_state = pulse_states.get(filled[-1]["state"], cue["state"])
            if mid_state != filled[-1]["state"] and mid <= cue["at"] - 0.35:
                phrase = grounded_phrase([filled[-1]["phrase"], cue["phrase"]], spoken, source) or cue["phrase"]
                filled.append({"at": mid, "state": mid_state, "phrase": phrase})
        filled.append(cue)
    cues = filled
    cursor = cues[-1]["at"] if cues else 0.0
    while cursor + 1.25 < window - 0.15:
        nxt = cursor + 1.2
        phrase = grounded_phrase([spoken_near(nxt), cues[-1]["phrase"] if cues else headline], spoken, source) or (cues[-1]["phrase"] if cues else headline)
        last_state = cues[-1]["state"] if cues else "show"
        nxt_state = pulse_states.get(last_state, "pulse")
        add(nxt, nxt_state, phrase)
        if cues:
            cursor = cues[-1]["at"]
        else:
            break

    if not cues:
        cues = [{"at": 0.0, "state": "show", "phrase": headline}]
    phrases = [c["phrase"] for c in cues]
    before_label = grounded_phrase(["paid software", "paid editor", "paid"], spoken, source)
    after_label = grounded_phrase(["free tool", "free editor", "free"], spoken, source)
    short_headline = clamp_opening_headline(headline)
    scene = {
        "kind": kind,
        "object": obj,
        "headline": short_headline,
        "product": product,
        "cues": cues,
        "phrases": phrases,
        "beforeLabel": before_label,
        "afterLabel": after_label,
        "source": source[:400],
        "spoken": spoken[:400],
    }
    if not opening_claims_supported(scene, source, spoken):
        scene["phrases"] = [p for p in phrases if opening_claims_supported({"phrases": [p], "product": ""}, source, spoken)]
        for cue in scene["cues"]:
            if cue["phrase"] not in scene["phrases"]:
                cue["phrase"] = headline
    return scene


def misleading_opening_text(visible: Sequence[str], narration: str, source: str = "") -> List[str]:
    """Flag on-screen instructions made by combining separate words."""
    blob = f"{narration} {source}"
    issues: List[str] = []
    cleaned = [_clean(v) for v in visible if _clean(v) and _clean(v) not in {"FetchUp", "IN BRIEF"}]
    imperative = re.compile(r"\b(update|delete|stop|run|install|hit)\s+(first|now|all|everything)\b", re.I)
    for text in cleaned:
        words = WORD_RE.findall(text)
        if imperative.search(text) and not phrase_in_text(text, blob):
            issues.append(text)
            continue
        if len(words) >= 2 and not phrase_in_text(text, blob):
            grounded = all(phrase_in_text(w, blob) for w in words if len(w) > 2)
            if not grounded:
                issues.append(text)
    joined = " ".join(cleaned)
    for i in range(len(cleaned) - 1):
        pair = f"{cleaned[i]} {cleaned[i + 1]}"
        if imperative.search(pair) and not phrase_in_text(pair, blob):
            issues.append(pair)
    if re.search(r"\bUPDATE FIRST\b", joined, re.I) and not phrase_in_text("update first", blob):
        issues.append("UPDATE FIRST")
    return list(dict.fromkeys(issues))


def opening_claims_supported(scene: Dict[str, Any], source: str, spoken: str = "") -> bool:
    blob = f"{source} {spoken}".lower()
    for phrase in scene.get("phrases") or []:
        for number in re.findall(r"\d+(?:\.\d+)?", phrase):
            if number not in blob:
                return False
        product = scene.get("product") or ""
        if product and product.lower() not in blob:
            return False
    return True


def opening_hook_beats(duration: float, words: Optional[Sequence[Dict[str, Any]]] = None, start: float = 0.0) -> Tuple[List[float], List[str]]:
    """Relative cue times and grounded phrases for the opening scene."""
    scene = build_opening_scene("", "", words, duration, start)
    times = [round(c["at"] / max(0.1, duration), 3) for c in scene["cues"][1:]]
    focus = [c["phrase"] for c in scene["cues"]]
    return times, focus


def prepare_opening_shot(
    shot: Dict[str, Any],
    words: Optional[Sequence[Dict[str, Any]]] = None,
    spoken: str = "",
    source: str = "",
) -> Dict[str, Any]:
    shot["open"] = True
    shot["transition"] = "cut"
    start = float(shot.get("start") or 0.0)
    duration = float(shot.get("duration") or OPENING_WINDOW_SEC)
    spoken = spoken or str(shot.get("spoken") or shot.get("headline") or "")
    source = source or str(shot.get("sourceText") or "")
    if not source:
        maybe = str(shot.get("source") or "")
        if maybe and not maybe.startswith("http"):
            source = maybe
    scene = build_opening_scene(spoken, source, words, duration, start)
    scene["headline"] = clamp_opening_headline(scene.get("headline") or spoken)
    shot["openingScene"] = scene
    shot["hookBeats"] = [round(c["at"] / max(0.1, duration), 3) for c in scene["cues"][1:]]
    shot["hookFocus"] = [c["phrase"] for c in scene["cues"]]
    shot["headline"] = scene["headline"]
    shot["labels"] = [
        clamp_opening_label(scene["phrases"][0] if scene.get("phrases") else ""),
        clamp_opening_label(scene.get("object") or ""),
        clamp_opening_label(scene.get("kind") or ""),
    ]
    shot["labels"] = [label or fallback for label, fallback in zip(shot["labels"], ("Hook", "files", "neutral"))]
    shot["spoken"] = spoken
    if source:
        shot["sourceText"] = source
    return shot


def prepare_opening_board(
    board: Dict[str, Any],
    words: Optional[Sequence[Dict[str, Any]]] = None,
    source: str = "",
) -> Dict[str, Any]:
    plan = board.get("motion_plan") or {}
    shots = plan.get("shots") or []
    scenes = board.get("scenes") or []
    spoken = ""
    headline = ""
    if scenes:
        spoken = str(scenes[0].get("spoken_text") or "")
        headline = str(scenes[0].get("headline") or "")
    if not spoken:
        chapters = board.get("chapters") or []
        first_beats = (chapters[0].get("beats") or []) if chapters else []
        if first_beats:
            spoken = str(first_beats[0].get("spoken_text") or "")
            headline = headline or str(first_beats[0].get("headline") or "")
    spoken = spoken or headline
    source = source or str(board.get("source_text") or (board.get("motion_plan") or {}).get("openingSource") or board.get("title") or "")
    if source:
        board["source_text"] = source
    if shots:
        prepare_opening_shot(shots[0], words, spoken=spoken, source=source)
        if plan.get("transitions"):
            plan["transitions"][0] = "cut"
        plan["opening"] = plan.get("layout", [shots[0].get("component")])[0]
    if scenes:
        scenes[0]["transition_type"] = "cut"
        if shots and shots[0].get("openingScene"):
            scenes[0]["headline"] = clamp_opening_headline(shots[0]["openingScene"]["headline"])
            shots[0]["headline"] = scenes[0]["headline"]
            shots[0]["openingScene"]["headline"] = scenes[0]["headline"]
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
    def content(img):
        ww, hh = img.size
        return img.crop((int(ww * 0.06), int(hh * 0.12), int(ww * 0.88), int(hh * 0.78)))
    for i in range(1, len(frames)):
        gap = sample_times[i] - sample_times[i - 1] if i < len(sample_times) else HOOK_INTERVAL_SEC
        if gap + 1e-6 < 1.0:
            continue
        if frame_delta(content(frames[i - 1]), content(frames[i])) < 1.05:
            issues.append({
                "code": "static_opening",
                "message": f"Opening picture barely changes between {sample_times[i-1]:.1f}s and {sample_times[i]:.1f}s",
            })
            break
    return issues


def boxes_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], pad: float = 4.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])
