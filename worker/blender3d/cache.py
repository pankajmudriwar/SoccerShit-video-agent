"""Deterministic spec-hash cache for rendered Blender 3D frame sequences."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from worker.blender3d.asset_registry import get_asset_version_hash
from worker.blender3d.scene_registry import SCENE_REGISTRY_VERSION
from worker.blender3d.schemas import RenderJobSpec

CACHE_SCHEMA_VERSION = "1.0.0"


def compute_spec_hash(
    spec: RenderJobSpec,
    blender_version: str,
    asset_version: Optional[str] = None,
) -> str:
    """Compute a stable SHA-256 cache key across spec, Blender version, assets, and preset."""
    used_assets: List[str] = sorted({a for shot in spec.shots for a in shot.assets})
    av = asset_version or get_asset_version_hash(used_assets)
    # Exclude non-render-affecting overlay-only text fields so tweaking a Hindi caption
    # reuses cached 3D frames instantly without re-rendering Blender!
    render_relevant = {
        "schema_version": spec.schema_version,
        "aspect": spec.aspect,
        "width": spec.width,
        "height": spec.height,
        "fps": spec.fps,
        "preset": spec.preset,
        "engine": spec.engine,
        "samples": spec.effective_samples,
        "seed": spec.seed,
        "shots": [
            {
                "shot_id": s.shot_id,
                "scene_family": s.scene_family,
                "duration_sec": s.duration_sec,
                "assets": list(s.assets),
                "camera": s.camera.model_dump(mode="json"),
                "params": s.params,
            }
            for s in spec.shots
        ],
    }
    envelope = {
        "cache_schema": CACHE_SCHEMA_VERSION,
        "scene_registry_version": SCENE_REGISTRY_VERSION,
        "blender_version": blender_version.strip(),
        "asset_version": av,
        "preset": spec.preset,
        "render_spec": render_relevant,
    }
    canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:24]


def _dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def validate_cached_entry(entry_dir: Path, expected_frames: int) -> Tuple[bool, str]:
    """Verify a cache directory contains a complete manifest and all frame PNGs."""
    manifest_path = entry_dir / "manifest.json"
    if not manifest_path.is_file():
        return False, "missing manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"corrupt manifest.json: {exc}"
    if manifest.get("total_frames") != expected_frames:
        return False, f"frame count mismatch ({manifest.get('total_frames')} != {expected_frames})"
    frame_files = manifest.get("frame_files") or []
    if len(frame_files) != expected_frames:
        return False, f"frame_files length mismatch ({len(frame_files)} != {expected_frames})"
    for rel in frame_files:
        fp = (entry_dir / rel).resolve()
        if entry_dir.resolve() not in fp.parents or not fp.is_file() or fp.stat().st_size < 64:
            return False, f"missing or corrupt frame: {rel}"
    return True, "ok"


class RenderCache:
    """Filesystem cache keyed by deterministic spec hash with disk-usage pruning."""

    def __init__(self, cache_root: Path, max_bytes: int = 4 * 1024 * 1024 * 1024):
        self.cache_root = Path(cache_root).resolve()
        self.max_bytes = max_bytes

    def entry_path(self, spec_hash: str) -> Path:
        if not spec_hash.isalnum():
            raise ValueError(f"Invalid cache key: {spec_hash!r}")
        return self.cache_root / spec_hash

    def lookup(
        self,
        spec: RenderJobSpec,
        blender_version: str,
        asset_version: Optional[str] = None,
    ) -> Optional[Path]:
        key = compute_spec_hash(spec, blender_version, asset_version)
        entry = self.entry_path(key)
        ok, _ = validate_cached_entry(entry, spec.total_frames)
        if not ok:
            return None
        # Touch mtime for LRU pruning
        try:
            (entry / "manifest.json").touch()
        except OSError:
            pass
        return entry

    def store(
        self,
        spec: RenderJobSpec,
        blender_version: str,
        source_dir: Path,
        asset_version: Optional[str] = None,
    ) -> Path:
        ok, reason = validate_cached_entry(source_dir, spec.total_frames)
        if not ok:
            raise ValueError(f"Refusing to cache invalid render output: {reason}")
        self.cache_root.mkdir(parents=True, exist_ok=True)
        key = compute_spec_hash(spec, blender_version, asset_version)
        dest = self.entry_path(key)
        tmp = self.cache_root / f".tmp-{key}-{int(time.time() * 1000)}"
        try:
            if tmp.exists():
                shutil.rmtree(tmp)
            shutil.copytree(source_dir, tmp)
            if dest.exists():
                shutil.rmtree(dest)
            tmp.rename(dest)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
        self.prune()
        return dest

    def prune(self) -> List[str]:
        """Evict oldest cache entries if total cache size exceeds max_bytes."""
        if not self.cache_root.exists():
            return []
        entries = []
        total = 0
        for child in self.cache_root.iterdir():
            if not child.is_dir() or child.name.startswith(".tmp-"):
                continue
            size = _dir_size_bytes(child)
            total += size
            manifest = child / "manifest.json"
            mtime = manifest.stat().st_mtime if manifest.exists() else child.stat().st_mtime
            entries.append((mtime, size, child))
        entries.sort(key=lambda item: item[0])
        removed: List[str] = []
        while total > self.max_bytes and entries:
            _, size, victim = entries.pop(0)
            shutil.rmtree(victim, ignore_errors=True)
            total -= size
            removed.append(victim.name)
        return removed

    def stats(self) -> Dict[str, Any]:
        if not self.cache_root.exists():
            return {"entries": 0, "total_bytes": 0, "max_bytes": self.max_bytes}
        dirs = [c for c in self.cache_root.iterdir() if c.is_dir() and not c.name.startswith(".tmp-")]
        return {
            "entries": len(dirs),
            "total_bytes": sum(_dir_size_bytes(d) for d in dirs),
            "max_bytes": self.max_bytes,
        }
