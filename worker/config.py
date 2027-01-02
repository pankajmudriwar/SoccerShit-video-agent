"""Shared configuration, Supabase admin client, and Gemini Interactions client helpers."""

from __future__ import annotations

import os
import random
import re
import sys
import time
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


import random
import re
import time

_UNSET: Any = object()
_PGRST_MISSING_COL_RE = re.compile(r"could not find the ['\"]([a-zA-Z0-9_]+)['\"] column", re.IGNORECASE)
_PG_MISSING_COL_RE = re.compile(
    r"column\s+(?:[a-zA-Z0-9_]+\.)?['\"]?([a-zA-Z0-9_]+)['\"]?\s+(?:of relation\s+[^\s]+\s+)?does not exist",
    re.IGNORECASE,
)


def _extract_missing_column(err_str: str) -> Optional[str]:
    m = _PGRST_MISSING_COL_RE.search(err_str) or _PG_MISSING_COL_RE.search(err_str)
    return m.group(1) if m else None


def _is_transient_db_error(exc: Exception) -> bool:
    code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if code is None:
        resp = getattr(exc, "response", None)
        code = getattr(resp, "status_code", None) if resp is not None else None
    try:
        code_int = int(code) if code is not None else None
    except (TypeError, ValueError):
        code_int = None
    if code_int in (429, 500, 502, 503, 504):
        return True
    if code_int is not None and 400 <= code_int < 500:
        return False
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    low = str(exc).lower()
    if "pgrst204" in low or "42703" in low or "does not exist" in low:
        return False
    return any(
        tok in low
        for tok in (
            "timeout",
            "timed out",
            "connection reset",
            "connection aborted",
            "broken pipe",
            "eof occurred",
            "server disconnected",
            "remoteprotocolerror",
            "temporarily unavailable",
            "bad gateway",
            "service unavailable",
            "gateway timeout",
            "network",
        )
    )


def update_job_status(
    sb: Any,
    job_id: str,
    status: Optional[str] = None,
    progress_percent: Optional[int] = None,
    step_log: Optional[str] = None,
    error_message: Any = _UNSET,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    payload: Dict[str, Any] = {}
    if status is not None:
        payload["status"] = status
    if progress_percent is not None:
        payload["progress_percent"] = max(0, min(100, int(progress_percent)))
    if step_log is not None:
        payload["current_step_log"] = step_log
    if error_message is not _UNSET:
        payload["error_message"] = error_message
    if extra:
        payload.update(extra)

    if not payload:
        return

    current_payload = dict(payload)
    dropped_cols: list[str] = []
    transient_attempts = 0
    max_transient_retries = 2

    while current_payload:
        try:
            sb.table("video_jobs").update(current_payload).eq("id", job_id).execute()
            break
        except Exception as exc:
            err_str = str(exc)
            is_schema_lag = (
                "PGRST204" in err_str
                or "42703" in err_str
                or "does not exist" in err_str
                or "schema cache" in err_str.lower()
            )
            if is_schema_lag:
                missing_col = _extract_missing_column(err_str)
                if missing_col and missing_col in current_payload and missing_col in _OPTIONAL_MEMORY_COLUMNS:
                    print(
                        f"[Worker:{job_id[:8]}] WARNING: Optional column '{missing_col}' missing or "
                        f"PostgREST schema cache stale ({err_str[:160]}). Retrying without '{missing_col}'."
                    )
                    current_payload.pop(missing_col, None)
                    dropped_cols.append(missing_col)
                    if not current_payload:
                        break
                    continue
                if missing_col is None and any(col in current_payload for col in _OPTIONAL_MEMORY_COLUMNS):
                    print(
                        f"[Worker:{job_id[:8]}] WARNING: Optional anti-repetition columns missing or "
                        f"PostgREST schema cache stale ({err_str[:160]}). Retrying update without them."
                    )
                    current_payload = {k: v for k, v in current_payload.items() if k not in _OPTIONAL_MEMORY_COLUMNS}
                    if not current_payload:
                        break
                    continue
                raise

            if transient_attempts < max_transient_retries and _is_transient_db_error(exc):
                transient_attempts += 1
                delay = random.uniform(0.2, 0.6) * transient_attempts
                print(
                    f"[Worker:{job_id[:8]}] WARNING: Transient DB error on status update "
                    f"(retry {transient_attempts}/{max_transient_retries} in {delay:.2f}s): {err_str[:140]}"
                )
                time.sleep(delay)
                continue
            raise

    print(
        f"[Worker:{job_id[:8]}] status={payload.get('status', '-')} "
        f"pct={payload.get('progress_percent', '-')} | {payload.get('current_step_log', '')}"
    )
