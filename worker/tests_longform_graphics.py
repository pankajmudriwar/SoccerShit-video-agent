import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from worker.longform_graphics import (
    composition_key,
    on_screen_words,
    plan_graphic,
    validate_graphic,
    validate_text_budget,
)
from worker.longform_semantic import fallback_visual, plan


class Graphics(unittest.TestCase):
    def test_text_budget_rejects_sentences_and_long_labels(self):
        with self.assertRaisesRegex(ValueError, "1 to 3 words"):
            validate_text_budget({"labels": ["Delete the old folder now"], "heading": ""})
        with self.assertRaisesRegex(ValueError, "5 words"):
            validate_text_budget({"labels": ["Backup"], "heading": "Delete the old folder only after backup"})
        with self.assertRaisesRegex(ValueError, "10 words"):
            validate_text_budget({
                "heading": "Back up both stores",
                "labels": ["photo files here", "album records", "database folder"],
            })
        self.assertTrue(validate_text_budget({"heading": "Back up both", "labels": ["photos", "albums"]}))

    def test_negation_and_condition_do_not_show_deletion_alone(self):
        blocked = {
            "spoken_text": "Do not delete the old folder yet.",
            "beat_narration": "Do not delete the old folder yet.",
        }
        graphic = plan_graphic(blocked, blocked["beat_narration"])
        self.assertEqual(graphic["action"], "protect")
        self.assertNotIn("trash", graphic["objects"])
        self.assertTrue({"lock", "shield"} & set(graphic["objects"]))

        conditional = {
            "spoken_text": "Delete the old folder only after a verified backup.",
            "beat_narration": "Delete the old folder only after a verified backup.",
        }
        waited = plan_graphic(conditional, conditional["beat_narration"])
        self.assertEqual(waited["action"], "wait")
        self.assertIn("folder", waited["objects"])
        self.assertTrue({"disk", "check", "lock"} & set(waited["objects"]))
        self.assertNotEqual(waited["action"], "move")

        visual = fallback_visual(conditional, "")
        self.assertTrue(visual["graphicLayout"])
        self.assertNotIn("statement", visual)
        shown = " ".join([visual["graphic"].get("heading") or ""] + list(visual["graphic"].get("labels") or []))
        self.assertNotIn("Delete the old folder only after", shown)

    def test_consecutive_scenes_do_not_repeat_composition(self):
        first = {
            "spoken_text": "Your photo files and your albums live in separate places.",
            "beat_narration": "Your photo files and your albums live in separate places.",
        }
        second = dict(first)
        one = plan_graphic(first, first["beat_narration"])
        two = plan_graphic(second, second["beat_narration"], previous=composition_key(one))
        self.assertNotEqual(composition_key(one), composition_key(two))

    def test_unavailable_gemini_plans_illustrated_scenes(self):
        scenes = []
        lines = [
            "Your photo files and your albums live in separate places.",
            "Do not delete the old folder yet.",
            "Upgrading right now is optional.",
        ]
        for line in lines:
            scenes.append({
                "spoken_text": line,
                "beat_narration": line,
                "archetype": "mechanism_flow",
                "micro_beats": [{}, {}, {}],
            })
        props = {"scenes": scenes}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            plan(props, " ".join(lines))
        compositions = []
        for scene in scenes:
            visual = scene["visual"]
            self.assertTrue(visual["graphicLayout"])
            self.assertFalse(visual.get("statementLayout"))
            self.assertFalse(visual.get("statement"))
            validate_graphic(visual["graphic"], scene, " ".join(lines))
            self.assertLessEqual(on_screen_words(visual["graphic"]), 10)
            compositions.append(visual["graphic"]["composition"])
        self.assertEqual(len(compositions), len(set(compositions)) or len(compositions))
        for left, right in zip(compositions, compositions[1:]):
            self.assertNotEqual(left, right)

    def test_rendered_illustrated_scene_passes_real_motion_gate(self):
        from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats
        from worker.longform_qa import run_pixel_motion_gate

        spoken = "Delete the old folder only after a verified backup."
        tokens = spoken.replace(".", "").split()
        words = [{"w": word, "start": i * 0.42, "end": i * 0.42 + 0.34} for i, word in enumerate(tokens)]
        board = {
            "title": "Backup first",
            "chapters": [{
                "chapter_index": 1, "chapter_title": "Open", "start_sec": 0.0, "end_sec": 5.2,
                "beats": [{
                    "archetype": "editorial_headline_hook", "headline": "Backup first",
                    "spoken_text": spoken, "start_sec": 0.0, "end_sec": 5.2,
                    "cue_events": [
                        {"t_sec": 0.0, "abs_sec": 0.0, "action": "reveal_cue", "target_index": 0},
                        {"t_sec": 1.8, "abs_sec": 1.8, "action": "reveal_cue", "target_index": 1},
                        {"t_sec": 3.4, "abs_sec": 3.4, "action": "reveal_cue", "target_index": 2},
                    ],
                }],
            }],
            "total_duration_sec": 5.2,
            "caption_groups": [{"start_sec": 0.0, "end_sec": 5.2, "words": words}],
        }
        props = compile_micro_beats(board, words=words, fps=24)
        validate_micro_beats(props)
        props["scenes"][0]["beat_narration"] = spoken
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("all models failed")):
            plan(props, spoken)
        props["motion"] = [{
            "component": "type/poster", "labels": ["Backup", "folder", "check"], "headline": "Backup first",
            "chapter": "hook", "seed": 1, "camera": "push", "transition": "wipe", "cue": 0.4,
            "start": 0, "duration": 5.2, "code": "", "source": "", "metrics": [],
        }]
        props["caption_groups"] = board["caption_groups"]
        with tempfile.TemporaryDirectory() as tmp:
            props_path = Path(tmp) / "props.json"
            props_path.write_text(json.dumps(props), encoding="utf-8")
            out = Path(tmp) / "graphic.mp4"
            rendered = subprocess.run(
                ["node", "remotion/scripts/render-chunk.mjs", "--props", str(props_path), "--chunk-index", "0", "--total-chunks", "1", "--out", str(out)],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(rendered.returncode, 0, rendered.stderr[-500:])
            gate = run_pixel_motion_gate(out, props=props)
            self.assertTrue(gate["pass"], gate.get("issues"))
            self.assertFalse(any("frozen" in issue or "missing progression" in issue for issue in gate["issues"]))


if __name__ == "__main__":
    unittest.main()
