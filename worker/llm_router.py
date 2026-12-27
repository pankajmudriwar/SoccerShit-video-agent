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

_UNAVAILABLE_MODELS: Set[str] = set()
_COOLDOWN_MODELS: Dict[str, float] = {}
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
    _UNAVAILABLE_MODELS.clear()
    _COOLDOWN_MODELS.clear()
    _CONSECUTIVE_TRANSIENT_FAILS.clear()
    _TELEMETRY["primary_model"] = ""
    _TELEMETRY["models_used"] = []
    _TELEMETRY["fallback_events"] = []


def get_model_telemetry() -> Dict[str, Any]:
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


def _classify_error_reason(exc: Exception) -> str:
    code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    low = str(exc).lower()
    if code == 400 or "400" in low or "invalid_argument" in low or "not supported" in low:
        return "400_bad_request"
    if code == 403 or "403" in low or "permission_denied" in low:
        return "403_permission_denied"
    if code == 404 or "404" in low or "not_found" in low:
        return "404_not_found"
    if code == 429 or "429" in low or "resource_exhausted" in low or "quota" in low or "rate limit" in low or "rate_limit" in low or "too many requests" in low:
        return "429_rate_or_quota"
    if code == 503 or "503" in low or "unavailable" in low or "high demand" in low or "timeout" in low:
        return "503_transient"
    if code == 500 or "500" in low or "internal" in low:
        return "500_transient"
    return f"error_{type(exc).__name__}"


def _record_success(model: str, primary: str) -> None:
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
    hold_lite_for_strong: bool = False,
    strong_wait_budget_sec: Optional[float] = None,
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
    last_tried_model = primary
    try:
        wait_budget = float(
            strong_wait_budget_sec
            if strong_wait_budget_sec is not None
            else os.getenv("LLM_STRONG_WAIT_BUDGET_SEC", str(TRANSIENT_COOLDOWN_SEC))
        )
    except Exception:
        wait_budget = TRANSIENT_COOLDOWN_SEC
    waited_for_strong = 0.0

    def _is_lite(model_name: str) -> bool:
        return "lite" in (model_name or "").lower()

    def _strong_models() -> List[str]:
        return [m for m in cascade if not _is_lite(m) and m not in _UNAVAILABLE_MODELS]

    for round_idx in range(max_rounds):
        now = time.monotonic()
        if hold_lite_for_strong:
            strong = _strong_models()
            cooling = [m for m in strong if _COOLDOWN_MODELS.get(m, 0.0) > now]
            ready_strong = [m for m in strong if m not in cooling]
            if strong and not ready_strong and cooling and waited_for_strong < wait_budget:
                wake_at = min(_COOLDOWN_MODELS.get(m, now) for m in cooling)
                wait_sec = min(max(0.0, wake_at - now), wait_budget - waited_for_strong)
                if wait_sec > 0:
                    print(
                        f"[LLMRouter:{role}] Holding lite fallback while stronger models cool down; "
                        f"waiting {wait_sec:.1f}s."
                    )
                    _sleep(wait_sec)
                    waited_for_strong += wait_sec
                    now = time.monotonic()
                    for model_name in cooling:
                        if _COOLDOWN_MODELS.get(model_name, 0.0) <= now or waited_for_strong > 0:
                            _COOLDOWN_MODELS.pop(model_name, None)
                            _CONSECUTIVE_TRANSIENT_FAILS.pop(model_name, None)
        available: List[str] = []
        for m in cascade:
            if m in _UNAVAILABLE_MODELS:
                continue
            if round_idx == 0 and _COOLDOWN_MODELS.get(m, 0.0) > now:
                continue
            available.append(m)
        if hold_lite_for_strong:
            strong_available = [m for m in available if not _is_lite(m)]
            if strong_available:
                available = strong_available
            elif _strong_models() and waited_for_strong < wait_budget:
                # Strong models exist but are still cooling after the wait budget slice; retry them later.
                cooling_left = [
                    m for m in _strong_models() if _COOLDOWN_MODELS.get(m, 0.0) > time.monotonic()
                ]
                if cooling_left:
                    available = [m for m in cascade if m not in _UNAVAILABLE_MODELS and not _is_lite(m)] or available
        if not available:
            available = [m for m in cascade if m not in _UNAVAILABLE_MODELS] or list(cascade)

        round_reasons: List[str] = []

        for idx, model in enumerate(available):
            last_tried_model = model
            next_model = available[idx + 1] if idx + 1 < len(available) else "none"
            try:
                raw_text = ""
                if use_google_search:
                    from google.genai import types

                    resp = active_client.models.generate_content(
                        model=model,
                        contents=f"{system_instruction}\n\n{user_input}",
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                        ),
                    )
                    _CONSECUTIVE_TRANSIENT_FAILS.pop(model, None)
                    _COOLDOWN_MODELS.pop(model, None)
                    _record_success(model, primary)
                    return resp

                # Prepare optional sampling params, stripping temperature/top_p/top_k on Gemini 3.6+ and Gemini 4
                filtered_sampling: Dict[str, Any] = {}
                if sampling_params and not _strips_sampling_params(model):
                    for k in ("temperature", "top_p", "top_k"):
                        if k in sampling_params and sampling_params[k] is not None:
                            filtered_sampling[k] = sampling_params[k]

                # Try Interactions API first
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
                    if reason in ("403_permission_denied", "404_not_found", "429_rate_or_quota", "503_transient", "500_transient"):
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
                            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=think_lvl)
                        except Exception:
                            pass
                    resp = active_client.models.generate_content(
                        model=model,
                        contents=f"{system_instruction}\n\n{user_input}",
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    raw_text = _strip_json_fences(getattr(resp, "text", "") or "")

                _CONSECUTIVE_TRANSIENT_FAILS.pop(model, None)
                _COOLDOWN_MODELS.pop(model, None)
                _record_success(model, primary)
                if schema_cls is not None:
                    return schema_cls.model_validate_json(raw_text)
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
                if reason in ("403_permission_denied", "404_not_found"):
                    _UNAVAILABLE_MODELS.add(model)
                elif reason in ("503_transient", "429_rate_or_quota"):
                    cnt = _CONSECUTIVE_TRANSIENT_FAILS.get(model, 0) + 1
                    _CONSECUTIVE_TRANSIENT_FAILS[model] = cnt
                    if cnt >= TRANSIENT_CIRCUIT_THRESHOLD:
                        _COOLDOWN_MODELS[model] = time.monotonic() + TRANSIENT_COOLDOWN_SEC
                        print(f"[LLMRouter:{role}] Circuit breaker: {model} hit {cnt}x {reason}; cooling down {int(TRANSIENT_COOLDOWN_SEC)}s.")
                _record_fallback(model, next_model, reason)
                print(f"[LLMRouter:{role}] {model} -> {next_model} ({reason})")
                if reason == "503_transient" and idx + 1 < len(available):
                    _sleep(random.uniform(0.8, 1.8))
                continue

        # Retry another round only if all failures in this round were transient (503/500/429)
        if round_idx < max_rounds - 1 and round_reasons and all(r in _TRANSIENT_REASONS for r in round_reasons):
            wait_sec = random.uniform(6.0, 10.0) if round_idx == 0 else random.uniform(16.0, 24.0)
            print(f"[LLMRouter:{role}] All models hit transient capacity; backoff round {round_idx + 2}/{max_rounds} in {wait_sec * backoff_scale:.1f}s...")
            _sleep(wait_sec)
            continue
        break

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
    joined = " ".join(errors).lower()
    if "429" in joined or "quota" in joined or "resource_exhausted" in joined:
        raise RuntimeError(
            "Gemini quota is used up. Wait for the quota to reset or raise the Gemini quota, "
            f"then retry this job. All models failed for role '{role}': {detail}"
        )
    if "503" in joined or "unavailable" in joined or "high demand" in joined:
        raise RuntimeError(
            "Gemini is temporarily overloaded after bounded retries. Wait a few minutes, "
            f"then retry this job. All models failed for role '{role}': {detail}"
        )
    raise RuntimeError(f"All models failed for role '{role}': {detail}")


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
