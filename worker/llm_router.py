"""
Smart Cascading Gemini 4 + Nano Banana 3 Model Router (`worker/llm_router.py`).
- Role-based model cascades (zero retired gemini-2.5-* or deprecated gemini-4-argon).
- Thinking-level safety (`medium` on Gemini 4, `minimal` only on gemini-3.5-flash-lite).
- Process-level 403/404 skip cache & 429 cooldown step-down + model_telemetry tracking.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

MAX_503_ROUNDS = 3

ROLE_CASCADES: Dict[str, List[str]] = {
    "bespoke_coder": [
        "gemini-4-hydrogen",
        "gemini-3-flash-preview",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "motion_coder": [
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "story_writer": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "deep_strategist": [
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "grounded_search": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "fast_utility": [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
        "gemini-4-hydrogen",
    ],
    "image_gen": [
        "gemini-nano-banana-3",
        "gemini-nano-banana-2.1",
        "gemini-3.1-flash-image",
        "gemini-3.1-flash-lite-image",
    ],
}

ROLE_CASCADES_FREE: Dict[str, List[str]] = {
    "bespoke_coder": [
        "gemini-4-hydrogen",
        "gemini-3-flash-preview",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "motion_coder": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "story_writer": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "deep_strategist": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "grounded_search": [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "fast_utility": [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
        "gemini-4-hydrogen",
    ],
    "image_gen": [],
}

_STATE_LOCK = threading.RLock()
_UNAVAILABLE_MODELS: Set[str] = set()
_COOLDOWN_MODELS: Dict[str, float] = {}
_COOLDOWN_REASONS: Dict[str, str] = {}
_CONSECUTIVE_TRANSIENT_FAILS: Dict[str, int] = {}
TRANSIENT_CIRCUIT_THRESHOLD = 2
TRANSIENT_COOLDOWN_SEC = 180.0
_TELEMETRY: Dict[str, Any] = {
    "primary_model": "",
    "models_used": [],
    "fallback_events": [],
}


def reset_router_state() -> None:
    """Reset process-level model cache & telemetry (for new job or unit tests)."""
    with _STATE_LOCK:
        _UNAVAILABLE_MODELS.clear()
        _COOLDOWN_MODELS.clear()
        _COOLDOWN_REASONS.clear()
        _CONSECUTIVE_TRANSIENT_FAILS.clear()
        _TELEMETRY["primary_model"] = ""
        _TELEMETRY["models_used"] = []
        _TELEMETRY["fallback_events"] = []


def get_model_telemetry() -> Dict[str, Any]:
    with _STATE_LOCK:
        return {
            "primary_model": _TELEMETRY.get("primary_model") or "",
            "models_used": list(_TELEMETRY.get("models_used") or []),
            "fallback_events": list(_TELEMETRY.get("fallback_events") or []),
        }


def get_role_cascade(role: str) -> List[str]:
    from worker.config import is_paid_gemini_enabled

    table = ROLE_CASCADES if is_paid_gemini_enabled() else ROLE_CASCADES_FREE
    base = list(table.get(role, table["story_writer"]))
    if role == "story_writer":
        override = os.getenv("GEMINI_STORY_PRIMARY", "").strip()
        if override and not override.startswith(("gemini-2.5", "gemini-2.0", "gemini-1.5", "gemini-4-argon")):
            if override in base:
                base.remove(override)
            base.insert(0, override)
    return base


def get_thinking_level(model_name: str, role: str = "", thinking_override: Optional[str] = None) -> Optional[str]:
    """`minimal` is ONLY valid on gemini-3.5-flash-lite; Gemini 4 defaults to `medium` (or explicit override) for speed."""
    low = (model_name or "").lower()
    if low.startswith("gemini-4"):
        if thinking_override in ("low", "medium", "high"):
            return thinking_override
        return "medium"
    if "3.5-flash-lite" in low:
        return "minimal"
    return None


def _strip_json_fences(raw: str) -> str:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    return txt


def _simplify_schema(node: Any, is_properties_map: bool = False) -> Any:
    constraint_keys = {
        "maxLength", "minLength", "minimum", "maximum",
        "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems", "discriminator",
    }
    if isinstance(node, dict):
        if is_properties_map:
            return {k: _simplify_schema(v, False) for k, v in node.items()}
        return {
            k: _simplify_schema(v, k == "properties")
            for k, v in node.items()
            if k not in constraint_keys
        }
    if isinstance(node, list):
        return [_simplify_schema(item, False) for item in node]
    return node


def _strips_sampling_params(model_name: str) -> bool:
    """Google deprecated temperature/top_p/top_k starting with Gemini 3.6 Flash and Gemini 4."""
    low = (model_name or "").lower()
    if low.startswith("gemini-4"):
        return True
    return any(low.startswith(p) for p in ("gemini-3.6", "gemini-3.7", "gemini-3.8", "gemini-3.9", "gemini-3-flash"))


def _extract_http_code(exc: Exception) -> Optional[int]:
    raw = getattr(exc, "status_code", None)
    if raw is None:
        raw = getattr(exc, "code", None)
    if raw is None:
        resp = getattr(exc, "response", None)
        if resp is not None:
            raw = getattr(resp, "status_code", None)
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def _extract_retry_after_sec(exc: Exception, cap_sec: float = 30.0) -> Optional[float]:
    headers = getattr(exc, "headers", None)
    if not headers:
        resp = getattr(exc, "response", None)
        headers = getattr(resp, "headers", None) if resp is not None else None
    if not headers or not hasattr(headers, "items"):
        return None
    val = None
    for k, v in headers.items():
        if str(k).lower() == "retry-after":
            val = str(v).strip()
            break
    if not val:
        return None
    try:
        return max(0.0, min(cap_sec, float(val)))
    except ValueError:
        pass
    try:
        from datetime import datetime, timezone
        from email.utils import parsedate_to_datetime

        dt = parsedate_to_datetime(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(cap_sec, delta))
    except Exception:
        return None


def _classify_error_reason(exc: Exception) -> str:
    code = _extract_http_code(exc)
    if code == 401:
        return "401_unauthenticated"
    if code == 400:
        return "400_bad_request"
    if code == 403:
        return "403_permission_denied"
    if code == 404:
        return "404_not_found"
    if code == 429:
        return "429_rate_or_quota"
    if code == 503:
        return "503_transient"
    if code in (500, 502, 504):
        return "500_transient"
    if isinstance(exc, TimeoutError):
        return "timeout"

    low = str(exc).lower()
    if (
        re.search(r"\b401\b", low)
        or "unauthenticated" in low
        or "invalid api key" in low
        or "api key not valid" in low
        or "invalid_api_key" in low
    ):
        return "401_unauthenticated"
    if re.search(r"\b400\b", low) or "invalid_argument" in low or "not supported" in low:
        return "400_bad_request"
    if re.search(r"\b403\b", low) or "permission_denied" in low:
        return "403_permission_denied"
    if re.search(r"\b404\b", low) or "not_found" in low:
        return "404_not_found"
    if (
        re.search(r"\b429\b", low)
        or "resource_exhausted" in low
        or "quota" in low
        or "rate limit" in low
        or "rate_limit" in low
        or "too many requests" in low
    ):
        return "429_rate_or_quota"
    if "timed out" in low or "timeout" in low or "deadline exceeded" in low:
        return "timeout"
    if re.search(r"\b503\b", low) or "unavailable" in low or "high demand" in low:
        return "503_transient"
    if re.search(r"\b50[024]\b", low) or "internal" in low:
        return "500_transient"
    return f"error_{type(exc).__name__}"


def summarize_failure_breakdown(errors: List[str]) -> Dict[str, int]:
    """Return structured counts across 429, 503, timeout, validation, and other."""
    counts: Dict[str, int] = {"429": 0, "503": 0, "timeout": 0, "validation": 0, "other": 0}
    for entry in errors or []:
        low = str(entry).lower()
        if "validationerror" in low or "validation_error" in low:
            counts["validation"] += 1
        elif "timeout" in low or "timed out" in low or "deadline exceeded" in low:
            counts["timeout"] += 1
        elif "429_rate_or_quota" in low or "429" in low or "quota" in low or "resource_exhausted" in low or "rate limit" in low:
            counts["429"] += 1
        elif "503_transient" in low or "503" in low or "unavailable" in low or "high demand" in low:
            counts["503"] += 1
        else:
            counts["other"] += 1
    return counts


def _record_success(model: str, primary: str) -> None:
    with _STATE_LOCK:
        if not _TELEMETRY["primary_model"]:
            _TELEMETRY["primary_model"] = primary
        if model not in _TELEMETRY["models_used"]:
            _TELEMETRY["models_used"].append(model)


def record_fallback_event(from_model: str, to_model: str, reason: str, scene: Optional[str] = None) -> None:
    ev: Dict[str, Any] = {
        "from": from_model,
        "to": to_model,
        "reason": reason,
    }
    if scene:
        ev["scene"] = scene
    with _STATE_LOCK:
        _TELEMETRY["fallback_events"].append(ev)


def _record_fallback(from_model: str, to_model: str, reason: str) -> None:
    record_fallback_event(from_model, to_model, reason)


def _call_groq_backup(
    system_instruction: str,
    user_input: str,
    schema_cls: Optional[Type[T]] = None,
    timeout_sec: float = 28.0,
) -> Optional[Any]:
    """Optional zero-cost text fallback to Groq llama-3.3-70b-versatile when GROQ_API_KEY is set."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_key:
        return None
    import requests

    sys_msg = system_instruction
    payload: Dict[str, Any] = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_input},
        ],
    }
    if schema_cls is not None:
        schema_json = json.dumps(schema_cls.model_json_schema())
        payload["messages"][0]["content"] = (
            f"{sys_msg}\n\nReturn ONLY valid JSON matching this JSON schema:\n{schema_json}"
        )
        payload["response_format"] = {"type": "json_object"}

    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=max(10.0, float(timeout_sec)),
    )
    resp.raise_for_status()
    data = resp.json()
    raw_text = _strip_json_fences(data["choices"][0]["message"]["content"])
    if schema_cls is not None:
        return schema_cls.model_validate_json(raw_text)
    return raw_text


def call_with_fallback(
    role: str,
    system_instruction: str,
    user_input: str,
    schema_cls: Optional[Type[T]] = None,
    client: Any = None,
    timeout_sec: float = 28.0,
    use_google_search: bool = False,
    sampling_params: Optional[Dict[str, Any]] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
    thinking_level: Optional[str] = None,
) -> Any:
    """
    Execute a Gemini API call using role-based multi-pool cascade with up to 3 jittered backoff rounds
    for 503/500/429 transient errors, plus optional GROQ_API_KEY backup for text roles.
    """
    from worker.config import get_genai_client

    active_client = client or get_genai_client()
    cascade = get_role_cascade(role)
    primary = cascade[0]

    try:
        max_rounds = max(1, int(os.getenv("LLM_MAX_503_ROUNDS", str(MAX_503_ROUNDS))))
    except Exception:
        max_rounds = MAX_503_ROUNDS
    try:
        backoff_scale = max(0.0, float(os.getenv("LLM_BACKOFF_SCALE", "1.0")))
    except Exception:
        backoff_scale = 1.0

    def _sleep(sec: float) -> None:
        scaled = max(0.0, sec * backoff_scale)
        if sleep_fn is not None:
            sleep_fn(scaled)
        elif scaled > 0:
            time.sleep(scaled)

    schema_dict = schema_cls.model_json_schema() if schema_cls else None
    gemini_schema = _simplify_schema(schema_dict) if schema_dict else None
    errors: List[str] = []
    _TRANSIENT_REASONS = {"503_transient", "500_transient", "429_rate_or_quota"}
    _FAST_FAIL_REASONS = ("401_unauthenticated",)
    _NON_FALLBACK_INTER_REASONS = (
        "401_unauthenticated",
        "403_permission_denied",
        "404_not_found",
        "429_rate_or_quota",
        "503_transient",
        "500_transient",
        "timeout",
    )
    last_tried_model = primary
    auth_failed = False

    def _build_http_options(types_mod: Any) -> Any:
        if hasattr(types_mod, "HttpOptions"):
            try:
                return types_mod.HttpOptions(timeout=int(max(1.0, float(timeout_sec)) * 1000))
            except Exception:
                return None
        return None

    for round_idx in range(max_rounds):
        now = time.monotonic()
        with _STATE_LOCK:
            available: List[str] = []
            cooling_notes: List[str] = []
            for m in cascade:
                if m in _UNAVAILABLE_MODELS:
                    continue
                until = _COOLDOWN_MODELS.get(m, 0.0)
                if until > now:
                    c_reason = _COOLDOWN_REASONS.get(m, "transient")
                    cooling_notes.append(f"{m}: {c_reason} (cooldown {int(max(1.0, until - now))}s)")
                    continue
                available.append(m)
        if not available:
            if cooling_notes:
                errors.extend(cooling_notes)
                print(f"[LLMRouter:{role}] All models in active cooldown; failing fast ({'; '.join(cooling_notes[-3:])}).")
            break

        round_reasons: List[str] = []
        round_retry_after: Optional[float] = None

        for idx, model in enumerate(available):
            last_tried_model = model
            next_model = available[idx + 1] if idx + 1 < len(available) else "none"
            try:
                raw_text = ""
                if use_google_search:
                    from google.genai import types

                    gs_cfg: Dict[str, Any] = {
                        "tools": [types.Tool(google_search=types.GoogleSearch())],
                    }
                    http_opts = _build_http_options(types)
                    if http_opts is not None:
                        gs_cfg["http_options"] = http_opts
                    resp = active_client.models.generate_content(
                        model=model,
                        contents=f"{system_instruction}\n\n{user_input}",
                        config=types.GenerateContentConfig(**gs_cfg),
                    )
                    with _STATE_LOCK:
                        _CONSECUTIVE_TRANSIENT_FAILS.pop(model, None)
                        _COOLDOWN_MODELS.pop(model, None)
                        _COOLDOWN_REASONS.pop(model, None)
                    _record_success(model, primary)
                    return resp

                # Prepare optional sampling params, stripping temperature/top_p/top_k on Gemini 3.6+ and Gemini 4
                filtered_sampling: Dict[str, Any] = {}
                if sampling_params and not _strips_sampling_params(model):
                    for k in ("temperature", "top_p", "top_k"):
                        if k in sampling_params and sampling_params[k] is not None:
                            filtered_sampling[k] = sampling_params[k]

                # Try Interactions API first
                saved_thinking_cfg: Any = None
                try:
                    kwargs: Dict[str, Any] = {
                        "model": model,
                        "system_instruction": system_instruction,
                        "input": user_input,
                        "timeout": timeout_sec,
                    }
                    if gemini_schema is not None:
                        kwargs["response_format"] = gemini_schema
                    if filtered_sampling:
                        kwargs.update(filtered_sampling)
                    interaction = active_client.interactions.create(**kwargs)
                    raw_text = _strip_json_fences(getattr(interaction, "output_text", "") or "")
                except Exception as inter_exc:
                    reason = _classify_error_reason(inter_exc)
                    if reason in _NON_FALLBACK_INTER_REASONS:
                        raise inter_exc
                    # Interactions unavailable -> standard generate_content
                    from google.genai import types

                    cfg_kwargs: Dict[str, Any] = {}
                    if schema_cls is not None:
                        cfg_kwargs["response_mime_type"] = "application/json"
                        cfg_kwargs["response_schema"] = schema_cls
                    if filtered_sampling:
                        cfg_kwargs.update(filtered_sampling)
                    think_lvl = get_thinking_level(model, role=role, thinking_override=thinking_level)
                    if think_lvl and hasattr(types, "ThinkingConfig"):
                        try:
                            saved_thinking_cfg = types.ThinkingConfig(thinking_level=think_lvl)
                            cfg_kwargs["thinking_config"] = saved_thinking_cfg
                        except Exception:
                            pass
                    http_opts = _build_http_options(types)
                    if http_opts is not None:
                        cfg_kwargs["http_options"] = http_opts
                    resp = active_client.models.generate_content(
                        model=model,
                        contents=f"{system_instruction}\n\n{user_input}",
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    raw_text = _strip_json_fences(getattr(resp, "text", "") or "")

                with _STATE_LOCK:
                    _CONSECUTIVE_TRANSIENT_FAILS.pop(model, None)
                    _COOLDOWN_MODELS.pop(model, None)
                    _COOLDOWN_REASONS.pop(model, None)
                _record_success(model, primary)
                if schema_cls is not None:
                    try:
                        return schema_cls.model_validate_json(raw_text)
                    except ValidationError as first_val_err:
                        # 1 compact schema-correction retry on the same healthy model before failing over.
                        fix_prompt = (
                            f"{user_input}\n\n"
                            "Your previous JSON failed strict schema validation. "
                            "Return ONLY corrected JSON matching the schema with zero extra prose.\n"
                            f"Validation error:\n{str(first_val_err)[:400]}"
                        )
                        print(f"[LLMRouter:{role}] {model} returned invalid schema; running 1 compact correction retry.")
                        try:
                            retry_raw = ""
                            try:
                                r_kwargs: Dict[str, Any] = {
                                    "model": model,
                                    "system_instruction": system_instruction,
                                    "input": fix_prompt,
                                    "timeout": timeout_sec,
                                }
                                if gemini_schema is not None:
                                    r_kwargs["response_format"] = gemini_schema
                                if filtered_sampling:
                                    r_kwargs.update(filtered_sampling)
                                retry_inter = active_client.interactions.create(**r_kwargs)
                                retry_raw = _strip_json_fences(getattr(retry_inter, "output_text", "") or "")
                            except Exception as retry_inter_exc:
                                r_reason = _classify_error_reason(retry_inter_exc)
                                if r_reason in _NON_FALLBACK_INTER_REASONS:
                                    raise retry_inter_exc
                                from google.genai import types
                                r_cfg: Dict[str, Any] = {
                                    "response_mime_type": "application/json",
                                    "response_schema": schema_cls,
                                }
                                if filtered_sampling:
                                    r_cfg.update(filtered_sampling)
                                if saved_thinking_cfg is not None:
                                    r_cfg["thinking_config"] = saved_thinking_cfg
                                else:
                                    think_lvl = get_thinking_level(model, role=role, thinking_override=thinking_level)
                                    if think_lvl and hasattr(types, "ThinkingConfig"):
                                        try:
                                            r_cfg["thinking_config"] = types.ThinkingConfig(thinking_level=think_lvl)
                                        except Exception:
                                            pass
                                http_opts = _build_http_options(types)
                                if http_opts is not None:
                                    r_cfg["http_options"] = http_opts
                                retry_resp = active_client.models.generate_content(
                                    model=model,
                                    contents=f"{system_instruction}\n\n{fix_prompt}",
                                    config=types.GenerateContentConfig(**r_cfg),
                                )
                                retry_raw = _strip_json_fences(getattr(retry_resp, "text", "") or "")
                            validated = schema_cls.model_validate_json(retry_raw)
                            _record_success(model, primary)
                            return validated
                        except ValidationError:
                            raise
                return raw_text

            except ValidationError as val_err:
                errors.append(f"{model}: ValidationError {str(val_err)[:120]}")
                round_reasons.append("validation_error")
                _record_fallback(model, next_model, "validation_error")
                continue
            except Exception as exc:
                reason = _classify_error_reason(exc)
                errors.append(f"{model}: {reason} ({str(exc)[:100]})")
                round_reasons.append(reason)
                if reason in _FAST_FAIL_REASONS:
                    auth_failed = True
                    _record_fallback(model, "none", reason)
                    print(f"[LLMRouter:{role}] {model} hit {reason}; failing fast without exhausting cascade.")
                    break
                retry_after = _extract_retry_after_sec(exc, cap_sec=30.0) if reason in ("429_rate_or_quota", "503_transient") else None
                if retry_after is not None:
                    round_retry_after = retry_after if round_retry_after is None else max(round_retry_after, retry_after)
                with _STATE_LOCK:
                    if reason in ("403_permission_denied", "404_not_found"):
                        _UNAVAILABLE_MODELS.add(model)
                    elif reason in ("503_transient", "500_transient", "429_rate_or_quota", "timeout"):
                        cnt = _CONSECUTIVE_TRANSIENT_FAILS.get(model, 0) + 1
                        _CONSECUTIVE_TRANSIENT_FAILS[model] = cnt
                        if cnt >= TRANSIENT_CIRCUIT_THRESHOLD:
                            _COOLDOWN_MODELS[model] = time.monotonic() + TRANSIENT_COOLDOWN_SEC
                            _COOLDOWN_REASONS[model] = reason
                            print(f"[LLMRouter:{role}] Circuit breaker: {model} hit {cnt}x {reason}; cooling down {int(TRANSIENT_COOLDOWN_SEC)}s.")
                _record_fallback(model, next_model, reason)
                print(f"[LLMRouter:{role}] {model} -> {next_model} ({reason})")
                if idx + 1 < len(available):
                    if retry_after is not None:
                        _sleep(retry_after)
                    elif reason == "503_transient":
                        _sleep(random.uniform(0.8, 1.8))
                continue

        if auth_failed:
            break
        # Fail fast if every attempted model hit 429 quota/rate exhaustion or all models are now cooling down
        if round_reasons and all(r == "429_rate_or_quota" for r in round_reasons) and round_retry_after is None:
            break
        now_after = time.monotonic()
        with _STATE_LOCK:
            still_ready = any(
                m not in _UNAVAILABLE_MODELS and _COOLDOWN_MODELS.get(m, 0.0) <= now_after
                for m in cascade
            )
        # Retry another round only if all failures in this round were transient (503/500/429) and healthy models remain
        if still_ready and round_idx < max_rounds - 1 and round_reasons and all(r in _TRANSIENT_REASONS for r in round_reasons):
            if round_retry_after is not None:
                wait_sec = min(30.0, round_retry_after)
            else:
                wait_sec = random.uniform(6.0, 10.0) if round_idx == 0 else random.uniform(16.0, 24.0)
            print(f"[LLMRouter:{role}] All models hit transient capacity; backoff round {round_idx + 2}/{max_rounds} in {wait_sec * backoff_scale:.1f}s...")
            _sleep(wait_sec)
            continue
        break

    if auth_failed:
        detail = " | ".join(errors[-2:])
        raise RuntimeError(
            f"Gemini authentication failed (401_unauthenticated). Check GEMINI_API_KEY configuration. "
            f"Role '{role}': {detail}"
        )

    # Optional zero-cost text backup via GROQ_API_KEY
    if not use_google_search and role in ("story_writer", "fast_utility", "motion_coder") and os.getenv("GROQ_API_KEY", "").strip():
        try:
            groq_res = _call_groq_backup(system_instruction, user_input, schema_cls=schema_cls, timeout_sec=timeout_sec)
            if groq_res is not None:
                _record_fallback(last_tried_model, "groq:llama-3.3-70b-versatile", "all_gemini_exhausted")
                _record_success("groq:llama-3.3-70b-versatile", primary)
                print(f"[LLMRouter:{role}] Gemini exhausted -> groq:llama-3.3-70b-versatile")
                return groq_res
        except Exception as groq_exc:
            errors.append(f"groq:llama-3.3-70b-versatile: {str(groq_exc)[:100]}")

    detail = " | ".join(errors[-4:])
    counts = summarize_failure_breakdown(errors)
    breakdown = ", ".join(f"{k}={v}" for k, v in counts.items() if v > 0) or "none"
    total_nonzero = {k: v for k, v in counts.items() if v > 0}
    if total_nonzero and set(total_nonzero.keys()) == {"429"}:
        raise RuntimeError(
            "Gemini quota is used up. Wait for the quota to reset or raise the Gemini quota, "
            f"then retry this job. All models failed for role '{role}' [{breakdown}]: {detail}"
        )
    if total_nonzero and set(total_nonzero.keys()) == {"503"}:
        raise RuntimeError(
            "Gemini is temporarily overloaded after bounded retries. Wait a few minutes, "
            f"then retry this job. All models failed for role '{role}' [{breakdown}]: {detail}"
        )
    raise RuntimeError(
        f"All models failed for role '{role}' [{breakdown}]: {detail}"
    )


def generate_image_with_fallback(
    prompt: str,
    out_path: Path,
    aspect_ratio: str = "9:16",
    client: Any = None,
) -> Optional[Dict[str, Any]]:
    """
    Generate bespoke editorial image via Nano Banana 3 -> 2.1 -> 3.1-flash-image cascade.
    Returns {"path": str(out_path), "model": model} or None if all models fail/quota-blocked.
    """
    from worker.config import get_genai_client

    active_client = client or get_genai_client()
    cascade = get_role_cascade("image_gen")
    if not cascade:
        return None
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    now = time.monotonic()

    for idx, model in enumerate(cascade):
        if model in _UNAVAILABLE_MODELS or _COOLDOWN_MODELS.get(model, 0.0) > now:
            continue
        next_model = cascade[idx + 1] if idx + 1 < len(cascade) else "none"
        try:
            from google.genai import types

            resp = active_client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                ) if hasattr(types, "ImageConfig") else types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )
            img_bytes: Optional[bytes] = None
            for cand in (getattr(resp, "candidates", None) or []):
                for part in (getattr(getattr(cand, "content", None), "parts", None) or []):
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        img_bytes = inline.data
                        break
                if img_bytes:
                    break
            if img_bytes and len(img_bytes) > 5_000:
                out_path.write_bytes(img_bytes)
                _record_success(model, cascade[0])
                return {"path": str(out_path), "model": model}
        except Exception as exc:
            reason = _classify_error_reason(exc)
            if reason in ("403_permission_denied", "404_not_found"):
                _UNAVAILABLE_MODELS.add(model)
            elif reason == "429_rate_or_quota":
                _COOLDOWN_MODELS[model] = time.monotonic() + 60.0
            _record_fallback(model, next_model, reason)
            print(f"[LLMRouter:image_gen] {model} -> {next_model} ({reason})")
            continue
    return None
