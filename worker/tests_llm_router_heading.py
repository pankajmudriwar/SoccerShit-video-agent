"""Regression tests for Heading/schema pre-validation clamping and shared LLMRouter cooldowns."""

from __future__ import annotations

import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from worker.llm_router import call_with_fallback, reset_router_state
from worker.longform_preflight import Heading, compact_word_boundary
from worker.longform_semantic import Detail, Visual

ROOT = Path(__file__).resolve().parent.parent


def _fake_config_modules() -> dict[str, object]:
    fake_cfg = types.ModuleType("worker.config")
    fake_cfg.get_genai_client = lambda: None  # type: ignore[attr-defined]
    fake_cfg.is_paid_gemini_enabled = lambda: False  # type: ignore[attr-defined]

    fake_types = types.ModuleType("google.genai.types")
    fake_types.GenerateContentConfig = lambda **kwargs: kwargs  # type: ignore[attr-defined]
    fake_genai = types.ModuleType("google.genai")
    fake_genai.types = fake_types  # type: ignore[attr-defined]
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai  # type: ignore[attr-defined]
    return {
        "worker.config": fake_cfg,
        "google": fake_google,
        "google.genai": fake_genai,
        "google.genai.types": fake_types,
    }


class HeadingClampAndRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_router_state()

    def test_heading_60_char_compacts_cleanly_on_word_boundary(self) -> None:
        raw = "Local AI Context Window Growth Consumes GPU Memory Very Fast"
        self.assertEqual(len(raw), 60)
        parsed = Heading(text=raw)
        self.assertLessEqual(len(parsed.text), 43)
        self.assertLessEqual(len(parsed.text.encode("utf-16-le")), 86)
        self.assertTrue(raw.startswith(parsed.text), f"Expected clean prefix, got {parsed.text!r}")
        self.assertFalse(parsed.text.endswith((" ", "and", "with", "of", "the", "for", "to", "from")))

    def test_compact_word_boundary_strips_dangling_stopwords(self) -> None:
        out = compact_word_boundary("Memory Growth of Local AI Models Running With Long Contexts", 43)
        self.assertLessEqual(len(out), 43)
        self.assertNotIn(out.split()[-1].lower(), {"and", "with", "of", "the", "for", "to", "from"})

    def test_semantic_schemas_clamp_tight_fields_before_validation(self) -> None:
        detail = Detail(
            label="Very Long Technical Label For Runtime Layer",
            detail="Explains how KV cache allocation scales quickly across long prompts",
        )
        self.assertLessEqual(len(detail.label), 24)
        self.assertLessEqual(len(detail.detail), 42)
        visual = Visual(
            concept="KV Cache Memory Explosion Across Long Context Windows",
            objective="Explain how context length changes GPU memory consumption.",
            kind="takeaway",
            basis="illustration",
            quote="",
            rows=[
                detail,
                Detail(label="Context Window", detail="Controls total KV cache footprint"),
            ],
        )
        self.assertLessEqual(len(visual.concept), 46)

    def test_shared_503_cooldown_between_story_writer_and_motion_coder(self) -> None:
        calls: list[str] = []

        def fake_gen(**kwargs):
            model = kwargs["model"]
            calls.append(model)
            if model == "gemini-4-hydrogen":
                raise RuntimeError("503 UNAVAILABLE: high demand")
            resp = MagicMock()
            resp.text = "OK"
            return resp

        client = MagicMock()
        client.interactions.create.side_effect = AttributeError("interactions unsupported")
        client.models.generate_content.side_effect = fake_gen

        with patch.dict(sys.modules, _fake_config_modules()), patch.dict(
            os.environ, {"GEMINI_ENABLE_PAID_MODELS": "false", "LLM_MAX_503_ROUNDS": "3", "LLM_BACKOFF_SCALE": "0"}
        ):
            self.assertEqual(call_with_fallback("story_writer", "sys", "u1", client=client, sleep_fn=lambda _: None), "OK")
            self.assertEqual(call_with_fallback("story_writer", "sys", "u2", client=client, sleep_fn=lambda _: None), "OK")
            calls.clear()
            # motion_coder shares the exact same process-wide cooldown state by model name
            self.assertEqual(call_with_fallback("motion_coder", "sys", "u3", client=client, sleep_fn=lambda _: None), "OK")
            self.assertNotIn("gemini-4-hydrogen", calls)
            self.assertEqual(calls[0], "gemini-3.8-flash")

    def test_cooldown_not_bypassed_on_later_rounds(self) -> None:
        calls: list[str] = []

        def all_503(**kwargs):
            calls.append(kwargs["model"])
            raise RuntimeError("503 UNAVAILABLE: high demand")

        client = MagicMock()
        client.interactions.create.side_effect = AttributeError("interactions unsupported")
        client.models.generate_content.side_effect = all_503
        with patch.dict(sys.modules, _fake_config_modules()), patch.dict(
            os.environ, {"GEMINI_ENABLE_PAID_MODELS": "false", "LLM_MAX_503_ROUNDS": "3", "LLM_BACKOFF_SCALE": "0"}
        ):
            with self.assertRaisesRegex(RuntimeError, "temporarily overloaded"):
                call_with_fallback("story_writer", "sys", "u1", client=client, sleep_fn=lambda _: None)
            # Every model has hit >= 2 consecutive 503s after round 2 -> round 3 must NOT re-hit them
            first_call_hits = calls.count("gemini-4-hydrogen")
            self.assertLessEqual(first_call_hits, 2)
            calls.clear()
            with self.assertRaisesRegex(RuntimeError, "temporarily overloaded"):
                call_with_fallback("motion_coder", "sys", "u2", client=client, sleep_fn=lambda _: None)
            self.assertEqual(calls, [])

    def test_full_429_quota_exhaustion_fails_fast_without_backoff_sleeps(self) -> None:
        sleeps: list[float] = []
        calls: list[str] = []

        def quota_429(**kwargs):
            calls.append(kwargs["model"])
            err = RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
            err.status_code = 429
            raise err

        client = MagicMock()
        client.interactions.create.side_effect = AttributeError("interactions unsupported")
        client.models.generate_content.side_effect = quota_429

        with patch.dict(sys.modules, _fake_config_modules()), patch.dict(
            os.environ, {"GEMINI_ENABLE_PAID_MODELS": "false", "LLM_MAX_503_ROUNDS": "3", "LLM_BACKOFF_SCALE": "1.0"}
        ):
            with self.assertRaisesRegex(RuntimeError, "Gemini quota is used up"):
                call_with_fallback("story_writer", "sys", "u1", client=client, sleep_fn=sleeps.append)
        self.assertEqual(sleeps, [])
        # Should try each model at most once (no multi-round sleep loops)
        self.assertEqual(len(calls), len(set(calls)))

    def test_longform_director_retry_respects_attempts_and_quota_fail_fast(self) -> None:
        src = (ROOT / "worker" / "longform_director.py").read_text(encoding="utf-8")
        self.assertIn('if "gemini quota is used up" in low:', src)
        self.assertIn("if attempts >= 2 and budget < 3", src)
        self.assertIn('@field_validator("label", mode="before")', src)


if __name__ == "__main__":
    unittest.main()
