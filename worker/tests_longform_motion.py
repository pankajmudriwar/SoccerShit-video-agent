import copy
import unittest
from PIL import Image, ImageDraw
from worker.longform_motion import analyse
from worker.longform_progression import (
    direct_scene,
    validate_scene,
    repair_plan,
    PURPOSE,
    GEOMETRY,
)
from worker.compile_micro_beats import compile_micro_beats


def frame(offset=0, width=15):
    im = Image.new("RGB", (640, 295), "#111927")
    draw = ImageDraw.Draw(im)
    draw.rectangle((50, 50, 120, 200), fill="white")
    draw.rectangle((350 + offset, 120, 350 + offset + width, 150), fill="white")
    return im


def props(arch="mechanism_flow", hold=0):
    scene = dict(
        archetype=arch,
        headline="Test",
        scene_index=0,
        startFrame=0,
        durationInFrames=96,
        transitionOutFrames=0,
        micro_beats=[],
        readingHoldFrames=hold,
    )
    direct_scene(scene, 24, [])
    return dict(
        scenes=[scene],
        caption_groups=[],
        durationInFrames=96,
        transition_windows=[],
        fps=24,
    )


class Motion(unittest.TestCase):
    def test_blank(self):
        self.assertFalse(analyse([Image.new("RGB", (640, 295), "white")] * 9)["pass"])

    def test_freeze(self):
        self.assertFalse(analyse([frame()] * 9)["pass"])

    def test_flash(self):
        for flash in [frame(70), Image.new("RGB", (640, 295), "white")]:
            self.assertFalse(analyse([frame()] * 4 + [flash] + [frame()] * 4)["pass"])

    def test_return(self):
        r = analyse([frame(x * 4) for x in [0, 1, 2, 3, 4, 3, 2, 1, 0]])
        self.assertTrue(r["pass"])
        self.assertEqual(r["min_delta"], 0)

    def test_transition_only(self):
        p = props()
        p["scenes"][0].update(durationInFrames=56, transitionOutFrames=8)
        p["scenes"].append(
            dict(
                p["scenes"][0],
                startFrame=48,
                durationInFrames=48,
                transitionOutFrames=0,
            )
        )
        self.assertFalse(
            analyse([frame()] * 8 + [frame(80)] + [frame(40)] * 7, p)["pass"]
        )

    def test_small_region(self):
        self.assertTrue(analyse([frame(k * 2) for k in range(9)])["pass"])

    def test_near_nominal(self):
        r = analyse([frame(k * 3, 18) for k in range(9)])
        self.assertAlmostEqual(r["min_delta"], 1.5, delta=0.11)
        self.assertTrue(r["pass"])

    def test_reading(self):
        p = props("evidence_press_card", 24)
        self.assertTrue(analyse([frame(min(i, 12) * 6) for i in range(16)], p)["pass"])
        self.assertFalse(analyse([frame(min(i, 4) * 6) for i in range(16)], p)["pass"])

    def test_missing_beat(self):
        p = props()
        images = [frame(i * 4) for i in range(16)]
        images[5:12] = [frame(20)] * 7
        report = analyse(images, p)
        self.assertFalse(report["pass"])
        self.assertTrue(any("target" in i for i in report["issues"]))
        self.assertEqual(repair_plan(p, report, 1, 1), [0])
        self.assertEqual(repair_plan(p, report, 1, 3), [])

    def test_cursor_cannot_substitute_for_cue(self):
        p = props()
        p["motion"] = [{}]
        p["scenes"][0]["focusWords"] = ["one", "two", "three"]
        self.assertFalse(analyse([frame(i * 4) for i in range(16)], p)["pass"])

    def test_cinematic_motion_does_not_require_focus_word_cues(self):
        p = props()
        p["animation_style"] = "3d_cinematic"
        p["motion"] = [{}]
        p["scenes"][0]["focusWords"] = ["one", "two", "three"]
        p["scenes"][0]["cinematic"] = {"scene_type": "hardware_reveal", "labels": ["Xbox sync failed", "server timeout"]}
        report = analyse([frame(i * 4) for i in range(16)], p)
        self.assertTrue(report["pass"], report["issues"])

    def test_bounds(self):
        for arch in PURPOSE:
            for fps in (24, 30):
                with self.subTest(arch=arch, fps=fps):
                    p = props(arch)
                    s = p["scenes"][0]
                    direct_scene(s, fps, [])
                    validate_scene(s, fps)
                    for field, value in [
                        ("frame", 999),
                        ("target_index", 0),
                        ("intensity", "invalid"),
                        ("t_sec", 0.2),
                    ]:
                        bad = copy.deepcopy(s)
                        bad["micro_beats"][1][field] = value
                        with self.assertRaises(ValueError):
                            validate_scene(bad, fps)

    def test_geometric_state_changes(self):
        for arch in GEOMETRY:
            self.assertTrue(
                analyse([frame(i * 4) for i in range(16)], props(arch))["pass"]
            )

    def test_compile_entire_palette(self):
        inputs = {
            "waffle_grid": dict(totalCount=12, before=5, after=11),
            "icon_array_analogy": dict(totalCount=12, idleCount=3, icon="server"),
            "parallel_track": dict(
                unit="ms", tracks=[dict(label=x, segments=[1, 2]) for x in "ABC"]
            ),
            "isometric_stack": dict(
                variant="radar_rings", items=["source", "queue", "target", "log"]
            ),
        }
        scenes = [
            dict(
                archetype=arch,
                headline="fixture",
                start_sec=i * 4,
                end_sec=i * 4 + 4,
                spoken_text="service queue",
                **inputs.get(arch, {})
            )
            for i, arch in enumerate(PURPOSE)
        ]
        p = compile_micro_beats(
            dict(
                chapters=[dict(chapter_index=1, beats=scenes)],
                total_duration_sec=len(scenes) * 4,
            )
        )
        self.assertEqual(set(PURPOSE), {s["archetype"] for s in p["scenes"]})
        self.assertEqual(
            sum(s["durationInFrames"] - s["transitionOutFrames"] for s in p["scenes"]),
            p["durationInFrames"],
        )
        for s in p["scenes"]:
            self.assertEqual(s["surface"], "cream")
            self.assertEqual(len(s["micro_beats"]), 3)

    def test_source_evidence(self):
        from worker.longform_progression import validate_geometry

        s = dict(
            archetype="waffle_grid",
            headline="activity",
            totalCount=10,
            before=2,
            after=6,
            geometry_evidence="2 of 10 became 6",
        )
        validate_geometry(s, s["geometry_evidence"])
        with self.assertRaises(ValueError):
            validate_geometry(dict(s, after=7), s["geometry_evidence"])
        with self.assertRaises(ValueError):
            validate_geometry(dict(s, before=11))
        with self.assertRaises(ValueError):
            validate_geometry(
                dict(s, archetype="icon_array_analogy", icon="user", idleCount=-1)
            )

    def test_repair_boundaries(self):
        p = props()
        p["transition_windows"] = []
        p["durationInFrames"] = 192
        p["scenes"].append(dict(p["scenes"][0], startFrame=96, scene_index=1))
        report = {
            "issues": ["REPAIR REQUIRED"],
            "beats": [dict(scene=1, samples=3, active=0)],
            "samples": [],
            "deltas": [],
        }
        original = copy.deepcopy(p["scenes"][0])
        self.assertEqual(repair_plan(p, report, 2, 1), [1])
        self.assertEqual(p["scenes"][0], original)
        first = copy.deepcopy(p["scenes"][1])
        self.assertEqual(repair_plan(p, report, 2, 2), [1])
        self.assertNotEqual(p["scenes"][1]["micro_beats"], first["micro_beats"])
        self.assertEqual(repair_plan(p, report, 2, 3), [])

    def test_geometry_blocks_moving_headline_only(self):
        images = []
        for i in range(16):
            im = frame()
            ImageDraw.Draw(im).rectangle(
                (150 + i * 4, 100, 190 + i * 4, 180), fill="white"
            )
            images.append(im)
        self.assertFalse(analyse(images, props("isometric_stack"))["pass"])
