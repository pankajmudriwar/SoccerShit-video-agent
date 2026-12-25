"""Illustrated long-form graphics. The picture carries the meaning; text is a few labels."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

OBJECTS = (
    "photo", "album", "database", "folder", "file", "server", "laptop", "terminal",
    "phone", "cloud", "user", "disk", "shield", "lock", "key", "clock", "gear",
    "package", "magnifier", "check", "cross", "warning", "trash",
)
ACTIONS = (
    "copy", "move", "split", "old_beside_new", "connect", "verify", "rollback",
    "protect", "wait", "choose", "steps", "compare", "neutral",
)
ObjectName = Literal[
    "photo", "album", "database", "folder", "file", "server", "laptop", "terminal",
    "phone", "cloud", "user", "disk", "shield", "lock", "key", "clock", "gear",
    "package", "magnifier", "check", "cross", "warning", "trash",
]
ActionName = Literal[
    "copy", "move", "split", "old_beside_new", "connect", "verify", "rollback",
    "protect", "wait", "choose", "steps", "compare", "neutral",
]

OBJECT_WORDS = {
    "photo": ("photo", "photos", "picture", "pictures", "image", "images"),
    "album": ("album", "albums"),
    "database": ("database", "databases", "postgres", "postgresql", "db"),
    "folder": ("folder", "folders", "directory"),
    "file": ("file", "files"),
    "server": ("server", "servers", "immich"),
    "laptop": ("laptop", "computer", "library"),
    "terminal": ("terminal", "command", "shell"),
    "phone": ("phone", "mobile"),
    "cloud": ("cloud",),
    "user": ("user", "users", "operator", "operators"),
    "disk": ("disk", "backup", "back", "drive", "volume"),
    "shield": ("protect", "protected", "safe"),
    "lock": ("lock", "locked"),
    "key": ("key",),
    "clock": ("wait", "until", "optional", "later"),
    "gear": ("upgrade", "upgrading", "setting", "settings", "version"),
    "package": ("container", "package", "image"),
    "magnifier": ("check", "inspect", "verify", "verified"),
    "check": ("check", "works", "verified", "succeeds"),
    "cross": ("fail", "failed", "wrong"),
    "warning": ("warning", "wrong", "stop"),
    "trash": ("delete", "remove", "trash"),
}

NEGATION = re.compile(r"\b(?:do not|don't|never|cannot|can't|no longer|not)\b", re.I)
CONDITION = re.compile(r"\b(?:only after|only if|if|unless|until|after|before|once|when)\b", re.I)
DELETE = re.compile(r"\b(?:delete|remove|trash)\b", re.I)


class GraphicPick(BaseModel):
    objects: list[ObjectName] = Field(min_length=2, max_length=4)
    action: ActionName
    labels: list[str] = Field(default_factory=list, max_length=3)
    heading: str = ""
    literal: str = ""


class GraphicBatch(BaseModel):
    visuals: list[GraphicPick]


GRAPHIC_PLAN_PROMPT = (
    "Return one illustrated graphic per passage, in order. "
    "objects: 2 to 4 names from this list only: " + ", ".join(OBJECTS) + ". "
    "action: one name from this list only: " + ", ".join(ACTIONS) + ". "
    "labels: at most 3 labels, each at most 3 words, copied from the passage or source. "
    "heading: optional, at most 5 words, copied from the passage or source. "
    "At most 10 on-screen words in total. No sentences and no detail lines. "
    "literal: empty, unless the passage is a terminal, code, or evidence excerpt; then one short literal excerpt. "
    "If the passage says do not delete, or delete only after a check, use protect or wait. "
    "Never show a deletion alone when a negation or condition is present. "
    "Do not invent numbers, results, or product logos."
)


def _words(text):
    return re.findall(r"[A-Za-z0-9$%+./'-]+", str(text or ""))


def _word_count(text):
    return len(_words(text))


def on_screen_words(graphic):
    total = _word_count(graphic.get("heading") or "")
    for label in graphic.get("labels") or []:
        total += _word_count(label)
    if graphic.get("literal"):
        total += _word_count(graphic["literal"])
    return total


def validate_text_budget(graphic):
    labels = list(graphic.get("labels") or [])
    if len(labels) > 3:
        raise ValueError("too many labels")
    for label in labels:
        if _word_count(label) > 3 or _word_count(label) < 1:
            raise ValueError("label must be 1 to 3 words")
        if len(_words(label)) > 3:
            raise ValueError("label must be 1 to 3 words")
    heading = str(graphic.get("heading") or "").strip()
    if heading and _word_count(heading) > 5:
        raise ValueError("heading exceeds 5 words")
    if on_screen_words(graphic) > 10:
        raise ValueError("on-screen text exceeds 10 words")
    blob = " ".join([heading] + labels)
    if re.search(r"[!?]|(?<![A-Za-z0-9])\.(?:\s|$)", blob):
        raise ValueError("on-screen text must not be a sentence")
    return True


def _grounded(label, narration, source):
    allowed = {word.casefold() for word in _words(narration) + _words(source)}
    return all(word.casefold() in allowed for word in _words(label))


def validate_graphic(graphic, scene, source=""):
    objects = list(graphic.get("objects") or [])
    action = graphic.get("action")
    if action not in ACTIONS:
        raise ValueError("unknown graphic action")
    if not 2 <= len(objects) <= 4 or any(item not in OBJECTS for item in objects):
        raise ValueError("graphic objects must be 2 to 4 known objects")
    if len(set(objects)) != len(objects):
        raise ValueError("duplicate graphic object")
    validate_text_budget(graphic)
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "")
    for label in list(graphic.get("labels") or []) + ([graphic.get("heading")] if graphic.get("heading") else []):
        if label and not _grounded(label, narration, source):
            raise ValueError("label is not grounded in the narration or source")
    literal = str(graphic.get("literal") or "")
    if literal and literal not in narration and literal not in str(source or ""):
        raise ValueError("literal excerpt is not in the narration or source")
    if _unsafe_action(narration, action, objects):
        raise ValueError("graphic action contradicts a negation or condition")
    for number in re.findall(r"\d[\d,.]*", " ".join([graphic.get("heading") or ""] + list(graphic.get("labels") or []))):
        if number not in narration and number not in str(source or ""):
            raise ValueError("unverified number " + number)
    return graphic


def _unsafe_action(narration, action, objects):
    text = str(narration or "")
    risky = bool(NEGATION.search(text) or CONDITION.search(text))
    if not risky:
        return False
    if action in ("move", "copy") and DELETE.search(text):
        return True
    if "trash" in objects and action not in ("protect", "wait", "neutral"):
        return True
    if DELETE.search(text) and action not in ("protect", "wait", "verify", "neutral", "rollback"):
        return True
    return False


def composition_key(graphic):
    return str(graphic.get("action") or "") + ":" + ",".join(graphic.get("objects") or [])


def _topic_objects(narration, source=""):
    blob = str(narration or "").casefold()
    if not blob.strip():
        blob = str(source or "").casefold()
    found = []
    for name, keys in OBJECT_WORDS.items():
        if any(re.search(r"\b" + re.escape(key) + r"\b", blob) for key in keys):
            found.append(name)
    # Prefer concrete story objects over status icons when both match.
    preferred = [name for name in found if name not in ("check", "cross", "warning", "clock", "gear")]
    chosen = (preferred or found or ["folder", "database"])[:4]
    if len(chosen) < 2:
        for extra in ("folder", "database", "server", "disk"):
            if extra not in chosen:
                chosen.append(extra)
            if len(chosen) == 2:
                break
    return chosen[:4]


def _labels_for(objects, narration, source=""):
    blob_words = _words(narration) or _words(source)
    labels = []
    for obj in objects:
        keys = OBJECT_WORDS.get(obj, (obj,))
        match = next((word for word in blob_words if word.casefold() in keys or word.casefold().startswith(obj)), "")
        if not match:
            match = next((word for word in _words(source) if word.casefold() in keys), "")
        label = match or ""
        if label and label.casefold() not in {item.casefold() for item in labels} and _word_count(label) <= 3:
            labels.append(label)
        if len(labels) == 3:
            break
    return labels


def _choose_action(narration):
    text = str(narration or "")
    low = text.casefold()
    if NEGATION.search(text) and DELETE.search(text):
        return "protect"
    if CONDITION.search(text) and DELETE.search(text):
        return "wait"
    if re.search(r"\b(?:roll back|rollback|switch back)\b", low):
        return "rollback"
    if re.search(r"\b(?:back up|backup|backed up)\b", low):
        return "copy"
    if re.search(r"\b(?:separate|split)\b", low):
        return "split"
    if re.search(r"\b(?:old|previous)\b", low) and re.search(r"\b(?:new|leaves|leave)\b", low):
        return "old_beside_new"
    if re.search(r"\b(?:check|verify|verified|works)\b", low):
        return "verify"
    if re.search(r"\b(?:if|wrong|stop)\b", low):
        return "choose"
    if re.search(r"\b(?:start|open|then)\b", low):
        return "steps"
    if re.search(r"\boptional\b", low):
        return "neutral"
    if re.search(r"\b(?:connect|live in|sit in)\b", low):
        return "connect"
    return "neutral"


def _safe_objects(narration, objects, action):
    cleaned = [item for item in objects if item in OBJECTS]
    if (NEGATION.search(narration) or CONDITION.search(narration)) and DELETE.search(narration):
        needed = ["folder", "lock", "disk", "check"] if action != "protect" else ["folder", "lock", "shield", "warning"]
        cleaned = [item for item in needed if item in OBJECTS]
    if len(cleaned) < 2:
        cleaned = _topic_objects(narration)
    return cleaned[:4]


def plan_graphic(scene, source="", previous=None):
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "").strip()
    if not narration:
        raise ValueError("missing narration")
    action = _choose_action(narration)
    objects = _safe_objects(narration, _topic_objects(narration, source), action)
    graphic = {
        "objects": objects,
        "action": action,
        "labels": _labels_for(objects, narration, source),
        "heading": "",
        "literal": "",
    }
    graphic["composition"] = composition_key(graphic)
    if previous and graphic["composition"] == previous:
        graphic = _vary_composition(graphic, narration, source)
    validate_graphic(graphic, scene, source)
    return graphic


def _vary_composition(graphic, narration, source):
    alternatives = [action for action in ("neutral", "connect", "steps", "compare", "verify") if action != graphic["action"]]
    for action in alternatives:
        candidate = dict(graphic)
        candidate["action"] = action
        candidate["objects"] = _safe_objects(narration, list(graphic["objects"]), action)
        candidate["labels"] = _labels_for(candidate["objects"], narration, source)
        candidate["composition"] = composition_key(candidate)
        if candidate["composition"] != graphic["composition"]:
            try:
                validate_graphic(candidate, {"beat_narration": narration, "spoken_text": narration}, source)
                return candidate
            except ValueError:
                continue
    rotated = list(graphic["objects"][1:] + graphic["objects"][:1])
    candidate = dict(graphic)
    candidate["objects"] = rotated
    candidate["composition"] = composition_key(candidate)
    return candidate


def normalize_graphic(raw, scene, source="", previous=None):
    if isinstance(raw, GraphicPick):
        data = raw.model_dump()
    elif isinstance(raw, dict):
        data = dict(raw)
    else:
        data = raw.model_dump()
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "")
    objects = [item for item in data.get("objects") or [] if item in OBJECTS]
    action = data.get("action") if data.get("action") in ACTIONS else _choose_action(narration)
    if _unsafe_action(narration, action, objects):
        return plan_graphic(scene, source, previous)
    labels = []
    raw_labels = list(data.get("labels") or [])
    for label in raw_labels:
        cleaned = " ".join(_words(label)[:3])
        if not cleaned or not _grounded(cleaned, narration, source):
            raise ValueError("label is not grounded in the narration or source")
        labels.append(cleaned)
        if len(labels) == 3:
            break
    heading_words = _words(data.get("heading") or "")[:5]
    heading = " ".join(heading_words)
    if heading and not _grounded(heading, narration, source):
        heading = ""
    graphic = {
        "objects": _safe_objects(narration, objects or _topic_objects(narration, source), action),
        "action": action,
        "labels": labels or _labels_for(objects, narration, source),
        "heading": heading if on_screen_words({"heading": heading, "labels": labels}) <= 10 else "",
        "literal": str(data.get("literal") or "")[:42],
    }
    if on_screen_words(graphic) > 10:
        graphic["heading"] = ""
        graphic["labels"] = graphic["labels"][:2]
    graphic["composition"] = composition_key(graphic)
    if previous and graphic["composition"] == previous:
        graphic = _vary_composition(graphic, narration, source)
    validate_graphic(graphic, scene, source)
    return graphic


def attach_graphic(scene, graphic, previous=None):
    labels = list(graphic.get("labels") or [])
    beats = scene.get("micro_beats") or [{}]
    scene["visual"] = {
        "kind": "takeaway",
        "concept": (graphic.get("heading") or (labels[0] if labels else "Illustrated scene"))[:46],
        "objective": "Show the narration with illustrated objects",
        "layout": "full",
        "basis": "illustration",
        "narration": str(scene.get("beat_narration") or scene.get("spoken_text") or ""),
        "component": scene.get("archetype") or "mechanism_flow",
        "quote": "",
        "rows": [],
        "graphicLayout": True,
        "graphic": graphic,
    }
    scene["focusWords"] = [labels[min(i, len(labels) - 1)] if labels else graphic["objects"][0] for i in range(len(beats))]
    scene["progression"] = [graphic["composition"] for _ in beats]
    return graphic["composition"]
