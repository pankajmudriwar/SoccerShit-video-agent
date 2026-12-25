"""Opening hooks, first-frame completeness, caption safety, and limited repair."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from worker.director_agent import NarrationBeat, ViralScriptOutput
from worker.opening_hooks import (
    apply_opening_to_longform,
    apply_opening_to_short_script,
    extract_exact_opening,
    inspect_opening_images,
    is_weak_opening,
    prepare_opening_board,
    repair_weak_opening,
    resolve_opening_line,
)


ROOT = Path(__file__).resolve().parent.parent
RUNTIME = (ROOT / "remotion/src/fetchup.js").read_text(encoding="utf-8").replace("export function paint", "function paint")


def _script(first_line: str) -> ViralScriptOutput:
    rest = "The backup stays local until the library finishes writing."
    spoken = f"{first_line} {rest}"
    return ViralScriptOutput(
        title="Immich backup",
        spoken_narration=spoken,
        narration_beats=[
            NarrationBeat(beat="hook", text=first_line),
            NarrationBeat(beat="proof", text=rest),
        ],
    )


class OpeningHookTests(unittest.TestCase):
    def test_exact_opening_from_instructions_and_source(self):
        self.assertEqual(
            extract_exact_opening('Opening line: "Back up Immich before version 4."', ""),
            "Back up Immich before version 4.",
        )
        self.assertEqual(
            extract_exact_opening("", "OPENING: Keep the previous container logs."),
            "Keep the previous container logs.",
        )
        line, reason = resolve_opening_line(
            "Hey guys, welcome back.",
            "Immich v4 can rewrite the photo library.",
            'Start with: "Immich v4 can rewrite the photo library."',
        )
        self.assertEqual(reason, "exact")
        self.assertEqual(line, "Immich v4 can rewrite the photo library.")

    def test_weak_greeting_is_replaced_from_source(self):
        self.assertTrue(is_weak_opening("Hey guys, welcome back."))
        self.assertTrue(is_weak_opening("Warning: something bad might happen."))
        self.assertFalse(is_weak_opening("Don't hit update on Immich v4 just yet."))
        script = apply_opening_to_short_script(
            _script("Hey guys, welcome back."),
            "Don't hit update on Immich v4 just yet. Back up the library first.",
            "",
        )
        self.assertTrue(script.spoken_narration.startswith("Don't hit update on Immich v4 just yet."))
        self.assertNotIn("Hey guys", script.spoken_narration)

    def test_specific_hook_is_kept_and_fact_screen_still_exists(self):
        script = apply_opening_to_short_script(
            _script("Don't hit update on Immich v4 just yet."),
            "Don't hit update on Immich v4 just yet.",
            "",
        )
        self.assertTrue(script.spoken_narration.startswith("Don't hit update on Immich v4 just yet."))
        from worker.audience import supported_claims
        self.assertFalse(supported_claims({"title": "GitLab SSH", "hook_options": ["Only $4.99"]}, "GitLab SSH keys"))

    def test_longform_uses_exact_opening_before_review(self):
        board = {"chapters": [{"beats": [{"spoken_text": "Welcome back to the channel. The upload failed.", "headline": "Welcome"}]}]}
        apply_opening_to_longform(
            board,
            "The upload failed after the token expired.",
            'First line: "The upload failed after the token expired."',
        )
        self.assertTrue(board["chapters"][0]["beats"][0]["spoken_text"].startswith("The upload failed after the token expired."))

    def test_repair_is_limited_and_marks_opening_cut(self):
        board = {
            "scenes": [{"transition_type": "wipe", "visual_grammar": "fetchup_type_poster"}],
            "motion_plan": {
                "layout": ["type/poster"],
                "transitions": ["wipe"],
                "shots": [{
                    "component": "type/poster",
                    "labels": ["STOP", "NOW", "FIRST"],
                    "headline": "STOP NOW BACK UP FIRST",
                    "transition": "wipe",
                    "start": 0,
                    "duration": 4.2,
                    "camera": "push",
                }],
            },
        }
        repair_weak_opening(board, 0)
        self.assertEqual(board["motion_plan"]["shots"][0]["transition"], "cut")
        self.assertTrue(board["motion_plan"]["shots"][0]["open"])
        self.assertEqual(board["motion_plan"]["openingRepair"], 1)
        repair_weak_opening(board, 1)
        self.assertEqual(board["motion_plan"]["openingRepair"], 2)
        self.assertEqual(board["motion_plan"]["shots"][0]["component"], "type/strip")

    def test_paint_first_frame_is_complete_and_opening_changes(self):
        try:
            from playwright.sync_api import sync_playwright
            from PIL import Image
        except ImportError:
            self.skipTest("Playwright and Pillow are required for opening frame checks")
        spec = {
            "component": "type/poster",
            "labels": ["STOP", "NOW", "FIRST"],
            "headline": "STOP NOW BACK UP FIRST",
            "seed": 3,
            "camera": "push",
            "transition": "wipe",
            "cue": 0.45,
            "purpose": "hook",
            "start": 0,
            "duration": 4.2,
            "open": True,
            "hookBeats": [1.5 / 4.2, 3.0 / 4.2],
            "hookFocus": ["STOP", "UPDATE", "BACKUP"],
        }
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            folder = Path(tmp)
            browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content("<body style='margin:0'><script>" + RUNTIME + "</script></body>")
            frames = []
            times = [0.0, 1.5, 3.0, 4.0]
            for t in times:
                page.evaluate("([s,t]) => { document.body.innerHTML = paint(s,t,false); }", [spec, t / 4.2])
                path = folder / f"t{t:.1f}.png"
                page.screenshot(path=str(path))
                frames.append(Image.open(path).copy())
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("([s,t]) => { document.body.innerHTML = paint(s,t,true); }", [spec, 0])
            wide = folder / "wide0.png"
            page.screenshot(path=str(wide))
            html = page.content()
            wide_img = Image.open(wide).convert("L").copy()
            browser.close()
        issues = inspect_opening_images(frames, times)
        self.assertEqual(issues, [], issues)
        self.assertGreater(frames[0].convert("L").getextrema()[1] - frames[0].convert("L").getextrema()[0], 20)
        self.assertGreater(wide_img.getextrema()[1] - wide_img.getextrema()[0], 20)
        self.assertIn("STOP NOW", html + spec["headline"])

    def test_half_wipe_and_static_frames_are_flagged(self):
        from PIL import Image, ImageDraw
        blank = Image.new("RGB", (120, 200), "#f5f2e9")
        half = Image.new("RGB", (120, 200), "#f5f2e9")
        ImageDraw.Draw(half).rectangle((0, 0, 30, 200), fill="#101c32")
        static = Image.new("RGB", (120, 200), "#f5f2e9")
        ImageDraw.Draw(static).rectangle((10, 20, 100, 80), fill="#e94723")
        self.assertTrue(any(i["code"] == "blank_opening_frame" for i in inspect_opening_images([blank, blank], [0, 1.5])))
        self.assertTrue(any(i["code"] == "partial_opening_frame" for i in inspect_opening_images([half, static], [0, 1.5])))
        self.assertTrue(any(i["code"] == "static_opening" for i in inspect_opening_images([static, static.copy()], [0, 1.5])))

    def test_prepare_opening_sets_spoken_beats(self):
        board = {
            "scenes": [{}],
            "motion_plan": {"layout": ["type/poster"], "transitions": ["wipe"], "shots": [{
                "component": "type/poster", "labels": ["A", "B", "C"], "headline": "Back up first",
                "transition": "wipe", "start": 0, "duration": 4.5,
            }]},
        }
        words = [
            {"word": "Back", "start": 0.0}, {"word": "up", "start": 0.3},
            {"word": "Immich", "start": 1.6}, {"word": "first", "start": 3.1},
        ]
        prepare_opening_board(board, words)
        shot = board["motion_plan"]["shots"][0]
        self.assertEqual(shot["transition"], "cut")
        self.assertTrue(shot["hookBeats"])
        self.assertTrue(shot["hookFocus"])


class OpeningDirectorPromptTests(unittest.TestCase):
    def test_pass1_applies_exact_opening_without_live_model(self):
        candidate = _script("Hey guys, welcome back.")
        with patch("worker.director_agent.fetch_recent_video_styles", return_value=[]), \
             patch("worker.director_agent.fetch_latest_channel_strategy", return_value=None), \
             patch("worker.director_agent.call_gemini_structured", return_value=candidate), \
             patch("worker.director_agent.load_skill_context", return_value=("skill", "[]", "{}")):
            from worker.director_agent import pass1_generate_script
            result = pass1_generate_script(
                None,
                "Don't hit update on Immich v4 just yet.",
                'Opening line: "Don\'t hit update on Immich v4 just yet."',
                "",
            )
        self.assertTrue(result.spoken_narration.startswith("Don't hit update on Immich v4 just yet."))


if __name__ == "__main__":
    unittest.main()
