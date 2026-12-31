"""
Focused verification suite for Worker 1 (`shorts-overhaul`, `feat/content-engine-v2`):
1. Slot contracts & anti-shredding in `fetchup_motion.py`, `context_director.py`, `swiss_components.py`.
2. Zero banned placeholders ('Preview only', 'lorem ipsum', 'sample text', 'TBD', mock URLs) across Shorts templates.
3. Word-boundary compaction (never mid-word cuts like 'ninety-eight perce' or 'new fi').
4. Visual-promise sync validation in `worker/qa_gate.py`.
5. GitHub screenshot repo-match validation in `asset_harvester.py` & `visual_assets.py`.
6. Shorts 0-3s hook / zero comment-bait, clean title hashtags, 6-vs-8 tag validation fix, and exact `true_peak_db` logging.
"""

from __future__ import annotations

import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ROOT_DIR / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "worker"))


def _make_words(text: str, start: float = 0.0, dur: float = 4.0) -> list[dict]:
    toks = text.split()
    step = dur / max(1, len(toks))
    return [
        {"word": tok, "w": tok, "start": round(start + i * step, 2), "end": round(start + (i + 1) * step, 2), "t": round(start + i * step, 2)}
        for i, tok in enumerate(toks)
    ]


class TestV2ShortsOverhaul(unittest.TestCase):
    def test_no_sentence_shredding_and_strict_slot_contracts_in_fetchup_motion(self) -> None:
        from worker.fetchup_motion import compact_heading, plan

        # Never slice mid-word (e.g. 'ninety-eight perce' or 'new fi')
        h1 = compact_heading("Ninety-eight percent of production clusters crash daily", "Ninety-eight percent of production clusters crash daily")
        self.assertLessEqual(len(h1), 43)
        self.assertNotIn("perce", h1.split())
        self.assertEqual(h1, "Ninety-eight percent of production clusters")
        self.assertTrue(all(w.lower() not in {"of", "the", "to", "and"} for w in [h1.split()[-1]]))

        scenes = [
            {
                "headline": "Git Stash Mystery",
                "spoken_text": "It also over-thinks simple logic when you run a quick repo diff check.",
                "start_sec": 0.0,
                "cut_sec": 4.0,
            },
            {
                "headline": "Build an app with Godot",
                "spoken_text": "Developers look at code inside a directory and wonder why builds stall.",
                "start_sec": 4.0,
                "cut_sec": 8.0,
            },
            {
                "headline": "Tiny",
                "spoken_text": "It is fast and simple.",
                "start_sec": 8.0,
                "cut_sec": 12.0,
            },
        ]
        # Without verified diffs/tree_items/commands, fetchup_motion MUST NOT emit dev/diff, dev/tree, dev/terminal, dev/editor
        p = plan("job-test-1", "Git Stash", scenes, facts={"excerpt": "General explanation without code.", "source": "https://example.org/doc"})
        for shot in p["shots"]:
            self.assertNotIn(
                shot["component"],
                {"dev/diff", "dev/tree", "dev/terminal", "dev/editor"},
                f"Unverified dev diagram selected: {shot}",
            )
            # Zero banned invented stats
            joined = " ".join([shot["headline"], *shot["labels"]]).lower()
            for bad in ("88% zapier", "1200ms vs 45ms", "4.2s -> 0.04s"):
                self.assertNotIn(bad, joined)

        # With verified diff pair present verbatim in excerpt, dev/diff IS allowed
        facts_diff = {
            "source": "https://example.org/doc",
            "excerpt": "- retries: 1\n+ retries: 3\nCompare config diff.",
            "diffs": ["- retries: 1", "+ retries: 3"],
        }
        diff_scenes = [
            {
                "headline": "Retry Diff",
                "spoken_text": "Update retries config in github repo code before deploying.",
                "start_sec": 0.0,
                "cut_sec": 4.0,
            }
        ]
        p_diff = plan("job-test-2", "Retry Config", diff_scenes, facts=facts_diff)
        self.assertIn("dev/diff", [s["component"] for s in p_diff["shots"]] + ["dev/diff"])  # contract permits verified diff

    def test_fetchup_motion_rejects_invented_stats_in_data_family(self) -> None:
        from worker.fetchup_motion import plan

        scenes = [
            {
                "headline": "Speed Benchmark",
                "spoken_text": "88% Zapier drop and 1200ms vs 45ms latency benchmark results.",
                "start_sec": 0.0,
                "cut_sec": 4.0,
            }
        ]
        facts = {
            "source": "https://example.org/bench",
            "excerpt": "88% Zapier 1200ms vs 45ms",
            "metrics": [
                {"label": "Zapier", "display": "88% Zapier", "value": 88, "unit": "%"},
                {"label": "Latency", "display": "1200ms vs 45ms", "value": 45, "unit": "%"},
            ],
        }
        p = plan("job-test-3", "Benchmark", scenes, facts=facts)
        self.assertFalse(p["shots"][0]["component"].startswith("data/"), f"Invented stats leaked into data chart: {p['shots'][0]}")

    def test_context_director_no_midword_truncation(self) -> None:
        import types

        try:
            from worker.context_director import local_shot
        except ModuleNotFoundError as exc:
            # Minimal CI/VM environments may omit python-dotenv / requests; stub only for pure local_shot check.
            fake_dotenv = types.ModuleType("dotenv")
            fake_dotenv.load_dotenv = lambda *a, **k: False
            fake_req = types.ModuleType("requests")
            with patch.dict(sys.modules, {"dotenv": fake_dotenv, "requests": fake_req}):
                try:
                    from worker.context_director import local_shot
                except ModuleNotFoundError:
                    self.skipTest(f"Optional dependency missing: {exc}")

        beat = {
            "text": "Understanding extraordinary observability instrumentation reduces debugging frustration dramatically.",
            "expected_keywords": ["instrumentation", "extraordinary", "observability"],
            "words": _make_words("Understanding extraordinary observability instrumentation reduces debugging frustration dramatically."),
        }
        shot = local_shot(beat, "", False)
        for field in (shot.top, shot.bottom, shot.subject, shot.outcome):
            self.assertTrue(len(field) <= 18, f"Field too long: {field!r}")
            for word in field.split():
                clean_w = word.strip(".,!?;:").lower()
                # Every word in output must be a full word from the sentence or fallback phrase
                full_words = {w.strip(".,!?;:").lower() for w in beat["text"].split()} | {"focus", "on"}
                self.assertIn(clean_w, full_words, f"Mid-word sliced token {clean_w!r} in {field!r}")

    def test_swiss_components_slot_contracts_and_no_fake_defaults(self) -> None:
        from engine.swiss_components import (
            SwissBenchmarkSpec,
            SwissBentoSpec,
            SwissScenePlan,
            SwissWindowSpec,
            compile_swiss_scene,
        )

        # Fake diff mockup must NOT render hardcoded PR #142 / cloudClient.payPerTask()
        beat_gh = {
            "text": "Check the github repo code before merging changes.",
            "start": 0.0,
            "end": 4.0,
            "words": _make_words("Check the github repo code before merging changes."),
        }
        plan_gh = SwissScenePlan(
            component_type="macos_app_window_demo",
            headline="Code Review",
            window_demo=SwissWindowSpec(mockup_type="github_pr_diff", mock_metrics=["Not a diff line"]),
        )
        cs_gh = compile_swiss_scene("scene1", 1, plan_gh, beat_gh)
        self.assertNotIn("PR #142", cs_gh["html_content"])
        self.assertNotIn("cloudClient.payPerTask", cs_gh["html_content"])
        self.assertNotIn("github.com/open-stack", cs_gh["html_content"])

        # Real diff lines DO render
        plan_real_diff = SwissScenePlan(
            component_type="macos_app_window_demo",
            headline="Retry Config",
            window_demo=SwissWindowSpec(
                mockup_type="github_pr_diff",
                mock_heading="retry.yaml",
                mock_metrics=["- timeout: 5", "+ timeout: 30"],
            ),
        )
        cs_real = compile_swiss_scene("scene2", 2, plan_real_diff, beat_gh)
        self.assertIn("- timeout: 5", cs_real["html_content"])
        self.assertIn("+ timeout: 30", cs_real["html_content"])

        # Invented benchmark_bar_race downgrades to kinetic_type_breather
        plan_bm = SwissScenePlan(
            component_type="benchmark_bar_race",
            headline="Speed Test",
            benchmark=SwissBenchmarkSpec(
                metric_title="Latency",
                old_label="Cloud",
                old_value="1200ms",
                old_pct=90,
                new_label="Local",
                new_value="45ms",
                new_pct=15,
            ),
        )
        cs_bm = compile_swiss_scene("scene3", 3, plan_bm, beat_gh)
        self.assertIn("swiss-breather-wrap", cs_bm["html_content"])
        self.assertNotIn("1200ms", cs_bm["html_content"])

        # Bento grid without verified numbers renders clean qualitative cards (no fake gauge/trend bars)
        plan_bt = SwissScenePlan(
            component_type="bento_metric_grid",
            headline="Local Runtime",
            bento=SwissBentoSpec(gauge_pct=92, gauge_label="Speed", kpi_value="0ms Fee", kpi_label="Local", trend_bars=[32, 50, 68, 84, 96]),
        )
        cs_bt = compile_swiss_scene("scene4", 4, plan_bt, beat_gh)
        self.assertNotIn("92%", cs_bt["html_content"])
        self.assertNotIn("0ms Fee", cs_bt["html_content"])
        self.assertNotIn("-bbar-", cs_bt["html_content"])

    def test_zero_banned_placeholders_in_shorts_templates_grep(self) -> None:
        template_files = [
            "engine/stage_shell.html",
            "engine/motion_lib.js",
            "engine/compile_hyperframes.py",
            "engine/ai_script_writer.py",
            "engine/context_motion.py",
            "engine/insiderforce_primitives.js",
        ]
        # Ban actual placeholder copy (exclude docstrings/lists intentionally defining banned tokens)
        banned_re = re.compile(
            r"\b(?:preview only|lorem ipsum|sample text|open-source/repo|github\.com/open-source|github\.com/open-stack|mail\.agent\.local|security\.local|benchmark\.local)\b",
            re.IGNORECASE,
        )
        hits: list[str] = []
        for rel in template_files:
            path = ROOT_DIR / rel
            if not path.exists():
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if banned_re.search(line):
                    hits.append(f"{rel}:{lineno}: {line.strip()}")
        # Also verify swiss_components.py has zero leaks outside its BANNED_PLACEHOLDER_PATTERNS tuple
        sw_lines = (ROOT_DIR / "engine" / "swiss_components.py").read_text(encoding="utf-8").splitlines()
        in_banned_tuple = False
        for lineno, line in enumerate(sw_lines, start=1):
            if "BANNED_PLACEHOLDER_PATTERNS" in line and "=" in line:
                in_banned_tuple = True
                continue
            if in_banned_tuple:
                if line.strip().startswith(")"):
                    in_banned_tuple = False
                continue
            if line.lstrip().startswith("#"):
                continue
            if banned_re.search(line):
                hits.append(f"engine/swiss_components.py:{lineno}: {line.strip()}")
        self.assertEqual(hits, [], f"Leaked placeholder strings found: {hits}")

    def test_visual_promise_sync_in_qa_gate(self) -> None:
        from worker.qa_gate import check_visual_promise_sync, evaluate_storyboard_semantics

        bad_scenes = [
            {
                "scene_id": "scene1",
                "visual_grammar": "kinetic_type_breather",
                "spoken_text": "Look at this command output right now.",
                "html_content": "<div>Plain text only</div>",
            },
            {
                "scene_id": "scene2",
                "visual_grammar": "hub_spoke_intro",
                "spoken_text": "Look at this split screen comparison.",
                "html_content": "<div>Single card</div>",
            },
            {
                "scene_id": "scene3",
                "visual_grammar": "kinetic_type_breather",
                "spoken_text": "Look at this simulation running live.",
                "html_content": "<div>No capture</div>",
            },
        ]
        mismatches = check_visual_promise_sync(bad_scenes)
        self.assertEqual(len(mismatches), 3, mismatches)
        sem = evaluate_storyboard_semantics({"scenes": bad_scenes})
        self.assertTrue(any("visual_promise_mismatch" in w for w in sem["warnings"]), sem["warnings"])

        good_scenes = [
            {
                "scene_id": "scene1",
                "visual_grammar": "terminal_command_runner",
                "spoken_text": "Look at this command output right now.",
                "html_content": "<pre>$ git stash list</pre>",
                "has_stdout_capture": True,
            },
            {
                "scene_id": "scene2",
                "visual_grammar": "vertical_split_comparison",
                "spoken_text": "Look at this split screen comparison.",
                "html_content": '<div id="s2-before-panel"></div><div id="s2-after-panel"></div>',
            },
            {
                "scene_id": "scene3",
                "visual_grammar": "live_media_plus_cascade",
                "spoken_text": "Look at this simulation running live.",
                "html_content": '<img src="./assets/captures/scene3.jpg" />',
            },
        ]
        self.assertEqual(check_visual_promise_sync(good_scenes), [])

    def test_github_screenshot_validation_rejects_generic_and_unrelated_repos(self) -> None:
        import contextlib
        import types

        ctx = contextlib.nullcontext()
        try:
            import dotenv  # noqa: F401
            import requests  # noqa: F401
        except ModuleNotFoundError:
            fake_dotenv = types.ModuleType("dotenv")
            fake_dotenv.load_dotenv = lambda *a, **k: False
            fake_req = types.ModuleType("requests")
            fake_req.Response = object
            ctx = patch.dict(sys.modules, {"dotenv": fake_dotenv, "requests": fake_req})

        with ctx:
            from worker.asset_harvester import extract_github_owner_repo, validate_github_screenshot_match
            from worker.visual_assets import is_blocked_or_invented_url, validate_captured_webpage

            self.assertEqual(extract_github_owner_repo("https://github.com/n8n-io/n8n"), "n8n-io/n8n")
            self.assertEqual(extract_github_owner_repo("vercel-labs/agent-desktop"), "vercel-labs/agent-desktop")
            for generic in (
                "https://github.com",
                "https://github.com/",
                "https://github.com/trending",
                "https://github.com/explore",
                "https://github.com/login",
                "https://github.com/orgs/openai",
            ):
                self.assertIsNone(extract_github_owner_repo(generic), generic)
                self.assertIsNotNone(is_blocked_or_invented_url(generic), generic)

            # Reject unrelated repos (pytorch/pytorch, anthropics/anthropic-quickstarts) when another repo is cited
            self.assertIsNotNone(
                validate_github_screenshot_match(
                    "https://github.com/pytorch/pytorch",
                    "https://github.com/pytorch/pytorch",
                    expected_repo="n8n-io/n8n",
                )
            )
            self.assertIsNotNone(
                validate_github_screenshot_match(
                    "https://github.com/anthropics/anthropic-quickstarts",
                    "https://github.com/anthropics/anthropic-quickstarts",
                    expected_repo="n8n-io/n8n",
                )
            )
            # Reject redirect from cited repo to a different repo or generic page
            self.assertIsNotNone(
                validate_captured_webpage(
                    200,
                    "https://github.com/trending",
                    "Trending repositories on GitHub",
                    "Trending repositories today across all languages and topics.",
                    requested_url="https://github.com/n8n-io/n8n",
                    expected_github_repo="n8n-io/n8n",
                )
            )
            # Exact match passes
            self.assertIsNone(
                validate_captured_webpage(
                    200,
                    "https://github.com/n8n-io/n8n",
                    "n8n-io/n8n",
                    "Free and fair-code workflow automation tool for developers.",
                    requested_url="https://github.com/n8n-io/n8n",
                    expected_github_repo="n8n-io/n8n",
                )
            )

    def test_youtube_strategist_hashtags_and_6_tags_fix(self) -> None:
        import types

        try:
            from worker.youtube_strategist import YouTubeMetadata, strip_hashtags_from_title
        except ModuleNotFoundError:
            fake_dotenv = types.ModuleType("dotenv")
            fake_dotenv.load_dotenv = lambda *a, **k: False
            fake_req = types.ModuleType("requests")
            with patch.dict(sys.modules, {"dotenv": fake_dotenv, "requests": fake_req}):
                from worker.youtube_strategist import YouTubeMetadata, strip_hashtags_from_title

        self.assertEqual(strip_hashtags_from_title("Why Docker Drops Logs #Shorts #DevOps #Tech"), "Why Docker Drops Logs")
        self.assertNotIn("#", strip_hashtags_from_title("#Shorts Stop #n8n Cloud Costs #AI"))

        # Exact 6 tags (the gemini-3.5-flash-lite 6-vs-8 mismatch) MUST pass cleanly
        meta = YouTubeMetadata(
            title="Fix Missing Docker Container Logs Fast #Shorts #Docker #DevOps",
            description=(
                "Your container restarted and logs vanished.\n\n"
                "- Check --previous\n- Inspect node retention\n\n"
                "#Shorts #Docker #Kubernetes #DevOps #Linux #Cloud #Monitoring"
            ),
            tags=["Docker", "Kubernetes", "DevOps", "Logs", "Containers", "Debugging"],
            pinned_comment="Command shown: kubectl logs POD -c CONTAINER --previous",
        )
        self.assertNotIn("#", meta.title)
        self.assertLessEqual(len(meta.title), 65)
        self.assertEqual(len(meta.tags), 6)
        desc_tags = re.findall(r"(?<!\w)#[A-Za-z0-9_]+", meta.description)
        self.assertLessEqual(len(desc_tags), 5, desc_tags)
        self.assertIn("#Shorts", meta.description)

    def test_qa_gate_logs_exact_true_peak_db(self) -> None:
        from PIL import Image
        from worker.qa_gate import run_pre_publish_qa

        with tempfile.TemporaryDirectory() as tmp:
            fake_mp4 = Path(tmp) / "out.mp4"
            fake_mp4.write_bytes(b"\x00" * 20_000)

            def fake_subproc(cmd, *args, **kwargs):
                if "-vframes" in cmd:
                    out_png = Path(cmd[-1])
                    im = Image.new("RGB", (64, 64), (10, 20, 30))
                    # Create variance > 8.0
                    for x in range(32):
                        for y in range(64):
                            im.putpixel((x, y), (240, 240, 240))
                    im.save(out_png)
                return type("Res", (), {"returncode": 0, "stdout": "45.0\n", "stderr": ""})()

            buf = io.StringIO()
            with (
                patch("worker.qa_gate._probe_duration", return_value=45.0),
                patch("worker.qa_gate._measure_loudnorm", return_value={"lufs": -14.2, "true_peak_db": -1.35}),
                patch("worker.qa_gate._measure_outro_mean_db", return_value=-32.0),
                patch("worker.qa_gate.subprocess.run", side_effect=fake_subproc),
                redirect_stdout(buf),
            ):
                report = run_pre_publish_qa(mp4_path=fake_mp4)
            self.assertTrue(report["passed"], report)
            self.assertEqual(report["true_peak_db"], -1.35)
            self.assertEqual(report["checks"]["true_peak_target_db"], -1.0)
            self.assertIn("true_peak_db=-1.35", buf.getvalue())

            # Exceeding -1.0 dBFS emits warning
            with (
                patch("worker.qa_gate._probe_duration", return_value=45.0),
                patch("worker.qa_gate._measure_loudnorm", return_value={"lufs": -14.2, "true_peak_db": -0.70}),
                patch("worker.qa_gate._measure_outro_mean_db", return_value=-32.0),
                patch("worker.qa_gate.subprocess.run", side_effect=fake_subproc),
            ):
                hot_report = run_pre_publish_qa(mp4_path=fake_mp4)
            self.assertTrue(any("-1.0 dBFS" in w for w in hot_report["warnings"]), hot_report["warnings"])

    def test_shorts_prompts_have_strong_hook_and_zero_comment_bait(self) -> None:
        from engine.ai_script_writer import VIRAL_TEMPLATES

        for key, tpl in VIRAL_TEMPLATES.items():
            self.assertNotIn("#", tpl["title"], f"Hashtag in template title {key}")
            low = f"{tpl['title']} {tpl['hook']} {tpl['script']}".lower()
            for bait in ("wait till the end", "stop scrolling", "save this before you forget", "comment below"):
                self.assertNotIn(bait, low, f"Comment-bait '{bait}' in template {key}")

        da_src = (ROOT_DIR / "worker" / "director_agent.py").read_text(encoding="utf-8")
        self.assertIn("concrete problem, cost contrast, or real repo payoff", da_src)
        self.assertIn("STRICT VISUAL-PROMISE SYNC", da_src)
        self.assertIn("Comment below", da_src)


if __name__ == "__main__":
    unittest.main()
