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

# Ensure engine/ is importable by worker modules without putting ROOT_DIR on sys.path
# (ROOT_DIR contains `supabase/` migrations folder which would shadow PyPI `supabase`).
if str(ENGINE_DIR) not in sys.path:
    sys.path.append(str(ENGINE_DIR))

load_dotenv(ROOT_DIR / ".env")

# Current non-deprecated Gemini 4 models (substitutes for legacy gemini-2.5-* names)
DEFAULT_PRIMARY_MODEL = "gemini-4-hydrogen"
DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"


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


def get_supabase_admin():
    from supabase import create_client

    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    return create_client(url, key)


def get_genai_client():
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY")
    http_opts = {"api_version": "v1", "timeout": 60000}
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

    if payload:
        sb.table("video_jobs").update(payload).eq("id", job_id).execute()
        print(f"[Worker:{job_id[:8]}] status={payload.get('status', '-')} pct={payload.get('progress_percent', '-')} | {payload.get('current_step_log', '')}")
