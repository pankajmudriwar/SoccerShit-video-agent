"""Opt-in cached 3D tech cutaway clip matcher and SHA256-verified downloader.

Gated strictly by `CLIP_LIBRARY_ENABLED` (default `"false"`). On ANY error
(flag off, manifest unreachable, malformed JSON, download failure, SHA256
mismatch, or zero matching beats), logs a warning and leaves `props` untouched
so Remotion's 2.5D motion graphics render cleanly without disruption.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

ENV_CLIP_LIBRARY_ENABLED = "CLIP_LIBRARY_ENABLED"
ENV_CLIP_LIBRARY_MANIFEST_URL = "CLIP_LIBRARY_MANIFEST_URL"
DEFAULT_MANIFEST_URL = (
    "https://github.com/pankajmudriwar/SoccerShit-video-agent/"
    "releases/download/tech-3d-clips-v1/clip_library_manifest.json"
)

_TRUTHY = {"1", "true", "yes", "on"}
_SAFE_CLIP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_CLIP_BYTES = 15 * 1024 * 1024
_PROTECTED_ARCHETYPES = frozenset({"evidence_press_card", "animated_cta_card"})
_PREFERRED_ARCHETYPES = frozenset({"mechanism_flow", "isometric_stack", "story_metaphor_stage"})
# Existing tech-3d-clips-v1 entries omit orientation; treat those as landscape.
DEFAULT_CLIP_ORIENTATION = "16:9"
_VALID_ORIENTATIONS = frozenset({"16:9", "9:16"})

# Rich keyword hints complementing manifest `tags`/`keywords` (kept lowercase).
_BUILTIN_KEYWORD_HINTS: Dict[str, Tuple[str, ...]] = {
    "gpu_vram_stack": ("vram", "hbm", "gpu", "memory", "bandwidth", "interposer", "silicon"),
    "server_rack_pulse": ("server", "rack", "node", "infra", "infrastructure", "blade", "datacenter"),
    "api_packet_flow": ("api", "gateway", "request", "http", "rest", "graphql", "endpoint", "packet"),
    "database_cylinder": ("database", "sql", "postgres", "disk", "storage", "shard", "wal", "index"),
    "neural_node_graph": ("neural", "model", "ai", "graph", "weights", "transformer", "inference"),
    "container_cluster": ("docker", "container", "kubernetes", "k8s", "pod", "cluster", "mesh"),
    "cache_hit_miss": ("cache", "redis", "latency", "l1", "l2", "memcache", "eviction", "ttl"),
    "context_window_belt": ("context", "token", "window", "prompt", "attention", "sliding", "kv"),
}


def is_clip_library_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Return True only when `CLIP_LIBRARY_ENABLED` is explicitly truthy (default False)."""
    src = env if env is not None else os.environ
    return str(src.get(ENV_CLIP_LIBRARY_ENABLED, "false")).strip().lower() in _TRUTHY


def resolve_manifest_url(env: Optional[Mapping[str, str]] = None) -> str:
    src = env if env is not None else os.environ
    raw = str(src.get(ENV_CLIP_LIBRARY_MANIFEST_URL) or "").strip()
    return raw or DEFAULT_MANIFEST_URL


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9][a-z0-9_-]*", (text or "").lower()))


def _is_valid_http_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(str(url or "").strip())
    return parsed.scheme in {"https", "http"} and bool(parsed.netloc)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _validate_manifest_entry(entry: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(entry, dict):
        return None
    clip_id = str(entry.get("clip_id") or "").strip().lower()
    if not _SAFE_CLIP_ID_RE.match(clip_id):
        return None
    sha = str(entry.get("sha256") or "").strip().lower()
    if not _SHA256_RE.match(sha):
        return None
    url = str(entry.get("url") or "").strip()
    if not _is_valid_http_url(url):
        return None
    try:
        dur = float(entry.get("duration_sec") or 4.0)
    except Exception:
        dur = 4.0
    if dur <= 0.1 or dur > 60.0:
        dur = 4.0
    raw_orientation = str(entry.get("orientation") or DEFAULT_CLIP_ORIENTATION).strip()
    if raw_orientation not in _VALID_ORIENTATIONS:
        return None
    return {
        **entry,
        "clip_id": clip_id,
        "sha256": sha,
        "url": url,
        "duration_sec": dur,
        "orientation": raw_orientation,
    }


def _score_scene_for_clip(scene: Dict[str, Any], entry: Dict[str, Any]) -> int:
    blob = " ".join(
        str(scene.get(k) or "")
        for k in ("headline", "sublabel", "spoken_text", "purpose", "act_title", "kicker")
    ).lower()
    if not blob.strip():
        return 0
    tokens = _tokenize(blob)
    clip_id = entry["clip_id"]

    keywords = {str(w).strip().lower() for w in (entry.get("keywords") or []) if str(w).strip()}
    keywords.update(_BUILTIN_KEYWORD_HINTS.get(clip_id, ()))
    tags = {str(w).strip().lower() for w in (entry.get("tags") or []) if str(w).strip()}

    score = 0
    for kw in keywords:
        if " " in kw or "-" in kw:
            if kw in blob:
                score += 3
        elif kw in tokens:
            score += 3
    for tag in tags:
        if tag in tokens:
            score += 2
    if score == 0:
        return 0

    if str(scene.get("archetype") or "") in _PREFERRED_ARCHETYPES:
        score += 1
    return score


def select_clip_matches(
    scenes: List[Dict[str, Any]],
    manifest_clips: List[Dict[str, Any]],
    *,
    max_clips: int = 2,
    min_score: int = 2,
) -> List[Tuple[int, Dict[str, Any], int]]:
    """Select up to `max_clips` distinct `(scene_idx, clip_entry, score)` pairs.

    Skips opening hook scene 0 (unless sole scene), skips scenes already carrying
    `blenderClip`, skips protected evidence/CTA archetypes, and never assigns the
    same `clip_id` twice in one video.
    """
    if not scenes or not manifest_clips or max_clips <= 0:
        return []

    # Long-Form stays on landscape clips. Vertical Shorts entries are ignored here.
    valid_entries = [
        e
        for raw in manifest_clips
        if (e := _validate_manifest_entry(raw)) is not None and e.get("orientation") == "16:9"
    ]
    if not valid_entries:
        return []

    candidates: List[Tuple[int, int, str, Dict[str, Any]]] = []
    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        if idx == 0 and len(scenes) > 1:
            continue
        if scene.get("blenderClip"):
            continue
        if str(scene.get("archetype") or "") in _PROTECTED_ARCHETYPES:
            continue
        for entry in valid_entries:
            score = _score_scene_for_clip(scene, entry)
            if score >= min_score:
                candidates.append((score, -idx, entry["clip_id"], entry))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_scenes: set[int] = set()
    used_clips: set[str] = set()
    chosen: List[Tuple[int, Dict[str, Any], int]] = []
    for score, neg_idx, clip_id, entry in candidates:
        idx = -neg_idx
        if idx in used_scenes or clip_id in used_clips:
            continue
        used_scenes.add(idx)
        used_clips.add(clip_id)
        chosen.append((idx, entry, score))
        if len(chosen) >= max_clips:
            break

    chosen.sort(key=lambda item: item[0])
    return chosen


def score_text_for_clip(text: str, entry: Dict[str, Any]) -> int:
    """Keyword score for a free-text blob against one validated manifest entry."""
    scene = {"headline": text, "spoken_text": text, "sublabel": "", "purpose": "", "act_title": "", "kicker": ""}
    return _score_scene_for_clip(scene, entry)


def select_shorts_hook_clip(
    topic_text: str,
    manifest_clips: List[Dict[str, Any]],
    *,
    min_score: int = 2,
) -> Optional[Tuple[Dict[str, Any], int]]:
    """Pick one Shorts hook clip: keyword-matched 9:16 first, else 16:9 crop fallback.

    Returns `(entry, score)` or None when nothing clears `min_score`.
    """
    valid_entries = [e for raw in manifest_clips if (e := _validate_manifest_entry(raw)) is not None]
    if not valid_entries or not str(topic_text or "").strip():
        return None

    def _best(orientation: str) -> Optional[Tuple[Dict[str, Any], int]]:
        ranked: List[Tuple[int, str, Dict[str, Any]]] = []
        for entry in valid_entries:
            if entry.get("orientation") != orientation:
                continue
            score = score_text_for_clip(topic_text, entry)
            if score >= min_score:
                ranked.append((score, entry["clip_id"], entry))
        if not ranked:
            return None
        ranked.sort(key=lambda item: (-item[0], item[1]))
        score, _clip_id, entry = ranked[0]
        return entry, score

    return _best("9:16") or _best("16:9")


def fetch_manifest(
    url: str,
    *,
    timeout_sec: float = 10.0,
) -> Dict[str, Any]:
    if not _is_valid_http_url(url):
        raise ValueError(f"Unsupported manifest URL scheme: {url!r}")
    req = urllib.request.Request(url, headers={"User-Agent": "reelshort-clip-matcher/1.0"})
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read(2 * 1024 * 1024)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("clips"), list):
        raise ValueError("Manifest JSON missing 'clips' list")
    return data


def download_and_verify_clip(
    entry: Dict[str, Any],
    dest_dir: Path,
    *,
    timeout_sec: float = 30.0,
    max_bytes: int = _MAX_CLIP_BYTES,
) -> Path:
    """Download a clip MP4 and strictly verify its SHA256 digest before moving into place."""
    validated = _validate_manifest_entry(entry)
    if validated is None:
        raise ValueError(f"Invalid clip manifest entry: {entry!r}")

    clip_id = validated["clip_id"]
    expected_sha = validated["sha256"]
    url = validated["url"]

    dest_dir = Path(dest_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    final_path = dest_dir / f"{clip_id}.mp4"
    if final_path.is_file() and final_path.stat().st_size <= max_bytes:
        if _sha256_file(final_path) == expected_sha:
            return final_path

    tmp_path = dest_dir / f".{clip_id}.tmp"
    hasher = hashlib.sha256()
    total = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "reelshort-clip-matcher/1.0"})
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp, tmp_path.open("wb") as out_fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(f"Clip {clip_id} exceeded max size ({max_bytes} bytes)")
                hasher.update(chunk)
                out_fh.write(chunk)
        actual_sha = hasher.hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(
                f"SHA256 mismatch for {clip_id}: expected={expected_sha} actual={actual_sha}"
            )
        if total == 0:
            raise ValueError(f"Downloaded empty clip file for {clip_id}")
        tmp_path.replace(final_path)
        return final_path
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def attach_cached_3d_clips(
    *,
    props: Dict[str, Any],
    out_dir: Path,
    remotion_public_dir: Optional[Path] = None,
    max_clips: int = 2,
    min_score: int = 2,
    env: Optional[Mapping[str, str]] = None,
    manifest_fetcher: Optional[Callable[[str], Dict[str, Any]]] = None,
    clip_downloader: Optional[Callable[[Dict[str, Any], Path], Path]] = None,
) -> Dict[str, Any]:
    """Attach 1-2 SHA256-verified cached 3D clips to `props['scenes']` when enabled.

    Never raises and leaves `props` untouched on any failure or when disabled.
    """
    if not is_clip_library_enabled(env):
        return {"enabled": False, "attached": [], "warnings": []}

    scenes = props.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return {"enabled": True, "attached": [], "warnings": []}

    manifest_url = resolve_manifest_url(env)
    warnings: List[str] = []
    fetcher = manifest_fetcher or fetch_manifest
    downloader = clip_downloader or download_and_verify_clip

    try:
        manifest = fetcher(manifest_url)
    except Exception as exc:
        msg = f"[clip_library] Manifest fetch failed ({manifest_url}): {exc}; leaving props untouched."
        print(msg, flush=True)
        return {"enabled": True, "attached": [], "warnings": [msg]}

    matches = select_clip_matches(
        scenes,
        manifest.get("clips") or [],
        max_clips=max_clips,
        min_score=min_score,
    )
    if not matches:
        return {"enabled": True, "attached": [], "warnings": []}

    clips_dir = Path(out_dir).resolve() / "clips"
    pub_clips_dir = (Path(remotion_public_dir).resolve() / "clips") if remotion_public_dir else None
    attached: List[Dict[str, Any]] = []

    for scene_idx, entry, score in matches:
        clip_id = entry["clip_id"]
        try:
            local_mp4 = downloader(entry, clips_dir)
            if pub_clips_dir is not None:
                pub_clips_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(local_mp4, pub_clips_dir / f"{clip_id}.mp4")

            rel_src = f"clips/{clip_id}.mp4"
            badge = f"3D · {entry.get('title') or clip_id.replace('_', ' ').title()}"[:60]
            # Mutate scene ONLY after download + SHA256 verification succeeded!
            scenes[scene_idx]["blenderClip"] = {
                "src": rel_src,
                "startSec": 0.0,
                "durationSec": round(float(entry["duration_sec"]), 3),
                "captionSafe": True,
                "simplifiedBadge": badge,
            }
            attached.append(
                {
                    "scene_index": scene_idx,
                    "clip_id": clip_id,
                    "score": score,
                    "src": rel_src,
                    "sha256": entry["sha256"],
                    "duration_sec": round(float(entry["duration_sec"]), 3),
                }
            )
        except Exception as exc:
            msg = f"[clip_library] Failed clip '{clip_id}' for scene {scene_idx}: {exc}; skipping."
            print(msg, flush=True)
            warnings.append(msg)

    return {"enabled": True, "attached": attached, "warnings": warnings}
