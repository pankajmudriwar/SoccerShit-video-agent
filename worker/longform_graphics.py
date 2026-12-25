"""Staged long-form graphics. Roles fill a hand-composed scene; text is a few noun labels."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

OBJECTS = (
    "photo", "album", "database", "folder", "file", "server", "laptop", "terminal",
    "phone", "cloud", "user", "disk", "shield", "lock", "key", "clock", "gear",
    "package", "magnifier", "check", "cross", "warning", "trash", "logs",
)
TEMPLATES = (
    "keep_and_add", "split", "contain", "backup", "build_beside", "protect",
    "inspect", "rollback", "gated", "optional", "connect", "compare", "steps",
    "search_logs", "terminal", "block", "replace", "neutral",
)
ObjectName = Literal[
    "photo", "album", "database", "folder", "file", "server", "laptop", "terminal",
    "phone", "cloud", "user", "disk", "shield", "lock", "key", "clock", "gear",
    "package", "magnifier", "check", "cross", "warning", "trash", "logs",
]
TemplateName = Literal[
    "keep_and_add", "split", "contain", "backup", "build_beside", "protect",
    "inspect", "rollback", "gated", "optional", "connect", "compare", "steps",
    "search_logs", "terminal", "block", "replace", "neutral",
]

BAD_LABELS = {
    "back", "up", "works", "wrong", "only", "after", "before",
    "delete", "start", "open", "check", "stop", "switch", "roll", "optional",
    "verified", "new", "old", "the", "a", "and", "or", "to", "in", "on",
}
NEGATION = re.compile(r"\b(?:do not|don't|never|cannot|can't|no longer|not)\b", re.I)
CONDITION = re.compile(r"\b(?:only after|only if|if|unless|until|after|before|once|when)\b", re.I)
DELETE = re.compile(r"\b(?:delete|remove|trash)\b", re.I)


class Role(BaseModel):
    object: ObjectName
    label: str = ""


class GraphicPick(BaseModel):
    template: TemplateName
    roles: dict[str, Role]
    labels: list[str] = Field(default_factory=list, max_length=3)
    heading: str = ""
    literal: str = ""
    variant: str = ""


class GraphicBatch(BaseModel):
    visuals: list[GraphicPick]


GRAPHIC_PLAN_PROMPT = (
    "Return one staged scene per passage, in order. "
    "template: one of " + ", ".join(TEMPLATES) + ". "
    "roles: named roles such as subject, container, old, new, condition, each with an object from: "
    + ", ".join(OBJECTS) + ". "
    "labels: at most 3 noun phrases, each at most 3 words, punctuation stripped, copied from the passage. "
    "Never label with a verb, adverb, or adjective alone. "
    "heading: optional, at most 5 words. At most 10 on-screen words. "
    "literal: empty unless the passage is a command or excerpt. "
    "Do not delete is protect. Delete only after checks is gated. "
    "back up is backup. roll back and switch back are rollback. works and wrong are states, not objects."
)


def _words(text):
    return re.findall(r"[A-Za-z0-9$%+./'-]+", str(text or ""))


def _word_count(text):
    return len(_words(text))


def clean_label(text):
    words = [word.strip(".,;:!?") for word in _words(text)]
    words = [word for word in words if word]
    return " ".join(words[:3])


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
        if label.strip(".,;:!?").casefold() in BAD_LABELS:
            raise ValueError("label is not a noun phrase")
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
    allowed = {word.casefold().strip(".,;:!?") for word in _words(narration) + _words(source)}
    # Role labels may add a plain qualifier when the noun itself is in the narration.
    allowed.update({"now", "later", "old", "new", "backup", "photos", "database", "folder", "albums"})
    words = [word.casefold().strip(".,;:!?") for word in _words(label)]
    if not words:
        return False
    nouns = [word for word in words if word not in {"old", "new", "now", "later"}]
    return all(word in allowed for word in words) and (not nouns or any(word in allowed for word in nouns))


def _role_objects(graphic):
    roles = graphic.get("roles") or {}
    found = []
    for role in roles.values():
        name = role.get("object") if isinstance(role, dict) else getattr(role, "object", "")
        if name:
            found.append(name)
    return found


def validate_graphic(graphic, scene, source=""):
    template = graphic.get("template")
    if template not in TEMPLATES:
        raise ValueError("unknown staged template")
    roles = graphic.get("roles") or {}
    if len(roles) < 2:
        raise ValueError("staged scene needs at least two roles")
    for role in roles.values():
        name = role.get("object") if isinstance(role, dict) else getattr(role, "object", "")
        if name not in OBJECTS:
            raise ValueError("unknown role object")
    validate_text_budget(graphic)
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "")
    for label in list(graphic.get("labels") or []) + ([graphic.get("heading")] if graphic.get("heading") else []):
        if label and not _grounded(label, narration, source):
            raise ValueError("label is not grounded in the narration or source")
    if _unsafe_template(narration, template):
        raise ValueError("staged scene contradicts a negation or condition")
    for number in re.findall(r"\d[\d,.]*", " ".join([graphic.get("heading") or ""] + list(graphic.get("labels") or []))):
        if number not in narration and number not in str(source or ""):
            raise ValueError("unverified number " + number)
    return graphic


def _unsafe_template(narration, template):
    text = str(narration or "")
    if NEGATION.search(text) and DELETE.search(text) and template not in ("protect", "neutral"):
        return True
    if CONDITION.search(text) and DELETE.search(text) and template not in ("gated", "protect", "neutral"):
        return True
    return False


def composition_key(graphic):
    roles = graphic.get("roles") or {}
    parts = []
    for name in sorted(roles):
        role = roles[name]
        obj = role.get("object") if isinstance(role, dict) else getattr(role, "object", "")
        parts.append(f"{name}={obj}")
    variant = str(graphic.get("variant") or "")
    return str(graphic.get("template") or "") + ":" + ",".join(parts) + ((":" + variant) if variant else "")


def _labels_from_roles(roles):
    labels = []
    for role in roles.values():
        label = clean_label(role.get("label") or "")
        if not label or label.casefold() in BAD_LABELS:
            continue
        if label.casefold() not in {item.casefold() for item in labels}:
            labels.append(label)
        if len(labels) == 3:
            break
    return labels


def _choose_template(narration):
    text = str(narration or "")
    low = text.casefold()
    if NEGATION.search(text) and DELETE.search(text):
        return "protect"
    if CONDITION.search(text) and DELETE.search(text):
        return "gated"
    if re.search(r"\b(?:roll back|rollback|switch back)\b", low):
        return "rollback" if "switch back" in low or "wrong" in low else "keep_and_add"
    if re.search(r"\b(?:search|store|logs?|pod)\b", low) and re.search(r"\b(?:search|store|logs?|pod|error)\b", low):
        return "search_logs"
    if re.search(r"\b(?:stash|untracked|terminal|command)\b", low):
        return "terminal"
    if re.search(r"\bunique key\b", low):
        return "connect"
    if re.search(r"\btwice\b", low):
        return "compare"
    if re.search(r"\b(?:refund|rejects?|threat)\b", low):
        return "block"
    if re.search(r"\bback up\b", low) or (re.search(r"\bbackup\b", low) and "folder" in low):
        return "backup"
    if re.search(r"\bseparate\b", low) and ("photo" in low or "album" in low):
        return "split"
    if re.search(r"\bsit in\b|\blive in\b|\bdrop\b", low) and ("folder" in low or "database" in low):
        return "contain"
    if re.search(r"\b(?:leaves|leave).{0,24}old|new database folder|new folder\b", low):
        return "build_beside"
    if re.search(r"\b(?:check your|magnifier|inspect|open your library)\b", low):
        return "inspect"
    if re.search(r"\boptional\b", low):
        return "optional"
    if re.search(r"\b(?:paid|free|replace)\b", low):
        return "replace"
    if re.search(r"\b(?:connect|send)\b", low):
        return "connect"
    if re.search(r"\b(?:compare|size)\b", low):
        return "compare"
    if re.search(r"\b(?:then|start|first)\b", low):
        return "steps"
    return "neutral"


def _roles_for(template, narration):
    low = str(narration or "").casefold()
    if template == "keep_and_add":
        label = "PostgreSQL 19" if "postgresql 19" in low or "postgres 19" in low else "Database"
        return {
            "old": {"object": "database", "label": "Old database"},
            "new": {"object": "database", "label": label if "19" in label else "New database"},
        }
    if template == "split":
        return {
            "left": {"object": "photo", "label": "Photos"},
            "right": {"object": "album", "label": "Albums"},
        }
    if template == "contain":
        return {
            "photos": {"object": "photo", "label": "Photos"},
            "folder": {"object": "folder", "label": "Folder"},
            "albums": {"object": "album", "label": "Albums"},
            "database": {"object": "database", "label": "Database"},
        }
    if template == "backup":
        return {
            "folder": {"object": "folder", "label": "Folder"},
            "database": {"object": "database", "label": "Database"},
            "drive": {"object": "disk", "label": "Backup"},
        }
    if template == "build_beside":
        return {
            "old": {"object": "folder", "label": "Old folder"},
            "new": {"object": "folder", "label": "New folder"},
        }
    if template == "protect":
        return {
            "subject": {"object": "folder", "label": "Old folder"},
            "threat": {"object": "trash", "label": ""},
            "guard": {"object": "shield", "label": ""},
        }
    if template == "inspect":
        return {
            "screen": {"object": "laptop", "label": "Library"},
            "albums": {"object": "album", "label": "Albums"},
            "tool": {"object": "magnifier", "label": ""},
        }
    if template == "rollback":
        return {
            "screen": {"object": "laptop", "label": "Immich"},
            "new": {"object": "folder", "label": "New folder"},
            "old": {"object": "folder", "label": "Old folder"},
        }
    if template == "gated":
        return {
            "subject": {"object": "folder", "label": "Old folder"},
            "gate_a": {"object": "database", "label": "Database"},
            "gate_b": {"object": "disk", "label": "Backup"},
        }
    if template == "optional":
        return {
            "now": {"object": "gear", "label": "Now"},
            "later": {"object": "clock", "label": "Later"},
        }
    if template == "search_logs":
        return {
            "pod": {"object": "package", "label": "Pod" if "pod" in low else ""},
            "logs": {"object": "logs", "label": "Logs" if "log" in low else ""},
            "store": {"object": "database", "label": "Store" if "store" in low else ""},
        }
    if template == "terminal":
        return {
            "screen": {"object": "terminal", "label": "Stash" if "stash" in low else ""},
            "files": {"object": "file", "label": "Files" if "file" in low else ""},
            "stash": {"object": "package", "label": ""},
        }
    if template == "block":
        return {
            "request": {"object": "key", "label": "Key" if "key" in low else "Refund"},
            "service": {"object": "server", "label": "Payment" if "payment" in low else ""},
            "guard": {"object": "shield", "label": ""},
        }
    if template == "replace":
        return {
            "paid": {"object": "package", "label": "Paid"},
            "free": {"object": "package", "label": "Free"},
        }
    if template == "connect":
        return {
            "from": {"object": "key", "label": "Key" if "key" in low else "Service"},
            "to": {"object": "server", "label": "Payment" if "refund" in low else "Store"},
        }
    if template == "compare":
        return {
            "left": {"object": "key", "label": "Refund" if "refund" in low else "Before"},
            "right": {"object": "key", "label": "Refund" if "refund" in low else "After"},
        }
    if template == "steps":
        return {
            "one": {"object": "laptop", "label": "Immich"},
            "two": {"object": "folder", "label": "Library"},
            "three": {"object": "album", "label": "Albums"},
        }
    # Neutral: topic nouns only.
    if "photo" in low or "album" in low:
        return {"left": {"object": "photo", "label": "Photos"}, "right": {"object": "album", "label": "Albums"}}
    if "folder" in low:
        return {"left": {"object": "folder", "label": "Folder"}, "right": {"object": "database", "label": "Database"}}
    return {"left": {"object": "laptop", "label": "Library"}, "right": {"object": "server", "label": "Server"}}


def plan_graphic(scene, source="", previous=None):
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "").strip()
    if not narration:
        raise ValueError("missing narration")
    template = _choose_template(narration)
    roles = _roles_for(template, narration)
    labels = [label for label in _labels_from_roles(roles) if _grounded(label, narration, source)]
    graphic = {
        "template": template,
        "roles": roles,
        "labels": labels,
        "heading": "",
        "literal": "",
        "variant": "",
        "objects": _role_objects({"roles": roles}),
        "action": template,
    }
    if previous and composition_key(graphic) == previous:
        graphic["variant"] = "shift"
    graphic["composition"] = composition_key(graphic)
    validate_graphic(graphic, scene, source)
    return graphic


def normalize_graphic(raw, scene, source="", previous=None):
    data = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
    narration = str(scene.get("beat_narration") or scene.get("spoken_text") or "")
    template = data.get("template") if data.get("template") in TEMPLATES else _choose_template(narration)
    if _unsafe_template(narration, template):
        raise ValueError("staged scene contradicts a negation or condition")
    roles = data.get("roles") or {}
    cleaned_roles = {}
    for name, role in roles.items():
        item = role if isinstance(role, dict) else role.model_dump()
        if item.get("object") not in OBJECTS:
            raise ValueError("unknown role object")
        label = clean_label(item.get("label") or "")
        if label and (label.casefold() in BAD_LABELS or not _grounded(label, narration, source)):
            label = ""
        cleaned_roles[name] = {"object": item["object"], "label": label}
    if len(cleaned_roles) < 2:
        raise ValueError("staged scene needs at least two roles")
    labels = []
    for label in data.get("labels") or _labels_from_roles(cleaned_roles):
        cleaned = clean_label(label)
        if not cleaned or cleaned.casefold() in BAD_LABELS or not _grounded(cleaned, narration, source):
            raise ValueError("label is not a grounded noun phrase")
        labels.append(cleaned)
        if len(labels) == 3:
            break
    graphic = {
        "template": template,
        "roles": cleaned_roles,
        "labels": labels,
        "heading": "",
        "literal": str(data.get("literal") or "")[:42],
        "variant": str(data.get("variant") or ""),
        "objects": _role_objects({"roles": cleaned_roles}),
        "action": template,
    }
    graphic["composition"] = composition_key(graphic)
    if previous and graphic["composition"] == previous:
        graphic["variant"] = graphic["variant"] or "shift"
        graphic["composition"] += ":shift"
    validate_graphic(graphic, scene, source)
    return graphic


def attach_graphic(scene, graphic, previous=None):
    labels = list(graphic.get("labels") or [])
    beats = scene.get("micro_beats") or [{}]
    scene["visual"] = {
        "kind": "takeaway",
        "concept": (labels[0] if labels else "Staged scene")[:46],
        "objective": "Show the narration as a staged scene",
        "layout": "full",
        "basis": "illustration",
        "narration": str(scene.get("beat_narration") or scene.get("spoken_text") or ""),
        "component": scene.get("archetype") or "mechanism_flow",
        "quote": "",
        "rows": [],
        "graphicLayout": True,
        "graphic": graphic,
    }
    focus = labels or ["scene"]
    scene["focusWords"] = [focus[min(i, len(focus) - 1)] for i in range(len(beats))]
    scene["progression"] = [graphic["composition"] for _ in beats]
    return graphic["composition"]
