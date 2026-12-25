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

    if issubclass(schema_cls, LongformActBeatsV5Schema):
        act_m = (
            re.search(r"Act (\d+) of", user_input)
            or re.search(r"Expand Act (\d+)", user_input)
            or re.search(r'"headline": "Act (\d+) Shift', user_input)
        )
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
                f"Act {act_num} beat {b_i + 1} shows a massive shift in unit economics that forces teams to rethink desktop automation scale."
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
        return schema_cls(beats=[beat.model_dump() for beat in beats])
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
            if Path(wf).name == "fetchup-watch.yml":
                # Existing owner-approved read-only monitoring. No new schedules.
                self.assertEqual(on_block["schedule"], [
                    {"cron": "17 2 * * *"}, {"cron": "37 3 * * 1"}, {"cron": "47 4 1 * *"}])
            else:
                self.assertNotIn("schedule", on_block, f"schedule found in {wf}")

    def test_trend_scout_never_emits_zero_to_prod_build_tutorial(self):
        from worker.longform_trend_scout import _fallback_pitches

        self.assertEqual(_fallback_pitches([], [], []), [])
        pitches = _fallback_pitches([{"name": "example/tool", "url": "https://github.com/example/tool",
                                      "description": "Trace Kubernetes deployments"}], [], [])
        self.assertEqual(len(pitches), 1)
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
                page.set_content(stage_html.read_text(encoding="utf-8"), wait_until="domcontentloaded")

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

    def test_micro_beats_hook_clamp_dead_gap_intensity_and_chunk_planner(self):
        from worker.compile_micro_beats import (
            compile_micro_beats,
            plan_transition_safe_chunks,
            validate_micro_beats,
        )

        # Build a storyboard with a 7.5s beat to test 4.0-6.0s splitting + 2.00s dead-gap injection + FPS clamping
        sb = {
            "title": "Why Vision Agents Stall",
            "hero_tool_name": "UI Tree Engine",
            "hero_domain": "github.com",
            "chapters": [
                {
                    "chapter_index": 1,
                    "chapter_title": "The 200 Dollar Tax",
                    "start_sec": 0.0,
                    "end_sec": 12.0,
                    "beats": [
                        {
                            "archetype": "editorial_headline_hook",
                            "headline": "The 200 Dollar Tax",
                            "start_num": "200",
                            "end_num": "0",
                            "unit": "$/mo",
                            "emphasis_text": "Cloud Wrappers",
                            "badge_text": "26X FASTER",
                            "spoken_text": "Cloud vendors charge two hundred a month, yet local trees solve it in fourteen milliseconds cleanly.",
                            "start_sec": 0.0,
                            "end_sec": 7.4,
                            "cue_events": [
                                {"t_sec": 0.0, "abs_sec": 0.0, "action": "reveal_cue", "target_index": 0, "sfx": "soft_thud"},
                                {"t_sec": 5.8, "abs_sec": 5.8, "action": "pop_badge", "target_index": 1, "sfx": "wood_tick"},
                            ],
                        },
                        {
                            "archetype": "mechanism_flow",
                            "headline": "Direct OS Tree",
                            "spoken_text": "Every button and label already sits inside the operating system memory tree.",
                            "start_sec": 7.4,
                            "end_sec": 12.0,
                            "cue_events": [
                                {"t_sec": 2.4, "abs_sec": 9.8, "action": "pulse_path", "target_index": 1, "sfx": "wood_tick"},
                            ],
                        },
                    ],
                },
            ],
            "total_duration_sec": 12.0,
            "caption_groups": [],
        }
        words = [
            {"w": "Cloud", "start": 0.05, "end": 0.35},
            {"w": "vendors", "start": 0.36, "end": 0.70},
            {"w": "charge", "start": 0.71, "end": 1.10},
            {"w": "two", "start": 1.12, "end": 1.40},
            {"w": "hundred", "start": 1.42, "end": 1.75},
            {"w": "yet", "start": 2.84, "end": 3.10},
            {"w": "local", "start": 3.20, "end": 3.60},
            {"w": "trees", "start": 3.65, "end": 4.10},
            {"w": "run", "start": 4.20, "end": 4.60},
            {"w": "fast", "start": 4.70, "end": 5.20},
            {"w": "all", "start": 5.30, "end": 5.80},
            {"w": "day.", "start": 5.85, "end": 6.40},
            {"w": "Every", "start": 7.45, "end": 7.90},
            {"w": "label", "start": 8.20, "end": 8.80},
            {"w": "lives", "start": 9.20, "end": 9.80},
            {"w": "locally.", "start": 10.20, "end": 11.40},
        ]

        for test_fps in (24, 30, 60):
            props = compile_micro_beats(sb, words=words, fps=test_fps)
            validate_micro_beats(props)
            self.assertEqual(props["fps"], test_fps)
            self.assertEqual(props["width"], 1920)
            self.assertEqual(props["height"], 1080)

            # Check First 3s hook clamping (Beat 2 strictly <= int(2.85 * fps), never rounds past 3.0s)
            mbs0 = props["scenes"][0]["micro_beats"]
            self.assertGreaterEqual(mbs0[0]["frame"], 0)
            self.assertLessEqual(mbs0[0]["frame"], int(0.4 * test_fps))
            early = [mb for mb in mbs0 if mb["frame"] <= int(2.85 * test_fps)]
            self.assertGreaterEqual(len(early), 2)
            for mb in early:
                self.assertLess(mb["frame"] / float(test_fps), 3.0)

            # Check transition-safe chunk planner in Python AND Node script
            sum_scene_frames = sum(s["durationInFrames"] for s in props["scenes"]) - sum(s.get("transitionOutFrames", 0) for s in props["scenes"])
            self.assertEqual(sum_scene_frames, props["durationInFrames"])

            chunks = plan_transition_safe_chunks(props["durationInFrames"], 3, props["transition_windows"])
            self.assertEqual(sum(e - s + 1 for s, e in chunks), props["durationInFrames"])
            for c_i in range(1, len(chunks)):
                boundary = chunks[c_i][0]
                self.assertEqual(boundary, chunks[c_i - 1][1] + 1)
                for ts, te in props["transition_windows"]:
                    self.assertFalse(ts < boundary <= te + 1, f"Chunk split inside transition [{ts}, {te}] at {boundary}")

        # Verify Node plan-chunks.mjs produces valid contiguous non-transition splits
        with tempfile.TemporaryDirectory() as tmp:
            props = compile_micro_beats(sb, words=words, fps=24)
            p_file = Path(tmp) / "props.json"
            p_file.write_text(json.dumps(props), encoding="utf-8")
            node_out = subprocess.check_output(
                ["node", str(ROOT / "remotion" / "scripts" / "plan-chunks.mjs"), "--props", str(p_file), "--chunks", "3"],
                text=True,
            )
            js_chunks = json.loads(node_out)
            self.assertEqual(sum(c["frameCount"] for c in js_chunks), props["durationInFrames"])
            for c in js_chunks[1:]:
                for ts, te in props["transition_windows"]:
                    self.assertFalse(ts < c["startFrame"] <= te + 1)

        # Negative tests on validate_micro_beats: gap > 2.05s, stuck (primitive, target_index), consecutive breathe
        bad_gap = json.loads(json.dumps(props))
        bad_gap["scenes"][0]["micro_beats"][1]["t_sec"] = 2.35
        bad_gap["scenes"][0]["micro_beats"][1]["frame"] = int(round(2.35 * 24))
        if len(bad_gap["scenes"][0]["micro_beats"]) > 2 and bad_gap["scenes"][0]["micro_beats"][1]["t_sec"] == 2.35:
            bad_gap["scenes"][0]["micro_beats"].pop(1)
        # Force explicit 2.2s gap between mb0 and mb1
        bad_gap["scenes"][0]["micro_beats"][0]["t_sec"] = 0.0
        bad_gap["scenes"][0]["micro_beats"][1]["t_sec"] = 2.20
        bad_gap["scenes"][0]["micro_beats"][1]["frame"] = 53
        with self.assertRaises(ValueError):
            validate_micro_beats(bad_gap)

        bad_pair = json.loads(json.dumps(props))
        bad_pair["scenes"][0]["micro_beats"][1]["primitive"] = bad_pair["scenes"][0]["micro_beats"][0]["primitive"]
        bad_pair["scenes"][0]["micro_beats"][1]["target_index"] = bad_pair["scenes"][0]["micro_beats"][0]["target_index"]
        with self.assertRaises(ValueError):
            validate_micro_beats(bad_pair)

        bad_breathe = json.loads(json.dumps(props))
        bad_breathe["scenes"][0]["micro_beats"][0]["intensity"] = "breathe"
        bad_breathe["scenes"][0]["micro_beats"][1]["intensity"] = "breathe"
        with self.assertRaises(ValueError):
            validate_micro_beats(bad_breathe)

    def test_audio_tension_riser_bgm_drop_envelope_and_true_peak(self):
        import math
        import struct
        import wave
        from worker.longform_audio import compute_bgm_drop_gain, mix_longform_master_audio
        from worker.sfx_synth import ensure_longform_v4_sfx_pack

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sfx = ensure_longform_v4_sfx_pack(tmp_dir / "sfx")
            self.assertIn("tension_riser", sfx)
            for name, wav_path in sfx.items():
                with wave.open(str(wav_path), "rb") as wf:
                    raw = wf.readframes(wf.getnframes())
                vals = struct.unpack(f"<{len(raw) // 2}h", raw)
                peak_db = 20.0 * math.log10(max(1e-6, max(abs(v) for v in vals) / 32767.0))
                self.assertLessEqual(peak_db, -18.0, f"SFX {name} peak {peak_db:.2f} > -18 dBFS")

            # BGM drop envelope: smooth 60ms attack, -35 dB floor for 0.7s, smooth 250ms release
            g_before = compute_bgm_drop_gain(1.0, [2.0])
            g_mid_attack = compute_bgm_drop_gain(1.97, [2.0])
            g_floor = compute_bgm_drop_gain(2.30, [2.0])
            g_after = compute_bgm_drop_gain(3.10, [2.0])
            self.assertAlmostEqual(g_before, 1.0, places=4)
            self.assertGreater(g_mid_attack, 0.02)
            self.assertLess(g_mid_attack, 0.98)
            self.assertAlmostEqual(20.0 * math.log10(g_floor), -35.0, delta=0.1)
            self.assertAlmostEqual(g_after, 1.0, places=4)

            # Full audio master check (voiceover + BGM drops + tension_riser -> <= -1.0 dBFS true-peak)
            voice_wav = tmp_dir / "voice.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=6:sample_rate=48000",
                    "-af", "volume=-16dB", "-ac", "2", str(voice_wav),
                ],
                check=True, capture_output=True, text=True,
            )
            props = {
                "total_duration_sec": 6.65,
                "act_bounds": [[0.0, 2.0], [2.0, 4.0], [4.0, 6.65]],
                "scenes": [
                    {
                        "micro_beats": [
                            {"t_sec": 0.0, "sfx": "soft_thud"},
                            {"t_sec": 1.85, "sfx": "soft_thud"},
                            {"t_sec": 3.5, "sfx": "wood_tick"},
                        ]
                    }
                ],
                "audio_cues": {"tension_riser_targets": [3.0, 5.0], "bgm_drop_times": [1.85, 4.5]},
            }
            master_wav = tmp_dir / "master.wav"
            meta = mix_longform_master_audio(voice_wav, props, master_wav, tmp_dir)
            self.assertTrue(master_wav.exists())
            self.assertLessEqual(meta["true_peak_dbfs"], -1.0)

    def test_vision_qa_fail_closed_parser_and_retries(self):
        from worker.longform_qa import parse_vision_qa_response, run_gemini_vision_qa

        # Strict schema validation rejects malformed / missing bool / non-str issues
        self.assertFalse(parse_vision_qa_response("not json")["pass"])
        self.assertFalse(parse_vision_qa_response('{"pass": "true", "issues": []}')["pass"])
        self.assertFalse(parse_vision_qa_response('{"pass": true, "issues": [123]}')['pass'])
        self.assertTrue(parse_vision_qa_response('```json\n{"pass": true, "issues": []}\n```')["pass"])

        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.jpg"
            Image.new("RGB", (1920, 540), (247, 245, 240)).save(sheet, format="JPEG")

            # Missing API key -> fail closed
            res_nokey = run_gemini_vision_qa(sheet, api_key="")
            self.assertFalse(res_nokey["pass"])

            # Transient 503 x3 -> retries max 2 times then fails closed
            calls = {"n": 0}

            def _fake_503(*args, **kwargs):
                calls["n"] += 1
                m = MagicMock()
                m.status_code = 503
                return m

            res_503 = run_gemini_vision_qa(sheet, api_key="dummy-key", post_fn=_fake_503, sleep_fn=lambda _: None)
            self.assertFalse(res_503["pass"])
            self.assertEqual(calls["n"], 3)

            # Timeout -> retries then fails closed
            def _fake_timeout(*args, **kwargs):
                raise TimeoutError("30s timeout")

            res_to = run_gemini_vision_qa(sheet, api_key="dummy-key", post_fn=_fake_timeout, sleep_fn=lambda _: None)
            self.assertFalse(res_to["pass"])

            # Valid strict JSON -> passes
            def _fake_ok(*args, **kwargs):
                m = MagicMock()
                m.status_code = 200
                m.json.return_value = {"candidates": [{"content": {"parts": [{"text": '{"pass": true, "issues": []}'}]}}]}
                return m

            res_ok = run_gemini_vision_qa(sheet, api_key="dummy-key", post_fn=_fake_ok, sleep_fn=lambda _: None)
            self.assertTrue(res_ok["pass"])
            self.assertEqual(res_ok["issues"], [])

    def test_director_bans_fake_tutorials_systemd_pm2_and_spoken_prefixes(self):
        from worker.longform_director import lint_conversational_chapter, sanitize_spoken_and_title

        issues = lint_conversational_chapter([
            {
                "spoken_text": "Run systemd and pm2 start with YOUR_API_KEY and Manual vs Automated. Example pricing breaks.",
                "delivery_style": "flat",
            }
        ])
        self.assertIn("fake_tutorial_command_in_speech", issues)
        self.assertTrue(any("banned_phrase" in i for i in issues))
        self.assertIn("visual_prefix_in_speech", issues)

        cleaned = sanitize_spoken_and_title("Example dashboard costs $50 with YOUR_API_KEY.")
        self.assertNotIn("YOUR_API_KEY", cleaned)
        self.assertNotIn("Example", cleaned)

    def test_remotion_six_second_smoke_render_and_pixel_motion_gate(self):
        from worker.compile_micro_beats import compile_micro_beats, validate_micro_beats
        from worker.longform_qa import run_pixel_motion_gate

        sb = {
            "title": "Why Cloud Wrappers Lose 85% Margin",
            "hero_tool_name": "UI Tree Engine",
            "chapters": [
                {
                    "chapter_index": 1,
                    "chapter_title": "The $200 Paradox",
                    "start_sec": 0.0,
                    "end_sec": 3.0,
                    "beats": [
                        {
                            "archetype": "editorial_headline_hook",
                            "headline": "Why Cloud Wrappers Lose Margin",
                            "sublabel": "Accessibility trees vs pixel streaming",
                            "start_num": "200",
                            "end_num": "0",
                            "unit": "$/mo",
                            "emphasis_text": "Cloud Wrappers",
                            "badge_text": "26X FASTER",
                            "spoken_text": "Cloud agents cost two hundred a month yet local trees run fast.",
                            "start_sec": 0.0,
                            "end_sec": 3.0,
                            "cue_events": [
                                {"t_sec": 0.0, "abs_sec": 0.0, "action": "reveal_cue", "target_index": 0, "sfx": "soft_thud"},
                                {"t_sec": 1.85, "abs_sec": 1.85, "action": "slash", "target_index": 1, "sfx": "soft_thud"},
                            ],
                        }
                    ],
                },
                {
                    "chapter_index": 2,
                    "chapter_title": "Native UI Trees",
                    "short_stinger_title": "UI Trees",
                    "start_sec": 3.0,
                    "end_sec": 5.35,
                    "beats": [
                        {
                            "archetype": "mechanism_flow",
                            "headline": "Inside Native UI Trees",
                            "sublabel": "Direct OS tree lookup skips pixels",
                            "flow_mode": "bypass",
                            "nodes": [
                                {"label": "User Action", "sub": "Trigger", "tone": "neutral"},
                                {"label": "Vision OCR", "sub": "2000ms Tax", "tone": "danger"},
                                {"label": "OS UI Tree", "sub": "14ms Direct", "tone": "success"},
                            ],
                            "spoken_text": "Instead of screenshots, native UI trees jump straight to controls.",
                            "start_sec": 3.0,
                            "end_sec": 5.35,
                            "cue_events": [
                                {"t_sec": 0.4, "abs_sec": 3.4, "action": "pulse_path", "target_index": 0, "sfx": "wood_tick"},
                                {"t_sec": 1.8, "abs_sec": 4.8, "action": "reveal_cue", "target_index": 1, "sfx": "alert_chime"},
                            ],
                        }
                    ],
                },
            ],
            "total_duration_sec": 5.35,
            "caption_groups": [
                {
                    "start_sec": 0.0,
                    "end_sec": 2.8,
                    "words": [
                        {"w": "Cloud", "start": 0.0, "end": 0.4},
                        {"w": "agents", "start": 0.4, "end": 0.9},
                        {"w": "burn", "start": 0.9, "end": 1.5},
                        {"w": "$200", "start": 1.5, "end": 2.2},
                    ],
                },
                {
                    "start_sec": 3.0,
                    "end_sec": 5.8,
                    "words": [
                        {"w": "Native", "start": 3.0, "end": 3.7},
                        {"w": "trees", "start": 3.7, "end": 4.4},
                        {"w": "take", "start": 4.4, "end": 5.0},
                        {"w": "14ms.", "start": 5.0, "end": 5.8},
                    ],
                },
            ],
        }
        words = [w for g in sb["caption_groups"] for w in g["words"]]
        props = compile_micro_beats(sb, words=words, fps=24, finale_hold_sec=0.65)
        self.assertEqual(props["durationInFrames"], 144)
        validate_micro_beats(props)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            p_path = tmp_dir / "smoke_props.json"
            p_path.write_text(json.dumps(props), encoding="utf-8")
            out_mp4 = tmp_dir / "smoke_144f.mp4"

            res = subprocess.run(
                [
                    "node",
                    str(ROOT / "remotion" / "scripts" / "render-chunk.mjs"),
                    "--props", str(p_path),
                    "--chunk-index", "0",
                    "--total-chunks", "1",
                    "--out", str(out_mp4),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=300,
            )
            print("[SMOKE_RENDER]", res.stdout.strip().splitlines()[-1])
            self.assertTrue(out_mp4.exists())

            gate = run_pixel_motion_gate(
                out_mp4,
                sample_times=[0.2, 2.2, 4.2],
                min_mean_delta=1.5,
                caption_mask_ratio=0.18,
            )
            print("[SMOKE_PIXEL_MOTION_GATE]", json.dumps(gate))
            self.assertTrue(gate["pass"], f"Pixel motion gate failed: {gate}")
            self.assertGreaterEqual(gate["frame0_stddev"], 5.0)
            self.assertGreaterEqual(gate["min_delta"], 1.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
