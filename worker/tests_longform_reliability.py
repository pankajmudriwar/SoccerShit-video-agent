import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from worker.longform_illustrations import (
    TEMPLATE_PHRASES,
    drop_repeated_sentences,
    prune_thin_beats,
    repeated_lines,
    uniquify_repeated_narration,
)
from worker.longform_motion import analyse
from worker.longform_progression import repair_plan
from worker.longform_qa import parse_vision_qa_response, run_gemini_vision_qa
from worker.longform_recovery import (
    drop_shorter_form_issues,
    explain_failure,
    job_fingerprint,
    motion_needs_repair,
    reconcile_vision_result,
    reusable_prep,
    still_or_broken_motion,
    visual_is_shorter_narration,
    write_checkpoint,
)
from worker.tests_longform_motion import frame, props


class Reliability(unittest.TestCase):
    def _assert_no_templates(self, chapters):
        blob = json.dumps(chapters)
        for phrase in TEMPLATE_PHRASES:
            self.assertNotIn(phrase, blob)

    def test_duplicate_sentence_is_dropped(self):
        chapters = [
            {"chapter_title": "Open", "beats": [
                {"headline": "Memory wall", "spoken_text": "Long-running AI swarms eventually consume all available memory. The first act keeps this fact."},
            ]},
            {"chapter_title": "Catch", "beats": [
                {"headline": "Idle drain", "spoken_text": "Long-running AI swarms eventually consume all available memory. Idle servers then drain the remaining budget overnight."},
            ]},
        ]
        self.assertTrue(repeated_lines([b for ch in chapters for b in ch["beats"]], []))
        drop_repeated_sentences(chapters)
        self.assertEqual(
            chapters[1]["beats"][0]["spoken_text"],
            "Idle servers then drain the remaining budget overnight.",
        )
        self.assertIn("Long-running AI swarms eventually consume all available memory.", chapters[0]["beats"][0]["spoken_text"])
        self._assert_no_templates(chapters)

    def test_emptied_beat_is_removed_or_merged(self):
        chapters = [{
            "chapter_title": "Catch",
            "beats": [
                {"headline": "Keep", "spoken_text": "Idle servers then drain the remaining budget overnight."},
                {"headline": "Copy", "spoken_text": "Idle servers then drain the remaining budget overnight."},
                {"headline": "Next", "spoken_text": "Operators still need a measured recovery window after the drain."},
            ],
        }]
        drop_repeated_sentences(chapters)
        self.assertEqual(chapters[0]["beats"][1]["spoken_text"], "")
        prune_thin_beats(chapters, min_chapter_beats=1)
        spoken = [beat["spoken_text"] for beat in chapters[0]["beats"]]
        self.assertEqual(len(spoken), 2)
        self.assertTrue(all(spoken))
        self._assert_no_templates(chapters)

    def test_chapter_only_beat_is_protected(self):
        chapters = [
            {"chapter_title": "Open", "beats": [
                {"headline": "Memory wall", "spoken_text": "Long-running AI swarms eventually consume all available memory."},
            ]},
            {"chapter_title": "Catch", "beats": [
                {"headline": "Idle drain", "spoken_text": "Long-running AI swarms eventually consume all available memory."},
            ]},
        ]
        uniquify_repeated_narration(chapters, min_chapter_beats=1)
        self.assertEqual(len(chapters[1]["beats"]), 1)
        self.assertEqual(chapters[1]["beats"][0]["spoken_text"], "")
        self._assert_no_templates(chapters)

    def test_impossible_repeat_repair_fails_clearly(self):
        from worker.longform_director import repair_repeated_chapters

        storyboard = {"chapters": [
            {"chapter_title": "Open", "beats": [
                {"headline": "Memory wall", "spoken_text": "Long-running AI swarms eventually consume all available memory."},
            ]},
            {"chapter_title": "Catch", "beats": [
                {"headline": "Idle drain", "spoken_text": "Long-running AI swarms eventually consume all available memory."},
            ]},
        ]}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("rewrite unavailable")):
            with self.assertRaisesRegex(ValueError, "Repeated narration after chapter repair"):
                repair_repeated_chapters(storyboard, "source text about memory")
        self._assert_no_templates(storyboard["chapters"])

    def test_unsupported_icon_falls_back_after_failed_correction(self):
        from worker.longform_director import _validate_directed_geometry

        icon = dict(
            archetype="icon_array_analogy",
            headline="Every server is busy",
            spoken_text="Every server is busy",
            totalCount=3,
            idleCount=0,
            iconType="server",
            geometry_evidence="too short",
        )
        chapters = [{"beats": [icon]}]
        with patch(
            "worker.longform_director._call_llm_with_retry",
            side_effect=RuntimeError("correction unavailable"),
        ):
            _validate_directed_geometry(chapters, "40 servers, 0 idle.")
        self.assertEqual(icon["archetype"], "story_metaphor_stage")
        self.assertEqual(icon["spoken_text"], "Every server is busy")
        self.assertNotIn("LEGACY TAX", icon.get("svg_markup") or "")
        self.assertNotIn("DIRECT LEVERAGE", icon.get("svg_markup") or "")
        self.assertIn("Every server is busy", icon.get("svg_markup") or "")

    def test_quota_and_overload_errors_are_actionable(self):
        from worker.llm_router import call_with_fallback, reset_router_state

        reset_router_state()
        client = MagicMock()

        def always_quota(**kwargs):
            err = RuntimeError("429 RESOURCE_EXHAUSTED: quota")
            err.status_code = 429
            raise err

        client.interactions.create.side_effect = always_quota
        with patch.dict("os.environ", {"LLM_MAX_503_ROUNDS": "1", "LLM_BACKOFF_SCALE": "0", "GEMINI_ENABLE_PAID_MODELS": "false"}):
            with self.assertRaisesRegex(RuntimeError, "Gemini quota is used up"):
                call_with_fallback("story_writer", "sys", "usr", client=client, sleep_fn=lambda _: None)
        message = explain_failure(RuntimeError("Gemini quota is used up. All models failed"))
        self.assertIn("Wait for the quota", message)
        overload = explain_failure(RuntimeError("503 UNAVAILABLE high demand"))
        self.assertIn("temporarily overloaded", overload)

    def test_shorter_on_screen_text_is_accepted(self):
        narration = "Long-running AI swarms eventually consume all available"
        visual = "Long-running AI swarms eventually"
        self.assertTrue(visual_is_shorter_narration(visual, narration))
        issues = [
            "Panel 1: Narration 'Long-running AI swarms eventually consume all available' does not match visual text 'Long-running AI swarms eventually'",
            "Panel 3: Narration 'native memory management, pushing systems toward instability. Codebase evidence reveals why traditional wrappers fail' does not match visual text 'instability.'",
        ]
        self.assertEqual(drop_shorter_form_issues(issues), [])
        parsed = parse_vision_qa_response(json.dumps({"pass": False, "issues": issues}))
        reconciled = reconcile_vision_result(parsed)
        self.assertTrue(reconciled["pass"])
        contradiction = reconcile_vision_result({
            "pass": False,
            "issues": ["Panel 1: Narration 'memory is limited' does not match visual text 'unlimited capacity'"],
        })
        self.assertFalse(contradiction["pass"])

    def test_vision_qa_retries_quota_then_accepts_shorter_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.jpg"
            Image.new("RGB", (1920, 540), (247, 245, 240)).save(sheet, format="JPEG")
            calls = {"n": 0}

            def fake_post(*args, **kwargs):
                calls["n"] += 1
                resp = MagicMock()
                if calls["n"] == 1:
                    resp.status_code = 429
                    return resp
                resp.status_code = 200
                resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": json.dumps({
                    "pass": False,
                    "issues": ["Panel 1: Narration 'Long-running AI swarms eventually consume all available' does not match visual text 'Long-running AI swarms eventually'"],
                })}]}}]}
                return resp

            result = run_gemini_vision_qa(sheet, api_key="dummy-key", post_fn=fake_post, sleep_fn=lambda _: None)
            self.assertTrue(result["pass"])
            self.assertEqual(calls["n"], 2)

    def test_near_threshold_motion_is_repaired_not_failed(self):
        report = analyse([frame(k * 3, 18) for k in range(9)])
        self.assertLess(report["min_delta"], 1.5)
        self.assertTrue(any(window["status"] == "MARGINAL" for window in report["deltas"]))
        self.assertTrue(report["pass"])
        self.assertTrue(motion_needs_repair(report))
        board = props()
        board["transition_windows"] = []
        self.assertEqual(repair_plan(board, report, 1, 1), [0])

    def test_still_scenes_still_fail(self):
        frozen = analyse([frame()] * 9)
        self.assertFalse(frozen["pass"])
        self.assertTrue(still_or_broken_motion(frozen))
        blank = analyse([Image.new("RGB", (640, 295), "white")] * 9)
        self.assertFalse(blank["pass"])
        self.assertTrue(still_or_broken_motion(blank))

    def test_retry_reuses_finished_prepare(self):
        job = {"id": "job-1", "instructions": "Stay close to the source", "voice_preset": "fenrir_investigative"}
        fingerprint = job_fingerprint(job)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for name in ("props.json", "storyboard.json"):
                (out / name).write_text("{}", encoding="utf-8")
            (out / "master.wav").write_bytes(b"wav")
            (out / "thumbnail.jpg").write_bytes(b"jpg")
            self.assertFalse(reusable_prep(out, fingerprint))
            write_checkpoint(out, fingerprint)
            self.assertTrue(reusable_prep(out, fingerprint))
            changed = dict(job, instructions="Different brief")
            self.assertFalse(reusable_prep(out, job_fingerprint(changed)))

    def _long_beat(self, spoken, headline):
        return {
            "headline": headline,
            "spoken_text": spoken,
            "archetype": "mechanism_flow",
            "cue_phrases": [
                {"phrase": spoken.split()[0], "target_index": 0},
                {"phrase": spoken.split()[-1].strip("."), "target_index": 1},
            ],
        }

    def test_duplicate_acts_survive_failed_rewrites(self):
        from worker.longform_director import repair_repeated_chapters
        from worker.longform_illustrations import MIN_CHAPTER_BEATS, MIN_SCRIPT_WORDS

        shared = "Long-running AI swarms eventually consume all available memory in the host."
        chapters = []
        for i in range(6):
            beats = []
            for j in range(5):
                if i and j == 0:
                    spoken = shared
                elif i == 0 and j == 0:
                    spoken = "The first act opens on a memory wall that operators can measure tonight."
                else:
                    spoken = (
                        f"Act {i+1} beat {j+1} explains a distinct source detail about queue pressure "
                        f"and the recovery window operators still need after the drain."
                    )
                beats.append(self._long_beat(spoken, f"Act {i+1} beat {j+1}"))
            chapters.append({"chapter_title": f"Act {i+1}", "beats": beats})
        storyboard = {"chapters": chapters}
        with patch("worker.longform_director._call_llm_with_retry", side_effect=RuntimeError("rewrite failed")):
            repair_repeated_chapters(storyboard, "source about memory")
        beats = [b for ch in storyboard["chapters"] for b in ch["beats"]]
        self.assertFalse(repeated_lines(beats, []))
        self.assertTrue(all(len(ch["beats"]) >= MIN_CHAPTER_BEATS for ch in storyboard["chapters"]))
        self.assertGreaterEqual(sum(len(b["spoken_text"].split()) for b in beats), MIN_SCRIPT_WORDS)
        self._assert_no_templates(storyboard["chapters"])

    def test_three_beat_acts_and_clamped_focus_box_are_accepted(self):
        from worker.longform_director import LongformBeatV5Schema, _act_contract

        schema, _ = _act_contract("plain source without numeric diagrams")
        beat = {
            "archetype": "evidence_press_card",
            "headline": "Queue pressure",
            "spoken_text": "Operators still need a measured recovery window after the drain.",
            "cue_phrases": [
                {"phrase": "Operators", "target_index": 0},
                {"phrase": "drain", "target_index": 1},
            ],
            "focus_box": {"x_pct": 99, "y_pct": 18, "w_pct": 76, "h_pct": 60},
        }
        parsed = schema.model_validate({"beats": [beat, beat, beat]})
        self.assertEqual(len(parsed.beats), 3)
        self.assertEqual(parsed.beats[0].focus_box.x_pct, 95)
        clamped = LongformBeatV5Schema.model_validate(beat)
        self.assertEqual(clamped.focus_box.x_pct, 95)

    def test_flagged_opening_is_rewritten_then_rechecked(self):
        from worker.longform_semantic import Finding, Review, repair_reviewed_narration, review_story

        story = {"chapters": [{"chapter_title": "Open", "beats": [
            self._long_beat("Photo files survive while albums disappear from the library.", "Opening claim"),
            self._long_beat("The source says albums and photo files are deleted together.", "Source line"),
        ]}]}
        source = "Albums and photo files are both deleted together."
        reviews = [
            Review(issues=[Finding(beat=0, problem="Unsupported factual assertion claiming photo files survive while albums disappear.")]),
            Review(issues=[]),
        ]

        def fake_llm(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                return reviews.pop(0)
            if name == "BeatFix":
                return schema(spoken_text="Albums and photo files are both deleted together.")
            raise AssertionError(name)

        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
            repair_reviewed_narration(story, source)
        self.assertIn("deleted together", story["chapters"][0]["beats"][0]["spoken_text"])
        with patch("worker.longform_director._call_llm_with_retry", return_value=Review(issues=[Finding(beat=0, problem="Unsupported factual assertion")])):
            with self.assertRaisesRegex(ValueError, "Narration beat 0"):
                review_story(story, source)

    def test_fact_check_still_blocks_unsupported_claims(self):
        from worker.longform_semantic import Finding, Review, review_story

        with patch(
            "worker.longform_director._call_llm_with_retry",
            return_value=Review(issues=[Finding(beat=2, problem="Misleading conflation of architecture")]),
        ):
            with self.assertRaisesRegex(ValueError, "Narration beat 2"):
                review_story(
                    {"chapters": [{"beats": [{"spoken_text": "The product uses a Node loop."}]}]},
                    "fcode explicitly rejects the Node.js/Python loop design.",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
