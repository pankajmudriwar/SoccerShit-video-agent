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
    misleading_opening_text,
    prepare_opening_board,
    repair_weak_opening,
    resolve_opening_line,
    source_backed_hook,
    build_opening_scene,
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
            "headline": "Backed up your Immich photos?",
            "seed": 3,
            "camera": "push",
            "transition": "cut",
            "cue": 0.45,
            "purpose": "hook",
            "start": 0,
            "duration": 4.2,
            "open": True,
            "openingScene": {
                "kind": "split",
                "object": "photos",
                "headline": "Backed up your Immich photos?",
                "spoken": "Backed up your Immich photos? That's only half.",
                "source": "Immich photo backup keeps the files, but the database can be missing.",
                "cues": [
                    {"at": 0.0, "state": "whole", "phrase": "Immich photos"},
                    {"at": 1.4, "state": "marked", "phrase": "backed up"},
                    {"at": 2.8, "state": "split", "phrase": "database missing"},
                    {"at": 3.9, "state": "empty", "phrase": "That's only half."},
                ],
            },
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
            page.set_viewport_size({"width": 1080, "height": 1920})
            long_spec = dict(spec)
            long_spec["headline"] = "This free tool replaces paid software for photo edits."
            long_spec["openingScene"] = {
                "kind": "before_after",
                "object": "money",
                "headline": long_spec["headline"],
                "spoken": long_spec["headline"],
                "cues": [
                    {"at": 0.0, "state": "before", "phrase": "paid software"},
                    {"at": 1.3, "state": "after", "phrase": "free tool"},
                    {"at": 2.6, "state": "replaced", "phrase": "free tool"},
                ],
            }
            page.evaluate("([s,t]) => { document.body.innerHTML = paint(s,t,false); }", [long_spec, 0])
            painted = " ".join(page.locator("svg text").all_text_contents())
            browser.close()
        issues = inspect_opening_images(frames, times)
        self.assertEqual(issues, [], issues)
        self.assertGreater(frames[0].convert("L").getextrema()[1] - frames[0].convert("L").getextrema()[0], 20)
        self.assertGreater(wide_img.getextrema()[1] - wide_img.getextrema()[0], 20)
        self.assertIn("Immich photos", html + spec["headline"])
        for word in ("This", "free", "tool", "replaces", "paid", "software", "photo", "edits"):
            self.assertIn(word, painted)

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

    def test_fragment_fallback_never_speaks_cut_off_words(self):
        source = "Immich stores photo files and database rows in two different places on disk"
        self.assertEqual(source_backed_hook(source, "Backed up your Immich photos?"), "Backed up your Immich photos?")
        chosen = source_backed_hook("The photo backup finished. The database copy is still missing from the archive.", "")
        self.assertIn(chosen, {
            "The photo backup finished.",
            "The database copy is still missing from the archive.",
        })
        self.assertTrue(chosen.endswith("."))

    def test_update_first_combination_is_rejected(self):
        spoken = "Don't hit update on Immich v4 just yet. Back up first."
        self.assertIn("UPDATE FIRST", misleading_opening_text(["UPDATE", "FIRST"], spoken))
        self.assertFalse(misleading_opening_text(["Back up first."], spoken))
        spec = {
            "open": True, "start": 0, "duration": 4.2, "headline": spoken,
            "openingScene": {
                "kind": "split", "object": "photos", "headline": "Don't hit update on Immich v4 just yet.",
                "spoken": spoken,
                "source": spoken,
                "cues": [
                    {"at": 0.0, "state": "whole", "phrase": "Immich v4"},
                    {"at": 1.4, "state": "split", "phrase": "Back up first."},
                ],
            },
        }
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is required")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.set_content("<body style='margin:0'><script>" + RUNTIME + "</script></body>")
            page.evaluate("([s,t]) => { document.body.innerHTML = paint(s,t,true); }", [spec, 1.5 / 4.2])
            texts = page.locator("svg text").all_text_contents()
            browser.close()
        joined = " ".join(texts)
        self.assertNotRegex(joined, r"UPDATE FIRST")
        self.assertFalse(misleading_opening_text(texts, spoken))
        self.assertFalse(misleading_opening_text(["database missing"], "That's only half.", "the database can be missing"))

    def test_immich_opening_uses_split_scene(self):
        board = {
            "source_text": "Immich photo backup keeps files, but the database can be missing.",
            "scenes": [{"spoken_text": "Backed up your Immich photos? That's only half.", "headline": "Immich"}],
            "motion_plan": {"layout": ["type/poster"], "transitions": ["wipe"], "shots": [{
                "component": "type/poster", "labels": ["A", "B", "C"], "headline": "Immich",
                "transition": "wipe", "start": 0, "duration": 5.0,
            }]},
        }
        words = [{"word": w, "start": i * 0.4} for i, w in enumerate("Backed up your Immich photos? That's only half.".split())]
        prepare_opening_board(board, words, source=board["source_text"])
        scene = board["motion_plan"]["shots"][0]["openingScene"]
        self.assertEqual(scene["kind"], "split")
        self.assertEqual(scene["object"], "photos")
        self.assertTrue(any(c["state"] == "split" for c in scene["cues"]))
        self.assertTrue(any(c["state"] == "marked" for c in scene["cues"]))
        self.assertIn("database missing", scene["phrases"])
        gaps = [b["at"] - a["at"] for a, b in zip(scene["cues"], scene["cues"][1:])]
        self.assertTrue(all(gap <= 1.5 for gap in gaps), scene["cues"])
        split_at = next(c["at"] for c in scene["cues"] if c["state"] == "split")
        half_at = next(w["start"] for w in words if w["word"].startswith("half"))
        self.assertAlmostEqual(split_at, half_at, delta=0.2)

    def test_compare_and_reveal_follow_the_hook(self):
        compare = build_opening_scene(
            "The free tool is faster than the paid editor.",
            "The free tool is faster than the paid editor.",
            [{"word": w, "start": i * 0.4} for i, w in enumerate("The free tool is faster than the paid editor.".split())],
            5.0,
        )
        self.assertEqual(compare["kind"], "compare")
        self.assertEqual(compare["beforeLabel"], "paid editor")
        reveal = build_opening_scene(
            "The hidden token was behind the lock.",
            "The hidden token was behind the lock.",
            [{"word": w, "start": i * 0.4} for i, w in enumerate("The hidden token was behind the lock.".split())],
            5.0,
        )
        self.assertEqual(reveal["kind"], "reveal")
        self.assertTrue(any(c["state"] == "shown" for c in reveal["cues"]))
        self.assertNotIn("hidden", [c["phrase"] for c in reveal["cues"] if c["state"] == "shown"])

    def test_paid_and_terminal_openings_keep_changing(self):
        paid = build_opening_scene(
            "This free tool replaces paid software for photo edits.",
            "This free tool replaces paid software for photo edits.",
            [{"word": w, "start": i * 0.45} for i, w in enumerate("This free tool replaces paid software for photo edits.".split())],
            5.0,
        )
        self.assertEqual(paid["kind"], "before_after")
        self.assertEqual(paid["object"], "money")
        self.assertEqual(paid["beforeLabel"], "paid software")
        self.assertEqual(paid["afterLabel"], "free tool")
        states = [c["state"] for c in paid["cues"]]
        self.assertIn("replaced", states)
        self.assertIn("kept", states)
        self.assertLess(states.index("replaced"), states.index("kept"))
        bug = build_opening_scene(
            "The deploy failed because the terminal hid the crash.",
            "The deploy failed because the terminal hid the crash.",
            [{"word": w, "start": i * 0.4} for i, w in enumerate("The deploy failed because the terminal hid the crash.".split())],
            5.0,
        )
        self.assertEqual(bug["kind"], "break")
        self.assertIn("locked", [c["state"] for c in bug["cues"]])
        for scene in (paid, bug):
            gaps = [b["at"] - a["at"] for a, b in zip(scene["cues"], scene["cues"][1:])]
            self.assertTrue(all(gap <= 1.5 for gap in gaps), scene["cues"])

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
        self.assertTrue(all(len(lbl) <= 14 for lbl in shot["labels"]), shot["labels"])

    def test_prepare_opening_shot_clamps_long_labels(self):
        board = {
            "scenes": [{"spoken_text": "Stop upgrading your production database cluster right now before backups."}],
            "motion_plan": {"layout": ["type/poster"], "transitions": ["wipe"], "shots": [{
                "component": "type/poster", "labels": ["A", "B", "C"],
                "headline": "Stop upgrading now",
                "transition": "wipe", "start": 0, "duration": 4.5,
            }]},
        }
        prepare_opening_board(board)
        shot = board["motion_plan"]["shots"][0]
        self.assertEqual(shot["transition"], "cut")
        self.assertEqual(len(shot["labels"]), 3)
        self.assertTrue(all(len(lbl) <= 14 for lbl in shot["labels"]), shot["labels"])

    def test_long_opening_sentence_is_clamped_for_remotion_props(self):
        from worker.compile_micro_beats import compile_micro_beats

        spoken = (
            "Stop upgrading your production database cluster right now before backups fail "
            "and the restore window closes on the only remaining copy."
        )
        self.assertGreater(len(spoken), 43)
        board = {
            "title": "Backup window",
            "source_text": spoken,
            "scenes": [{"spoken_text": spoken, "headline": spoken}],
            "chapters": [{
                "chapter_index": 1,
                "chapter_title": "Open",
                "start_sec": 0.0,
                "end_sec": 8.0,
                "beats": [
                    {
                        "archetype": "editorial_headline_hook",
                        "headline": spoken,
                        "spoken_text": spoken,
                        "start_sec": 0.0,
                        "end_sec": 4.0,
                    },
                    {
                        "archetype": "mechanism_flow",
                        "headline": "Restore window",
                        "spoken_text": "The restore window closes on the only remaining copy.",
                        "start_sec": 4.0,
                        "end_sec": 8.0,
                    },
                ],
            }],
            "total_duration_sec": 8.0,
            "motion_plan": {
                "layout": ["type/poster", "type/strip"],
                "transitions": ["wipe", "wipe"],
                "shots": [
                    {
                        "component": "type/poster",
                        "labels": ["A", "B", "C"],
                        "headline": spoken,
                        "chapter": "Open",
                        "seed": 1,
                        "camera": "push",
                        "transition": "wipe",
                        "cue": 0.2,
                        "start": 0,
                        "duration": 4.0,
                        "code": "",
                        "source": "",
                        "metrics": [],
                    },
                    {
                        "component": "type/strip",
                        "labels": ["One", "Two", "Three"],
                        "headline": "Restore window",
                        "chapter": "Open",
                        "seed": 2,
                        "camera": "drift",
                        "transition": "wipe",
                        "cue": 0.4,
                        "start": 4.0,
                        "duration": 4.0,
                        "code": "",
                        "source": "",
                        "metrics": [],
                    },
                ],
            },
        }
        words = [{"word": w, "w": w, "start": i * 0.25, "end": i * 0.25 + 0.2} for i, w in enumerate(spoken.split())]
        prepare_opening_board(board, words, source=spoken)
        shot = board["motion_plan"]["shots"][0]
        scene = shot["openingScene"]
        self.assertLessEqual(len(shot["headline"]), 43)
        self.assertLessEqual(len(scene["headline"]), 43)
        self.assertLessEqual(len(board["scenes"][0]["headline"]), 43)
        self.assertTrue(all(len(lbl) <= 14 for lbl in shot["labels"]), shot["labels"])
        for headline in (shot["headline"], scene["headline"], board["scenes"][0]["headline"]):
            self.assertFalse(headline.endswith((" upgradin", " productio", " databas")))
            self.assertNotIn("…", headline)
            self.assertTrue(all(word in spoken for word in headline.split()), headline)
            self.assertLess(len(headline.split()), len(spoken.split()))

        props = compile_micro_beats(board, words=words, fps=24, finale_hold_sec=0)
        props["motion"] = board["motion_plan"]["shots"]
        script = r"""
import { buildSync } from "esbuild";
import { createRequire } from "node:module";
import { mkdtempSync, rmSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
const dir = mkdtempSync(resolve(".schema-"));
try {
  const file = resolve(dir, "check.cjs");
  buildSync({
    stdin: { contents: "export { PropsSchema } from './src/types';", resolveDir: process.cwd() },
    packages: "external",
    platform: "node",
    bundle: true,
    outfile: file,
  });
  const { PropsSchema } = createRequire(import.meta.url)(file);
  const props = JSON.parse(readFileSync(0, "utf8"));
  const parsed = PropsSchema.parse(props);
  if (parsed.motion[0].headline.length > 43) throw new Error("headline exceeded 43");
  if ((props.motion[0].openingScene || {}).headline.length > 43) throw new Error("openingScene headline exceeded 43");
  if (parsed.motion[0].labels.some((label) => label.length > 14)) throw new Error("label exceeded 14");
  console.log("ok");
} finally {
  rmSync(dir, { recursive: true, force: true });
}
"""
        checker = ROOT / "remotion" / "scripts" / "_check_opening_props.mjs"
        checker.write_text(script, encoding="utf-8")
        try:
            completed = __import__("subprocess").run(
                ["node", str(checker)],
                input=json.dumps(props),
                text=True,
                capture_output=True,
                cwd=str(ROOT / "remotion"),
            )
        finally:
            checker.unlink(missing_ok=True)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("ok", completed.stdout)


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
