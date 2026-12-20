"""Shared configuration, Supabase admin client, and Gemini Interactions client helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT_DIR / "engine"
SKILL_DIR = ROOT_DIR / ".agents" / "skills" / "viral-reelshort-director"

# Ensure engine/ and ROOT_DIR are importable by worker modules.
# Appending ROOT_DIR to the end of sys.path keeps PyPI `supabase` ahead of ROOT_DIR/supabase/.
if str(ENGINE_DIR) not in sys.path:
    sys.path.append(str(ENGINE_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

# Current non-deprecated Gemini 4 models (substitutes for legacy gemini-2.5-* names)
DEFAULT_PRIMARY_MODEL = "gemini-4-hydrogen"
DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
COMMENT_AUTO_REPLY_MODE = os.getenv("COMMENT_AUTO_REPLY_MODE", "disabled").strip().lower() or "disabled"
DEFAULT_AUTOPILOT_MODE = "paused"


def is_paid_gemini_enabled() -> bool:
    """Return True only when paid-tier Gemini/Nano Banana models are explicitly enabled."""
    return os.getenv("GEMINI_ENABLE_PAID_MODELS", "false").strip().lower() == "true"

# Optional schema columns introduced in 002_anti_repetition_memory.sql / 003_render_style.sql / 005_job_cancellation.sql
_OPTIONAL_MEMORY_COLUMNS = ("theme_id", "transition_pack", "scene_signature", "render_style", "github_run_id", "cancelled_at")


def get_primary_model() -> str:
    raw = os.getenv("GEMINI_MODEL", DEFAULT_PRIMARY_MODEL).strip()
    if raw.startswith(("gemini-2.5", "gemini-2.0", "gemini-1.5")):
        return DEFAULT_PRIMARY_MODEL
    return raw or DEFAULT_PRIMARY_MODEL


def get_fast_model() -> str:
    raw = os.getenv("GEMINI_FAST_MODEL", DEFAULT_FAST_MODEL).strip()
    if raw.startswith(("gemini-2.5", "gemini-2.0", "gemini-1.5")):
        return DEFAULT_FAST_MODEL
    return raw or DEFAULT_FAST_MODEL


def sanitize_watermark(raw: Optional[str]) -> str:
    """Ignore legacy 'SoccerShit' default watermarks unless ALLOW_SOCCERSHIT_BRAND=true."""
    val = (raw or "").strip()
    if val.lower().lstrip("@").replace(" ", "") == "openstackdaily":
        val = "FetchUp"
    if val.lower() == "soccershit" and os.getenv("ALLOW_SOCCERSHIT_BRAND", "").strip().lower() != "true":
        return ""
    return val


def get_channel_watermark(explicit_value: Optional[str] = None) -> str:
    """Resolve optional channel watermark dynamically from job metadata or CHANNEL_WATERMARK env."""
    if explicit_value is not None:
        cleaned = sanitize_watermark(explicit_value)
        if cleaned:
            return cleaned
    return sanitize_watermark(os.getenv("CHANNEL_WATERMARK", ""))


def get_supabase_admin():
    from supabase import create_client

    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    return create_client(url, key)


def get_genai_client():
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY")
    http_opts = {"api_version": "v1beta", "timeout": 60000}
    client = genai.Client(api_key=api_key, http_options=http_opts) if api_key else genai.Client(http_options=http_opts)
    # Disable Speakeasy multi-minute backoff loops so 503/429 falls back to Flash in <1s
    try:
        rc = client.interactions.sdk_configuration.retry_config
        if hasattr(rc, "strategy"):
            rc.strategy = "none"
        if hasattr(rc, "max_retries"):
            rc.max_retries = 0
    except Exception:
        pass
    return client


def update_job_status(
    sb: Any,
    job_id: str,
    status: Optional[str] = None,
    progress_percent: Optional[int] = None,
    step_log: Optional[str] = None,
    error_message: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    payload: Dict[str, Any] = {}
    if status is not None:
        payload["status"] = status
    if progress_percent is not None:
        payload["progress_percent"] = max(0, min(100, int(progress_percent)))
    if step_log is not None:
        payload["current_step_log"] = step_log
    if error_message is not None:
        payload["error_message"] = error_message
    if extra:
        payload.update(extra)

    if not payload:
        return

    try:
        sb.table("video_jobs").update(payload).eq("id", job_id).execute()
    except Exception as exc:
        err_str = str(exc)
        has_optional = any(col in payload for col in _OPTIONAL_MEMORY_COLUMNS)
        is_schema_lag = (
            "PGRST204" in err_str
            or "does not exist" in err_str
            or "schema cache" in err_str.lower()
            or any(col in err_str for col in _OPTIONAL_MEMORY_COLUMNS)
        )
        if has_optional and is_schema_lag:
            print(
                f"[Worker:{job_id[:8]}] WARNING: Optional anti-repetition columns missing or "
                f"PostgREST schema cache stale ({err_str[:160]}). Retrying update without them."
            )
            fallback_payload = {k: v for k, v in payload.items() if k not in _OPTIONAL_MEMORY_COLUMNS}
            if fallback_payload:
                sb.table("video_jobs").update(fallback_payload).eq("id", job_id).execute()
        else:
            raise

    print(
        f"[Worker:{job_id[:8]}] status={payload.get('status', '-')} "
        f"pct={payload.get('progress_percent', '-')} | {payload.get('current_step_log', '')}"
    )
