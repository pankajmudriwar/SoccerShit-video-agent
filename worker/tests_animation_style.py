import unittest
from pathlib import Path

from worker.animation_style import (
    DEFAULT_STYLE,
    PALETTES,
    apply_cinematic_plan,
    build_short_props,
    choose_palette,
    inspect_cinematic,
    normalize_style,
    plan_cinematic_scene,
    resolve_animation_style,
    short_label,
    _contrast,
)


class AnimationStyleTests(unittest.TestCase):
    def test_default_style_is_mixed(self):
        self.assertEqual(normalize_style(""), DEFAULT_STYLE)
        self.assertEqual(resolve_animation_style({}, {}), "mixed")
        self.assertEqual(resolve_animation_style({"animation_style": "3d_cinematic"}, {}), "3d_cinematic")
        self.assertEqual(normalize_style("nope"), "mixed")

    def test_short_labels_stay_within_three_words(self):
        label = short_label("The sync protocol failed across the live service")
        self.assertLessEqual(len(label.split()), 3)
        self.assertLessEqual(len(label), 28)
        self.assertNotIn("The", label.split()[:1])
        long = short_label("speculation confirmed primary immediately atomic transactions")
        self.assertLessEqual(len(long), 28)
        self.assertLessEqual(len(long.split()), 3)

    def test_planner_grounds_labels_and_varies_scene_types(self):
        evidence = "Xbox Live sync protocol failed for 6 hours after a server timeout."
        first = plan_cinematic_scene(index=0, text=evidence, evidence=evidence, seed_key="job-a")
        second = plan_cinematic_scene(
            index=1,
            text="Servers dropped the session",
            evidence=evidence,
            seed_key="job-a",
            recent_types=[first["scene_type"]],
            recent_cameras=[first["camera"]],
        )
        self.assertIn(first["scene_type"], {
            "hardware_reveal", "exploded_device", "server_topology", "data_towers",
            "timeline_corridor", "globe", "concept_metaphor",
        })
        self.assertNotEqual(first["camera"], second["camera"])
        self.assertTrue(all(len(label.split()) <= 3 for label in first["labels"]))
        self.assertTrue(any(term.lower() in evidence.lower() for term in first["labels"]))

    def test_palette_avoids_recent_video(self):
        first = choose_palette("video-1")
        second = choose_palette("video-1", recent_ids=[first["id"]])
        self.assertNotEqual(first["id"], second["id"])

    def test_cinematic_plan_covers_every_scene_and_passes_inspect(self):
        props = {
            "scenes": [
                {"headline": "Xbox outage", "spoken_text": "Xbox Live sync failed"},
                {"headline": "Six hours", "spoken_text": "The outage lasted 6 hours"},
            ]
        }
        apply_cinematic_plan(props, evidence="Xbox Live sync protocol outage lasted 6 hours", seed_key="8458")
        report = inspect_cinematic(props)
        self.assertTrue(report["pass"], report["issues"])
        self.assertEqual(props["animation_style"], "3d_cinematic")
        self.assertEqual(len(props["cinematic_fingerprint"]["scene_types"]), 2)

    def test_short_hook_pushes_in_the_opening(self):
        props = build_short_props(
            {"title": "Xbox sync", "scenes": [{"headline": "Sync failed", "start_sec": 0, "end_sec": 2.4, "narration": "Xbox sync failed"}]},
            evidence="Xbox Live sync failed",
            seed_key="short-1",
        )
        self.assertEqual(props["width"], 1080)
        self.assertEqual(props["height"], 1920)
        self.assertEqual(props["scenes"][0]["cinematic"]["camera"], "push")
        self.assertTrue(inspect_cinematic(props)["pass"])

    def test_palettes_keep_label_contrast(self):
        for palette in PALETTES:
            self.assertGreaterEqual(_contrast(palette["ink"], palette["plate"]), 4.5, palette["id"])

    def test_motion_graphics_is_an_explicit_style(self):
        self.assertEqual(normalize_style("motion_graphics"), "motion_graphics")
        self.assertEqual(resolve_animation_style({"storyboard_json": {"meta": {"animation_style": "motion_graphics"}}}, {}), "motion_graphics")

    def test_resume_reseals_the_current_remotion_lockfile(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8")
        resume = workflow.split("Restore Prepared Checkpoint when Resuming", 1)[1].split("Prepare Micro-Beats", 1)[0]
        self.assertIn("cp remotion/package-lock.json longform_prep/package-lock.json", resume)
        self.assertLess(
            resume.index("cp remotion/package-lock.json longform_prep/package-lock.json"),
            resume.index("sha256sum package-lock.json props.json > render.sha256"),
        )


if __name__ == "__main__":
    unittest.main()
