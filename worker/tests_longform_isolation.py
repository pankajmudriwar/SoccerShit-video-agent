import glob
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


def _mock_two_stage_llm(role, system_instruction, user_input, schema_cls=None, **kwargs):
    from worker.longform_director import (
        LongformBeatSchema,
        LongformBlueprintChapter,
        LongformBlueprintSchema,
        LongformChapterBeatsSchema,
    )

    if schema_cls is LongformBlueprintSchema:
        return LongformBlueprintSchema(
            title="OpenAI Skydive vs Simular Agent S vs Vercel agent-desktop",
            hero_tool_name="OpenAI Skydive",
            hero_domain="github.com",
            thumbnail_metric="42% OSWorld",
            thumbnail_circled_word="BENCHMARK",
            thumbnail_category="AGENTS",
            yt_title="OpenAI Skydive vs Simular Agent S vs Vercel agent-desktop",
            yt_description="Full comparison & links on FetchUp.",
            yt_tags=["OpenAI Skydive", "Simular Agent S", "agent-desktop", "open-computer-use"],
            chapters=[
                LongformBlueprintChapter(
                    chapter_title="Why Desktop Agents Fail Today",
                    topic_focus="OpenAI Skydive paradox hook",
                    assigned_source_url="https://github.com/vercel-labs/agent-desktop",
                    takeaway_rule="Inspect accessibility trees before pixel clicking.",
                ),
                LongformBlueprintChapter(
                    chapter_title="OpenAI Skydive Architecture",
                    topic_focus="How Skydive controls browser and OS",
                    assigned_source_url="https://github.com/openai/skydive",
                    takeaway_rule="Keep action loops bounded.",
                ),
                LongformBlueprintChapter(
                    chapter_title="Simular Agent S on OSWorld",
                    topic_focus="42% OSWorld benchmark breakdown",
                    assigned_source_url="https://github.com/simular-ai/Agent-S",
                    takeaway_rule="Planner-worker split beats single prompts.",
                ),
                LongformBlueprintChapter(
                    chapter_title="Vercel agent-desktop CLI",
                    topic_focus="Fast macOS accessibility tree wrapper",
                    assigned_source_url="https://github.com/vercel-labs/agent-desktop",
                    takeaway_rule="Accessibility selectors run 10x faster than OCR.",
                ),
                LongformBlueprintChapter(
                    chapter_title="open-computer-use Local Stack",
                    topic_focus="Self-hosted computer use without lock-in",
                    assigned_source_url="https://github.com/e2b-dev/open-computer-use",
                    takeaway_rule="Sandboxed containers prevent host drift.",
                ),
                LongformBlueprintChapter(
                    chapter_title="Latency and Reliability Trade-Offs",
                    topic_focus="Comparing failure modes across all four",
                    assigned_source_url="",
                    takeaway_rule="Match runtime to task determinism.",
                ),
                LongformBlueprintChapter(
                    chapter_title="Which Agent Should You Ship",
                    topic_focus="Final decision framework and FetchUp guide",
                    assigned_source_url="https://www.fetchup.xyz/category/technology/",
                    takeaway_rule="Read the full pillar guide on FetchUp.",
                ),
            ],
        )

    if schema_cls is LongformChapterBeatsSchema:
        ch_match = re.search(r"Chapter (\d+) of", user_input)
        ch_num = int(ch_match.group(1)) if ch_match else 1
        filler_sentences = [
            f"In chapter {ch_num}, OpenAI Skydive and Simular Agent S handle screen state differently under real desktop load with bounded retries.",
            f"Meanwhile, Vercel agent-desktop queries native accessibility nodes so chapter {ch_num} workflows skip slow pixel OCR across macOS windows.",
            f"Teams pairing open-computer-use with structured verification in stage {ch_num} cut flaky retry loops dramatically while keeping host state isolated.",
            f"Look at the latency curve in step {ch_num}: deterministic accessibility selectors stay predictable even when dialogs move or resize unexpectedly.",
            f"Every action loop in chapter {ch_num} logs typed DOM and UI tree diffs so engineers can audit failures without replaying full screen recordings.",
            f"When you benchmark chapter {ch_num} workloads side by side, structured tool contracts beat raw vision-only clicking on both speed and cost.",
            f"Check FetchUp for the full command reference covering chapter {ch_num} benchmarks, architecture diagrams, and repository setup steps.",
        ]
        b1_text = " ".join(filler_sentences[:3])
        b2_text = " ".join(filler_sentences[3:5])
        b3_text = " ".join(filler_sentences[5:])
        return LongformChapterBeatsSchema(
            beats=[
                LongformBeatSchema(
                    beat_type="if_diagram",
                    headline=f"Stage {ch_num}: Skydive & Agent S",
                    sublabel="Accessibility vs Vision",
                    spoken_text=b1_text,
                    diagram_kind="flowPath",
                    diagram_nodes=[f"Ch{ch_num} Input", f"Skydive Step {ch_num}", f"Agent S Output {ch_num}"],
                ),
                LongformBeatSchema(
                    beat_type="code_walkthrough",
                    headline=f"Stage {ch_num}: agent-desktop CLI",
                    sublabel="Terminal Execution",
                    spoken_text=b2_text,
                    code_lines=[f"# Chapter {ch_num}", f"npx agent-desktop snapshot --ch {ch_num}"],
                ),
                LongformBeatSchema(
                    beat_type="evidence_capture",
                    headline=f"Stage {ch_num}: open-computer-use",
                    sublabel="Repository Proof",
                    spoken_text=b3_text,
                    source_url="https://github.com/vercel-labs/agent-desktop",
                ),
            ]
        )
    raise AssertionError(f"Unexpected schema_cls: {schema_cls}")


class TestLongformIsolation(unittest.TestCase):
    def test_default_format_mode_is_short_9x16_and_uploader_preserves_shorts(self):
        from worker.youtube_uploader import build_youtube_upload_body

        short_job = {
            "id": "job-short-1",
            "publish_mode": "review_before_upload",
            "yt_title": "DuckDB in 45 Seconds",
            "yt_description": "Local SQL analytics.",
            "yt_tags": ["DuckDB"],
            "storyboard_json": {"meta": {"voice_preset": "fenrir_investigative"}},
        }
        body_short = build_youtube_upload_body(short_job)
        self.assertIn("#Shorts", body_short["snippet"]["description"])
        self.assertEqual(body_short["snippet"]["tags"], ["DuckDB"])

        long_job = {
            "id": "job-long-1",
            "publish_mode": "review_before_upload",
            "yt_title": "OpenAI Skydive vs Agent S",
            "yt_description": "Full engineering breakdown.",
            "yt_tags": ["Open Source", "AI"],
            "storyboard_json": {
                "meta": {
                    "format_mode": "long_16x9",
                    "chapter_timestamps_text": "00:00 Paradox Hook\n01:15 Skydive",
                }
            },
        }
        body_long = build_youtube_upload_body(long_job)
        self.assertNotIn("#shorts", body_long["snippet"]["description"].lower())
        self.assertIn("00:00 Paradox Hook", body_long["snippet"]["description"])

    def test_main_routes_default_job_to_shorts_not_longform(self):
        import worker.main as wmain

        fake_sb = MagicMock()
        fake_sb.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data = {
            "id": "job-default-short",
            "status": "queued",
            "source_type": "text",
            "raw_text": "DuckDB short",
            "storyboard_json": {"meta": {}},
        }
        with patch.object(wmain, "get_supabase_admin", return_value=fake_sb), \
             patch("worker.config.get_genai_client", return_value=MagicMock()), \
             patch("worker.main.save_github_run_id"), \
             patch("worker.main.is_job_cancelled", return_value=True), \
             patch("worker.main.process_longform_render_job") as m_lf:
            wmain.process_render_job("job-default-short")
        m_lf.assert_not_called()

    def test_two_stage_director_word_budget_entities_and_sanitization(self):
        from worker.longform_director import direct_longform_storyboard, extract_clean_urls

        raw_thoughts = (
            "Compare OpenAI Skydive vs Simular Agent S vs Vercel agent-desktop vs open-computer-use. "
            "Check `https://www.fetchup.xyz/category/technology/` and https://github.com/vercel-labs/agent-desktop."
        )
        urls = extract_clean_urls(raw_thoughts)
        self.assertEqual(urls, [
            "https://www.fetchup.xyz/category/technology/",
            "https://github.com/vercel-labs/agent-desktop",
        ])
        for u in urls:
            self.assertFalse(u.endswith("`"))

        with patch("worker.longform_director.call_with_fallback", side_effect=_mock_two_stage_llm):
            sb = direct_longform_storyboard(
                genai_client=None,
                source_text=raw_thoughts,
                target_duration_min=7,
            )

        self.assertEqual(sb["format_mode"], "long_16x9")
        self.assertGreaterEqual(len(sb["chapters"]), 6)
        self.assertLessEqual(len(sb["chapters"]), 8)
        self.assertGreaterEqual(sb["total_words"], 900)
        self.assertTrue(sb["chapter_timestamps_text"].startswith("00:00 "))

        all_text = json.dumps(sb)
        for ent in ("Skydive", "Agent S", "agent-desktop", "open-computer-use"):
            self.assertIn(ent, all_text)

        self.assertNotIn("the link in the description", all_text.lower())
        self.assertNotIn("specifically in", all_text.lower())
        self.assertIsNone(re.search(r"match .* to your actual constraint", all_text.lower()))
        for ch in sb["chapters"]:
            for b in ch["beats"]:
                self.assertNotIn("http://", b["spoken_text"])
                self.assertNotIn("https://", b["spoken_text"])

    def test_director_raises_runtime_error_when_llm_fails_no_garbage_fallback(self):
        from worker.longform_director import direct_longform_storyboard

        with patch("worker.longform_director.call_with_fallback", side_effect=RuntimeError("503 down")):
            with self.assertRaises(RuntimeError):
                direct_longform_storyboard(genai_client=None, source_text="OpenAI Skydive")

    def test_blank_screenshot_guard_subtitle_chunks_and_tail_padding(self):
        from worker.longform_renderer import (
            TAIL_PAD_SEC,
            capture_evidence_screenshot,
            chunk_subtitle_phrases,
            is_blank_or_low_variance_image,
        )

        self.assertGreaterEqual(TAIL_PAD_SEC, 0.65)
        chunks = chunk_subtitle_phrases(
            "OpenAI Skydive and Simular Agent S execute desktop tasks while Vercel agent-desktop reads macOS accessibility trees directly.",
            max_words=10,
        )
        self.assertGreaterEqual(len(chunks), 2)
        for c in chunks:
            self.assertLessEqual(len(c.split()), 14)

        with tempfile.TemporaryDirectory() as tmp:
            blank_png = Path(tmp) / "blank.png"
            Image.new("RGB", (1280, 720), (255, 255, 255)).save(blank_png)
            self.assertTrue(is_blank_or_low_variance_image(blank_png))

            rich_png = Path(tmp) / "rich.png"
            im = Image.new("RGB", (1280, 720), (245, 241, 232))
            draw = ImageDraw.Draw(im)
            draw.rectangle([80, 80, 620, 640], fill=(15, 23, 42))
            draw.rectangle([680, 120, 1180, 560], fill=(37, 99, 235))
            im.save(rich_png)
            self.assertFalse(is_blank_or_low_variance_image(rich_png))

            fake_page = MagicMock()
            fake_page.url = "https://github.com/vercel-labs/agent-desktop"
            fake_page.goto.return_value = MagicMock(status=200)
            fake_page.evaluate.return_value = "A" * 120
            fake_page.screenshot.side_effect = lambda path: Image.new("RGB", (1280, 720), (255, 255, 255)).save(path)
            fake_browser = MagicMock()
            fake_browser.new_page.return_value = fake_page

            ev_out = Path(tmp) / "ev.png"
            ok = capture_evidence_screenshot(fake_browser, "https://github.com/vercel-labs/agent-desktop", ev_out)
            self.assertFalse(ok)
            self.assertFalse(ev_out.exists())

    def test_longform_thumbnail_renders_1280x720_cleanly(self):
        from worker.longform_thumbnail import generate_longform_thumbnail

        with tempfile.TemporaryDirectory() as tmp:
            out_png = Path(tmp) / "thumb_16x9.png"
            res = generate_longform_thumbnail(
                out_png,
                {
                    "title": "OpenAI Skydive vs Agent S",
                    "hero_tool_name": "Skydive",
                    "thumbnail_metric": "42% OSWorld",
                    "thumbnail_circled_word": "BENCHMARK",
                    "thumbnail_category": "AGENTS",
                },
            )
            self.assertTrue(res["ok"])
            with Image.open(out_png) as im:
                self.assertEqual(im.size, (1280, 720))

    def test_workflows_zero_schedule_and_longform_isolated(self):
        wf_files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
        self.assertGreaterEqual(len(wf_files), 5)
        for wf in wf_files:
            parsed = yaml.safe_load(Path(wf).read_text(encoding="utf-8"))
            on_block = parsed.get("on") or parsed.get(True) or {}
            self.assertNotIn("schedule", on_block, f"schedule found in {wf}")

        lf_wf = yaml.safe_load((ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8"))
        lf_on = lf_wf.get("on") or lf_wf.get(True) or {}
        self.assertEqual(set(lf_on["repository_dispatch"]["types"]), {"render_longform", "scout_longform_trends"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
