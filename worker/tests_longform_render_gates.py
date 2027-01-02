"""Regression tests for the long-form prepare/QA gates that blocked end-to-end renders."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))

from worker.longform_progression import (
    chunks_for_scenes,
    is_unitless_metric_label,
    pick_metric_aware_focus,
    sanitize_scene_focus_words,
)
from worker.longform_semantic import Finding, Review, repair_reviewed_narration


def _install_director_stub() -> None:
    """Keep CI able to patch the fact-check helper without importing the full director stack."""
    import types

    if "worker.longform_director" in sys.modules:
        return
    try:
        import worker.longform_director  # noqa: F401
    except Exception:
        stub = types.ModuleType("worker.longform_director")
        stub._call_llm_with_retry = lambda *a, **k: None
        sys.modules["worker.longform_director"] = stub


class FocusWordMetricTests(unittest.TestCase):
    def test_bare_spoken_numbers_are_unitless(self):
        self.assertTrue(is_unitless_metric_label("forty-eight"))
        self.assertTrue(is_unitless_metric_label("two-hundred-fifty-six"))
        self.assertFalse(is_unitless_metric_label("forty-eight gigabytes"))
        self.assertFalse(is_unitless_metric_label(">= 48 GiB 256,000"))

    def test_picker_keeps_units_with_spoken_numbers(self):
        tokens = ["forty-eight", "gigabytes", "hit", "two-hundred-fifty-six", "thousand", "tokens"]
        first = pick_metric_aware_focus(tokens, [], [])
        second = pick_metric_aware_focus(tokens, [first], [])
        self.assertIn("gigabyte", first.lower() + second.lower())
        self.assertFalse(is_unitless_metric_label(first))
        self.assertNotEqual(first, "forty-eight")
        self.assertNotEqual(second, "tokens")

    def test_sanitize_replaces_panel4_fragments_with_row_metrics(self):
        scene = {
            "spoken_text": "forty-eight gigabytes hit two-hundred-fifty-six thousand tokens.",
            "focusWords": ["forty-eight", "two-hundred-fifty-six", "tokens"],
            "micro_beats": [{}, {}, {}],
            "rows": [
                {"label": "Base Tier", "left_val": "< 24 GiB", "right_val": "4,000"},
                {"label": "Mid Tier", "left_val": "24-48 GiB", "right_val": "32,000"},
                {"label": "High Tier", "left_val": ">= 48 GiB", "right_val": "256,000"},
            ],
        }
        self.assertTrue(sanitize_scene_focus_words(scene))
        self.assertEqual(
            scene["focusWords"],
            [
                "forty-eight gigabytes",
                "two-hundred-fifty-six thousand tokens",
                "two-hundred-fifty-six thousand tokens",
            ],
        )
        self.assertTrue(all(not is_unitless_metric_label(label) for label in scene["focusWords"]))
        self.assertNotIn("tokens", scene["focusWords"])

    def test_changed_scenes_map_to_overlapping_chunks(self):
        props = {
            "durationInFrames": 120,
            "transition_windows": [],
            "scenes": [
                {"startFrame": 0, "durationInFrames": 60},
                {"startFrame": 60, "durationInFrames": 60},
            ],
        }
        self.assertEqual(chunks_for_scenes(props, [1], 2), [1])


class FactRepairLastResortTests(unittest.TestCase):
    def test_unresolved_critical_beat_is_grounded_from_source_when_rewrite_stalls(self):
        source = (
            "Ollama offloads layers to the CPU when the selected context length does not fit in VRAM. "
            "Keep the model on GPU by lowering context or using a smaller model."
        )
        story = {
            "chapters": [
                {
                    "chapter_title": "Offload",
                    "beats": [
                        {
                            "headline": "CPU offload",
                            "spoken_text": "A larger context makes CPU offloading inevitable on most consumer-grade chips.",
                        },
                        {
                            "headline": "Stay on GPU",
                            "spoken_text": "Keep the model on GPU by lowering context or using a smaller model.",
                        },
                    ],
                }
            ]
        }
        reviews = [
            Review(issues=[Finding(beat=0, severity="critical", problem="CPU offloading inevitable contradicts the documentation.")]),
            Review(issues=[Finding(beat=0, severity="critical", problem="CPU offloading inevitable contradicts the documentation.")]),
            Review(issues=[Finding(beat=0, severity="critical", problem="CPU offloading inevitable contradicts the documentation.")]),
            Review(issues=[]),
        ]

        def fake_llm(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                return reviews.pop(0)
            if name == "BeatRewrites":
                return schema(rewrites=[{
                    "beat": 0,
                    "spoken_text": "A larger context makes CPU offloading inevitable on most consumer-grade chips.",
                }])
            raise AssertionError(name)

        _install_director_stub()
        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
            repair_reviewed_narration(story, source, rounds=2)
        spoken = story["chapters"][0]["beats"][0]["spoken_text"]
        self.assertIn("CPU", spoken)
        self.assertNotIn("inevitable", spoken.lower())
        self.assertFalse(reviews)


if __name__ == "__main__":
    unittest.main()
