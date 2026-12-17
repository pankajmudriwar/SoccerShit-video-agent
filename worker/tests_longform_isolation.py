import glob
import io
import json
import re
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


def _mock_v4_two_stage_llm(role, system_instruction, user_input, schema_cls=None, **kwargs):
    from worker.longform_director import (
        CuePhraseSchema,
        FocusBoxSchema,
        LongformBeatV4Schema,
        LongformBlueprintChapter,
        LongformBlueprintSchema,
        LongformChapterBeatsV4Schema,
        PipelineNodeSchema,
        TelemetrySeriesSchema,
        TerminalCommandSchema,
        VersusRowSchema,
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
                LongformBlueprintChapter(chapter_title="Why Desktop Agents Break Today", short_stinger_title="Desktop Agent Trap", topic_focus="Paradox hook", assigned_source_url="https://github.com/vercel-labs/agent-desktop", takeaway_rule="Use accessibility trees first."),
                LongformBlueprintChapter(chapter_title="OpenAI Skydive Action Loop", short_stinger_title="Skydive Loop", topic_focus="Skydive architecture", assigned_source_url="https://github.com/openai/skydive", takeaway_rule="Bound retries tightly."),
                LongformBlueprintChapter(chapter_title="Simular Agent S on OSWorld", short_stinger_title="Agent S OSWorld", topic_focus="42% OSWorld", assigned_source_url="https://github.com/vercel-labs/agent-desktop", takeaway_rule="Split planner and worker."),
                LongformBlueprintChapter(chapter_title="Vercel agent-desktop CLI", short_stinger_title="agent-desktop CLI", topic_focus="macOS accessibility tree", assigned_source_url="https://github.com/vercel-labs/agent-desktop", takeaway_rule="Selectors beat OCR."),
                LongformBlueprintChapter(chapter_title="open-computer-use Sandboxing", short_stinger_title="Local Sandboxes", topic_focus="Local containers", assigned_source_url="", takeaway_rule="Isolate host state."),
                LongformBlueprintChapter(chapter_title="Latency and Reliability Curves", short_stinger_title="Latency Curves", topic_focus="Benchmarks", assigned_source_url="", takeaway_rule="Measure p95 latency."),
                LongformBlueprintChapter(chapter_title="Which Agent Should You Ship", short_stinger_title="Final Verdict", topic_focus="Decision framework", assigned_source_url="https://www.fetchup.xyz/category/technology/", takeaway_rule="Check FetchUp guide."),
            ],
        )

    if schema_cls is LongformChapterBeatsV4Schema:
        ch_match = re.search(r"Chapter (\d+) of", user_input)
        ch_num = int(ch_match.group(1)) if ch_match else 1
        s1 = (
            f"Here's why chapter {ch_num} matters: OpenAI Skydive and Simular Agent S don't parse screens the same way, "
            f"and that's where most teams hit brittle timeouts. You're watching native accessibility trees beat raw pixel OCR every single time. "
            f"Whenever a modal shifts by twelve pixels, vision-only agents lose their target and retry from scratch, which burns seconds and tokens."
        )
        s2 = (
            f"When you run Vercel agent-desktop in stage {ch_num}, it's querying structured UI nodes in milliseconds so you don't burn tokens "
            f"re-scanning static menus. We'll trace the exact CLI flags and latency numbers right here. "
            f"Instead of guessing coordinates on a flattened PNG, your script reads the exact button role, bounding box, and live focus state directly."
        )
        s3 = (
            f"Pair open-computer-use with bounded verification in step {ch_num}, and you'll see why deterministic selectors cut retry loops by half. "
            f"Check FetchUp if you want the full reproducible benchmark suite for chapter {ch_num}. "
            f"That's the difference between a fragile weekend demo and an agent you can actually trust on production workflows."
        )
        archs = [
            "kinetic_hook" if ch_num == 1 else "live_pipeline",
            "versus_battle" if ch_num % 2 == 1 else "live_terminal",
            "spotlight_browser" if ch_num in (2, 4) else "telemetry_graph",
        ]
        beats = [
            LongformBeatV4Schema(
                archetype=archs[0],
                headline=f"Stage {ch_num}: Skydive vs Agent S",
                sublabel="Accessibility vs Pixel OCR",
                spoken_text=s1,
                delivery_style="intrigued, leaning in with quiet disbelief, brisk storytelling",
                cue_phrases=[CuePhraseSchema(phrase=f"chapter {ch_num} matters", action="morph", target_index=0)],
                start_metric="18%",
                end_metric="42%",
                metric_unit="OSWorld Score",
                strikethrough_text="Raw Pixel OCR",
                badge_text="42% OSWorld",
                nodes=[
                    PipelineNodeSchema(label=f"Ch{ch_num} Input", sub="UI Tree", tone="neutral"),
                    PipelineNodeSchema(label="agent-desktop", sub="14ms Query", tone="accent"),
                    PipelineNodeSchema(label="Verified Action", sub="Zero Drift", tone="success"),
                ],
            ),
            LongformBeatV4Schema(
                archetype=archs[1],
                headline=f"Stage {ch_num}: Execution Benchmark",
                sublabel="Latency & Determinism",
                spoken_text=s2,
                delivery_style="candid, practical friend-to-friend tone, crisp emphasis on numbers",
                cue_phrases=[CuePhraseSchema(phrase="native accessibility", action="highlight_row", target_index=0)],
                left_title="Vision OCR",
                right_title="agent-desktop",
                rows=[
                    VersusRowSchema(label="Latency", left_val="1.8s", right_val="14ms", winner="right", bar_left_pct=88, bar_right_pct=18),
                    VersusRowSchema(label="Accuracy", left_val="61%", right_val="94%", winner="right", bar_left_pct=61, bar_right_pct=94),
                ],
                verdict_text="agent-desktop runs 10x faster",
                commands=[TerminalCommandSchema(cmd=f"npx agent-desktop snapshot --ch {ch_num}", output_lines=["[ok] 42 nodes", "[ok] 14ms"], focus_note="No OCR", status="ok")],
            ),
            LongformBeatV4Schema(
                archetype=archs[2],
                headline=f"Stage {ch_num}: open-computer-use",
                sublabel="Telemetry & Repo Proof",
                spoken_text=s3,
                delivery_style="confident, grounded engineering breakdown with measured pacing",
                cue_phrases=[CuePhraseSchema(phrase="deterministic selectors", action="draw_alert", target_index=0)],
                series=[TelemetrySeriesSchema(label="Success Rate", points=[22, 44, 68, 84, 93], threshold_pct=75, threshold_label="Prod Target")],
                alert_callout="Threshold cleared at step 4",
                gauge_label="Reliability",
                gauge_pct=93,
                source_url="https://github.com/vercel-labs/agent-desktop" if ch_num == 2 else "https://github.com/openai/skydive",
                callout_label="Verified Repo",
                focus_box=FocusBoxSchema(x_pct=10, y_pct=16, w_pct=76, h_pct=50),
            ),
        ]
        return LongformChapterBeatsV4Schema(beats=beats)

    raise AssertionError(f"Unexpected schema_cls: {schema_cls}")


class TestLongformIsolationV4(unittest.TestCase):
    def test_default_format_mode_is_short_9x16_and_workflows_safe(self):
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

        wf_files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
        self.assertGreaterEqual(len(wf_files), 5)
        for wf in wf_files:
            parsed = yaml.safe_load(Path(wf).read_text(encoding="utf-8"))
            on_block = parsed.get("on") or parsed.get(True) or {}
            self.assertNotIn("schedule", on_block, f"schedule found in {wf}")

        lf_wf = yaml.safe_load((ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8"))
        lf_on = lf_wf.get("on") or lf_wf.get(True) or {}
        self.assertEqual(set(lf_on["repository_dispatch"]["types"]), {"render_longform", "scout_longform_trends"})

    def test_v4_director_word_budget_contractions_and_structure_rules(self):
        from worker.longform_director import direct_longform_storyboard, lint_conversational_chapter

        raw = (
            "OpenAI Skydive vs Simular Agent S vs Vercel agent-desktop vs open-computer-use. "
            "Check `https://www.fetchup.xyz/category/technology/` and https://github.com/vercel-labs/agent-desktop."
        )
        with patch("worker.longform_director.call_with_fallback", side_effect=_mock_v4_two_stage_llm):
            sb = direct_longform_storyboard(genai_client=None, source_text=raw, target_duration_min=8)

        self.assertEqual(sb["engine_version"], "longform_v4")
        self.assertGreaterEqual(len(sb["chapters"]), 7)
        self.assertGreaterEqual(sb["total_words"], 1080)  # 8 * 135

        # Cold open Ch1 Beat 1 = kinetic_hook
        self.assertEqual(sb["chapters"][0]["beats"][0]["archetype"], "kinetic_hook")
        # Ch2 Beat 1 has stinger metadata
        self.assertEqual(sb["chapters"][1]["beats"][0]["stinger"]["badge"], "CH 02")

        all_archs = []
        spotlight_urls = []
        for ch in sb["chapters"]:
            self.assertEqual(lint_conversational_chapter(ch["beats"]), [])
            for b in ch["beats"]:
                self.assertNotEqual(b["archetype"], "chapter_card")
                self.assertNotIn("http://", b["spoken_text"])
                self.assertNotIn("https://", b["spoken_text"])
                all_archs.append(b["archetype"])
                if b["archetype"] == "spotlight_browser":
                    spotlight_urls.append(b["source_url"])

        # No consecutive duplicate archetypes
        for i in range(1, len(all_archs)):
            self.assertNotEqual(all_archs[i], all_archs[i - 1])
        # >= 5 distinct archetypes across 7+ chapters
        self.assertGreaterEqual(len(set(all_archs)), 5)
        # Max 2 spotlight_browser and max 1 per unique URL
        self.assertLessEqual(len(spotlight_urls), 2)
        self.assertEqual(len(spotlight_urls), len(set(spotlight_urls)))

    def test_v41_polish_no_placeholders_focus_box_cue_actions_tokens_colors_and_megabeat_split(self):
        from worker.longform_director import (
            ARCHETYPE_ALLOWED_ACTIONS,
            HIGH_CONTRAST_SERIES_COLORS,
            _enforce_v4_structure_and_sanitization,
            align_beats_and_cues_to_whisper,
        )

        raw_sb = {
            "title": "Local Bot Guide",
            "hero_tool_name": "LocalBot",
            "thumbnail_metric": "14ms",
            "chapters": [
                {
                    "chapter_title": "Hook",
                    "assigned_source_url": "https://github.com/example/bot",
                    "beats": [
                        {
                            "archetype": "kinetic_hook",
                            "headline": "Run Local Inference",
                            "spoken_text": "You're paying cloud fees for a bot that runs locally with token 12345678:ABCDEFGHijklmnop and it is absolutely private.",
                            "start_metric": "",
                            "end_metric": "",
                            "metric_unit": "",
                            "strikethrough_text": "",
                            "focus_box": {"x_pct": 10, "y_pct": 10, "w_pct": 50, "h_pct": 50},
                            "cue_phrases": [{"phrase": "runs locally", "action": "reveal_node", "target_index": 0}],
                        },
                        {
                            "archetype": "spotlight_browser",
                            "headline": "Repo Proof",
                            "spoken_text": "Here's the repository layout.",
                            "source_url": "https://github.com/example/bot",
                            "cue_phrases": [{"phrase": "repository layout", "action": "slash", "target_index": 0}],
                        },
                        {
                            "archetype": "spotlight_browser",
                            "headline": "Duplicate URL Downgrade",
                            "spoken_text": "Notice how local routing cuts latency while keeping retries bounded.",
                            "source_url": "https://github.com/example/bot",
                            "focus_box": {"x_pct": 15, "y_pct": 15, "w_pct": 60, "h_pct": 40},
                            "cue_phrases": [{"phrase": "local routing", "action": "draw_alert", "target_index": 0}],
                        },
                        {
                            "archetype": "telemetry_graph",
                            "headline": "RAM Usage",
                            "y_unit": "GB",
                            "spoken_text": "Illustrative memory stays under 16 GB on desktop.",
                            "series": [{"label": "RAM", "color": "#00ffcc", "points": [6, 10, 14, 15], "threshold_pct": 16}],
                            "cue_phrases": [{"phrase": "stays under", "action": "draw_alert", "target_index": 0}],
                        },
                    ],
                }
            ],
        }
        cleaned = _enforce_v4_structure_and_sanitization(raw_sb)
        all_json = json.dumps(cleaned)
        for bad in ("Deterministic Pass", "Zero Drift", "Setup Overhead", "12345678:ABCDEFGHijklmnop", "#00ffcc", "absolutely private"):
            self.assertNotIn(bad, all_json)
        self.assertIn("YOUR_TELEGRAM_BOT_TOKEN", all_json)

        b0, b1, b2, b3 = cleaned["chapters"][0]["beats"]
        self.assertTrue(b0["start_metric"] and b0["end_metric"] and b0["metric_unit"] and b0["strikethrough_text"])
        self.assertIsNone(b0["focus_box"])
        self.assertIsNotNone(b1["focus_box"])
        self.assertNotEqual(b2["archetype"], "spotlight_browser")
        self.assertIsNone(b2["focus_box"])
        self.assertIsNone(b3["focus_box"])
        self.assertIn(b3["series"][0]["color"], HIGH_CONTRAST_SERIES_COLORS)

        for b in cleaned["chapters"][0]["beats"]:
            allowed = ARCHETYPE_ALLOWED_ACTIONS[b["archetype"]]
            for cp in b["cue_phrases"]:
                self.assertIn(cp["action"], allowed)

        # Mega-beat (> 18s) splits cleanly into 2 alternating beats
        mega_ch = [
            {
                "chapter_index": 1,
                "chapter_title": "Mega",
                "beats": [
                    {
                        "archetype": "live_pipeline",
                        "headline": "Long Explanation",
                        "spoken_text": "First sentence explains the local runner. Second sentence explains bounded retries.",
                        "cue_phrases": [{"phrase": "local runner", "action": "reveal_node", "target_index": 0}],
                    }
                ],
            }
        ]
        mega_words = [
            {"w": "First", "start": 0.1, "end": 1.0},
            {"w": "sentence", "start": 1.1, "end": 3.0},
            {"w": "explains", "start": 3.1, "end": 6.0},
            {"w": "the", "start": 6.1, "end": 8.0},
            {"w": "local", "start": 8.1, "end": 10.0},
            {"w": "runner.", "start": 10.1, "end": 12.0},
            {"w": "Second", "start": 12.1, "end": 15.0},
            {"w": "sentence", "start": 15.1, "end": 18.0},
            {"w": "explains", "start": 18.1, "end": 21.0},
            {"w": "bounded", "start": 21.1, "end": 24.0},
            {"w": "retries.", "start": 24.1, "end": 26.0},
        ]
        aligned = align_beats_and_cues_to_whisper(mega_ch, [mega_words], chapter_durations=[26.5])
        split_beats = aligned["chapters"][0]["beats"]
        self.assertEqual(len(split_beats), 2)
        self.assertNotEqual(split_beats[0]["archetype"], split_beats[1]["archetype"])
        for sb_b in split_beats:
            self.assertLessEqual(sb_b["end_sec"] - sb_b["start_sec"], 18.0)

    def test_whisper_word_anchoring_and_karaoke_caption_groups(self):
        from worker.longform_director import align_beats_and_cues_to_whisper

        chapters = [
            {
                "chapter_index": 1,
                "chapter_title": "Hook",
                "beats": [
                    {
                        "archetype": "kinetic_hook",
                        "spoken_text": "Here is why agents fail today.",
                        "cue_phrases": [{"phrase": "agents fail today", "action": "slash", "target_index": 0}],
                    },
                    {
                        "archetype": "live_pipeline",
                        "spoken_text": "Now watch native accessibility trees run fast.",
                        "cue_phrases": [{"phrase": "accessibility trees run", "action": "reveal_node", "target_index": 1}],
                    },
                ],
            }
        ]
        # Synthetic variable-speed Whisper words: Beat 1 takes 4.2s, Beat 2 starts at 4.5s
        words = [
            {"w": "Here", "start": 0.10, "end": 0.35},
            {"w": "is", "start": 0.40, "end": 0.55},
            {"w": "why", "start": 0.60, "end": 0.90},
            {"w": "agents", "start": 1.20, "end": 2.10},
            {"w": "fail", "start": 2.20, "end": 3.10},
            {"w": "today.", "start": 3.20, "end": 4.20},
            {"w": "Now", "start": 4.50, "end": 4.80},
            {"w": "watch", "start": 4.85, "end": 5.10},
            {"w": "native", "start": 5.15, "end": 5.50},
            {"w": "accessibility", "start": 5.55, "end": 6.10},
            {"w": "trees", "start": 6.15, "end": 6.50},
            {"w": "run", "start": 6.55, "end": 6.80},
            {"w": "fast.", "start": 6.85, "end": 7.20},
        ]
        aligned = align_beats_and_cues_to_whisper(chapters, [words], chapter_durations=[7.4])
        b1, b2 = aligned["chapters"][0]["beats"]
        self.assertEqual(b1["start_sec"], 0.0)
        self.assertAlmostEqual(b2["start_sec"], 4.50, places=2)
        self.assertAlmostEqual(b1["end_sec"], 4.50, places=2)
        self.assertAlmostEqual(b1["cue_events"][0]["t_sec"], 1.20, places=2)
        self.assertAlmostEqual(b2["cue_events"][0]["t_sec"], 1.05, places=2)  # 5.55 - 4.50
        self.assertGreaterEqual(len(aligned["caption_groups"]), 2)
        for cg in aligned["caption_groups"]:
            self.assertLessEqual(len(cg["words"]), 6)

    def test_playwright_v4_all_six_archetypes_animate_and_benchmark_fps(self):
        from playwright.sync_api import sync_playwright

        stage_html = ROOT / "engine" / "longform_stage.html"
        with tempfile.TemporaryDirectory() as tmp:
            spot_png = Path(tmp) / "spot.png"
            im = Image.new("RGB", (1280, 720), (240, 244, 248))
            ImageDraw.Draw(im).rectangle([100, 100, 900, 500], fill=(37, 99, 235))
            im.save(spot_png)

            samples = [
                {"archetype": "kinetic_hook", "headline": "42% OSWorld", "start_metric": "18", "end_metric": "42", "strikethrough_text": "Pixel OCR", "badge_text": "Verified"},
                {"archetype": "live_pipeline", "headline": "Accessibility Flow", "nodes": [{"label": "Input", "sub": "DOM", "tone": "neutral"}, {"label": "Core", "sub": "14ms", "tone": "accent"}, {"label": "Out", "sub": "OK", "tone": "success"}]},
                {"archetype": "versus_battle", "headline": "OCR vs CLI", "left_title": "OCR", "right_title": "CLI", "rows": [{"label": "Speed", "left_val": "1.8s", "right_val": "14ms", "winner": "right", "bar_left_pct": 88, "bar_right_pct": 18}], "verdict_text": "CLI wins"},
                {"archetype": "live_terminal", "headline": "CLI Walkthrough", "commands": [{"cmd": "npx agent-desktop snapshot", "output_lines": ["[ok] 14ms"], "focus_note": "Zero OCR", "status": "ok"}]},
                {"archetype": "telemetry_graph", "headline": "Success Curve", "series": [{"label": "Rate", "points": [20, 45, 72, 93], "threshold_pct": 75}], "alert_callout": "Cleared", "gauge_pct": 93},
                {"archetype": "spotlight_browser", "headline": "GitHub Repo", "source_url": "https://github.com/vercel-labs/agent-desktop", "captured_image_uri": spot_png.resolve().as_uri(), "callout_label": "Repo"},
            ]
            meta = {
                "total_duration_sec": 30.0,
                "total_chapters": 7,
                "caption_groups": [
                    {"start_sec": 0.0, "end_sec": 3.5, "words": [{"w": "OpenAI", "start": 0.1, "end": 0.6}, {"w": "Skydive", "start": 0.6, "end": 1.5}, {"w": "runs", "start": 1.5, "end": 2.9}]}
                ],
            }

            errors = []
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                try:
                    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
                    page.on("pageerror", lambda err: errors.append(str(err)))
                    page.goto(stage_html.resolve().as_uri(), wait_until="domcontentloaded")

                    t_bench0 = time.monotonic()
                    shot_count = 0
                    for idx, b in enumerate(samples):
                        beat = dict(b, start_sec=0.0, end_sec=4.0, chapter_index=idx + 1, chapter_title=f"Ch {idx + 1}")
                        page.evaluate("([b, m]) => window.__loadBeat(b, m)", [beat, meta])
                        page.evaluate("([lt, at]) => window.__setTime(lt, at)", [0.4, 0.4])
                        j1 = page.screenshot(type="jpeg", quality=90)
                        page.evaluate("([lt, at]) => window.__setTime(lt, at)", [2.8, 2.8])
                        j2 = page.screenshot(type="jpeg", quality=90)
                        shot_count += 2

                        im1 = Image.open(io.BytesIO(j1)).convert("RGB")
                        im2 = Image.open(io.BytesIO(j2)).convert("RGB")
                        diff = ImageChops.difference(im1, im2).getbbox()
                        self.assertIsNotNone(diff, f"Archetype {b['archetype']} showed zero pixel change between t=0.4s and t=2.8s")
                    elapsed = max(0.01, time.monotonic() - t_bench0)
                    print(f"[Bench1920x1080] {shot_count} JPEG frames in {elapsed:.2f}s ({shot_count / elapsed:.2f} fps)")
                finally:
                    browser.close()
            self.assertEqual(errors, [])

    def test_blank_guard_and_v4_sfx_scheduler_no_clipping(self):
        from worker.longform_renderer import TAIL_PAD_SEC, capture_evidence_screenshot, is_blank_or_low_variance_image, schedule_v4_sfx_events
        from worker.sfx_synth import ensure_longform_v4_sfx_pack

        self.assertGreaterEqual(TAIL_PAD_SEC, 0.65)
        with tempfile.TemporaryDirectory() as tmp:
            blank_png = Path(tmp) / "blank.png"
            Image.new("RGB", (1280, 720), (255, 255, 255)).save(blank_png)
            self.assertTrue(is_blank_or_low_variance_image(blank_png))

            fake_page = MagicMock()
            fake_page.url = "https://github.com/vercel-labs/agent-desktop"
            fake_page.goto.return_value = MagicMock(status=200)
            fake_page.evaluate.return_value = "A" * 120
            fake_page.screenshot.side_effect = lambda path: Image.new("RGB", (1280, 720), (255, 255, 255)).save(path)
            fake_browser = MagicMock()
            fake_browser.new_page.return_value = fake_page
            self.assertFalse(capture_evidence_screenshot(fake_browser, "https://github.com/vercel-labs/agent-desktop", Path(tmp) / "ev.png"))

            sfx_map = ensure_longform_v4_sfx_pack(Path(tmp) / "sfx_v4")
            self.assertEqual(set(sfx_map.keys()), {"soft_thud", "wood_tick", "airy_whoosh", "soft_keys", "alert_chime"})
            for wav_p in sfx_map.values():
                with wave.open(str(wav_p), "rb") as wf:
                    raw = wf.readframes(wf.getnframes())
                    self.assertGreater(len(raw), 0)

        chapters = [
            {
                "beats": [
                    {"start_sec": 0.0, "cue_events": [{"abs_sec": 1.0, "sfx": "soft_thud"}, {"abs_sec": 1.15, "sfx": "wood_tick"}, {"abs_sec": 2.0, "sfx": "soft_keys"}]},
                    {"start_sec": 5.0, "stinger": {"badge": "CH 02", "title": "Loop"}, "cue_events": [{"abs_sec": 5.1, "sfx": "wood_tick"}, {"abs_sec": 99.0, "sfx": "alert_chime"}]},
                ]
            }
        ]
        evs = schedule_v4_sfx_events(chapters, total_duration_sec=10.0)
        for idx, ev in enumerate(evs):
            self.assertGreaterEqual(ev["t"], 0.0)
            self.assertLess(ev["t"], 10.0)
            if idx > 0:
                self.assertGreaterEqual(ev["t"] - evs[idx - 1]["t"], 0.34)

    def test_jpeg_pipe_to_real_ffmpeg_succeeds_without_value_error(self):
        from worker.longform_renderer import _pipe_jpeg_frames_to_ffmpeg

        frames = []
        for i in range(6):
            buf = io.BytesIO()
            im = Image.new("RGB", (640, 360), (240 - i * 10, 245, 250))
            ImageDraw.Draw(im).rectangle([40 + i * 20, 40, 220 + i * 20, 200], fill=(79, 70, 229))
            im.save(buf, format="JPEG", quality=85)
            frames.append(buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "pipe_ok.mp4"
            written = _pipe_jpeg_frames_to_ffmpeg(frames, out_mp4=out_mp4, fps=12)
            self.assertEqual(written, 6)
            self.assertTrue(out_mp4.exists())
            self.assertGreater(out_mp4.stat().st_size, 2000)

    def test_jpeg_pipe_early_ffmpeg_exit_raises_runtime_error_not_value_error(self):
        from worker.longform_renderer import _pipe_jpeg_frames_to_ffmpeg

        buf = io.BytesIO()
        Image.new("RGB", (320, 180), (200, 210, 220)).save(buf, format="JPEG", quality=80)
        sample_jpg = buf.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "pipe_fail.mp4"
            bad_cmd = ["ffmpeg", "-y", "-invalid_flag_xyz_test", str(out_mp4)]
            with self.assertRaises(RuntimeError) as ctx:
                _pipe_jpeg_frames_to_ffmpeg([sample_jpg] * 4, out_mp4=out_mp4, fps=24, ffmpeg_cmd=bad_cmd)
            self.assertIn("FFmpeg JPEG pipe failed", str(ctx.exception))

    def test_enforce_supabase_size_limit_untouched_under_cap_and_shrinks_oversized(self):
        import subprocess
        from worker.longform_renderer import compute_target_bitrates, enforce_supabase_size_limit

        # Verify bitrate math for 6m, 8m, and 10m stays strictly under 45 MB
        for dur in (360.0, 480.0, 600.0):
            v_kbps, a_kbps = compute_target_bitrates(dur, max_mb=45.0)
            est_mb = ((v_kbps + a_kbps) * dur) / 8000.0
            self.assertLess(est_mb, 45.0)

        with tempfile.TemporaryDirectory() as tmp:
            small_mp4 = Path(tmp) / "small.mp4"
            small_mp4.write_bytes(b"\x00" * 1024)
            with patch("worker.longform_renderer.subprocess.run") as m_run:
                res_mb = enforce_supabase_size_limit(small_mp4, duration_sec=480.0, max_mb=45.0)
            self.assertLess(res_mb, 1.0)
            m_run.assert_not_called()

            # Build a real 6s synthetic high-entropy MP4 and shrink below cap_mb via FFmpeg
            big_mp4 = Path(tmp) / "oversized.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "mandelbrot=size=1280x720:rate=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                    "-t", "6", "-c:v", "libx264", "-crf", "10", "-c:a", "aac", "-b:a", "192k",
                    str(big_mp4),
                ],
                check=True, capture_output=True, text=True,
            )
            orig_mb = big_mp4.stat().st_size / (1024 * 1024)
            cap_mb = orig_mb * 0.65
            new_mb = enforce_supabase_size_limit(big_mp4, duration_sec=6.0, max_mb=cap_mb)
            self.assertLessEqual(new_mb, cap_mb)
            self.assertLess(new_mb, orig_mb)


if __name__ == "__main__":
    unittest.main(verbosity=2)
