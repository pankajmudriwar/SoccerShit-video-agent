"""Selectable animation styles for Shorts and long-form.

``mixed`` keeps the current pipeline. ``motion_graphics`` forces the 2D path.
``3d_cinematic`` plans grounded Three.js scenes and renders them in Remotion.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

STYLES = ("mixed", "motion_graphics", "3d_cinematic")
DEFAULT_STYLE = "mixed"

SCENE_TYPES = (
    "hardware_reveal",
    "exploded_device",
    "server_topology",
    "data_towers",
    "timeline_corridor",
    "globe",
    "concept_metaphor",
)
CAMERAS = ("orbit", "push", "drift", "crane", "dolly_reveal")
LIGHTING = ("studio_key", "rim_cyan", "warm_practical", "overhead_soft", "split_contrast")

PALETTES = (
    {"id": "obsidian_cyan", "bg": "#071018", "fog": "#0B1C28", "key": "#7DD3FC", "accent": "#F59E0B", "metal": "#94A3B8", "ink": "#F8FAFC", "plate": "#0F172A"},
    {"id": "graphite_amber", "bg": "#12100C", "fog": "#1C1812", "key": "#FBBF24", "accent": "#38BDF8", "metal": "#A8A29E", "ink": "#FFFBEB", "plate": "#1C1917"},
    {"id": "navy_emerald", "bg": "#06141A", "fog": "#0B2428", "key": "#34D399", "accent": "#F472B6", "metal": "#CBD5E1", "ink": "#ECFDF5", "plate": "#022C22"},
    {"id": "slate_violet", "bg": "#0C0A14", "fog": "#1A1430", "key": "#C4B5FD", "accent": "#FB7185", "metal": "#E2E8F0", "ink": "#F5F3FF", "plate": "#1E1B4B"},
    {"id": "paper_copper", "bg": "#1A120E", "fog": "#2A1C16", "key": "#FDBA74", "accent": "#67E8F9", "metal": "#D6D3D1", "ink": "#FFF7ED", "plate": "#292524"},
)

_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "after",
    "about", "their", "there", "which", "while", "where", "have", "has", "was",
    "were", "are", "been", "will", "just", "than", "then", "they", "them",
}
_FILLER = _STOP | {
    "a", "an", "of", "to", "in", "on", "at", "by", "as", "or", "if", "so", "but",
    "not", "no", "yes", "see", "exactly", "let", "lets", "when", "how", "why",
    "what", "who", "whom", "you", "we", "i", "me", "my", "our", "your", "us",
    "here", "really", "very", "quite", "okay", "ok", "well", "now", "also",
    "even", "still", "be", "is", "am", "being", "do", "does", "did", "can",
    "could", "should", "would", "may", "might", "must", "get", "got", "make",
    "made", "go", "going", "went", "say", "said", "know", "think", "look",
    "looking", "come", "came", "these", "those", "its", "it", "up", "down",
    "out", "off", "because", "since", "until", "ll", "re", "ve", "nt",
}
_CONTRACTION_RE = re.compile(
    r"\b(?:[A-Za-z]+n['’]t|[A-Za-z]+['’](?:ll|re|ve|d|s|m)|let['’]s)\b",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+\-]*")
LABEL_MIN_WORDS = 2
LABEL_MAX_WORDS = 4
LABEL_MAX_CHARS = 42
_FRAGMENT_WORDS = {"ll", "re", "ve", "nt", "t"}


def normalize_style(value: Any) -> str:
    style = str(value or "").strip().lower()
    return style if style in STYLES else DEFAULT_STYLE


def resolve_animation_style(job: Optional[Dict[str, Any]] = None, meta: Optional[Dict[str, Any]] = None) -> str:
    """Resolve style. Env override wins so a private re-render can set it. Default is mixed."""
    env = os.getenv("ANIMATION_STYLE", "").strip()
    if env:
        return normalize_style(env)
    job = job or {}
    meta = meta or {}
    board = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    board_meta = board.get("meta") if isinstance(board.get("meta"), dict) else {}
    return normalize_style(
        job.get("animation_style")
        or meta.get("animation_style")
        or board_meta.get("animation_style")
        or DEFAULT_STYLE
    )


def _seed(value: str) -> int:
    return int(hashlib.sha256(value.encode("utf-8")).hexdigest()[:8], 16)


def _strip_contractions(text: str) -> str:
    return _CONTRACTION_RE.sub(" ", text or "")


def _words(text: str) -> List[str]:
    return _WORD_RE.findall(_strip_contractions(text))


def content_words(text: str) -> List[str]:
    picked: List[str] = []
    for word in _words(text):
        key = word.lower()
        if key in _FILLER or key in _FRAGMENT_WORDS:
            continue
        if word.isalpha() and (len(word) < 2 or len(word) > 18):
            continue
        if len(word) > 22:
            continue
        picked.append(word)
    return picked


def short_label(text: str, fallback: str = "Signal path") -> str:
    """Return a 2-4 word whole-word phrase. Contractions and spoken filler are dropped."""
    picked: List[str] = []
    seen = set()
    for word in content_words(text):
        key = word.lower()
        if key in seen:
            continue
        candidate = " ".join(picked + [word])
        if len(picked) >= LABEL_MAX_WORDS or len(candidate) > LABEL_MAX_CHARS:
            break
        seen.add(key)
        picked.append(word)
    if len(picked) >= LABEL_MIN_WORDS:
        return " ".join(picked)
    fallback_text = str(fallback or "").strip()
    if fallback_text and fallback_text != str(text or "").strip() and fallback_text != "Signal path":
        return short_label(fallback_text, "Signal path")
    if len(fallback_text.split()) >= LABEL_MIN_WORDS:
        return fallback_text
    return "Signal path"


def evidence_terms(evidence: str, limit: int = 12) -> List[str]:
    seen = set()
    terms: List[str] = []
    for word in content_words(evidence):
        key = word.lower()
        if key in seen or len(word) < 3:
            continue
        seen.add(key)
        terms.append(word)
        if len(terms) >= limit:
            break
    return terms or ["Signal", "System", "Path"]


def phrase_labels(text: str, evidence: str, limit: int = 3) -> List[str]:
    labels: List[str] = []
    used = set()
    primary = short_label(text, evidence)
    if primary:
        labels.append(primary)
        used.update(word.lower() for word in primary.split())
    remaining = [word for word in content_words(f"{text} {evidence}") if word.lower() not in used]
    while remaining and len(labels) < limit:
        phrase = short_label(" ".join(remaining), "")
        if len(phrase.split()) < LABEL_MIN_WORDS or phrase in labels:
            break
        labels.append(phrase)
        used.update(word.lower() for word in phrase.split())
        remaining = [word for word in remaining if word.lower() not in used]
    return labels or ["Signal path"]


def keyword_caption_groups(groups: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Replace spoken caption lines with short keyword captions for 3D long-form."""
    rewritten: List[Dict[str, Any]] = []
    previous = "Signal path"
    for group in groups or []:
        if not isinstance(group, dict):
            continue
        raw_words = [word for word in (group.get("words") or []) if isinstance(word, dict)]
        text = " ".join(str(word.get("w") or "") for word in raw_words)
        if len(content_words(text)) >= LABEL_MIN_WORDS:
            phrase = short_label(text, previous)
            previous = phrase
        else:
            phrase = previous
        tokens = phrase.split()
        start = float(group.get("start_sec") or 0.0)
        end = float(group.get("end_sec") or start)
        span = max(0.05, (end - start) / max(1, len(tokens)))
        rewritten.append(
            {
                **group,
                "words": [
                    {
                        "w": token,
                        "start": round(start + index * span, 3),
                        "end": round(start + (index + 1) * span, 3),
                    }
                    for index, token in enumerate(tokens)
                ],
            }
        )
    return rewritten


def _is_longform_canvas(props: Dict[str, Any]) -> bool:
    width = int(props.get("width") or 1920)
    height = int(props.get("height") or 1080)
    return width >= height


def choose_palette(seed_key: str, recent_ids: Sequence[str] = ()) -> Dict[str, str]:
    recent = {str(item) for item in recent_ids}
    start = _seed(seed_key) % len(PALETTES)
    for offset in range(len(PALETTES)):
        palette = PALETTES[(start + offset) % len(PALETTES)]
        if palette["id"] not in recent:
            return dict(palette)
    return dict(PALETTES[start])


def _scene_type_for(text: str, index: int, recent_types: Sequence[str]) -> str:
    lowered = (text or "").lower()
    rules = (
        ("hardware_reveal", r"\b(xbox|console|device|chip|hardware|gpu|phone|server rack)\b"),
        ("exploded_device", r"\b(inside|cutaway|component|board|module|exploded)\b"),
        ("server_topology", r"\b(server|network|sync|protocol|cluster|cloud|api|node)\b"),
        ("data_towers", r"\b(hour|percent|million|latency|outage|metric|chart|data)\b"),
        ("timeline_corridor", r"\b(timeline|before|after|then|history|second|again)\b"),
        ("globe", r"\b(global|region|world|users|worldwide)\b"),
    )
    ranked = [name for name, pattern in rules if re.search(pattern, lowered)]
    ranked.extend(SCENE_TYPES)
    recent = list(recent_types)[-2:]
    for name in ranked:
        if name not in recent:
            return name
    return SCENE_TYPES[index % len(SCENE_TYPES)]


def plan_cinematic_scene(
    *,
    index: int,
    text: str,
    evidence: str,
    seed_key: str,
    recent_types: Sequence[str] = (),
    recent_cameras: Sequence[str] = (),
    palette: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    terms = evidence_terms(f"{text} {evidence}")
    scene_type = _scene_type_for(text, index, recent_types)
    camera_start = _seed(f"{seed_key}:{index}:cam") % len(CAMERAS)
    camera = CAMERAS[camera_start]
    if recent_cameras and camera == recent_cameras[-1]:
        camera = CAMERAS[(camera_start + 1) % len(CAMERAS)]
    lighting = LIGHTING[_seed(f"{seed_key}:{index}:light") % len(LIGHTING)]
    labels = phrase_labels(text, evidence or " ".join(terms), limit=3)
    metric_match = re.search(r"\b\d+(?:\.\d+)?\b", text or "")
    metric = metric_match.group(0)[:8] if metric_match else ""
    chosen = palette or choose_palette(seed_key)
    return {
        "scene_type": scene_type,
        "camera": camera,
        "lighting": lighting,
        "palette_id": chosen["id"],
        "labels": labels[:3],
        "metric": metric[:8],
        "objects": labels[:3],
        "depth_of_field": True,
        "seed": _seed(f"{seed_key}:{index}:{scene_type}"),
    }


def apply_cinematic_plan(
    props: Dict[str, Any],
    *,
    evidence: str,
    seed_key: str,
    recent_types: Sequence[str] = (),
    recent_cameras: Sequence[str] = (),
    recent_palettes: Sequence[str] = (),
) -> Dict[str, Any]:
    palette = choose_palette(seed_key, recent_palettes)
    props["animation_style"] = "3d_cinematic"
    props["cinematic_palette"] = palette
    used_types: List[str] = list(recent_types)
    used_cameras: List[str] = list(recent_cameras)
    for index, scene in enumerate(props.get("scenes") or []):
        if not isinstance(scene, dict):
            continue
        text = " ".join(
            str(scene.get(key) or "")
            for key in ("spoken_text", "headline", "sublabel", "emphasis_text")
        )
        spec = plan_cinematic_scene(
            index=index,
            text=text,
            evidence=evidence,
            seed_key=seed_key,
            recent_types=used_types,
            recent_cameras=used_cameras,
            palette=palette,
        )
        scene["cinematic"] = spec
        used_types.append(spec["scene_type"])
        used_cameras.append(spec["camera"])
    if _is_longform_canvas(props):
        props["caption_groups"] = keyword_caption_groups(props.get("caption_groups") or [])
    props["cinematic_fingerprint"] = {
        "scene_types": [((scene.get("cinematic") or {}).get("scene_type")) for scene in props.get("scenes") or [] if isinstance(scene, dict)],
        "cameras": [((scene.get("cinematic") or {}).get("camera")) for scene in props.get("scenes") or [] if isinstance(scene, dict)],
        "palette_id": palette["id"],
        "lighting": [((scene.get("cinematic") or {}).get("lighting")) for scene in props.get("scenes") or [] if isinstance(scene, dict)],
    }
    return props


def _contrast(foreground: str, background: str) -> float:
    def channel(value: int) -> float:
        scaled = value / 255
        return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4

    def luminance(color: str) -> float:
        red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
        return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)

    left, right = luminance(foreground), luminance(background)
    lighter, darker = max(left, right), min(left, right)
    return (lighter + 0.05) / (darker + 0.05)


def load_recent_cinematic(sb: Any, job_id: str) -> Dict[str, List[str]]:
    if sb is None:
        return {"scene_types": [], "cameras": [], "palettes": []}
    try:
        rows = (
            sb.table("video_jobs")
            .select("id,status,storyboard_json")
            .neq("id", job_id)
            .order("created_at", desc=True)
            .limit(40)
            .execute()
            .data
            or []
        )
    except Exception:
        return {"scene_types": [], "cameras": [], "palettes": []}
    completed = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").strip().lower()
        if status and status not in {"completed", "published", "awaiting_review", "uploaded"}:
            continue
        completed.append(row)
        if len(completed) >= 20:
            break
    return recent_cinematic_history(completed)


def inspect_cinematic(props: Dict[str, Any]) -> Dict[str, Any]:
    issues: List[str] = []
    if props.get("animation_style") != "3d_cinematic":
        return {"pass": True, "issues": []}
    scenes = [scene for scene in (props.get("scenes") or []) if isinstance(scene, dict)]
    if not scenes:
        issues.append("3D cinematic plan has no scenes")
    cinematic_count = 0
    for index, scene in enumerate(scenes):
        spec = scene.get("cinematic") if isinstance(scene.get("cinematic"), dict) else None
        if not spec:
            issues.append(f"scene {index} missing 3D cinematic spec")
            continue
        cinematic_count += 1
        if spec.get("scene_type") not in SCENE_TYPES:
            issues.append(f"scene {index} unknown 3D scene type")
        if spec.get("camera") not in CAMERAS:
            issues.append(f"scene {index} missing camera path")
        labels = spec.get("labels") or []
        if not labels:
            issues.append(f"scene {index} missing short labels")
        for label in labels:
            words = str(label).split()
            if not (LABEL_MIN_WORDS <= len(words) <= LABEL_MAX_WORDS) or len(str(label)) > LABEL_MAX_CHARS:
                issues.append(f"scene {index} label is not a short complete phrase: {label}")
            if any(word.lower() in _FRAGMENT_WORDS or "'" in word or "’" in word for word in words):
                issues.append(f"scene {index} label has a broken fragment: {label}")
    if _is_longform_canvas(props):
        for index, group in enumerate(props.get("caption_groups") or []):
            words = [str(word.get("w") or "") for word in (group.get("words") or []) if isinstance(word, dict)]
            caption = " ".join(words).strip()
            if not (LABEL_MIN_WORDS <= len(words) <= LABEL_MAX_WORDS):
                issues.append(f"caption group {index} is not a short keyword caption: {caption}")
            if any(word.lower() in _FRAGMENT_WORDS or "'" in word or "’" in word for word in words):
                issues.append(f"caption group {index} has a broken fragment: {caption}")
    if scenes and cinematic_count < max(1, int(len(scenes) * 0.9)):
        issues.append("3D cinematic style must cover nearly every beat")
    palette = props.get("cinematic_palette") if isinstance(props.get("cinematic_palette"), dict) else {}
    ink = str(palette.get("ink") or "")
    plate = str(palette.get("plate") or "")
    if ink.startswith("#") and plate.startswith("#") and len(ink) == 7 and len(plate) == 7:
        if _contrast(ink, plate) < 4.5:
            issues.append("3D label contrast is below 4.5:1")
    return {"pass": not issues, "issues": issues}


def recent_cinematic_history(rows: Iterable[Dict[str, Any]]) -> Dict[str, List[str]]:
    types: List[str] = []
    cameras: List[str] = []
    palettes: List[str] = []
    for row in rows:
        board = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else row
        meta = board.get("meta") if isinstance(board.get("meta"), dict) else {}
        fingerprint = meta.get("cinematic_fingerprint") if isinstance(meta.get("cinematic_fingerprint"), dict) else {}
        types.extend(str(item) for item in (fingerprint.get("scene_types") or []) if item)
        cameras.extend(str(item) for item in (fingerprint.get("cameras") or []) if item)
        if fingerprint.get("palette_id"):
            palettes.append(str(fingerprint["palette_id"]))
    return {"scene_types": types[-20:], "cameras": cameras[-20:], "palettes": palettes[-20:]}


def apply_style_to_prep(prep_dir: Path, job: Optional[Dict[str, Any]] = None) -> str:
    props_path = prep_dir / "props.json"
    story_path = prep_dir / "storyboard.json"
    props = json.loads(props_path.read_text(encoding="utf-8"))
    storyboard = json.loads(story_path.read_text(encoding="utf-8")) if story_path.exists() else {}
    meta = storyboard.get("meta") if isinstance(storyboard.get("meta"), dict) else {}
    style = resolve_animation_style(job, meta)
    meta["animation_style"] = style
    storyboard["meta"] = meta
    if style == "3d_cinematic":
        evidence = str(storyboard.get("source_text") or storyboard.get("title") or "")
        for scene in props.get("scenes") or []:
            if isinstance(scene, dict):
                evidence += " " + str(scene.get("spoken_text") or scene.get("headline") or "")
        recent = {"scene_types": [], "cameras": [], "palettes": []}
        job_id = str((job or {}).get("id") or "")
        if job_id and os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
            try:
                from worker.config import get_supabase_admin
                recent = load_recent_cinematic(get_supabase_admin(), job_id)
            except Exception as exc:
                print(f"[AnimationStyle] recent cinematic history skipped: {exc}")
        apply_cinematic_plan(
            props,
            evidence=evidence,
            seed_key=job_id or str(storyboard.get("title") or "cinematic"),
            recent_types=recent.get("scene_types") or [],
            recent_cameras=recent.get("cameras") or [],
            recent_palettes=recent.get("palettes") or [],
        )
        report = inspect_cinematic(props)
        if not report["pass"]:
            raise RuntimeError("3D cinematic pre-check failed: " + "; ".join(report["issues"][:6]))
        meta["cinematic_fingerprint"] = props.get("cinematic_fingerprint")
        storyboard["meta"] = meta
    elif style == "motion_graphics":
        props["animation_style"] = "motion_graphics"
        for scene in props.get("scenes") or []:
            if isinstance(scene, dict):
                scene.pop("cinematic", None)
    else:
        props["animation_style"] = "mixed"
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
    if story_path.exists():
        story_path.write_text(json.dumps(storyboard, indent=2), encoding="utf-8")
    return style


def build_short_props(
    storyboard: Dict[str, Any],
    *,
    evidence: str,
    seed_key: str,
    fps: int = 30,
    recent_types: Sequence[str] = (),
    recent_cameras: Sequence[str] = (),
    recent_palettes: Sequence[str] = (),
) -> Dict[str, Any]:
    scenes_in = [scene for scene in (storyboard.get("scenes") or []) if isinstance(scene, dict)]
    if not scenes_in:
        scenes_in = [{"headline": storyboard.get("title") or "Hook", "start_sec": 0, "end_sec": 3}]
    scenes = []
    cursor = 0
    for index, scene in enumerate(scenes_in):
        start = float(scene.get("start_sec") or scene.get("start") or 0)
        end = float(scene.get("end_sec") or scene.get("end") or (start + 3))
        duration = max(1, int(round((end - start) * fps)))
        scenes.append(
            {
                "scene_index": index,
                "headline": short_label(str(scene.get("headline") or scene.get("narration") or "Hook"), "Hook line"),
                "spoken_text": str(scene.get("narration") or scene.get("voiceover") or scene.get("headline") or ""),
                "startFrame": cursor,
                "durationInFrames": duration,
                "start_sec": cursor / fps,
                "end_sec": (cursor + duration) / fps,
            }
        )
        cursor += duration
    props = {
        "fps": fps,
        "width": 1080,
        "height": 1920,
        "durationInFrames": max(cursor, fps * 3),
        "title": short_label(str(storyboard.get("title") or "Hook"), "Hook line"),
        "animation_style": "3d_cinematic",
        "scenes": scenes,
        "caption_groups": storyboard.get("caption_groups") or [],
    }
    apply_cinematic_plan(
        props,
        evidence=evidence,
        seed_key=seed_key,
        recent_types=recent_types,
        recent_cameras=recent_cameras,
        recent_palettes=recent_palettes,
    )
    # Hook must move inside the first 1-3 seconds.
    if props["scenes"]:
        props["scenes"][0]["cinematic"]["camera"] = "push"
        props["scenes"][0]["durationInFrames"] = max(props["scenes"][0]["durationInFrames"], int(fps * 1.2))
        if isinstance(props.get("cinematic_fingerprint"), dict) and props["cinematic_fingerprint"].get("cameras"):
            props["cinematic_fingerprint"]["cameras"][0] = "push"
    return props


def render_cinematic_short(props: Dict[str, Any], audio_path: Path, out_mp4: Path, work_dir: Path) -> None:
    remotion = Path(__file__).resolve().parents[1] / "remotion"
    props_path = work_dir / "short_cinematic_props.json"
    silent = work_dir / "short_cinematic_silent.mp4"
    props_path.write_text(json.dumps(props), encoding="utf-8")
    subprocess.run(
        ["node", str(remotion / "scripts" / "render-short.mjs"), "--props", str(props_path), "--out", str(silent)],
        check=True,
        cwd=str(remotion),
        timeout=2400,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(silent), "-i", str(audio_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["apply-prep"])
    parser.add_argument("--prep-dir", required=True)
    parser.add_argument("--job-id", default="")
    args = parser.parse_args()
    job = {"id": args.job_id} if args.job_id else {}
    if args.job_id and os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        try:
            from worker.config import get_supabase_admin
            row = get_supabase_admin().table("video_jobs").select("*").eq("id", args.job_id).single().execute().data
            if isinstance(row, dict):
                job = row
        except Exception as exc:
            print(f"[AnimationStyle] job lookup skipped: {exc}")
    style = apply_style_to_prep(Path(args.prep_dir), job)
    print(f"[AnimationStyle] applied {style}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
