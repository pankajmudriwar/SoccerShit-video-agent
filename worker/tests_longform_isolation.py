import glob
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


def _mock_insiderforce_llm(role, system_instruction, user_input, schema_cls=None, **kwargs):
    from worker.longform_director import (
        ClashRowSchema,
        CuePhraseSchema,
        DEFAULT_EDITORIAL_SVG,
        EconomicsSeriesSchema,
        LongformActBeatsV5Schema,
        LongformBeatV5Schema,
        LongformBlueprintAct,
        LongformBlueprintSchema,
        MechanismNodeSchema,
        MilestoneSchema,
    )

    if schema_cls is LongformBlueprintSchema:
        return LongformBlueprintSchema(
            title="Why Cloud AI Wrappers Are Losing Their 85% Margin",
            hero_tool_name="Accessibility Agents",
            hero_domain="github.com",
            thumbnail_metric="26X FASTER",
            thumbnail_circled_word="NO PIXELS",
            thumbnail_category="INVESTIGATION",
            yt_title="Why Cloud AI Wrappers Are Losing Their 85% Margin",
            yt_description="Full investigative breakdown on FetchUp.",
            yt_tags=["AI Economics", "Open Source", "Tech Strategy"],
            acts=[
                LongformBlueprintAct(act_title="The $200 Seat Paradox", short_stinger_title="Seat Paradox", story_focus="Cold open", assigned_source_url="https://github.com/vercel-labs/agent-desktop", takeaway_rule="Pixels cost too much."),
                LongformBlueprintAct(act_title="The Hidden Screenshot Tax", short_stinger_title="Hidden Tax", story_focus="Status quo", assigned_source_url="", takeaway_rule="Vision loops stall."),
                LongformBlueprintAct(act_title="Inside Native UI Trees", short_stinger_title="UI Trees", story_focus="Hidden mechanism", assigned_source_url="", takeaway_rule="OS trees skip pixels."),
                LongformBlueprintAct(act_title="Margin Math & OSWorld Proof", short_stinger_title="Margin Math", story_focus="Economics", assigned_source_url="", takeaway_rule="14ms vs 2s."),
                LongformBlueprintAct(act_title="Where UI Trees Go Blind", short_stinger_title="The Catch", story_focus="Unspoken catch", assigned_source_url="", takeaway_rule="Canvas apps fail."),
                LongformBlueprintAct(act_title="Who Wins Next Year", short_stinger_title="Final Verdict", story_focus="Payoff", assigned_source_url="", takeaway_rule="Hybrid wins."),
            ],
        )

    if schema_cls is LongformActBeatsV5Schema:
        act_m = re.search(r"Act (\d+) of", user_input)
        act_num = int(act_m.group(1)) if act_m else 1
        archs = [
            "editorial_headline_hook" if act_num == 1 else "story_metaphor_stage",
            "mechanism_flow",
            "evidence_press_card",
            "economics_chart",
            "clash_scorecard",
            "timeline_escalation",
        ]
        beats = []
        for b_i, arch in enumerate(archs):
            spoken = (
                f"In act {act_num} beat {b_i + 1}, you're seeing why legacy cloud wrappers can't defend a two-second screenshot tax. "
                f"That's a massive shift in unit economics, and it's forcing teams to rethink how desktop automation scales."
            )
            beats.append(
                LongformBeatV5Schema(
                    archetype=arch,
                    headline=f"Act {act_num} Shift {b_i + 1}",
                    sublabel="Structural Economics",
                    spoken_text=spoken,
                    delivery_style="intrigued, leaning in with quiet disbelief, brisk storytelling",
                    cue_phrases=[
                        CuePhraseSchema(phrase=f"act {act_num} beat", action="reveal_cue", target_index=0),
                        CuePhraseSchema(phrase="two-second screenshot tax", action="reveal_cue", target_index=1),
                        CuePhraseSchema(phrase="unit economics", action="pop_badge", target_index=2),
                    ],
                    start_num="200",
                    end_num="0",
                    unit="$/mo",
                    emphasis_text="Cloud Wrappers",
                    badge_text="26X FASTER",
                    svg_markup=DEFAULT_EDITORIAL_SVG,
                    nodes=[
                        MechanismNodeSchema(label="Legacy Loop", sub="2000ms", tone="danger"),
                        MechanismNodeSchema(label="OS UI Tree", sub="14ms", tone="accent"),
                        MechanismNodeSchema(label="Zero Pixel Tax", sub="Local", tone="success"),
                    ],
                    evidence_mode="press_quote",
                    publication_name="BENCHMARK REPORT",
                    quote_text="Native accessibility selectors cut action latency by 26x.",
                    highlight_phrase="cut action latency by 26x",
                    y_unit="ms",
                    x_labels=["V1", "V2", "V3", "V4"],
                    series=[EconomicsSeriesSchema(label="Latency", color="#4F46E5", points=[2000, 900, 140, 14])],
                    left_title="Vision Bot",
                    right_title="UI Tree",
                    rows=[ClashRowSchema(label="Latency", left_val="2.0s", right_val="14ms", winner="right", bar_left_pct=90, bar_right_pct=15)],
                    verdict_text="OS selectors win on speed",
                    milestones=[
                        MilestoneSchema(stage_label="2024", title="Pixel Bots", detail="Slow OCR", is_inflection=False),
                        MilestoneSchema(stage_label="2025", title="Hybrid Trees", detail="14ms queries", is_inflection=True),
                        MilestoneSchema(stage_label="2026", title="Local Moats", detail="Zero seat tax", is_inflection=False),
                    ],
                )
            )
        return LongformActBeatsV5Schema(beats=beats)
    raise AssertionError(f"Unexpected schema_cls: {schema_cls}")


class TestInsiderForceLongform(unittest.TestCase):
    def test_strict_shorts_isolation_and_zero_workflow_crons(self):
        from worker.youtube_uploader import build_youtube_upload_body

        short_job = {
            "id": "job-short-1",
            "publish_mode": "review_before_upload",
            "yt_title": "DuckDB in 45s",
            "yt_description": "Local SQL.",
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

    def test_trend_scout_never_emits_zero_to_prod_build_tutorial(self):
        from worker.longform_trend_scout import _fallback_pitches

        pitches = _fallback_pitches([], [], [])
        self.assertEqual(len(pitches), 5)
        allowed = {
            "business_moat_breakdown",
            "hidden_mechanism_explainer",
            "industry_clash_showdown",
            "systemic_shift_documentary",
        }
        for p in pitches:
            self.assertIn(p["format_type"], allowed)
            self.assertNotEqual(p["format_type"], "zero_to_prod_build")
            self.assertEqual(len(p["act_outline"]), 6)

    def test_director_no_fake_tutorials_sequential_cues_cap_14s_and_svg_sanitizer(self):
        from worker.longform_director import (
            align_beats_and_cues_to_whisper,
            direct_longform_storyboard,
            sanitize_editorial_svg,
        )

        # SVG sanitizer strips <script> and external href
        dirty_svg = (
            '<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">'
            '<script>alert(1)</script>'
            '<image href="https://evil.example/x.png" />'
            '<g data-cue="0"><rect x="10" y="10" width="50" height="50" onclick="hack()" /></g>'
            '<g data-cue="1"><circle cx="50" cy="50" r="20" /></g>'
            '</svg>'
        )
        clean_svg = sanitize_editorial_svg(dirty_svg)
        self.assertNotIn("<script", clean_svg.lower())
        self.assertNotIn("href=", clean_svg.lower())
        self.assertNotIn("onclick", clean_svg.lower())
        self.assertIn('viewBox="0 0 880 420"', clean_svg)

        with patch("worker.longform_director.call_with_fallback", side_effect=_mock_insiderforce_llm):
            sb = direct_longform_storyboard(
                genai_client=None,
                source_text="Why Cloud AI Wrappers Are Losing Their 85% Margin",
                target_duration_min=6,
            )

        self.assertEqual(len(sb["chapters"]), 6)
        self.assertGreaterEqual(sb["total_words"], 810)
        self.assertEqual(sb["chapters"][0]["beats"][0]["archetype"], "editorial_headline_hook")
        self.assertEqual(sb["chapters"][1]["beats"][0]["stinger"]["badge"], "ACT 02")

        all_json = json.dumps(sb)
        for forbidden in ("git clone", "nano .env", "Manual vs Automated", "Example 12GB", "YOUR_TELEGRAM_BOT_TOKEN"):
            self.assertNotIn(forbidden, all_json)

        used_archs = set()
        prev_arch = None
        for ch in sb["chapters"]:
            for b in ch["beats"]:
                used_archs.add(b["archetype"])
                self.assertNotEqual(b["archetype"], prev_arch)
                prev_arch = b["archetype"]
                indices = [cp["target_index"] for cp in b["cue_phrases"]]
                self.assertEqual(indices, list(range(len(indices))))
        self.assertGreaterEqual(len(used_archs), 5)

        # Verify Whisper alignment caps beats at <= 14s
        long_ch = [
            {
                "chapter_index": 1,
                "chapter_title": "Act 1",
                "beats": [
                    {
                        "archetype": "mechanism_flow",
                        "headline": "Long Flow",
                        "spoken_text": "Sentence one explains the cost tax. Sentence two explains the local shortcut.",
                        "cue_phrases": [
                            {"phrase": "cost tax", "action": "reveal_cue", "target_index": 0},
                            {"phrase": "local shortcut", "action": "pulse_path", "target_index": 1},
                        ],
                    }
                ],
            }
        ]
        long_words = [
            {"w": "Sentence", "start": 0.1, "end": 1.5},
            {"w": "one", "start": 1.6, "end": 3.5},
            {"w": "explains", "start": 3.6, "end": 5.5},
            {"w": "cost", "start": 5.6, "end": 8.0},
            {"w": "tax.", "start": 8.1, "end": 11.0},
            {"w": "Sentence", "start": 11.1, "end": 13.5},
            {"w": "two", "start": 13.6, "end": 15.5},
            {"w": "explains", "start": 15.6, "end": 18.0},
            {"w": "local", "start": 18.1, "end": 20.5},
            {"w": "shortcut.", "start": 20.6, "end": 23.0},
        ]
        aligned = align_beats_and_cues_to_whisper(long_ch, [long_words], chapter_durations=[23.2])
        for ab in aligned["chapters"][0]["beats"]:
            self.assertLessEqual(ab["end_sec"] - ab["start_sec"], 14.0)

    def test_playwright_all_seven_editorial_archetypes_and_finale_hold(self):
        from playwright.sync_api import sync_playwright
        from worker.longform_director import DEFAULT_EDITORIAL_SVG

        stage_html = ROOT / "engine" / "longform_stage.html"
        samples = [
            {"archetype": "editorial_headline_hook", "headline": "The $200 Seat Tax", "start_num": "200", "end_num": "0", "unit": "$/mo", "emphasis_text": "Cloud Wrappers", "badge_text": "26X FASTER"},
            {"archetype": "story_metaphor_stage", "headline": "Bypassing The Toll", "svg_markup": DEFAULT_EDITORIAL_SVG, "metaphor_caption": "Direct Leverage"},
            {"archetype": "mechanism_flow", "headline": "OS Tree Shortcut", "flow_mode": "bypass", "nodes": [{"label": "Trigger", "sub": "UI", "tone": "neutral"}, {"label": "UI Tree", "sub": "14ms", "tone": "accent"}, {"label": "Done", "sub": "Local", "tone": "success"}]},
            {"archetype": "evidence_press_card", "headline": "Benchmark Proof", "evidence_mode": "press_quote", "publication_name": "ENGINEERING BRIEF", "quote_text": "Native selectors cut latency by 26x.", "highlight_phrase": "cut latency by 26x"},
            {"archetype": "economics_chart", "headline": "Latency Collapse", "y_unit": "ms", "x_labels": ["V1", "V2", "V3", "V4"], "series": [{"label": "Latency", "color": "#4F46E5", "points": [100, 60, 25, 8], "raw_points": [2000, 1200, 500, 14]}], "y_max": 2500, "peak_label": "PEAK", "peak_value": "2000ms", "alert_callout": "26x drop"},
            {"archetype": "clash_scorecard", "headline": "Vision vs UI Tree", "left_title": "Vision", "right_title": "UI Tree", "rows": [{"label": "Speed", "left_val": "2.0s", "right_val": "14ms", "winner": "right", "bar_left_pct": 90, "bar_right_pct": 14}], "verdict_text": "UI Tree wins"},
            {"archetype": "timeline_escalation", "headline": "Market Shift", "milestones": [{"stage_label": "2024", "title": "Pixel Bots", "detail": "Slow", "is_inflection": False}, {"stage_label": "2025", "title": "UI Trees", "detail": "14ms", "is_inflection": True}, {"stage_label": "2026", "title": "Local", "detail": "Zero tax", "is_inflection": False}], "is_final_beat": True},
        ]
        meta = {"total_duration_sec": 30.0, "total_chapters": 6, "caption_groups": []}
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

                for idx, b in enumerate(samples):
                    beat = dict(b, start_sec=0.0, end_sec=4.0, chapter_index=min(6, idx + 1), chapter_title=f"Act {idx + 1}")
                    page.evaluate("([b, m]) => window.__loadBeat(b, m)", [beat, meta])
                    page.evaluate("([lt, at]) => window.__setTime(lt, at)", [0.4, 0.4])
                    j1 = page.screenshot(type="jpeg", quality=88)
                    page.evaluate("([lt, at]) => window.__setTime(lt, at)", [3.5, 3.5])
                    j2 = page.screenshot(type="jpeg", quality=88)

                    if b["archetype"] == "economics_chart":
                        body_txt = page.evaluate("() => document.body.innerText")
                        self.assertNotIn("SCORE 86%", body_txt)

                    if b.get("is_final_beat"):
                        page.evaluate("([lt, at]) => window.__setTime(lt, at)", [3.95, 3.95])
                        op = page.evaluate("() => parseFloat(getComputedStyle(document.getElementById('lf-stage')).opacity)")
                        self.assertGreaterEqual(op, 0.95)
                        pill_vis = page.evaluate("() => getComputedStyle(document.getElementById('lf-finale-pill')).display")
                        self.assertNotEqual(pill_vis, "none")

                    im1 = Image.open(io.BytesIO(j1)).convert("RGB")
                    im2 = Image.open(io.BytesIO(j2)).convert("RGB")
                    self.assertIsNotNone(ImageChops.difference(im1, im2).getbbox(), f"Zero motion in {b['archetype']}")
            finally:
                browser.close()
        self.assertEqual(errors, [])

    def test_size_guard_and_jpeg_pipe_preserved(self):
        from worker.longform_renderer import compute_target_bitrates, enforce_supabase_size_limit

        for dur in (360.0, 480.0):
            v_kbps, a_kbps = compute_target_bitrates(dur, max_mb=45.0)
            self.assertLess(((v_kbps + a_kbps) * dur) / 8000.0, 45.0)

        with tempfile.TemporaryDirectory() as tmp:
            big_mp4 = Path(tmp) / "oversized.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "mandelbrot=size=1280x720:rate=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                    "-t", "5", "-c:v", "libx264", "-crf", "10", "-c:a", "aac", "-b:a", "192k",
                    str(big_mp4),
                ],
                check=True, capture_output=True, text=True,
            )
            orig_mb = big_mp4.stat().st_size / (1024 * 1024)
            cap_mb = orig_mb * 0.65
            new_mb = enforce_supabase_size_limit(big_mp4, duration_sec=5.0, max_mb=cap_mb)
            self.assertLessEqual(new_mb, cap_mb)


if __name__ == "__main__":
    unittest.main(verbosity=2)
