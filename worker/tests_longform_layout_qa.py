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
        self.assertNotIn("start_sec - 0.04", captions)
        self.assertIn("visibleUntil", captions)

    def test_caption_holds_until_the_next_line_starts(self):
        from worker.longform_layout_qa import caption_text_at
        props = {
            "caption_groups": [
                {"start_sec": 7.53, "end_sec": 9.07, "words": [{"w": "systemic"}, {"w": "breakdown"}, {"w": "occurred."}]},
                {"start_sec": 9.48, "end_sec": 11.53, "words": [{"w": "Behind"}, {"w": "the"}, {"w": "headlines,"}]},
            ]
        }
        self.assertEqual(caption_text_at(props, 9.458), "systemic breakdown occurred.")
        self.assertEqual(caption_text_at(props, 9.48), "Behind the headlines,")
        captions = (ROOT / "remotion" / "src" / "components" / "KaraokeCaptions.tsx").read_text(encoding="utf-8")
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
            self.assertLessEqual(len(row.detail.split()), 4)
        for row in visual.rows:
            self.assertFalse(row.detail.startswith("box "))
            self.assertFalse(row.label[:1].islower())

    def test_fallback_rows_keep_whole_words_from_a_story_title(self):
        scene = {
            "spoken_text": "Six hours of downtime and a single sync error triggered the second major Xbox",
            "headline": "Xbox Outage: 2Nd Major Failure",
        }
        source = (
            "Long-Form Story Title: Xbox Outage: 2nd Major Failure, 6 Hours, 1 Sync Error - shattered.io\n\n"
            "Format: systemic_shift_documentary (6 min)\n\n"
            "Paradox Hook: Everyone saw the headline about Xbox Outage: 2nd Major Failure, 6 Hours, 1 Sync Error - shattere, but the mechanism underneath works differently."
        )
        visual = fallback_grounded_visual(scene, source)
        blob = " ".join(f"{row.label} {row.detail}" for row in visual.rows)
        self.assertNotIn("m Story", blob)
        self.assertFalse(any(row.detail.startswith("box ") or row.label.startswith("box ") for row in visual.rows))
        self.assertTrue(any("Sync" in row.label or "Sync" in row.detail or "Hours" in row.detail for row in visual.rows))
        props = {
            "themePreset": "marine",
            "scenes": [_scene(
                spoken_text=scene["spoken_text"],
                headline=scene["headline"],
                visual={
                    "concept": visual.concept,
                    "objective": visual.objective,
                    "kind": "process",
                    "layout": "full",
                    "basis": "source",
                    "quote": visual.quote,
                    "rows": [
                        {"label": "Story", "detail": "m Story Title: Xbox Outage: 2nd Major Fail"},
                        {"label": "Xbox", "detail": "box Outage: 2nd Major Failure, 6 Hours, 1"},
                    ],
                },
            )],
            "caption_groups": [{"start_sec": 0.1, "end_sec": 1.2, "words": [{"w": "Six"}, {"w": "hours"}]}],
        }
        report = inspect_props(props)
        self.assertFalse(report["pass"])
        repaired = repair_props(props)
        repaired_blob = " ".join(
            f"{row['label']} {row['detail']}" for row in repaired["scenes"][0]["visual"]["rows"]
        )
        self.assertNotIn("m Story", repaired_blob)
        self.assertFalse(any(str(row["detail"]).startswith("box ") for row in repaired["scenes"][0]["visual"]["rows"]))
        self.assertTrue(inspect_props(repaired)["pass"])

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

    def test_metadata_labels_and_incomplete_details_are_repaired(self):
        props = {
            "themePreset": "marine",
            "scenes": [_scene(
                archetype="clash_scorecard",
                headline="Validation Logic Stack",
                spoken_text="critical sync paths. Use these layers to maintain stability.",
                visual={
                    "concept": "clash scorecard",
                    "objective": "Show the architecture layers",
                    "kind": "architecture",
                    "layout": "full",
                    "basis": "source",
                    "quote": "Long-Form Story Title: Xbox Outage: 2nd Major Failure, 6 Hours, 1 Sync Error",
                    "rows": [
                        {"label": "Long-Form", "detail": "critical sync paths identified"},
                        {"label": "Story", "detail": "Major Failure 6 Hours 1"},
                    ],
                },
            )],
            "caption_groups": [{"start_sec": 0.1, "end_sec": 1.2, "words": [{"w": "critical"}, {"w": "sync"}]}],
        }
        report = inspect_props(props)
        self.assertFalse(report["pass"])
        self.assertTrue(any("metadata label" in issue for issue in report["issues"]))
        self.assertTrue(any("incomplete" in issue for issue in report["issues"]))
        self.assertTrue(any("generic component" in issue for issue in report["issues"]))
        repaired = repair_props(props)
        blob = " ".join(
            f"{row['label']} {row['detail']}" for row in repaired["scenes"][0]["visual"]["rows"]
        )
        self.assertNotIn("Long-Form", blob)
        self.assertNotIn("Story", blob)
        self.assertEqual(repaired["scenes"][0]["visual"]["concept"], "Validation Logic Stack")
        self.assertTrue(inspect_props(repaired)["pass"])
        diagrams = (ROOT / "remotion" / "src" / "components" / "IsometricTechSvgs.tsx").read_text(encoding="utf-8")
        self.assertNotIn("…", diagrams)
        cards = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertNotIn('textOverflow: "ellipsis"', cards)

    def test_layout_repair_stages_clips_before_rerender(self):
        pipeline = (ROOT / "worker" / "longform_pipeline.py").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8")
        self.assertIn("def stage_prep_media", pipeline)
        self.assertLess(
            pipeline.index("stage_prep_media(prep_dir)"),
            pipeline.index('f"layout-repair-{chunk_index}.mp4"'),
        )
        stitch = workflow.split("stitch_and_upload:", 1)[1]
        self.assertIn("longform_prep/clips", stitch)
        self.assertLess(stitch.index("longform_prep/clips"), stitch.index("stitch-qa-upload"))

    def test_stale_chunks_require_renderer_revision(self):
        source = (ROOT / "worker" / "longform_recovery.py").read_text(encoding="utf-8")
        self.assertIn("renderer_revision", source)
        self.assertEqual(RENDERER_REVISION, "longform-visual-qa-10")
        self.assertIn('meta.get("renderer_revision") != RENDERER_REVISION', source)


if __name__ == "__main__":
    unittest.main()
