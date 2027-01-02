import unittest
from pathlib import Path

from worker.animation_style import (
    DEFAULT_STYLE,
    PALETTES,
    apply_cinematic_plan,
    build_short_props,
    choose_palette,
    evidence_noun_phrases,
    inspect_cinematic,
    keyword_caption_groups,
    label_problem,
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

    def test_short_labels_are_complete_whole_word_phrases(self):
        label = short_label("The sync protocol failed across the live service")
        self.assertGreaterEqual(len(label.split()), 2)
        self.assertLessEqual(len(label.split()), 4)
        self.assertLessEqual(len(label), 42)
        self.assertFalse(label_problem(label))
        self.assertNotIn("The", label.split()[:1])
        self.assertTrue(all(word.isalpha() or word[:1].isdigit() for word in label.split()))
        long = short_label("speculation confirmed primary immediately atomic transactions")
        self.assertLessEqual(len(long), 42)
        self.assertLessEqual(len(long.split()), 4)
        self.assertFalse(label_problem(long))
        self.assertNotIn("synchronizatio", long)

    def test_contractions_and_spoken_filler_are_stripped(self):
        first = short_label("failure. You'll see exactly how this systemic breakdown occurred.")
        second = short_label("nationwide We'll trace the exact mechanism")
        third = short_label("When player synchronization failed")
        self.assertEqual(first, "Systemic Failure")
        self.assertNotIn("ll", first.lower().split())
        self.assertNotIn("You", first.split())
        self.assertGreaterEqual(len(first.split()), 2)
        self.assertLessEqual(len(first.split()), 4)
        self.assertNotIn("ll", second.lower().split())
        self.assertNotIn("We", second.split())
        self.assertFalse(label_problem(second))
        self.assertNotIn("synchronizatio", third.split())
        self.assertIn("Synchronization", third)
        self.assertNotIn("When", third.split())
        self.assertFalse(label_problem(third))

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
        self.assertNotEqual(first["camera"], second["camera"])
        self.assertTrue(all(2 <= len(label.split()) <= 4 for label in first["labels"]))
        self.assertTrue(any(any(word.lower() in evidence.lower() for word in label.split()) for label in first["labels"]))
        self.assertFalse(any("ll" in label.lower().split() for label in first["labels"]))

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
        for scene in props["scenes"]:
            spec = scene["cinematic"]
            self.assertTrue(spec.get("entities"))
            self.assertEqual(spec.get("narration"), scene["spoken_text"])
            self.assertNotIn(spec["scene_type"], {
                "hardware_reveal", "exploded_device", "server_topology", "data_towers",
                "timeline_corridor", "concept_metaphor",
            })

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

    def test_longform_captions_become_short_keyword_phrases(self):
        groups = [
            {
                "start_sec": 0.1,
                "end_sec": 1.92,
                "words": [
                    {"w": "Six", "start": 0.1, "end": 0.4},
                    {"w": "hours", "start": 0.4, "end": 0.7},
                    {"w": "of", "start": 0.7, "end": 0.9},
                    {"w": "downtime", "start": 0.9, "end": 1.3},
                    {"w": "and", "start": 1.3, "end": 1.5},
                    {"w": "a", "start": 1.5, "end": 1.92},
                ],
            },
            {
                "start_sec": 6.07,
                "end_sec": 7.53,
                "words": [
                    {"w": "You'll", "start": 6.07, "end": 6.4},
                    {"w": "see", "start": 6.4, "end": 6.7},
                    {"w": "exactly", "start": 6.7, "end": 7.1},
                    {"w": "how", "start": 7.1, "end": 7.3},
                    {"w": "this", "start": 7.3, "end": 7.53},
                ],
            },
        ]
        rewritten = keyword_caption_groups(groups)
        first = " ".join(word["w"] for word in rewritten[0]["words"])
        second = " ".join(word["w"] for word in rewritten[1]["words"])
        self.assertEqual(first, "6 Hours Down")
        self.assertNotEqual(first, "Six hours downtime")
        self.assertNotIn("You'll", second)
        self.assertNotIn("ll", second.lower().split())
        self.assertNotEqual(second, "Signal Path")
        self.assertGreaterEqual(len(second.split()), 2)
        self.assertLessEqual(len(second.split()), 4)
        props = {
            "width": 1920,
            "height": 1080,
            "caption_groups": groups,
            "scenes": [
                {"headline": "Xbox outage", "spoken_text": "failure. You'll see exactly how this systemic breakdown occurred."},
                {"headline": "Nationwide", "spoken_text": "nationwide We'll trace exact"},
            ],
        }
        apply_cinematic_plan(props, evidence="Xbox Live sync protocol outage lasted 6 hours", seed_key="8458")
        report = inspect_cinematic(props)
        self.assertTrue(report["pass"], report["issues"])
        captions = [" ".join(word["w"] for word in group["words"]) for group in props["caption_groups"]]
        self.assertTrue(all(2 <= len(caption.split()) <= 4 for caption in captions))
        self.assertFalse(any(caption == "Signal Path" for caption in captions))
        self.assertFalse(any("You'll" in caption or "We'll" in caption for caption in captions))
        labels = [label for scene in props["scenes"] for label in scene["cinematic"]["labels"]]
        self.assertFalse(any("ll" in label.lower().split() for label in labels))
        self.assertTrue(all(2 <= len(label.split()) <= 4 for label in labels))

    def test_short_captions_stay_spoken_lines(self):
        props = build_short_props(
            {
                "title": "Xbox sync",
                "caption_groups": [{"start_sec": 0, "end_sec": 1.2, "words": [{"w": "You'll"}, {"w": "see"}, {"w": "the"}, {"w": "sync"}, {"w": "fail"}]}],
                "scenes": [{"headline": "Sync failed", "start_sec": 0, "end_sec": 2.4, "narration": "Xbox sync failed"}],
            },
            evidence="Xbox Live sync failed",
            seed_key="short-1",
        )
        spoken = " ".join(word["w"] for word in props["caption_groups"][0]["words"])
        self.assertEqual(spoken, "You'll see the sync fail")

    def test_filler_captions_use_the_scene_label_instead_of_signal_path(self):
        props = {
            "width": 1920,
            "height": 1080,
            "caption_groups": [
                {
                    "start_sec": 6.07,
                    "end_sec": 7.53,
                    "words": [
                        {"w": "You'll", "start": 6.07, "end": 6.4},
                        {"w": "see", "start": 6.4, "end": 6.7},
                        {"w": "exactly", "start": 6.7, "end": 7.1},
                        {"w": "how", "start": 7.1, "end": 7.3},
                        {"w": "this", "start": 7.3, "end": 7.53},
                    ],
                }
            ],
            "scenes": [
                {
                    "headline": "Xbox outage",
                    "spoken_text": "failure. You'll see exactly how this systemic breakdown occurred.",
                    "start_sec": 5.1,
                    "end_sec": 9.5,
                }
            ],
        }
        apply_cinematic_plan(
            props,
            evidence="Xbox Outage: 2nd Major Failure, 6 Hours, 1 Sync Error. A single sync error caused a systemic breakdown.",
            seed_key="8458",
        )
        caption = " ".join(word["w"] for word in props["caption_groups"][0]["words"])
        self.assertNotEqual(caption, "Signal Path")
        self.assertIn("Systemic", caption)
        self.assertFalse(label_problem(caption))
        self.assertTrue(inspect_cinematic(props)["pass"], inspect_cinematic(props)["issues"])

    def test_word_salad_labels_are_rejected_and_replaced(self):
        evidence = "Xbox Outage: 2nd Major Failure, 6 Hours, 1 Sync Error. A single sync error caused a systemic breakdown."
        self.assertTrue(label_problem("Six hours downtime single", evidence))
        self.assertTrue(label_problem("failure systemic breakdown occurred", evidence))
        first = evidence_noun_phrases(
            "Six hours of downtime and a single sync error triggered the second major Xbox",
            evidence,
        )
        second = evidence_noun_phrases(
            "failure. You'll see exactly how this systemic breakdown occurred.",
            evidence,
        )
        self.assertIn("6 Hours Down", first)
        self.assertIn("One Sync Error", first)
        self.assertNotIn("Six hours downtime single", first)
        self.assertNotIn("Six Hours", first)
        self.assertIn("Systemic Failure", second)
        self.assertNotIn("failure systemic breakdown occurred", second)
        for label in first + second:
            self.assertFalse(label_problem(label, evidence), label)
            self.assertGreaterEqual(len(label.split()), 2)
            self.assertLessEqual(len(label.split()), 4)
            self.assertFalse(label.split()[-1].lower() in {"single", "the", "of", "occurred"})

    def test_resume_reseals_the_current_remotion_lockfile(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8")
        resume = workflow.split("Restore Prepared Checkpoint when Resuming", 1)[1].split("Prepare Micro-Beats", 1)[0]
        stage = (Path(__file__).resolve().parents[1] / "remotion" / "src" / "cinematic" / "CinematicStage.tsx").read_text(encoding="utf-8")
        self.assertIn("slice(0, 2)", stage)
        self.assertIn('flexDirection: "column"', stage)
        self.assertIn('whiteSpace: "nowrap"', stage)
        self.assertIn("transitionOutFrames", stage)
        self.assertIn("height > width ? 188 : 148", stage)
        self.assertIn("entities", stage)
        models = (Path(__file__).resolve().parents[1] / "remotion" / "src" / "cinematic" / "models.tsx").read_text(encoding="utf-8")
        for name in ("ConsoleModel", "ServerRackModel", "PacketModel", "LockModel", "ValidatorGateModel", "ClockModel", "GlobeModel", "QueueModel", "TerminalModel"):
            self.assertIn(name, models)
        longform = (Path(__file__).resolve().parents[1] / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("CinematicCrossfade", longform)
        self.assertIn('props.animation_style === "3d_cinematic"', longform)
        stinger = (Path(__file__).resolve().parents[1] / "remotion" / "src" / "components" / "ActStinger.tsx").read_text(encoding="utf-8")
        self.assertIn("top: 78", stinger)
        self.assertIn("actsMeta", stinger)
        self.assertIn("transitionOutFrames={scene.transitionOutFrames ?? 0}", longform)
        schema = (Path(__file__).resolve().parents[1] / "remotion" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("labels: z.array(z.string().max(42)).max(3)", schema)
        self.assertIn("entities:", schema)
        self.assertIn("narration:", schema)
        self.assertNotIn("labels: z.array(z.string().max(28)).max(3)", schema)
        self.assertIn("cp remotion/package-lock.json longform_prep/package-lock.json", resume)
        self.assertLess(
            resume.index("cp remotion/package-lock.json longform_prep/package-lock.json"),
            resume.index("sha256sum package-lock.json props.json > render.sha256"),
        )


class GroundedSceneTests(unittest.TestCase):
    def test_script_lines_map_to_recognisable_actions(self):
        from worker.cinematic_scenes import plan_beat, relevance_problem

        cascade = plan_beat(text="A cascading failure locked out players", evidence="Xbox servers", start_sec=1, end_sec=5)
        clock = plan_beat(text="The outage lasted 6 hours", evidence="Xbox", start_sec=5, end_sec=9)
        reject = plan_beat(text="The validator rejects a bad write", evidence="Xbox", start_sec=9, end_sec=13)
        flood = plan_beat(text="Packets flood the server queue", evidence="Xbox", start_sec=13, end_sec=17)
        self.assertEqual(cascade["action"], "cascade")
        self.assertIn("server_rack", [item["kind"] for item in cascade["entities"]])
        self.assertEqual(clock["action"], "spin")
        self.assertIn("clock", [item["kind"] for item in clock["entities"]])
        self.assertIn("validator_gate", [item["kind"] for item in reject["entities"]])
        self.assertIn("packet", [item["kind"] for item in flood["entities"]])
        self.assertEqual(cascade["narration"], "A cascading failure locked out players")
        self.assertEqual(cascade["start_sec"], 1)
        self.assertFalse(relevance_problem(cascade, cascade["narration"], "Xbox servers"))

        from worker.animation_style import apply_cinematic_plan, inspect_cinematic
        split = {
            "width": 1920,
            "height": 1080,
            "scenes": [
                {"spoken_text": "Legacy architecture could", "start_sec": 0, "end_sec": 2},
                {"spoken_text": "not handle the rapid influx of simultaneous client validation packets.", "start_sec": 2, "end_sec": 6},
            ],
        }
        apply_cinematic_plan(split, evidence="Xbox servers rejected validation packets", seed_key="split")
        first = split["scenes"][0]["cinematic"]
        second = split["scenes"][1]["cinematic"]
        self.assertEqual(first["action"], second["action"])
        self.assertIn("packet", [item["kind"] for item in first["entities"]])
        self.assertIn("influx", first["claim"])
        self.assertTrue(inspect_cinematic(split)["pass"], inspect_cinematic(split)["issues"])

    def test_abstract_blocks_and_repeated_templates_fail_the_gate(self):
        from worker.cinematic_scenes import relevance_problem, variety_problems

        bad = {
            "scene_type": "data_towers",
            "action": "reveal",
            "entities": [],
            "narration": "The outage lasted 6 hours",
            "start_sec": 0,
            "end_sec": 4,
        }
        self.assertTrue(relevance_problem(bad, "The outage lasted 6 hours", "Xbox"))
        self.assertTrue(variety_problems(["spin:clock:console", "spin:clock:console"]))
        self.assertTrue(variety_problems(["a", "b", "a", "c", "a"]))

    def test_glitch_detector_flags_a_split_frame_and_a_black_void(self):
        from PIL import Image, ImageDraw
        from worker.cinematic_qa import glitch_issues

        split = Image.new("RGB", (320, 180), (20, 24, 40))
        draw = ImageDraw.Draw(split)
        draw.rectangle((160, 0, 319, 179), fill=(210, 210, 220))
        self.assertTrue(any("split" in issue for issue in glitch_issues(split)))

        void = Image.new("RGB", (320, 180), (70, 90, 120))
        draw = ImageDraw.Draw(void)
        draw.rectangle((0, 80, 319, 179), fill=(4, 4, 6))
        self.assertTrue(any("black" in issue for issue in glitch_issues(void)))

        clean = Image.new("RGB", (320, 180), (18, 28, 48))
        draw = ImageDraw.Draw(clean)
        draw.ellipse((110, 70, 210, 150), fill=(90, 140, 180))
        self.assertEqual(glitch_issues(clean), [])

        grey = Image.new("RGB", (320, 180), (18, 28, 48))
        draw = ImageDraw.Draw(grey)
        draw.rectangle((0, 90, 319, 179), fill=(150, 150, 152))
        self.assertTrue(any("grey" in issue for issue in glitch_issues(grey)))


if __name__ == "__main__":
    unittest.main()
