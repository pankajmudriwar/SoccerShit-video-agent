"""Bounded recovery helpers for long-form prepare, QA, retries, and failure text."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

PIPELINE_SCHEMA_VERSION = "v3.0"
# Chunk pictures depend on the renderer. Bump when scene drawing changes so resume
# re-renders chunks while script, TTS, and prepare checkpoints stay reusable.
RENDERER_REVISION = "longform-visual-qa-10"
CHECKPOINT_BUCKET = "job-exports"
CHECKPOINT_PRIVATE_BUCKET = "job-inputs"
CHECKPOINT_DEDICATED_BUCKET = "job-checkpoints"
CHECKPOINT_MANIFEST_NAME = "checkpoint_manifest.json"
VALID_CHECKPOINT_STAGES = ("script", "tts", "sync", "directing", "prepare", "render", "stitched")
MAX_CHECKPOINT_BUNDLE_BYTES = 45_000_000
JOB_INPUTS_MAX_BYTES = 25_000_000
_CHECKPOINT_READ_BUCKETS = (
    CHECKPOINT_DEDICATED_BUCKET,
    CHECKPOINT_PRIVATE_BUCKET,
    CHECKPOINT_BUCKET,
)
PREP_MARKERS = ("props.json", "storyboard.json", "master.wav", "thumbnail.jpg")
ASSET_PREFIXES = ("evidence/", "clips/", "blender3d/")
FAILURE_PATH = Path("longform_failure.txt")

_CHUNK_STAGE_RE = re.compile(r"^chunk_\d+$")
_MISMATCH_RE = re.compile(
    r"Narration\s+['\"“](.+?)['\"”]\s+does not match visual text\s+['\"“](.+?)['\"”]",
    re.IGNORECASE | re.DOTALL,
)
_TOKEN_RE = re.compile(r"[\w$%+-]+")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_valid_stage_name(stage: str) -> bool:
    return stage in VALID_CHECKPOINT_STAGES or bool(_CHUNK_STAGE_RE.fullmatch(stage or ""))


def checkpoint_prefix(job_id: str) -> str:
    clean_id = str(job_id or "").strip().strip("/")
    return f"{clean_id}/checkpoints/"


def _exc_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}".lower()


def _is_mime_rejection(exc: BaseException) -> bool:
    text = _exc_text(exc)
    return "invalid_mime_type" in text or "mime type" in text or "415" in text


def _is_missing_bucket(exc: BaseException) -> bool:
    text = _exc_text(exc)
    return "bucket not found" in text or "not found" in text and "bucket" in text


def upload_checkpoint_bytes(
    sb: Any,
    path: str,
    data: bytes,
    *,
    media_mp4: bool = False,
) -> str:
    """Upload checkpoint bytes using a MIME type the production buckets actually accept.

    Production `job-exports` currently allows only video/mp4, image/png, and image/jpeg.
    JSON/gzip uploads therefore fail with HTTP 415 unless we fall back to an allowed type
    or a private bucket. Restore keys off object path, not Content-Type.
    """
    payload = bytes(data)
    attempts: List[tuple[str, str]] = []
    if media_mp4:
        attempts.append((CHECKPOINT_BUCKET, "video/mp4"))
    else:
        attempts.append((CHECKPOINT_DEDICATED_BUCKET, "application/octet-stream"))
        if len(payload) <= JOB_INPUTS_MAX_BYTES:
            attempts.append((CHECKPOINT_PRIVATE_BUCKET, "text/plain"))
        attempts.append((CHECKPOINT_BUCKET, "application/json"))
        attempts.append((CHECKPOINT_BUCKET, "application/gzip"))
        attempts.append((CHECKPOINT_BUCKET, "image/jpeg"))
    last_exc: Optional[BaseException] = None
    for bucket_name, mime in attempts:
        try:
            sb.storage.from_(bucket_name).upload(
                path=path,
                file=payload,
                file_options={"content-type": mime, "upsert": "true"},
            )
            return bucket_name
        except Exception as exc:
            last_exc = exc
            if media_mp4:
                break
            continue
    raise RuntimeError(f"Checkpoint upload failed for {path}: {last_exc}")


def download_checkpoint_bytes(sb: Any, path: str) -> bytes:
    """Download a checkpoint object from the first bucket that still holds it."""
    last_exc: Optional[BaseException] = None
    for bucket_name in _CHECKPOINT_READ_BUCKETS:
        try:
            raw = sb.storage.from_(bucket_name).download(path)
            if isinstance(raw, (bytes, bytearray)) and raw:
                return bytes(raw)
        except Exception as exc:
            last_exc = exc
            continue
    raise FileNotFoundError(f"Checkpoint object not found: {path} ({last_exc})")


def tokens(text: str) -> List[str]:
    return _TOKEN_RE.findall((text or "").lower())


def visual_is_shorter_narration(visual: str, narration: str) -> bool:
    """True when on-screen text is a contiguous shorter excerpt of the spoken line."""
    visual_tokens = tokens(visual)
    spoken_tokens = tokens(narration)
    if not visual_tokens or not spoken_tokens or len(visual_tokens) > len(spoken_tokens):
        return False
    span = len(visual_tokens)
    if any(spoken_tokens[i : i + span] == visual_tokens for i in range(len(spoken_tokens) - span + 1)):
        return True
    if not (2 <= len(visual_tokens) <= 4):
        return False
    spoken = set(spoken_tokens)
    return all(token in spoken for token in visual_tokens)


def drop_shorter_form_issues(issues: Sequence[str]) -> List[str]:
    kept: List[str] = []
    for issue in issues:
        match = _MISMATCH_RE.search(issue or "")
        if match and visual_is_shorter_narration(match.group(2), match.group(1)):
            continue
        kept.append(issue)
    return kept


def reconcile_vision_result(result: Dict[str, Any]) -> Dict[str, Any]:
    issues = drop_shorter_form_issues(result.get("issues") or [])
    passed = bool(result.get("pass")) and not (result.get("issues") or [])
    if not passed and not issues and (result.get("issues") or []):
        passed = True
    return {**result, "pass": passed and not issues, "issues": issues}


def job_fingerprint(job: Dict[str, Any]) -> str:
    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
    longform_pitch = meta.get("longform_pitch")
    if not isinstance(longform_pitch, dict):
        longform_pitch = job.get("longform_pitch") if isinstance(job.get("longform_pitch"), dict) else {}
    max_3d_sec = job.get("blender_max_3d_sec")
    if max_3d_sec is None:
        max_3d_sec = meta.get("blender_max_3d_sec", "")
    payload = {
        "pipeline_schema_version": PIPELINE_SCHEMA_VERSION,
        "id": job.get("id"),
        "source_type": job.get("source_type") or "",
        "source_url": job.get("source_url") or job.get("source") or "",
        "source_file_path": job.get("source_file_path") or "",
        "raw_text": job.get("raw_text") or "",
        "instructions": job.get("instructions") or "",
        "voice_preset": job.get("voice_preset") or meta.get("voice_preset") or "",
        "bgm_preset": job.get("bgm_preset") or meta.get("bgm_preset") or "",
        "target_duration_min": job.get("target_duration_min") or meta.get("target_duration_min") or "",
        "title": job.get("title") or "",
        "format_mode": job.get("format_mode") or meta.get("format_mode") or "",
        "render_mode": job.get("render_mode") or meta.get("render_mode") or "",
        "blender_style": job.get("blender_style") or meta.get("blender_style") or "",
        "blender_quality": job.get("blender_quality") or meta.get("blender_quality") or "",
        "blender_max_3d_sec": max_3d_sec,
        "video_canvas": job.get("video_canvas") or meta.get("video_canvas") or "",
        "render_style": job.get("render_style") or meta.get("render_style") or "",
        "longform_pitch": longform_pitch,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _collect_referenced_asset_paths(node: Any, out: Optional[set[str]] = None) -> set[str]:
    found = out if out is not None else set()
    if isinstance(node, str):
        val = node.strip().replace("\\", "/")
        if val.startswith(("http://", "https://", "data:", "file://")):
            return found
        normalized = val.lstrip("./")
        if normalized.startswith(ASSET_PREFIXES) and ".." not in Path(normalized).parts:
            found.add(normalized)
    elif isinstance(node, dict):
        for v in node.values():
            _collect_referenced_asset_paths(v, found)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _collect_referenced_asset_paths(item, found)
    return found


def _verify_render_sha256(out_dir: Path) -> bool:
    sha_file = out_dir / "render.sha256"
    if not sha_file.exists():
        return True
    try:
        lines = [ln.strip() for ln in sha_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except Exception:
        return False
    if not lines:
        return False
    root = out_dir.resolve()
    for line in lines:
        parts = line.split(None, 1)
        if len(parts) != 2:
            return False
        expected_hash, rel_name = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        target = (out_dir / rel_name).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return False
        if not target.is_file() or _sha256_file(target) != expected_hash:
            return False
    return True


def write_checkpoint(out_dir: Path, fingerprint: str, stage: str = "prepare_complete") -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "checkpoint.json.tmp"
    tmp.write_text(
        json.dumps(
            {
                "fingerprint": fingerprint,
                "stage": stage,
                "schema_version": PIPELINE_SCHEMA_VERSION,
                "saved_at": _utc_now_iso(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    tmp.replace(out_dir / "checkpoint.json")


def reusable_prep(out_dir: Path, fingerprint: str) -> bool:
    base = Path(out_dir)
    marker = base / "checkpoint.json"
    if not marker.exists():
        return False
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except Exception:
        return False
    if data.get("fingerprint") != fingerprint or data.get("stage") != "prepare_complete":
        return False
    saved_ver = data.get("schema_version")
    if saved_ver is not None and saved_ver != PIPELINE_SCHEMA_VERSION:
        return False
    if not all((base / name).is_file() and (base / name).stat().st_size > 0 for name in PREP_MARKERS):
        return False
    try:
        props = json.loads((base / "props.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    base_resolved = base.resolve()
    for rel_asset in _collect_referenced_asset_paths(props):
        asset_path = (base / rel_asset).resolve()
        try:
            asset_path.relative_to(base_resolved)
        except ValueError:
            return False
        if not asset_path.is_file() or asset_path.stat().st_size <= 0:
            return False
    return _verify_render_sha256(base)


def load_checkpoint_manifest(out_dir: Path) -> Dict[str, Any]:
    path = Path(out_dir) / CHECKPOINT_MANIFEST_NAME
    if not path.is_file():
        return {"schema_version": PIPELINE_SCHEMA_VERSION, "fingerprint": "", "stages": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("stages"), dict):
            return data
    except Exception:
        pass
    return {"schema_version": PIPELINE_SCHEMA_VERSION, "fingerprint": "", "stages": {}}


def _write_checkpoint_manifest(out_dir: Path, manifest: Dict[str, Any]) -> Path:
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)
    target = base / CHECKPOINT_MANIFEST_NAME
    tmp = base / f"{CHECKPOINT_MANIFEST_NAME}.tmp"
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(target)
    return target


def save_stage_checkpoint(
    out_dir: Path,
    fingerprint: str,
    stage: str,
    artifacts: Optional[Dict[str, str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    sb: Any = None,
    job_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist a stage checkpoint entry (script, tts, prepare, chunk_N, stitched) locally and optionally to Supabase Storage."""
    if not _is_valid_stage_name(stage):
        raise ValueError(f"Unsupported checkpoint stage: {stage!r}")
    base = Path(out_dir)
    manifest = load_checkpoint_manifest(base)
    manifest["schema_version"] = PIPELINE_SCHEMA_VERSION
    manifest["fingerprint"] = fingerprint

    artifact_hashes: Dict[str, str] = {}
    base_resolved = base.resolve()
    for rel_key, rel_or_path in (artifacts or {}).items():
        p = Path(rel_or_path)
        full = p if p.is_absolute() else (base / p)
        if not full.is_file() or full.stat().st_size <= 0:
            continue
        try:
            rel_name = str(full.resolve().relative_to(base_resolved)).replace("\\", "/")
        except ValueError:
            rel_name = str(rel_key).replace("\\", "/")
        artifact_hashes[rel_name] = _sha256_file(full)

    entry: Dict[str, Any] = {
        "stage": stage,
        "fingerprint": fingerprint,
        "schema_version": PIPELINE_SCHEMA_VERSION,
        "saved_at": _utc_now_iso(),
        "artifacts": artifact_hashes,
        "metadata": dict(metadata or {}),
    }
    manifest.setdefault("stages", {})[stage] = entry
    manifest_path = _write_checkpoint_manifest(base, manifest)

    if stage == "prepare":
        write_checkpoint(base, fingerprint, stage="prepare_complete")

    if sb is not None and job_id:
        try:
            upload_checkpoint_bytes(
                sb,
                f"{checkpoint_prefix(job_id)}manifest.json",
                manifest_path.read_bytes(),
            )
        except Exception as exc:
            print(f"[Checkpoint:{str(job_id)[:8]}] Non-fatal manifest upload warning ({stage}): {str(exc)[:160]}")

    return entry


def load_stage_checkpoint(
    out_dir: Path,
    fingerprint: str,
    stage: str,
    sb: Any = None,
    job_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Load and verify a stage checkpoint entry; fails closed (returns None) on fingerprint/schema/hash mismatch."""
    if not _is_valid_stage_name(stage):
        return None
    base = Path(out_dir)
    manifest = load_checkpoint_manifest(base)
    if stage not in (manifest.get("stages") or {}) and sb is not None and job_id:
        try:
            raw = download_checkpoint_bytes(sb, f"{checkpoint_prefix(job_id)}manifest.json")
            remote = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
            if isinstance(remote, dict) and isinstance(remote.get("stages"), dict):
                manifest = remote
                _write_checkpoint_manifest(base, manifest)
        except Exception:
            pass

    entry = (manifest.get("stages") or {}).get(stage)
    if not isinstance(entry, dict):
        return None
    if entry.get("fingerprint") != fingerprint:
        return None
    if entry.get("schema_version") != PIPELINE_SCHEMA_VERSION:
        return None

    base_resolved = base.resolve()
    for rel_name, expected_hash in (entry.get("artifacts") or {}).items():
        clean_rel = str(rel_name).replace("\\", "/").lstrip("/")
        if ".." in Path(clean_rel).parts:
            return None
        target = (base / clean_rel).resolve()
        try:
            target.relative_to(base_resolved)
        except ValueError:
            return None
        if not target.is_file() or target.stat().st_size <= 0:
            return None
        if expected_hash and _sha256_file(target) != expected_hash:
            return None
    return entry


def _collect_bundle_files(local_dir: Path, include_patterns: Optional[Sequence[str]] = None) -> List[Path]:
    base = local_dir.resolve()
    if include_patterns:
        seen: set[Path] = set()
        files: List[Path] = []
        for pat in include_patterns:
            for p in sorted(base.glob(pat)):
                if p.is_file() and p not in seen:
                    seen.add(p)
                    files.append(p)
        return files
    return sorted(
        p for p in base.rglob("*")
        if p.is_file() and not p.name.endswith(".tmp") and "_work" not in p.relative_to(base).parts
    )


def _safe_extract_tar(tar_bytes: bytes, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            target = (dest_resolved / member.name).resolve()
            try:
                target.relative_to(dest_resolved)
            except ValueError:
                raise ValueError(f"Unsafe path in checkpoint archive: {member.name}")
            extracted = tf.extractfile(member)
            if extracted is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(extracted.read())


def upload_checkpoint_bundle(
    sb: Any,
    job_id: str,
    local_dir: Path,
    fingerprint: str,
    stage: str = "prepare",
    include_patterns: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Upload a stage directory bundle to private `job-exports/<job_id>/checkpoints/` (fail-soft if storage offline/mock)."""
    if not _is_valid_stage_name(stage):
        return {"ok": False, "stage": stage, "error": f"Invalid stage name: {stage}"}
    base = Path(local_dir)
    if not base.is_dir():
        return {"ok": False, "stage": stage, "error": f"Directory not found: {base}"}
    try:
        files = _collect_bundle_files(base, include_patterns=include_patterns)
        if not files:
            return {"ok": False, "stage": stage, "error": "No checkpoint files to upload."}

        base_resolved = base.resolve()
        file_hashes: Dict[str, str] = {}
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for fp in files:
                rel = str(fp.resolve().relative_to(base_resolved)).replace("\\", "/")
                file_hashes[rel] = _sha256_file(fp)
                tf.add(fp, arcname=rel)
        archive_bytes = buf.getvalue()
        prefix = checkpoint_prefix(job_id)

        manifest = load_checkpoint_manifest(base)
        manifest["schema_version"] = PIPELINE_SCHEMA_VERSION
        manifest["fingerprint"] = fingerprint

        if len(archive_bytes) <= MAX_CHECKPOINT_BUNDLE_BYTES:
            bundle_path = f"{prefix}{stage}.tar.gz"
            archive_sha = hashlib.sha256(archive_bytes).hexdigest()
            upload_checkpoint_bytes(sb, bundle_path, archive_bytes)
            entry = {
                "stage": stage,
                "mode": "bundle",
                "bundle_path": bundle_path,
                "bundle_sha256": archive_sha,
                "bundle_size_bytes": len(archive_bytes),
                "fingerprint": fingerprint,
                "schema_version": PIPELINE_SCHEMA_VERSION,
                "saved_at": _utc_now_iso(),
                "artifacts": file_hashes,
            }
        else:
            uploaded_files: Dict[str, str] = {}
            for fp in files:
                rel = str(fp.resolve().relative_to(base_resolved)).replace("\\", "/")
                raw = fp.read_bytes()
                if len(raw) > MAX_CHECKPOINT_BUNDLE_BYTES:
                    raise ValueError(f"Checkpoint file exceeds size budget ({rel}: {len(raw)} bytes)")
                upload_checkpoint_bytes(sb, f"{prefix}{stage}/{rel}", raw)
                uploaded_files[rel] = file_hashes[rel]
            entry = {
                "stage": stage,
                "mode": "files",
                "files_prefix": f"{prefix}{stage}/",
                "fingerprint": fingerprint,
                "schema_version": PIPELINE_SCHEMA_VERSION,
                "saved_at": _utc_now_iso(),
                "artifacts": uploaded_files,
            }

        manifest.setdefault("stages", {})[stage] = entry
        manifest_path = _write_checkpoint_manifest(base, manifest)
        if stage == "prepare":
            write_checkpoint(base, fingerprint, stage="prepare_complete")
        upload_checkpoint_bytes(sb, f"{prefix}manifest.json", manifest_path.read_bytes())
        return {"ok": True, "stage": stage, "mode": entry["mode"], "file_count": len(file_hashes)}
    except Exception as exc:
        print(f"[Checkpoint:{str(job_id)[:8]}] Non-fatal upload_checkpoint_bundle failure ({stage}): {str(exc)[:180]}")
        return {"ok": False, "stage": stage, "error": str(exc)[:240]}


def restore_checkpoint_bundle(
    sb: Any,
    job_id: str,
    dest_dir: Path,
    fingerprint: str,
    stage: str = "prepare",
) -> bool:
    """Restore and hash-verify a stage bundle from private `job-exports/<job_id>/checkpoints/` (fail-soft)."""
    if not _is_valid_stage_name(stage):
        return False
    dest = Path(dest_dir)
    prefix = checkpoint_prefix(job_id)
    try:
        raw_manifest = download_checkpoint_bytes(sb, f"{prefix}manifest.json")
        manifest = json.loads(raw_manifest.decode("utf-8") if isinstance(raw_manifest, (bytes, bytearray)) else raw_manifest)
        entry = (manifest.get("stages") or {}).get(stage) if isinstance(manifest, dict) else None
        if not isinstance(entry, dict):
            return False
        if entry.get("fingerprint") != fingerprint or entry.get("schema_version") != PIPELINE_SCHEMA_VERSION:
            return False

        mode = entry.get("mode", "bundle")
        dest.mkdir(parents=True, exist_ok=True)
        if mode == "bundle":
            bundle_path = str(entry.get("bundle_path") or f"{prefix}{stage}.tar.gz")
            archive_bytes = download_checkpoint_bytes(sb, bundle_path)
            if not isinstance(archive_bytes, (bytes, bytearray)) or not archive_bytes:
                return False
            expected_sha = str(entry.get("bundle_sha256") or "")
            if expected_sha and hashlib.sha256(archive_bytes).hexdigest() != expected_sha:
                return False
            _safe_extract_tar(bytes(archive_bytes), dest)
        elif mode == "files":
            files_prefix = str(entry.get("files_prefix") or f"{prefix}{stage}/")
            dest_resolved = dest.resolve()
            for rel, expected_hash in (entry.get("artifacts") or {}).items():
                clean_rel = str(rel).replace("\\", "/").lstrip("/")
                if ".." in Path(clean_rel).parts:
                    return False
                raw = download_checkpoint_bytes(sb, f"{files_prefix}{clean_rel}")
                if not isinstance(raw, (bytes, bytearray)):
                    return False
                if expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash:
                    return False
                target = (dest_resolved / clean_rel).resolve()
                target.relative_to(dest_resolved)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bytes(raw))
        else:
            return False

        _write_checkpoint_manifest(dest, manifest)
        if stage == "prepare":
            if not (dest / "checkpoint.json").is_file():
                write_checkpoint(dest, fingerprint, stage="prepare_complete")
            return reusable_prep(dest, fingerprint)
        return True
    except Exception as exc:
        print(f"[Checkpoint:{str(job_id)[:8]}] Non-fatal restore_checkpoint_bundle warning ({stage}): {str(exc)[:180]}")
        return False


def upload_chunk_checkpoint(
    sb: Any,
    job_id: str,
    chunk_index: int,
    chunk_path: Path,
    fingerprint: str,
) -> Dict[str, Any]:
    """Upload a single rendered chunk MP4 + metadata under private `job-exports/<job_id>/checkpoints/chunks/`."""
    path = Path(chunk_path)
    idx = int(chunk_index)
    if idx < 0:
        return {"ok": False, "chunk_index": idx, "error": "Invalid chunk_index"}
    if not path.is_file():
        return {"ok": False, "chunk_index": idx, "error": f"Chunk file missing: {path}"}
    try:
        size = path.stat().st_size
        if size <= 0 or size > MAX_CHECKPOINT_BUNDLE_BYTES:
            return {"ok": False, "chunk_index": idx, "error": f"Chunk size out of range: {size} bytes"}
        digest = _sha256_file(path)
        prefix = f"{checkpoint_prefix(job_id)}chunks/"
        mp4_key = f"{prefix}chunk_{idx}.mp4"
        meta_key = f"{prefix}chunk_{idx}.json"
        meta = {
            "chunk_index": idx,
            "fingerprint": fingerprint,
            "schema_version": PIPELINE_SCHEMA_VERSION,
            "renderer_revision": RENDERER_REVISION,
            "sha256": digest,
            "size_bytes": size,
            "saved_at": _utc_now_iso(),
        }
        upload_checkpoint_bytes(sb, mp4_key, path.read_bytes(), media_mp4=True)
        upload_checkpoint_bytes(sb, meta_key, json.dumps(meta, indent=2).encode("utf-8"))
        return {"ok": True, "chunk_index": idx, "path": mp4_key, "sha256": digest, "size_bytes": size}
    except Exception as exc:
        print(f"[Checkpoint:{str(job_id)[:8]}] Non-fatal upload_chunk_checkpoint warning (chunk {idx}): {str(exc)[:180]}")
        return {"ok": False, "chunk_index": idx, "error": str(exc)[:240]}


def restore_chunk_checkpoints(
    sb: Any,
    job_id: str,
    chunks_dir: Path,
    fingerprint: str,
    total_chunks: int,
) -> List[int]:
    """Restore any missing chunk MP4s matching fingerprint/schema/sha256 from private Supabase Storage."""
    dest = Path(chunks_dir)
    dest.mkdir(parents=True, exist_ok=True)
    restored: List[int] = []
    prefix = f"{checkpoint_prefix(job_id)}chunks/"
    if sb is None:
        print(f"[Checkpoint:{str(job_id)[:8]}] Storage unavailable for chunk restore: missing client")
        return restored

    for idx in range(max(0, int(total_chunks))):
        local_chunk = dest / f"chunk_{idx}.mp4"
        if local_chunk.is_file() and local_chunk.stat().st_size > 0:
            restored.append(idx)
            continue
        try:
            raw_meta = download_checkpoint_bytes(sb, f"{prefix}chunk_{idx}.json")
            meta = json.loads(raw_meta.decode("utf-8") if isinstance(raw_meta, (bytes, bytearray)) else raw_meta)
            if not isinstance(meta, dict):
                continue
            if (
                meta.get("fingerprint") != fingerprint
                or meta.get("schema_version") != PIPELINE_SCHEMA_VERSION
                or meta.get("renderer_revision") != RENDERER_REVISION
            ):
                continue
            raw_mp4 = download_checkpoint_bytes(sb, f"{prefix}chunk_{idx}.mp4")
            if not isinstance(raw_mp4, (bytes, bytearray)) or not raw_mp4:
                continue
            expected_size = int(meta.get("size_bytes") or 0)
            if expected_size and len(raw_mp4) != expected_size:
                continue
            expected_sha = str(meta.get("sha256") or "")
            if expected_sha and hashlib.sha256(raw_mp4).hexdigest() != expected_sha:
                continue
            local_chunk.write_bytes(bytes(raw_mp4))
            restored.append(idx)
        except Exception as exc:
            print(f"[Checkpoint:{str(job_id)[:8]}] Chunk {idx} checkpoint unavailable: {str(exc)[:140]}")
            continue
    return sorted(restored)


def persist_stage_bundle(
    sb: Any,
    job_id: str,
    local_dir: Path,
    fingerprint: str,
    stage: str,
    artifacts: Optional[Dict[str, str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    include_patterns: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Save a local stage checkpoint and upload the matching bundle for later resume."""
    save_stage_checkpoint(
        local_dir,
        fingerprint,
        stage,
        artifacts=artifacts,
        metadata=metadata,
        sb=sb,
        job_id=job_id,
    )
    return upload_checkpoint_bundle(
        sb,
        job_id,
        local_dir,
        fingerprint,
        stage=stage,
        include_patterns=include_patterns,
    )


def restore_latest_stage_bundle(
    sb: Any,
    job_id: str,
    dest_dir: Path,
    fingerprint: str,
    stages: Sequence[str],
) -> Optional[str]:
    """Restore the latest matching stage bundle from `stages` (latest first)."""
    for stage in stages:
        if restore_checkpoint_bundle(sb, job_id, dest_dir, fingerprint, stage=stage):
            print(f"[Checkpoint:{str(job_id)[:8]}] Restored {stage} checkpoint bundle.")
            return stage
    return None


def explain_failure(exc: BaseException) -> str:
    text = str(exc) or type(exc).__name__
    low = text.lower()
    next_step = "Retry this job. Finished prepare files are reused when the source has not changed."
    if "quota" in low or "429" in low or "resource_exhausted" in low:
        next_step = (
            "Gemini quota is used up or rate-limited. Wait for the quota window to reset "
            "or raise the Gemini quota, then retry this job."
        )
    elif "503" in low or "unavailable" in low or "high demand" in low or "overloaded" in low:
        next_step = "Gemini is temporarily overloaded. Wait a few minutes, then retry this job."
    elif "narration beat" in low or "misleading" in low or "unsupported" in low:
        next_step = "Review the source evidence and rewrite the unsupported narration before retrying."
    elif "repeated narration" in low:
        next_step = "Retry this job so chapter repair can rewrite the repeated lines."
    elif "qa gate failed" in low:
        next_step = "Inspect the QA artifact, then retry. Still or broken scenes stay blocked."
    elif "invalid or unsupported" in low or "correction attempts" in low:
        next_step = "Retry this job so the unsupported visual can fall back to a supported scene."
    reason = text[:400]
    return f"{reason} Next: {next_step}"


def record_failure(exc: BaseException, path: Optional[Path] = None) -> str:
    message = explain_failure(exc)
    target = path or FAILURE_PATH
    try:
        target.write_text(message, encoding="utf-8")
    except Exception:
        pass
    return message


def motion_needs_repair(result: Dict[str, Any]) -> bool:
    if not result.get("pass"):
        return True
    return any(window.get("status") == "MARGINAL" for window in result.get("deltas") or [])


def still_or_broken_motion(result: Dict[str, Any]) -> bool:
    issues = " ".join(result.get("issues") or []).lower()
    if any(token in issues for token in ("blank", "flash", "frozen", "truncated", "missing samples", "no non-transition")):
        return True
    for window in result.get("deltas") or []:
        if window.get("status") == "CRITICAL FAILURE":
            return True
        if window.get("status") == "MARGINAL" and float(window.get("mean_delta") or 0) < 0.4 and int(window.get("active") or 0) < 2:
            return True
    return False


def _cli() -> int:
    parser = argparse.ArgumentParser(description="Long-form checkpoint storage helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_up_prep = sub.add_parser("upload-prep")
    p_up_prep.add_argument("--job-id", required=True)
    p_up_prep.add_argument("--prep-dir", default="longform_prep")

    p_re_prep = sub.add_parser("restore-prep")
    p_re_prep.add_argument("--job-id", required=True)
    p_re_prep.add_argument("--prep-dir", default="longform_prep")

    p_up_chunk = sub.add_parser("upload-chunk")
    p_up_chunk.add_argument("--job-id", required=True)
    p_up_chunk.add_argument("--chunk-index", type=int, required=True)
    p_up_chunk.add_argument("--chunk-path", required=True)

    p_re_chunks = sub.add_parser("restore-chunks")
    p_re_chunks.add_argument("--job-id", required=True)
    p_re_chunks.add_argument("--chunks-dir", default="longform_chunks")
    p_re_chunks.add_argument("--total-chunks", type=int, required=True)

    args = parser.parse_args()
    from worker.config import get_supabase_admin

    sb = get_supabase_admin()
    row = sb.table("video_jobs").select("*").eq("id", args.job_id).single().execute().data
    if not row:
        print(f"[Checkpoint] Job {args.job_id} not found.")
        return 1
    fp = job_fingerprint(row)

    if args.cmd == "upload-prep":
        res = upload_checkpoint_bundle(sb, args.job_id, Path(args.prep_dir), fp, stage="prepare")
        print(json.dumps(res))
        return 0 if res.get("ok") else 1
    if args.cmd == "restore-prep":
        ok = restore_checkpoint_bundle(sb, args.job_id, Path(args.prep_dir), fp, stage="prepare")
        print(json.dumps({"ok": ok, "stage": "prepare"}))
        return 0 if ok else 1
    if args.cmd == "upload-chunk":
        res = upload_chunk_checkpoint(sb, args.job_id, args.chunk_index, Path(args.chunk_path), fp)
        print(json.dumps(res))
        return 0 if res.get("ok") else 1
    if args.cmd == "restore-chunks":
        restored = restore_chunk_checkpoints(sb, args.job_id, Path(args.chunks_dir), fp, args.total_chunks)
        print(json.dumps({"restored": restored}))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
