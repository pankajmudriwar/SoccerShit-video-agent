"""Bounded recovery helpers for long-form prepare, QA, retries, and failure text."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

PREP_MARKERS = ("props.json", "storyboard.json", "master.wav", "thumbnail.jpg")
FAILURE_PATH = Path("longform_failure.txt")

_MISMATCH_RE = re.compile(
    r"Narration\s+['\"“](.+?)['\"”]\s+does not match visual text\s+['\"“](.+?)['\"”]",
    re.IGNORECASE | re.DOTALL,
)
_TOKEN_RE = re.compile(r"[\w$%+-]+")


def tokens(text: str) -> List[str]:
    return _TOKEN_RE.findall((text or "").lower())


def visual_is_shorter_narration(visual: str, narration: str) -> bool:
    """True when on-screen text is a contiguous shorter excerpt of the spoken line."""
    visual_tokens = tokens(visual)
    spoken_tokens = tokens(narration)
    if not visual_tokens or not spoken_tokens or len(visual_tokens) > len(spoken_tokens):
        return False
    span = len(visual_tokens)
    return any(spoken_tokens[i : i + span] == visual_tokens for i in range(len(spoken_tokens) - span + 1))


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
    meta = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    meta = meta.get("meta") if isinstance(meta.get("meta"), dict) else {}
    payload = {
        "id": job.get("id"),
        "source_url": job.get("source_url") or job.get("source") or "",
        "source_file_path": job.get("source_file_path") or "",
        "raw_text": job.get("raw_text") or "",
        "instructions": job.get("instructions") or "",
        "voice_preset": job.get("voice_preset") or meta.get("voice_preset") or "",
        "bgm_preset": job.get("bgm_preset") or meta.get("bgm_preset") or "",
        "target_duration_min": job.get("target_duration_min") or meta.get("target_duration_min") or "",
        "title": job.get("title") or "",
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def current_code_version() -> str:
    return (os.getenv("GITHUB_SHA") or os.getenv("LONGFORM_CODE_VERSION") or "local").strip() or "local"


def write_checkpoint(out_dir: Path, fingerprint: str, stage: str = "prepare_complete", code_version: Optional[str] = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "checkpoint.json").write_text(
        json.dumps({
            "fingerprint": fingerprint,
            "stage": stage,
            "code_version": code_version or current_code_version(),
            "fact_checked": stage in {"script_ready", "audio_ready", "prepare_complete"},
        }, indent=2),
        encoding="utf-8",
    )


def read_checkpoint(out_dir: Path) -> Dict[str, Any]:
    marker = Path(out_dir) / "checkpoint.json"
    if not marker.exists():
        return {}
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def checkpoint_matches(out_dir: Path, fingerprint: str, stages: Sequence[str], code_version: Optional[str] = None) -> bool:
    data = read_checkpoint(out_dir)
    if data.get("fingerprint") != fingerprint or data.get("stage") not in set(stages):
        return False
    expected = code_version or current_code_version()
    saved = str(data.get("code_version") or "")
    if saved and saved != expected:
        return False
    if data.get("stage") in {"script_ready", "audio_ready", "prepare_complete"} and data.get("fact_checked") is False:
        return False
    return True


def reusable_prep(out_dir: Path, fingerprint: str) -> bool:
    if not checkpoint_matches(out_dir, fingerprint, ("prepare_complete",)):
        return False
    return all((Path(out_dir) / name).is_file() and (Path(out_dir) / name).stat().st_size > 0 for name in PREP_MARKERS)


def reusable_script(out_dir: Path, fingerprint: str) -> bool:
    if not checkpoint_matches(out_dir, fingerprint, ("script_ready", "audio_ready", "prepare_complete")):
        return False
    path = Path(out_dir) / "storyboard.json"
    return path.is_file() and path.stat().st_size > 0


def reusable_audio(out_dir: Path, fingerprint: str) -> bool:
    if not checkpoint_matches(out_dir, fingerprint, ("audio_ready", "prepare_complete")):
        return False
    voice = Path(out_dir) / "_work" / "longform_voiceover.mp3"
    board = Path(out_dir) / "storyboard.json"
    return voice.is_file() and voice.stat().st_size > 0 and board.is_file() and board.stat().st_size > 0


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
