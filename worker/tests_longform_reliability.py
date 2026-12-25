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
    reusable_audio,
    reusable_prep,
    reusable_script,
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
            if name == "BeatRewrites":
                return schema(rewrites=[{"beat": 0, "spoken_text": "Albums and photo files are both deleted together."}])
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

    def _script_chapters(self, first_spoken, first_headline):
        chapters = []
        for i in range(6):
            beats = []
            for j in range(3):
                if i == 0 and j == 0:
                    spoken = first_spoken
                    headline = first_headline
                else:
                    spoken = (
                        f"Act {i+1} beat {j+1} explains a distinct source detail about queue pressure "
                        f"and the recovery window operators still need after the drain."
                    )
                    headline = f"Act {i+1} beat {j+1}"
                beat = self._long_beat(spoken, headline)
                beat["subject_label"] = "photo files" if i == 0 and j == 0 else f"detail {j+1}"
                beat["result_label"] = "albums disappear" if i == 0 and j == 0 else f"window {j+1}"
                beat["items"] = ["photo files survive", "albums disappear"] if i == 0 and j == 0 else [f"item {j+1}a", f"item {j+1}b"]
                beats.append(beat)
            chapters.append({
                "chapter_title": f"Act {i+1}",
                "takeaway_rule": "photo files survive while albums disappear" if i == 0 else f"Act {i+1} takeaway",
                "beats": beats,
            })
        return chapters

    def test_pipeline_opening_line_cannot_restore_rejected_claim(self):
        from worker.longform_pipeline import prepare_longform_job
        from worker.longform_semantic import Finding, Review
        from worker.opening_hooks import prepare_opening_board

        false_line = "Your photo files can survive an Immich upgrade while every album disappears."
        supported = "Albums and photo files are both deleted together during the upgrade."
        source = "Albums and photo files are both deleted together during an Immich upgrade."
        storyboard = {
            "title": "Immich upgrade",
            "chapters": self._script_chapters(
                "Welcome back to the channel. The library still needs a backup plan tonight.",
                "Welcome back",
            ),
        }
        job = {
            "id": "job-open-1",
            "status": "queued",
            "instructions": f'Opening line: "{false_line}"',
            "raw_text": source,
            "source_type": "text",
            "voice_preset": "fenrir_investigative",
            "storyboard_json": {"meta": {"format_mode": "long_16x9"}},
        }
        captured = {}

        class FakeResult:
            def __init__(self, data):
                self.data = data

        class FakeQuery:
            def __init__(self, store):
                self.store = store
                self._single = False

            def select(self, *_args, **_kwargs):
                return self

            def update(self, payload):
                self.store["updates"].append(payload)
                return self

            def eq(self, *_args, **_kwargs):
                return self

            def maybe_single(self):
                self._single = True
                return self

            def single(self):
                self._single = True
                return self

            def execute(self):
                return FakeResult(self.store["job"] if self._single or True else self.store["job"])

        class FakeSB:
            def __init__(self, job_row):
                self.store = {"job": job_row, "updates": []}

            def table(self, _name):
                return FakeQuery(self.store)

        class FakeCompanion:
            def __init__(self, *_args, **_kwargs):
                pass

            def begin(self, text):
                return text

            def get(self, _name):
                return {"raw_excerpt": source}

            def prepare(self, _script):
                return None

        reviews = {"n": 0}

        def fake_llm(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                reviews["n"] += 1
                speech = json.loads(user).get("speech") or []
                first = speech[0] if speech else ""
                if "survive" in first.lower() or "album disappears" in first.lower():
                    return Review(issues=[Finding(beat=0, problem="Unsupported factual assertion claiming photo files survive while albums disappear.")])
                return Review(issues=[])
            if name == "BeatRewrites":
                return schema(rewrites=[{"beat": 0, "spoken_text": supported}])
            raise AssertionError(name)

        def fake_audio(board, *_args, **_kwargs):
            captured["storyboard"] = board
            raise RuntimeError("stop-after-script")

        with tempfile.TemporaryDirectory() as tmp:
            with patch("worker.longform_pipeline.ingest_job_source", return_value=source), \
                 patch("worker.longform_pipeline.get_genai_client", return_value=MagicMock()), \
                 patch("worker.longform_pipeline.direct_longform_storyboard", return_value=storyboard), \
                 patch("worker.longform_pipeline.update_job_status"), \
                 patch("worker.longform_pipeline.synthesize_longform_chapters_audio", side_effect=fake_audio), \
                 patch("worker.companion.Companion", FakeCompanion), \
                 patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
                with self.assertRaisesRegex(RuntimeError, "stop-after-script"):
                    prepare_longform_job(FakeSB(job), job["id"], Path(tmp))

        final = captured["storyboard"]
        beat = final["chapters"][0]["beats"][0]
        blob = json.dumps(final)
        self.assertNotIn("survive", beat["spoken_text"].lower())
        self.assertIn("deleted together", beat["spoken_text"])
        self.assertNotIn("survive", str(beat.get("headline") or "").lower())
        self.assertNotIn("albums disappear", str(beat.get("headline") or "").lower())
        self.assertNotIn("photo files survive", blob.lower())
        self.assertGreaterEqual(reviews["n"], 2)

        opening_board = {
            "chapters": final["chapters"],
            "source_text": source,
            "motion_plan": {
                "layout": ["type/poster"],
                "transitions": ["wipe"],
                "shots": [{
                    "component": "type/poster",
                    "labels": ["A", "B", "C"],
                    "headline": beat.get("headline") or "",
                    "transition": "wipe",
                    "start": 0,
                    "duration": 5.0,
                }],
            },
        }
        prepare_opening_board(opening_board, source=source)
        opening_blob = json.dumps(opening_board["motion_plan"]["shots"][0].get("openingScene") or {})
        self.assertNotIn("survive", opening_blob.lower())
        self.assertNotIn("album disappears", opening_blob.lower())
        self.assertIn("deleted", opening_blob.lower())

    def test_saved_draft_is_not_reused_under_a_new_blueprint(self):
        from worker.longform_pipeline import prepare_longform_job

        draft_line = "Draft beat text that must never be reused under a new blueprint title."
        source = "Albums and photo files are both deleted together during an Immich upgrade."
        job = {
            "id": "job-draft-1",
            "status": "queued",
            "instructions": "Stay close to the source",
            "raw_text": source,
            "source_type": "text",
            "storyboard_json": {"meta": {"format_mode": "long_16x9"}},
        }
        job["storyboard_json"]["longform_draft"] = {
            "fingerprint": job_fingerprint(job),
            "chapters": self._script_chapters(draft_line, "Draft headline"),
        }
        seen = {}

        class FakeResult:
            def __init__(self, data):
                self.data = data

        class FakeQuery:
            def select(self, *_a, **_k):
                return self
            def update(self, *_a, **_k):
                return self
            def eq(self, *_a, **_k):
                return self
            def maybe_single(self):
                return self
            def single(self):
                return self
            def execute(self):
                return FakeResult(job)

        class FakeSB:
            def table(self, _name):
                return FakeQuery()

        class FakeCompanion:
            def __init__(self, *_a, **_k):
                pass
            def begin(self, text):
                return text
            def get(self, _name):
                return {"raw_excerpt": source}
            def prepare(self, _script):
                return None

        def fake_direct(*_args, **kwargs):
            seen["kwargs"] = kwargs
            return {
                "title": "Fresh blueprint",
                "chapters": self._script_chapters(
                    "The source says albums and photo files are deleted together.",
                    "Deleted together",
                ),
            }

        def fake_audio(board, *_a, **_k):
            seen["storyboard"] = board
            raise RuntimeError("stop-after-script")

        from worker.longform_semantic import Review
        with tempfile.TemporaryDirectory() as tmp:
            with patch("worker.longform_pipeline.ingest_job_source", return_value=source), \
                 patch("worker.longform_pipeline.get_genai_client", return_value=MagicMock()), \
                 patch("worker.longform_pipeline.direct_longform_storyboard", side_effect=fake_direct), \
                 patch("worker.longform_pipeline.update_job_status"), \
                 patch("worker.longform_pipeline.synthesize_longform_chapters_audio", side_effect=fake_audio), \
                 patch("worker.companion.Companion", FakeCompanion), \
                 patch("worker.longform_director._call_llm_with_retry", return_value=Review(issues=[])):
                with self.assertRaisesRegex(RuntimeError, "stop-after-script"):
                    prepare_longform_job(FakeSB(), job["id"], Path(tmp))

        self.assertNotIn("existing_chapters", seen.get("kwargs") or {})
        blob = json.dumps(seen["storyboard"])
        self.assertNotIn(draft_line, blob)
        self.assertIn("deleted together", blob)

        base = {"id": "job-1", "instructions": "Stay close to the source", "raw_text": "original source"}
        edited = dict(base, raw_text="edited source about a different product")
        self.assertNotEqual(job_fingerprint(base), job_fingerprint(edited))

    def test_multi_beat_fact_repair_uses_one_model_call(self):
        from worker.longform_semantic import Finding, Review, repair_reviewed_narration

        story = {"chapters": [{"chapter_title": "Open", "beats": [
            self._long_beat("Photo files survive while albums disappear from the library tonight.", "Survive claim"),
            self._long_beat("Every album is restored automatically after the Immich upgrade finishes.", "Restore claim"),
            self._long_beat("The source says albums and photo files are deleted together.", "Source line"),
        ]}]}
        source = "Albums and photo files are both deleted together."
        rewrite_calls = []
        reviews = [
            Review(issues=[
                Finding(beat=0, problem="Unsupported survival claim."),
                Finding(beat=1, problem="Unsupported restore claim."),
            ]),
            Review(issues=[]),
        ]

        def fake_llm(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                return reviews.pop(0)
            if name == "BeatRewrites":
                rewrite_calls.append(json.loads(user))
                return schema(rewrites=[
                    {"beat": 0, "spoken_text": "Albums and photo files are both deleted together."},
                    {"beat": 1, "spoken_text": "The upgrade does not restore albums that were deleted."},
                ])
            raise AssertionError(name)

        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
            repair_reviewed_narration(story, source)
        self.assertEqual(len(rewrite_calls), 1)
        self.assertEqual(len(rewrite_calls[0]["beats"]), 2)
        self.assertIn("deleted together", story["chapters"][0]["beats"][0]["spoken_text"])
        self.assertIn("does not restore", story["chapters"][0]["beats"][1]["spoken_text"])
        self.assertNotIn("survive", story["chapters"][0]["beats"][0]["headline"].lower())

    def test_fact_check_cleans_doubled_function_words(self):
        from worker.longform_semantic import Review, collect_review_issues

        story = {"chapters": [{"beats": [{"spoken_text": "Read the the journal before the upgrade."}]}]}
        seen = {}

        def fake_llm(system, user, schema, attempts=2):
            seen["speech"] = json.loads(user)["speech"]
            return Review(issues=[])

        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm):
            collect_review_issues(story, "Read the journal before the upgrade.")
        self.assertEqual(story["chapters"][0]["beats"][0]["spoken_text"], "Read the journal before the upgrade.")
        self.assertEqual(seen["speech"], ["Read the journal before the upgrade."])

    def test_resume_after_plan_failure_reuses_script_and_narration(self):
        from worker.longform_pipeline import prepare_longform_job

        source = "Albums and photo files are both deleted together during an Immich upgrade."
        storyboard = {
            "title": "Immich upgrade",
            "visual_world": "context_mode",
            "fact_checked": True,
            "source_text": source,
            "evidence_excerpt": source,
            "words": [{"w": "Albums", "start": 0.0, "end": 0.4}],
            "chapters": self._script_chapters(
                "Albums and photo files are both deleted together during the upgrade.",
                "Deleted together",
            ),
        }
        for chapter in storyboard["chapters"]:
            for index, beat in enumerate(chapter["beats"]):
                beat["start_sec"] = float(index)
                beat["end_sec"] = float(index) + 1.0
        job = {
            "id": "job-resume-1",
            "status": "queued",
            "instructions": "Stay close to the source",
            "raw_text": source,
            "source_type": "text",
            "voice_preset": "fenrir_investigative",
            "storyboard_json": {"meta": {"format_mode": "long_16x9"}},
        }
        fingerprint = job_fingerprint(job)
        calls = {"direct": 0, "tts": 0}

        class FakeResult:
            def __init__(self, data):
                self.data = data

        class FakeQuery:
            def select(self, *_a, **_k):
                return self
            def update(self, *_a, **_k):
                return self
            def eq(self, *_a, **_k):
                return self
            def maybe_single(self):
                return self
            def single(self):
                return self
            def execute(self):
                return FakeResult(job)

        class FakeSB:
            def table(self, _name):
                return FakeQuery()

        class FakeCompanion:
            def __init__(self, *_a, **_k):
                pass
            def begin(self, text):
                calls["direct"] += 1
                return text
            def get(self, _name):
                return {"raw_excerpt": source}
            def prepare(self, _script):
                return None

        def boom_direct(*_a, **_k):
            calls["direct"] += 1
            raise AssertionError("script should have been reused")

        def boom_tts(*_a, **_k):
            calls["tts"] += 1
            raise AssertionError("narration should have been reused")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            work = out / "_work"
            work.mkdir()
            (out / "storyboard.json").write_text(json.dumps(storyboard), encoding="utf-8")
            (work / "longform_voiceover.mp3").write_bytes(b"voice")
            write_checkpoint(out, fingerprint, stage="audio_ready")
            self.assertTrue(reusable_script(out, fingerprint))
            self.assertTrue(reusable_audio(out, fingerprint))
            changed = dict(job, instructions="Different brief")
            self.assertFalse(reusable_audio(out, job_fingerprint(changed)))

            with patch("worker.longform_pipeline.ingest_job_source", return_value=source), \
                 patch("worker.longform_pipeline.direct_longform_storyboard", side_effect=boom_direct), \
                 patch("worker.longform_pipeline.synthesize_longform_chapters_audio", side_effect=boom_tts), \
                 patch("worker.longform_pipeline.update_job_status"), \
                 patch("worker.longform_pipeline.compile_micro_beats", return_value={"scenes": [{"spoken_text": "Albums and photo files are both deleted together.", "start_sec": 0, "end_sec": 4}], "total_duration_sec": 4}), \
                 patch("worker.longform_pipeline.validate_micro_beats"), \
                 patch("worker.fetchup_motion.direct", return_value=({"shots": []}, [])), \
                 patch("worker.opening_hooks.prepare_opening_board"), \
                 patch("worker.longform_toolkit.direct_toolkit", return_value={}), \
                 patch("worker.longform_pipeline.illustrated_shots", return_value=[]), \
                 patch("worker.longform_semantic.plan", side_effect=RuntimeError("plan-stage reached")), \
                 patch("worker.companion.Companion", FakeCompanion):
                with self.assertRaisesRegex(RuntimeError, "plan-stage reached"):
                    prepare_longform_job(FakeSB(), job["id"], out)
        self.assertEqual(calls["direct"], 0)
        self.assertEqual(calls["tts"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
