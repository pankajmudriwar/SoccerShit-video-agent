"""Regression tests for long-form progression, caption fit, and contrast."""

import unittest
from pathlib import Path

from worker.longform_layout_qa import (
    beat_progress_changes,
    contrast_ratio,
    inspect_props,
    repair_props,
    row_for_beat,
)
from worker.longform_recovery import RENDERER_REVISION
from worker.longform_semantic import fallback_grounded_visual

ROOT = Path(__file__).resolve().parents[1]


def _scene(**overrides):
    scene = {
        "startFrame": 0,
        "durationInFrames": 96,
        "transitionOutFrames": 8,
        "headline": "Sync failure",
        "spoken_text": "A single sync error triggered a six hour outage.",
        "micro_beats": [
            {"frame": 0, "target_index": 0},
            {"frame": 32, "target_index": 1},
            {"frame": 64, "target_index": 2},
        ],
        "visual": {
            "concept": "Sync failure",
            "kind": "process",
            "layout": "full",
            "basis": "source",
            "rows": [
                {"label": "Sync error", "detail": "One failed handshake"},
                {"label": "Outage", "detail": "Six hours down"},
            ],
        },
    }
    scene.update(overrides)
    return scene


class LongformLayoutQaTests(unittest.TestCase):
    def test_semantic_visual_wins_over_native_scene(self):
        source = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn('scene.visual?.layout !== "native"', source)
        self.assertIn("!semanticVisual", source)
        self.assertIn("beatFill", source)

    def test_each_beat_advances_the_sampled_row(self):
        scene = _scene()
        self.assertTrue(beat_progress_changes(scene))
        self.assertEqual(row_for_beat(0, 3, 2, 0.2), 0)
        self.assertEqual(row_for_beat(2, 3, 2, 0.9), 1)
        stalled = _scene(
            durationInFrames=12,
            transitionOutFrames=2,
            micro_beats=[{"frame": 10, "target_index": 0}],
        )
        self.assertFalse(beat_progress_changes(stalled))

    def test_caption_and_title_fit_inside_limits(self):
        props = {
            "themePreset": "paper",
            "scenes": [_scene()],
            "caption_groups": [{"words": [{"w": "Behind"}, {"w": "the"}, {"w": "headlines"}]}],
        }
        self.assertTrue(inspect_props(props)["pass"])
        props["scenes"][0]["visual"]["concept"] = "Google's 2027 Silicon Timeline and the next packaging generation"
        props["caption_groups"][0]["words"] = [{"w": f"word{i}"} for i in range(8)]
        report = inspect_props(props)
        self.assertFalse(report["pass"])
        repaired = repair_props(props)
        self.assertLessEqual(len(repaired["scenes"][0]["visual"]["concept"]), 46)
        self.assertLessEqual(len(repaired["caption_groups"][0]["words"]), 6)
        captions = (ROOT / "remotion" / "src" / "components" / "KaraokeCaptions.tsx").read_text(encoding="utf-8")
        self.assertIn("captionFontSize", captions)
        self.assertIn("SAFE_INSET", captions)
        self.assertIn("overflowWrap", captions)

    def test_contrast_meets_wcag_floor(self):
        self.assertGreaterEqual(contrast_ratio("#10213B", "#FFFFFF"), 4.5)
        self.assertGreaterEqual(contrast_ratio("#F8FAFC", "#102036"), 4.5)
        self.assertGreaterEqual(contrast_ratio("#FFFFFF", "#0F172A"), 4.5)
        self.assertLess(contrast_ratio("#A7BACD", "#FFFFFF"), 4.5)
        theme = (ROOT / "remotion" / "src" / "theme.ts").read_text(encoding="utf-8")
        self.assertIn("readableInk", theme)
        self.assertIn("4.5", theme)

    def test_fallback_process_visual_uses_short_labels(self):
        scene = {
            "spoken_text": "A single sync error triggered a six hour Xbox outage.",
            "headline": "Xbox outage",
        }
        source = "Reporting confirmed a single sync error triggered a six hour Xbox outage across regions."
        visual = fallback_grounded_visual(scene, source)
        self.assertEqual(visual.kind, "process")
        self.assertGreaterEqual(len(visual.rows), 2)
        for row in visual.rows:
            self.assertLessEqual(len(row.label), 24)
            self.assertLessEqual(len(row.detail), 42)
            self.assertLessEqual(len(row.detail.split()), 6)

    def test_cta_title_follows_spoken_takeaway(self):
        props = {
            "themePreset": "paper",
            "scenes": [_scene(
                archetype="animated_cta_card",
                headline="Timeline of the Six-Hour Halt",
                spoken_text="drift cascading into total service unavailability within minutes.",
                visual={
                    "concept": "Total service unavailability",
                    "kind": "takeaway",
                    "layout": "native",
                    "basis": "source",
                    "narration": "drift cascading into total service unavailability within minutes.",
                    "rows": [
                        {"label": "Cascade Effect", "detail": "Drift spreads across dependents"},
                        {"label": "Final Outcome", "detail": "Total service unavailability"},
                    ],
                },
            )],
            "caption_groups": [{"words": [{"w": "unavailability"}, {"w": "within"}, {"w": "minutes."}]}],
        }
        report = inspect_props(props)
        self.assertFalse(report["pass"])
        self.assertTrue(any("contradicts narration" in issue for issue in report["issues"]))
        repaired = repair_props(props)
        self.assertEqual(repaired["scenes"][0]["headline"], "Total service unavailability")
        self.assertTrue(inspect_props(repaired)["pass"])
        pro = (ROOT / "remotion" / "src" / "scenes" / "Pro.tsx").read_text(encoding="utf-8")
        self.assertIn("s.visual?.concept", pro)
        semantic = {
            "themePreset": "paper",
            "scenes": [_scene(headline="The Sync Failure Cascade")],
            "caption_groups": [{"words": [{"w": "Behind"}, {"w": "the"}, {"w": "headlines"}]}],
        }
        kept = repair_props(semantic)
        self.assertEqual(kept["scenes"][0]["headline"], "The Sync Failure Cascade")
        longform = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("!semanticVisual && Object.hasOwn(library, scene.archetype)", longform)

    def test_stale_chunks_require_renderer_revision(self):
        source = (ROOT / "worker" / "longform_recovery.py").read_text(encoding="utf-8")
        self.assertIn("renderer_revision", source)
        self.assertEqual(RENDERER_REVISION, "longform-visual-qa-2")
        self.assertIn('meta.get("renderer_revision") != RENDERER_REVISION', source)


if __name__ == "__main__":
    unittest.main()
