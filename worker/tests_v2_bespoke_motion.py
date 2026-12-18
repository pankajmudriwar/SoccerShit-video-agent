"""
V2 Bespoke Motion Architecture Reset verification suite (`worker/tests_v2_bespoke_motion.py`):
1. Delimiter parser (`parse_bespoke_response`) extracts HTML with nested double quotes, CSS, and GSAP JS cleanly.
2. Any bespoke failure records exact `error_stage: error_detail` instead of `"bespoke coder returned None"`.
3. A 5-6 chapter storyboard targets ALL scenes for bespoke coding (not 3 of 12) and passes Playwright validation.
4. `qa_gate.py` scores < 50 and sets `passed=False` when `bespoke_count == 0` OR when `benchmark.local` /
   `Main Takeaway` / `Core Highlight` / `Key Shift` leaks into HTML.
5. `render_press_clipping_card` generates an authentic editorial clipping image.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.asset_harvester import render_press_clipping_card
from worker.generative_scene_coder import (
    generate_bespoke_swiss_scene_result,
    parse_bespoke_response,
)
from worker.qa_gate import evaluate_storyboard_semantics
from worker.scene_artist import generate_swiss_storyboard


class TestV2BespokeMotionReset(unittest.TestCase):
    def test_delimited_parser_handles_nested_quotes_and_newlines(self):
        raw = """<<<META>>>
{"layout_metaphor": "Press Cutout", "sfx_events": [{"t": 0.15, "type": "tick"}]}
<<<END_META>>>
<<<HTML>>>
<div id="scene1-card" class="card hero" data-x="1" data-quote='hello "world"'>
  <h2 id="scene1-title" style="font-size:56px;color:#111114;">Cellebrite Unlocked It</h2>
</div>
<<<END_HTML>>>
<<<CSS>>>
#scene1-card { background: #FFFFFF; padding: 32px; border-radius: 24px; }
<<<END_CSS>>>
<<<GSAP>>>
tl.set("#scene1-card", { autoAlpha: 1 }, st);
tl.fromTo("#scene1-title", { y: 18, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.25 }, st + 0.1);
<<<END_GSAP>>>"""
        parsed = parse_bespoke_response(raw)
        self.assertEqual(parsed.layout_metaphor, "Press Cutout")
        self.assertIn('data-x="1"', parsed.html)
        self.assertIn("Cellebrite Unlocked It", parsed.html)
        self.assertIn("#scene1-card", parsed.css)
        self.assertIn("tl.fromTo", parsed.gsap_code)
        self.assertEqual(len(parsed.sfx_events), 1)

    def test_bespoke_failure_reports_exact_error_stage_and_detail(self):
        beat = {"text": "Cellebrite extracts data.", "start": 0.0, "end": 6.0, "words": []}
        with patch("worker.generative_scene_coder.call_with_fallback", return_value="garbage not delimited or json"):
            res = generate_bespoke_swiss_scene_result(
                client=MagicMock(),
                scene_idx=1,
                beat=beat,
                beat_role="hook",
                prior_metaphors=[],
                recent_openings=[],
            )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_stage"], "parse")
        self.assertTrue(len(res["error_detail"]) > 5)

    def test_five_chapter_storyboard_targets_all_scenes_bespoke_and_passes_playwright(self):
        # 5 sentences of 5.6s each fit the new 6.2s beat budget.
        words = []
        sentences = [
            "Police unlocked a locked iPhone in minutes using Cellebrite forensic hardware.",
            "Apple tried to patch USB ports with Restricted Mode in iOS updates.",
            "GrayKey and Cellebrite still bypass older bootloaders in active investigations.",
            "Court filings confirm local departments pay thousands per device extraction.",
            "Should phone makers keep emergency backdoors closed or allow warrants?",
        ]
        t = 0.0
        for sent in sentences:
            s_words = sent.split()
            step = 5.6 / len(s_words)
            for w in s_words:
                words.append({"word": w, "start": round(t, 2), "end": round(t + step, 2)})
                t += step
        ts_data = {"duration": round(t, 2), "words": words}

        def _fake_llm(role, system_instruction, user_input, **kwargs):
            if role == "story_writer" and "Art Director" in system_instruction:
                m = MagicMock()
                m.model_dump.return_value = {
                    "visual_world": "Investigative Press & Dark UI Noir",
                    "palette": {"bg": "#0B0D12", "ink": "#FFFFFF", "accent": "#EAB308"},
                    "opening_metaphor": "USB Forensic Lockscreen",
                    "chapter_visual_briefs": ["Lockscreen", "USB Patch", "GrayKey Box", "Invoice", "Gavel Poll"],
                }
                return m
            if "<<<META>>>" in system_instruction:
                # Return valid delimited bespoke scene for whichever sceneN is requested
                import re
                sid_m = re.search(r"ID: #(scene\d+)", system_instruction)
                sid = sid_m.group(1) if sid_m else "scene1"
                return (
                    f'<<<META>>>{{"layout_metaphor": "Forensic {sid}", "sfx_events": [{{"t": 0.2, "type": "tick"}}]}}<<<END_META>>>\n'
                    f'<<<HTML>>>\n<div id="{sid}-stage" class="bespoke-safe-stage">'
                    f'<div id="{sid}-wrap" style="width:740px;min-height:440px;padding:48px;border-radius:28px;background:#111114;color:#FFFFFF;display:flex;align-items:center;">'
                    f'<div id="{sid}-hl" style="font-size:58px;font-weight:900;">Cellebrite &amp; GrayKey {sid}</div></div></div>\n<<<END_HTML>>>\n'
                    f'<<<CSS>>>\n#{sid}-wrap {{ box-shadow: 0 24px 60px rgba(0,0,0,0.22); }}\n<<<END_CSS>>>\n'
                    f'<<<GSAP>>>\ntl.set("#{sid}-wrap", {{ autoAlpha: 1 }}, st);\ntl.fromTo("#{sid}-hl", {{ y: 16, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.25 }}, st + 0.05);\ntl.to("#{sid}-wrap", {{ scale: 1.06, y: -24, duration: 2.4 }}, st + 1.4);\n<<<END_GSAP>>>'
                )
            return None

        with patch.dict(os.environ, {"LLM_SCENE_PACING_SEC": "0"}):
            with patch("worker.generative_scene_coder.call_with_fallback", side_effect=_fake_llm):
                with patch("worker.scene_artist._generate_art_direction_brief", return_value={"visual_world": "Dark UI Noir"}):
                    with patch("worker.scene_artist._call_gemini_full_swiss_storyboard", return_value=None):
                        with patch("worker.generative_scene_coder.fetch_recent_opening_metaphors", return_value=[]):
                            sb = generate_swiss_storyboard(
                                client=MagicMock(),
                                script_text=" ".join(sentences),
                                timestamps_data=ts_data,
                                title="Cellebrite vs iPhone Security",
                                recent_history=[],
                            )
        self.assertEqual(len(sb.scenes), 5)
        self.assertEqual(sb.gen_motion_report["bespoke_count"], 5)
        self.assertEqual(sb.gen_motion_report["swiss_count"], 0)
        self.assertEqual(sb.gen_motion_report["rejection_reasons"], [])

    def test_qa_gate_fails_on_zero_bespoke_or_benchmark_leaks(self):
        res_zero = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 0, "swiss_count": 6, "emergency_fallback_count": 0},
            "scenes": [{"spoken_text": "Cellebrite tools.", "html_content": "<div>Clean text</div>"}],
        })
        self.assertFalse(res_zero["passed"])
        self.assertLess(100 - res_zero["penalty"], 51)

        res_leak = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 5, "swiss_count": 0, "emergency_fallback_count": 0},
            "scenes": [{"spoken_text": "Apple iOS news.", "html_content": "<div>benchmark.local/stack-compare</div><div>Main Takeaway</div><div>Core Highlight</div>"}],
        })
        self.assertFalse(res_leak["passed"])
        self.assertLess(100 - res_leak["penalty"], 51)

    def test_render_press_clipping_card(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = Path(tmp) / "clip.jpg"
            hit = render_press_clipping_card("Apple Locks Apps on Missed Financing Payments", "9to5Mac", "Dec 2026", out)
            self.assertIsNotNone(hit)
            self.assertTrue(out.exists())
            with Image.open(out) as im:
                self.assertEqual(im.size, (960, 520))

    def test_broken_js_fails_fast_and_valid_scene_passes_playwright(self):
        import time
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        bad_js = GeneratedBespokeScene(
            layout_metaphor="Broken JS",
            html='<div id="scene1-box" style="width:600px;height:300px;background:#111114;color:#FFFFFF;">Hello</div>',
            css="",
            gsap_code="const x = {{{;",
        )
        t0 = time.monotonic()
        res_bad = validate_generated_scene(1, bad_js, 0.0, 4.0)
        elapsed = time.monotonic() - t0
        self.assertFalse(res_bad["ok"])
        self.assertEqual(res_bad["error_stage"], "playwright_js")
        self.assertLess(elapsed, 30.0)

        good = GeneratedBespokeScene(
            layout_metaphor="Valid Card",
            html='<div id="scene1-box" style="width:640px;margin:auto;padding:40px;border-radius:24px;background:#111114;color:#FFFFFF;font-size:48px;">OpenCode CLI</div>',
            css="",
            gsap_code='tl.set("#scene1-box", { autoAlpha: 1 }, st); tl.to("#scene1-box", { scale: 1.02, duration: 0.3 }, st + 0.1);',
        )
        res_ok = validate_generated_scene(1, good, 0.0, 4.0)
        self.assertTrue(res_ok["ok"], f"Expected valid scene to pass, got: {res_ok}")

    def test_strategist_and_autopilot_lock_to_swiss_studio(self):
        from worker.monetization_agent import run_autopilot_cycle
        from worker.trend_strategist import StrategyIdeaOutput

        # Strategist schema rejects or defaults to swiss_studio
        idea = StrategyIdeaOutput(
            topic_title="OpenCode Local AI Coding CLI",
            angle_brief="Terminal agent for local repos",
            why_now="Trending on GitHub",
            hook_options=["Hook 1", "Hook 2", "Hook 3"],
            reach_score=92,
        )
        self.assertEqual(idea.recommended_style, "swiss_studio")

        # Autopilot forces swiss_studio even when suggested row had cinematic_flux
        mock_sb = MagicMock()
        mock_sb.table.return_value.select.return_value.in_.return_value.limit.return_value.execute.return_value = MagicMock(data=[])
        mock_sb.table.return_value.select.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(data={"id": "latest", "channel_metrics": {"topic_affinity": {}}})
        mock_sb.table.return_value.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = MagicMock(
            data=[{
                "id": "idea-cin-1",
                "topic_title": "OpenCode CLI Agent",
                "angle_brief": "Local AI coding",
                "why_now": "Viral now",
                "recommended_style": "cinematic_flux",
                "hook_options": ["H1", "H2", "H3"],
                "source_urls": ["https://github.com/opencode-ai/opencode"],
                "reach_score": 95,
            }]
        )
        mock_sb.table.return_value.insert.return_value.execute.return_value = MagicMock(data=[{"id": "job-sw-1"}])

        with patch("requests.post"), patch.dict(os.environ, {"GITHUB_TOKEN": "test", "AUTOPILOT_ENABLED": "true", "AUTOPILOT_MODE": "draft_only", "AUTOPILOT_INTERVAL_HOURS": "0"}):
            with patch("worker.topic_dedup.build_covered_ledger", return_value={"covered_titles": [], "covered_entities": set(), "raw_items": []}):
                with patch("worker.topic_dedup.check_topic_uniqueness", return_value={"is_duplicate": False}):
                    res = run_autopilot_cycle(sb=mock_sb)
        self.assertEqual(res["action"], "dispatched")
        inserted_payload = mock_sb.table.return_value.insert.call_args.args[0]
        self.assertEqual(inserted_payload["render_style"], "swiss_studio")

    def test_phase75_full_bleed_validator_multi_format_parser_and_poll_neutral(self):
        from engine.swiss_components import SwissDebatePollSpec, SwissScenePlan, compile_swiss_scene
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        # 1. Full-bleed 1080x1920 bespoke scene with zoomed scene2-bg-grid passes cleanly; off-screen <h1> fails
        full_bleed_ok = GeneratedBespokeScene(
            layout_metaphor="Dark Grid Noir",
            html=(
                '<div id="scene2-bg-grid" style="position:absolute;inset:0;width:1080px;height:1920px;background:#0B0D12;transform:scale(1.06);"></div>'
                '<div id="scene2-content" style="position:relative;padding:260px 64px;min-height:640px;">'
                '<h1 id="scene2-title" style="font-size:64px;font-weight:900;color:#FFFFFF;">Localhost 11434</h1>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene2-title", { autoAlpha: 1 }, st);',
        )
        v_ok = validate_generated_scene(2, full_bleed_ok, 0.0, 5.0)
        self.assertTrue(v_ok["ok"], f"Full-bleed bg-grid falsely flagged: {v_ok}")

        offscreen_h1 = GeneratedBespokeScene(
            layout_metaphor="Clipped H1",
            html='<div style="position:relative;width:1080px;height:1920px;background:#111114;"><h1 style="position:absolute;left:1150px;top:300px;color:#FFFFFF;font-size:56px;">Offscreen</h1></div>',
            css="",
            gsap_code='tl.set("#scene2 h1", { autoAlpha: 1 }, st);',
        )
        v_clip = validate_generated_scene(2, offscreen_h1, 0.0, 5.0)
        self.assertFalse(v_clip["ok"])
        self.assertEqual(v_clip["error_stage"], "playwright_clip")

        # 2. Multi-format parser: delimiters without <<<END_GSAP>>>, markdown fences, and raw JSON
        no_end_tag = '<<<META>>>{"layout_metaphor":"No End Tag"}<<<END_META>>>\n<<<HTML>>><div id="scene1-a">Hi</div><<<CSS>>>#scene1-a{color:#111;}<<<GSAP>>>tl.set("#scene1-a",{autoAlpha:1},st);'
        p1 = parse_bespoke_response(no_end_tag)
        self.assertEqual(p1.layout_metaphor, "No End Tag")
        self.assertIn("scene1-a", p1.html)
        self.assertIn("tl.set", p1.gsap_code)

        md_fenced = '```html\n<div id="scene1-b">Fenced</div>\n```\n```css\n#scene1-b{color:#000;}\n```\n```js\ntl.set("#scene1-b",{autoAlpha:1},st);\n```'
        p2 = parse_bespoke_response(md_fenced)
        self.assertIn("scene1-b", p2.html)
        self.assertIn("#scene1-b", p2.css)
        self.assertIn("tl.set", p2.gsap_code)

        raw_json = '{"layout_metaphor":"JSON Card","html":"<div id=\\"scene1-c\\">J</div>","css":"","gsap_code":"tl.set(\\"#scene1-c\\",{autoAlpha:1},st);"}'
        p3 = parse_bespoke_response(raw_json)
        self.assertEqual(p3.layout_metaphor, "JSON Card")

        # 3. debate_poll_cta does not auto-checkmark Option B
        poll_plan = SwissScenePlan(
            component_type="debate_poll_cta",
            surface_mode="primary",
            headline="Your Choice",
            debate_poll=SwissDebatePollSpec(
                question="Local AI or Cloud?",
                option_a="A: Run Ollama Local",
                option_b="B: Pay ChatGPT ($20/mo)",
                comment_cta="Comment A or B",
            ),
        )
        poll_beat = {"start": 0.0, "end": 5.0, "mid": 2.5, "cut_sec": 5.0, "text": "Local AI or Cloud?", "words": [], "cues": {"c1": 0.0, "c2": 1.5, "c3": 3.0}}
        poll_comp = compile_swiss_scene("scene6", 6, poll_plan, poll_beat)
        opt_b_chunk = poll_comp["html_content"].split("scene6-opt-b")[1].split("scene6-poll-cta")[0]
        self.assertNotIn("M22 11.08V12", opt_b_chunk)  # check_circle SVG must not be on Option B

    def test_full_bleed_zero_offset_contrast_world_rotation_and_outro_bgm(self):
        import json
        import re
        import subprocess
        import wave
        import struct
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition
        from worker.audio_mix import mix_studio_audio
        from worker.generative_scene_coder import (
            VISUAL_WORLDS,
            GeneratedBespokeScene,
            validate_generated_scene,
        )
        from worker.scene_artist import _choose_next_visual_world

        # 1. .scene-bespoke renders at (0, 0, 1080, 1920) with zero offset and passes validate_generated_scene()
        full_bleed = GeneratedBespokeScene(
            layout_metaphor="Zero Offset Terminal",
            html=(
                '<div id="scene1-wrap" style="width:1080px;height:1920px;padding:120px 220px 120px 64px;box-sizing:border-box;'
                'display:flex;flex-direction:column;justify-content:center;gap:32px;background:var(--bg);">'
                '<h1 id="scene1-h1" style="font-size:68px;font-weight:900;color:var(--text);">DUCKDB LOCAL SQL</h1>'
                '<p id="scene1-p" style="font-size:44px;color:var(--accent);">0.04s on 10GB Parquet</p>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-wrap", { autoAlpha: 1 }, st);',
        )
        v_ok = validate_generated_scene(1, full_bleed, 0.0, 4.0, visual_world="cyber_terminal_demo")
        self.assertTrue(v_ok["ok"], f"Expected full-bleed bespoke scene to pass, got: {v_ok}")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            sb_p = tmp_p / "sb.json"
            ts_p = tmp_p / "ts.json"
            html_p = tmp_p / "index.html"
            sb_p.write_text(json.dumps({
                "title": "Zero Offset",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "DUCKDB",
                    "visual_grammar": "generative_bespoke",
                    "start_sec": 0.0,
                    "end_sec": 4.0,
                    "cut_sec": 4.0,
                    "html_content": f'<div class="scene-camera-wrap">{full_bleed.html}</div>',
                    "gsap_script": full_bleed.gsap_code,
                }],
            }), encoding="utf-8")
            ts_p.write_text(json.dumps({"words": [], "duration": 4.0}), encoding="utf-8")
            compile_composition(sb_p, ts_p, "", html_p, watermark_override="")
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_p.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=5000)
                rect = page.evaluate("""() => {
                    window.__timelines["main"].seek(1.0, false);
                    const sc = document.getElementById("scene1").getBoundingClientRect();
                    const cw = document.querySelector("#scene1 .scene-camera-wrap").getBoundingClientRect();
                    return { sc: [sc.left, sc.top, sc.width, sc.height], cw: [cw.left, cw.top, cw.width, cw.height] };
                }""")
                browser.close()
            self.assertEqual(rect["sc"], [0, 0, 1080, 1920])
            self.assertEqual(rect["cw"], [0, 0, 1080, 1920])

        # 2. Black text (#111) on dark navy (#0B1120) FAILS with error_stage == "playwright_contrast"
        bad_contrast = GeneratedBespokeScene(
            layout_metaphor="Dark On Dark",
            html=(
                '<div id="scene1-wrap" style="width:1080px;height:1920px;padding:120px 220px 120px 64px;box-sizing:border-box;'
                'background:#0B1120;display:flex;flex-direction:column;justify-content:center;">'
                '<h1 id="scene1-bad" style="font-size:64px;color:#111111;">Unreadable Dark Text</h1>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-wrap", { autoAlpha: 1 }, st);',
        )
        v_con = validate_generated_scene(1, bad_contrast, 0.0, 4.0, visual_world="blueprint_architect")
        self.assertFalse(v_con["ok"])
        self.assertEqual(v_con["error_stage"], "playwright_contrast")

        # 3. Signature Light Studio visual identity (insiderforce_studio)
        w1 = _choose_next_visual_world([])
        self.assertIn(w1, VISUAL_WORLDS)
        self.assertEqual(w1, "insiderforce_studio")

        # 4. Outro BGM loop stays audible through duration - 1.5s
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            vo_wav = tmp_p / "vo.wav"
            sr = 24000
            n_frames = sr * 12  # 12s voiceover (first 2s tone, rest quiet)
            with wave.open(str(vo_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                samples = [int(4000) if (i < sr * 2 and i % 100 < 50) else 0 for i in range(n_frames)]
                wf.writeframes(struct.pack(f"<{n_frames}h", *samples))
            master = mix_studio_audio(
                voiceover_mp3=vo_wav,
                cut_times=[4.0, 8.0],
                pop_times=[2.0, 6.0],
                work_dir=tmp_p,
                render_style="swiss_studio",
                target_duration_sec=14.0,
            )
            probe = subprocess.run(
                ["ffmpeg", "-y", "-ss", "12.50", "-i", str(master), "-t", "0.50", "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True, text=True,
            )
            m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", probe.stderr or "")
            self.assertIsNotNone(m, f"Expected volumedetect output, got: {probe.stderr[-300:]}")
            self.assertGreater(float(m.group(1)), -45.0)

    def test_v21_safe_zone_motion_liveness_and_six_layout_diversity(self):
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene
        from worker.scene_artist import _generate_art_direction_brief

        # 1. Text placed at y=1600px FAILS with error_stage == "playwright_unsafe_bottom"
        unsafe_bottom = GeneratedBespokeScene(
            layout_metaphor="Bottom Buried Poll",
            html=(
                '<div id="scene1-stage" class="bespoke-safe-stage">'
                '<h1 id="scene1-h1" style="font-size:64px;color:var(--text);">Top Headline</h1>'
                '</div>'
                '<p id="scene1-bot" style="position:absolute;left:60px;top:1600px;font-size:48px;color:var(--text);">Buried Question</p>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_bot = validate_generated_scene(1, unsafe_bottom, 0.0, 5.0, visual_world="cyber_terminal_demo")
        self.assertFalse(v_bot["ok"])
        self.assertEqual(v_bot["error_stage"], "playwright_unsafe_bottom")

        # 2. Text placed inside y=280..1180, x=60..860 PASSES safe-zone validation
        # 3. Frozen scene (start+1.5s to end-1.0s) FAILS with playwright_frozen_scene, while mid-beat GSAP animation PASSES
        frozen_safe = GeneratedBespokeScene(
            layout_metaphor="Frozen Safe Card",
            html=(
                '<div id="scene1-stage" class="bespoke-safe-stage" style="top:280px;left:60px;width:800px;height:860px;justify-content:flex-start;">'
                '<h1 id="scene1-h1" style="font-size:64px;color:var(--text);">DuckDB Local SQL</h1>'
                '<div id="scene1-bar-bg" style="width:760px;height:84px;background:var(--surface);border-radius:18px;overflow:hidden;">'
                '<div id="scene1-bar-fill" style="width:680px;height:84px;background:var(--accent);"></div>'
                '</div>'
                '<p id="scene1-p" style="font-size:44px;color:var(--muted);">0.04s on 10GB Parquet</p>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_safe_no_live = validate_generated_scene(1, frozen_safe, 0.0, 6.0, visual_world="cyber_terminal_demo", check_motion_liveness=False)
        self.assertTrue(v_safe_no_live["ok"], f"Expected safe-zone scene to pass, got: {v_safe_no_live}")

        v_frozen = validate_generated_scene(1, frozen_safe, 0.0, 6.0, visual_world="cyber_terminal_demo", check_motion_liveness=True)
        self.assertFalse(v_frozen["ok"])
        self.assertEqual(v_frozen["error_stage"], "playwright_frozen_scene")

        animated_safe = GeneratedBespokeScene(
            layout_metaphor="Live Racing Bar",
            html=(
                '<div id="scene1-stage" class="bespoke-safe-stage" style="top:280px;left:60px;width:800px;height:860px;justify-content:flex-start;">'
                '<h1 id="scene1-h1" style="font-size:64px;color:var(--text);">DuckDB Local SQL</h1>'
                '<div id="scene1-bar-bg" style="width:760px;height:140px;background:var(--surface);border-radius:18px;overflow:hidden;">'
                '<div id="scene1-bar-fill" style="width:80px;height:140px;background:var(--accent);"></div>'
                '</div>'
                '<p id="scene1-p" style="font-size:44px;color:var(--muted);">0.04s on 10GB Parquet</p>'
                '</div>'
            ),
            css="",
            gsap_code=(
                'tl.set("#scene1-stage", { autoAlpha: 1 }, st);'
                'tl.to("#scene1-bar-fill", { width: 740, duration: 2.8, ease: "power2.out" }, st + 1.4);'
            ),
        )
        v_live = validate_generated_scene(1, animated_safe, 0.0, 6.0, visual_world="cyber_terminal_demo", check_motion_liveness=True)
        self.assertTrue(v_live["ok"], f"Expected mid-beat animated scene to pass liveness, got: {v_live}")

        # 4. _generate_art_direction_brief() assigns unique scene_archetypes with at most 1 terminal scene
        beats = [{"text": f"Chapter {i}"} for i in range(1, 7)]
        brief = _generate_art_direction_brief(None, "DuckDB Local SQL", "DuckDB runs SQL locally.", beats, [])
        archs = brief.get("scene_archetypes") or []
        self.assertEqual(len(archs), 6)
        self.assertEqual(len(set(archs)), 6)
        self.assertLessEqual(archs.count("live_execution_or_benchmark"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
