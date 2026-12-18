"""File-level invariants shared by both renderers and upload-only jobs."""
from hashlib import sha256
from pathlib import Path

TARGET_BYTES = 42_000_000
RELEASE_BYTES = 45_000_000
HARD_LIMIT = 50_000_000


def verify_export(path: Path, limit: int = RELEASE_BYTES, expected_sha256: str = "") -> str:
    size = path.stat().st_size
    if not 0 < size <= min(limit, RELEASE_BYTES, HARD_LIMIT - 1):
        raise ValueError(f"Export blocked: {size} bytes outside delivery budget")
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if expected_sha256 and digest.hexdigest() != expected_sha256:
        raise ValueError("Export changed since QA. Review the new file before upload.")
    return digest.hexdigest()


def eligible_for_auto_upload(report: dict, minimum: int) -> bool:
    return (report.get("passed") is True and report.get("visual_passed") is True
            and not str(report.get("tts_engine") or "").startswith("edge-tts")
            and bool(report.get("sha256")) and int(report.get("score") or 0) >= minimum)
