"""V3 InsiderForce Motion Engine test suite (`worker/tests_v3_insiderforce_primitives.py`)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TestV3InsiderForcePrimitives(unittest.TestCase):
    def test_if_primitives_deterministic_seek_and_camera_pan_blur_reset(self):
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition

        html_content = (
            '<div class="scene-camera-wrap">'
            '<div class="if-dot-matrix" data-layout-ignore="true"></div>'
            '<div class="if-safe-stage" id="scene1-stage">'
            '  <div id="scene1-track" style="display:flex;flex-direction:column;gap:20px;">'
            '    <div class="if-card" style="padding:24px;display:flex;align-items:center;justify-content:space-between;">'
            '      <span id="scene1-odo" style="font-size:64px;font-weight:900;color:#0F172A;">$0</span>'
            '      <div class="if-squircle" id="scene1-sq1" style="padding:14px 20px;font-weight:800;">SQL Engine</div>'
            '    </div>'
            '    <div id="scene1-iso"></div>'
            '    <svg id="scene1-svg" width="800" height="120" viewBox="0 0 800 120">'
            '      <path id="scene1-path" d="M 40 60 C 260 10, 540 110, 760 60" stroke="#6366F1" stroke-width="6" fill="none" />'
            '      <circle id="scene1-dot" cx="40" cy="60" r="12" fill="#F97316" />'
            '    </svg>'
            '    <div id="scene1-bars"></div>'
            '  </div>'
            '</div>'
            '</div>'
        )
        gsap_script = (
            'IFPrimitives.isoStack(tl, "#scene1-iso", ["Storage", "Query", "Local Core"], 0.1, { activeIndex: 2 });'
            'IFPrimitives.flowPath(tl, "#scene1-svg", "#scene1-path", "#scene1-dot", 0.3, 1.8);'
            'IFPrimitives.odometer(tl, "#scene1-odo", { from: 0, to: 1000, prefix: "$", suffix: "" }, 0.2, 2.0);'
            'IFPrimitives.syllablePop(tl, "#scene1-sq1", [0.4]);'
            'IFPrimitives.depthBars(tl, "#scene1-bars", [{ label: "Cloud", valueLabel: "42s", percent: 88 }, { label: "Local", valueLabel: "0.04s", percent: 18, highlight: true }], 0.5, 1.2);'
            'IFPrimitives.cameraPan(tl, "#scene1-track", { fromX: 0, toX: -40, blurPx: 8 }, 2.4, 0.30);'
        )

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            sb_p = tmp_p / "sb.json"
            ts_p = tmp_p / "ts.json"
            html_p = tmp_p / "index.html"
            sb_p.write_text(json.dumps({
                "title": "IFPrimitives Test",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "IFPrimitives",
                    "visual_grammar": "generative_bespoke",
                    "start_sec": 0.0,
                    "end_sec": 4.0,
                    "cut_sec": 4.0,
                    "html_content": html_content,
                    "gsap_script": gsap_script,
                }],
            }), encoding="utf-8")
            ts_p.write_text(json.dumps({"words": [], "duration": 4.0}), encoding="utf-8")
            compile_composition(sb_p, ts_p, "", html_p, watermark_override="")

            js_errs = []
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.on("pageerror", lambda e: js_errs.append(str(e)))
                page.goto(html_p.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.IFPrimitives && window.__timelines && window.__timelines["main"])', timeout=5000)

                mid_state = page.evaluate("""() => {
                    window.__timelines["main"].seek(1.2, false);
                    return {
                        odo: document.getElementById("scene1-odo").textContent,
                        dotX: parseFloat(document.getElementById("scene1-dot").getAttribute("cx") || "0"),
                        plates: document.querySelectorAll(".if-iso-plate").length,
                    };
                }""")
                post_pan = page.evaluate("""() => {
                    window.__timelines["main"].seek(3.0, false);
                    return {
                        odo: document.getElementById("scene1-odo").textContent,
                        filter: getComputedStyle(document.getElementById("scene1-track")).filter,
                    };
                }""")
                browser.close()

            self.assertEqual(js_errs, [])
            self.assertEqual(mid_state["plates"], 3)
            self.assertGreater(mid_state["dotX"], 45.0)
            self.assertNotIn(mid_state["odo"], ("$0", "$1,000"))
            self.assertEqual(post_pan["odo"], "$1,000")
            self.assertEqual(post_pan["filter"], "none")

    def test_validate_generated_scene_safe_zone_and_liveness_light_studio(self):
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        # 1. Valid Light Studio scene using IFPrimitives inside y:240..1230, x:52..888 PASSES
        valid_light = GeneratedBespokeScene(
            layout_metaphor="Light Studio Odometer",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:62px;font-weight:900;color:#0F172A;margin:0;">Local SQL Speed</h1>'
                '  <div class="if-card" id="scene1-card" style="padding:36px;display:flex;flex-direction:column;gap:24px;">'
                '    <span id="scene1-odo" style="font-size:78px;font-weight:900;color:#4F46E5;">$0</span>'
                '    <div id="scene1-bars"></div>'
                '  </div>'
                '</div>'
            ),
            css="",
            gsap_code=(
                'tl.set("#scene1-stage", { autoAlpha: 1 }, st);'
                'IFPrimitives.odometer(tl, "#scene1-odo", { from: 0, to: 5000, prefix: "$", suffix: "/mo" }, st + 0.3, 2.2);'
                'IFPrimitives.depthBars(tl, "#scene1-bars", [{ label: "Cloud", valueLabel: "42.8s", percent: 92 }, { label: "DuckDB", valueLabel: "0.04s", percent: 18, highlight: true }], st + 1.0, 2.6);'
            ),
        )
        v_ok = validate_generated_scene(1, valid_light, 0.0, 5.0, visual_world="insiderforce_studio", check_motion_liveness=True)
        self.assertTrue(v_ok["ok"], f"Expected Light Studio IFPrimitives scene to pass, got: {v_ok}")

        # 2. Foreground element at y=1450px FAILS with playwright_unsafe_bottom
        bad_bottom = GeneratedBespokeScene(
            layout_metaphor="Bottom Leak",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:58px;color:#0F172A;">Top Title</h1>'
                '</div>'
                '<p id="scene1-p-low" style="position:absolute;left:60px;top:1450px;font-size:48px;color:#0F172A;">Too Low</p>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_bot = validate_generated_scene(1, bad_bottom, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertFalse(v_bot["ok"])
        self.assertEqual(v_bot["error_stage"], "playwright_unsafe_bottom")

        # 3. Foreground element at x=980, y=950 FAILS with playwright_unsafe_right
        bad_right = GeneratedBespokeScene(
            layout_metaphor="Right Rail Leak",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:58px;color:#0F172A;">Top Title</h1>'
                '</div>'
                '<p id="scene1-p-right" style="position:absolute;left:720px;width:260px;top:950px;font-size:46px;color:#0F172A;">Right Edge</p>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_right = validate_generated_scene(1, bad_right, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertFalse(v_right["ok"])
        self.assertEqual(v_right["error_stage"], "playwright_unsafe_right")

        # 4. Frozen scene FAILS with playwright_frozen_scene
        frozen = GeneratedBespokeScene(
            layout_metaphor="Static Frozen Card",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <div class="if-card" style="padding:48px;min-height:420px;display:flex;align-items:center;">'
                '    <h1 id="scene1-h1" style="font-size:60px;color:#0F172A;">Static Card</h1>'
                '  </div>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_froz = validate_generated_scene(1, frozen, 0.0, 5.0, visual_world="insiderforce_studio", check_motion_liveness=True)
        self.assertFalse(v_froz["ok"])
        self.assertEqual(v_froz["error_stage"], "playwright_frozen_scene")

    def test_art_direction_insiderforce_studio_and_zero_workflow_crons(self):
        import yaml
        from worker.scene_artist import _generate_art_direction_brief

        beats = [{"text": f"Beat {i}"} for i in range(1, 6)]
        brief = _generate_art_direction_brief(None, "DuckDB Local SQL", "DuckDB runs SQL locally.", beats, [])
        self.assertEqual(brief.get("visual_world"), "insiderforce_studio")
        self.assertTrue(bool(brief.get("hero_anchor")))
        self.assertEqual(len(brief.get("chapter_primitives") or []), 5)
        self.assertEqual(len(set(brief.get("chapter_primitives") or [])), 5)

        for wf in ("render-job.yml", "comment-responder.yml", "autopilot-publisher.yml"):
            data = yaml.safe_load((ROOT_DIR / ".github" / "workflows" / wf).read_text(encoding="utf-8"))
            on_block = data.get("on") if "on" in data else data.get(True, {})
            self.assertNotIn("schedule", on_block or {}, f"Unexpected schedule trigger in {wf}")

    def test_isolated_iife_scope_prevents_st_syntax_error(self):
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition
        from worker.generative_scene_coder import _isolate_bespoke_gsap

        g1 = _isolate_bespoke_gsap('const st = 0.2; const el = "#s1"; tl.set(el, { opacity: 1 }, st);', 0.0, 2.5, include_cam=True, sid="scene1")
        g2 = _isolate_bespoke_gsap('const st = 2.6; const el = "#s2"; tl.set(el, { opacity: 1 }, st);', 2.5, 5.0, include_cam=True, sid="scene2")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            sb_p = tmp_p / "sb.json"
            ts_p = tmp_p / "ts.json"
            html_p = tmp_p / "index.html"
            sb_p.write_text(json.dumps({
                "title": "IIFE Isolation Test",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "scenes": [
                    {
                        "scene_id": "scene1",
                        "headline": "Scene 1",
                        "visual_grammar": "generative_bespoke",
                        "start_sec": 0.0,
                        "end_sec": 2.5,
                        "cut_sec": 2.5,
                        "html_content": '<div class="scene-camera-wrap"><div class="if-safe-stage" id="scene1-stage"><h1 id="s1" style="font-size:52px;color:#0F172A;">One</h1></div></div>',
                        "gsap_script": g1,
                    },
                    {
                        "scene_id": "scene2",
                        "headline": "Scene 2",
                        "visual_grammar": "generative_bespoke",
                        "start_sec": 2.5,
                        "end_sec": 5.0,
                        "cut_sec": 5.0,
                        "html_content": '<div class="scene-camera-wrap"><div class="if-safe-stage" id="scene2-stage"><h1 id="s2" style="font-size:52px;color:#0F172A;">Two</h1></div></div>',
                        "gsap_script": g2,
                    },
                ],
            }), encoding="utf-8")
            ts_p.write_text(json.dumps({"words": [], "duration": 5.0}), encoding="utf-8")
            compile_composition(sb_p, ts_p, "", html_p, watermark_override="")

            js_errs = []
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.on("pageerror", lambda e: js_errs.append(str(e)))
                page.goto(html_p.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=5000)
                browser.close()
            self.assertEqual(js_errs, [])

    def test_safe_stage_flush_edges_pass_and_y1350_fails(self):
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        flush_ok = GeneratedBespokeScene(
            layout_metaphor="Flush Safe Stage",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:58px;font-weight:900;color:#0F172A;margin:0;text-align:right;">Flush Right</h1>'
                '  <div class="if-card" style="padding:28px;min-height:450px;display:flex;align-items:flex-end;justify-content:flex-end;">'
                '    <span id="scene1-edge" style="font-size:32px;font-weight:800;color:#0F172A;">Edge Ready</span>'
                '  </div>'
                '  <div class="if-caption-line" data-caption="true">Bottom of safe stage</div>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_ok = validate_generated_scene(1, flush_ok, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertTrue(v_ok["ok"], f"Expected flush 830x1010 safe stage to pass, got: {v_ok}")

        leak_1350 = GeneratedBespokeScene(
            layout_metaphor="Leak Y1350",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:58px;color:#0F172A;">Title</h1>'
                '</div>'
                '<p id="scene1-leak" style="position:absolute;left:60px;top:1350px;font-size:36px;color:#0F172A;">Blocked Zone</p>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_bad = validate_generated_scene(1, leak_1350, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertFalse(v_bad["ok"])
        self.assertEqual(v_bad["error_stage"], "playwright_unsafe_bottom")

    def test_wcag_large_ui_contrast_pass_and_low_contrast_fail(self):
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        # #6366F1 on #FFFFFF is ~4.47:1; large 32px bold UI text must PASS (>= 3.0 threshold)
        large_ok = GeneratedBespokeScene(
            layout_metaphor="Large Accent UI",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:56px;font-weight:900;color:#0F172A;margin:0;">Headline</h1>'
                '  <div class="if-card" style="padding:36px;min-height:420px;background:#FFFFFF;">'
                '    <span id="scene1-accent" style="font-size:32px;font-weight:800;color:#6366F1;">4.47 Accent Metric</span>'
                '  </div>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_ok = validate_generated_scene(1, large_ok, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertTrue(v_ok["ok"], f"Expected 32px bold 4.47:1 UI text to pass WCAG large threshold, got: {v_ok}")

        # #A1A1AA on #FFFFFF is ~2.59:1 -> must FAIL playwright_contrast
        low_bad = GeneratedBespokeScene(
            layout_metaphor="Low Contrast Text",
            html=(
                '<div class="if-safe-stage" id="scene1-stage">'
                '  <h1 id="scene1-h1" style="font-size:56px;font-weight:900;color:#0F172A;margin:0;">Headline</h1>'
                '  <div class="if-card" style="padding:36px;min-height:420px;background:#FFFFFF;">'
                '    <span id="scene1-low" style="font-size:32px;font-weight:700;color:#A1A1AA;">Faded Text</span>'
                '  </div>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-stage", { autoAlpha: 1 }, st);',
        )
        v_bad = validate_generated_scene(1, low_bad, 0.0, 4.0, visual_world="insiderforce_studio")
        self.assertFalse(v_bad["ok"])
        self.assertEqual(v_bad["error_stage"], "playwright_contrast")

    def test_legacy_swiss_fallback_scenes_inside_top_65_percent(self):
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition
        from engine.swiss_components import SwissDebatePollSpec, SwissScenePlan, compile_swiss_scene

        plans = [
            SwissScenePlan(component_type="hub_spoke_intro", headline="Agent Jam", kicker="STEP 01", brand_name="Agent Jam"),
            SwissScenePlan(
                component_type="vertical_split_comparison",
                headline="Local vs Cloud",
                kicker="COMPARE",
                brand_name="Agent Jam",
                competitor_name="Cloud SaaS",
            ),
            SwissScenePlan(
                component_type="debate_poll_cta",
                surface_mode="contrast_slate",
                headline="Your Pick",
                debate_poll=SwissDebatePollSpec(question="Which workflow wins?", option_a="Local Free", option_b="Paid Cloud", comment_cta="Comment A or B"),
            ),
        ]
        scenes = []
        for idx, pl in enumerate(plans, start=1):
            st = (idx - 1) * 3.0
            en = st + 3.0
            beat = {"start": st, "end": en, "text": f"Sample caption line for fallback scene {idx}", "words": []}
            comp = compile_swiss_scene(f"scene{idx}", idx, pl, beat, skin_pack="porcelain_cobalt")
            scenes.append({
                "scene_id": f"scene{idx}",
                "headline": pl.headline,
                "visual_grammar": pl.component_type,
                "surface_mode": pl.surface_mode,
                "start_sec": st,
                "end_sec": en,
                "cut_sec": en,
                "html_content": comp["html_content"],
                "gsap_script": comp["gsap_script"],
            })

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            sb_p = tmp_p / "sb.json"
            ts_p = tmp_p / "ts.json"
            html_p = tmp_p / "index.html"
            sb_p.write_text(json.dumps({
                "title": "Fallback Safe Zone",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "skin_pack": "porcelain_cobalt",
                "scenes": scenes,
            }), encoding="utf-8")
            ts_p.write_text(json.dumps({"words": [], "duration": 9.0}), encoding="utf-8")
            compile_composition(sb_p, ts_p, "", html_p, watermark_override="")

            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_p.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=5000)
                for idx in range(1, 4):
                    t_seek = (idx - 1) * 3.0 + 1.5
                    diag = page.evaluate("""({ sid, t }) => {
                        window.__timelines["main"].seek(t, false);
                        const sc = document.getElementById(sid);
                        const wrap = sc.querySelector(".scene-camera-wrap");
                        const wr = wrap.getBoundingClientRect();
                        const bd = sc.querySelector(".scene-backdrop");
                        const bdBg = bd ? getComputedStyle(bd).backgroundColor : "";
                        let maxCaptionBottom = 0;
                        sc.querySelectorAll(".swiss-phrase-zone, .swiss-kphrase").forEach(el => {
                            const r = el.getBoundingClientRect();
                            if (r.height > 0 && r.bottom > maxCaptionBottom) maxCaptionBottom = r.bottom;
                        });
                        return {
                            wrapTop: Math.round(wr.top),
                            wrapBottom: Math.round(wr.bottom),
                            wrapRight: Math.round(wr.right),
                            maxCaptionBottom: Math.round(maxCaptionBottom),
                            bdBg,
                        };
                    }""", {"sid": f"scene{idx}", "t": t_seek})
                    self.assertLessEqual(diag["wrapBottom"], 1250, f"scene{idx} wrapBottom exceeded 1250px: {diag}")
                    self.assertLessEqual(diag["maxCaptionBottom"], 1250, f"scene{idx} caption leaked into bottom 35%: {diag}")
                    if idx == 3:
                        self.assertNotIn("15, 23, 42", diag["bdBg"], f"debate_poll_cta flashed dark navy: {diag}")
                browser.close()

    def test_audio_mix_outro_bgm_and_qa_gate_no_false_quiet_warning(self):
        import math
        import struct
        import wave
        from worker.audio_mix import mix_studio_audio
        from worker.qa_gate import _measure_outro_mean_db

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            voice_wav = tmp_p / "voice.wav"
            out_mp3 = tmp_p / "mixed.mp3"
            # Generate 5.0s synthetic 16kHz mono voice WAV (last 1.0s silent outro)
            sr = 16000
            n_frames = sr * 5
            with wave.open(str(voice_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                frames = bytearray()
                for i in range(n_frames):
                    val = int(4000 * math.sin(2.0 * math.pi * 220.0 * i / sr)) if i < sr * 4 else 0
                    frames.extend(struct.pack("<h", val))
                wf.writeframes(bytes(frames))

            res_path = mix_studio_audio(
                voiceover_mp3=voice_wav,
                cut_times=[2.0],
                pop_times=[],
                work_dir=tmp_p,
                theme_id="swiss_studio",
                out_path=out_mp3,
                render_style="swiss_studio",
                target_duration_sec=5.6,
            )
            self.assertTrue(res_path.exists(), f"mix_studio_audio failed: {res_path}")
            outro_db = _measure_outro_mean_db(res_path, 5.6)
            self.assertGreater(outro_db, -55.0, f"Outro BGM still too quiet ({outro_db} dB)")

    def test_wcag_emerald_orange_pass_caption_locked_and_exit_slide_safe(self):
        from worker.generative_scene_coder import GeneratedBespokeScene, validate_generated_scene

        gen = GeneratedBespokeScene(
            layout_metaphor="WCAG Emerald & Orange Check",
            html=(
                '<div class="if-safe-stage" id="scene2-stage">'
                '  <div id="scene2-card" class="if-card" style="padding:36px;">'
                '    <h1 id="scene2-h1" style="font-size:56px;color:#0F172A;margin:0 0 18px 0;">Zero Cloud Cost</h1>'
                '    <div id="scene2-em" style="font-size:28px;font-weight:800;color:#047857;margin-bottom:14px;">Local Speed +10x</div>'
                '    <div id="scene2-or" style="font-size:28px;font-weight:800;color:#C2410C;">Paid API $480/mo</div>'
                '  </div>'
                '  <div id="scene2-caption" class="if-caption-line" data-caption="true" style="top:1400px;">Caption Locked Inside Safe Stage</div>'
                '</div>'
            ),
            css="#scene2-card { margin-top: 40px; min-height: 460px; }",
            gsap_code=(
                "gsap.fromTo('#scene2-card', { y: 40, opacity: 0.9 }, { y: 0, opacity: 1, duration: 0.5 }, st);\n"
                "tl.to('#scene2-card', { y: 160, duration: 1.8 }, st + 1.4);\n"
                "tl.to('#scene2-card', { x: -1200, duration: 0.35 }, en - 0.35);"
            ),
            sfx_events=[{"t": 2.2, "type": "tick"}],
        )
        res = validate_generated_scene(2, gen, start_sec=2.0, end_sec=6.0, check_motion_liveness=True)
        self.assertTrue(res["ok"], f"Expected WCAG emerald/orange + exit slide + locked caption to pass, got: {res}")

    def test_qa_gate_allows_zero_dollar_and_catches_real_placeholders(self):
        from worker.qa_gate import evaluate_storyboard_semantics

        ok_sb = {
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 4, "emergency_fallback_count": 0},
            "scenes": [
                {"spoken_text": "AgentJam runs locally.", "html_content": "<div>$0</div>"},
                {"spoken_text": "Zero latency.", "html_content": "<div>0.04s</div>"},
                {"spoken_text": "Open source.", "html_content": "<div>MIT</div>"},
                {"spoken_text": "Try it now.", "html_content": "<div>CLI</div>"},
            ],
        }
        res_ok = evaluate_storyboard_semantics(ok_sb)
        self.assertTrue(res_ok["passed"], f"Expected $0 to pass QA gate, got: {res_ok}")

        for bad_tok in ("$XX", "Lorem ipsum", "benchmark.local"):
            bad_sb = {
                "render_style": "swiss_studio",
                "gen_motion_report": {"bespoke_count": 4, "emergency_fallback_count": 0},
                "scenes": [
                    {"spoken_text": "AgentJam runs locally.", "html_content": f"<div>{bad_tok}</div>"},
                    {"spoken_text": "Zero latency.", "html_content": "<div>0.04s</div>"},
                    {"spoken_text": "Open source.", "html_content": "<div>MIT</div>"},
                    {"spoken_text": "Try it now.", "html_content": "<div>CLI</div>"},
                ],
            }
            res_bad = evaluate_storyboard_semantics(bad_sb)
            self.assertFalse(res_bad["passed"], f"Expected {bad_tok} to fail QA gate")
            self.assertTrue(any("leaked_placeholder_text" in w for w in res_bad["warnings"]))

    def test_emoji_squircle_and_pale_gray_auto_normalizer_pass_contrast(self):
        from worker.generative_scene_coder import (
            GeneratedBespokeScene,
            _normalize_light_studio_grays,
            validate_generated_scene,
        )

        norm_css, norm_html = _normalize_light_studio_grays(
            "#scene2-stage .muted-note { color: #94A3B8; }",
            (
                '<div class="if-safe-stage" id="scene2-stage">'
                '  <div id="scene2-card" class="if-card" style="padding:36px;min-height:460px;">'
                '    <div id="scene2-ico" class="if-squircle" style="width:88px;height:88px;display:flex;align-items:center;justify-content:center;background:#4F46E5;font-size:44px;">🤖</div>'
                '    <h1 id="scene2-h1" style="font-size:54px;color:#0F172A;margin:16px 0 8px 0;">Local Agents</h1>'
                '    <p id="scene2-sub" class="muted-note" style="font-size:20px;margin:0;">Zero cloud bill today</p>'
                '  </div>'
                '</div>'
            ),
        )
        self.assertIn("#475569", norm_css)
        gen = GeneratedBespokeScene(
            layout_metaphor="Emoji Squircle & Slate Gray Normalizer",
            html=norm_html,
            css=norm_css,
            gsap_code=(
                "gsap.fromTo('#scene2-card', { y: 30, opacity: 0.9 }, { y: 0, opacity: 1, duration: 0.4 }, st);\n"
                "tl.to('#scene2-card', { y: 150, duration: 1.6 }, st + 1.4);"
            ),
            sfx_events=[{"t": 2.1, "type": "tick"}],
        )
        res = validate_generated_scene(2, gen, start_sec=2.0, end_sec=6.0, check_motion_liveness=True)
        self.assertTrue(res["ok"], f"Expected emoji squircle + normalized #94A3B8 to pass, got: {res}")

    def test_light_studio_canvas_paginated_captions_and_cta_duration_cap(self):
        from unittest.mock import patch
        from engine.swiss_components import SwissScenePlan, compile_swiss_scene, generate_swiss_skin_css
        from worker.scene_artist import generate_swiss_storyboard

        # 1. contrast_slate skin CSS & stage_shell use Light Studio (no dark canvas, transparent .if-safe-stage)
        skin_css = generate_swiss_skin_css("porcelain_cobalt")
        self.assertNotIn("#0F172A;\n      background-color: #0F172A", skin_css)
        shell_txt = (ROOT_DIR / "engine" / "stage_shell.html").read_text(encoding="utf-8")
        self.assertIn("background: transparent !important;", shell_txt)
        self.assertIn("radial-gradient(circle at 50% 30%, #FFFFFF 0%, #F4F6FA 58%, #E7ECF4 100%) !important", shell_txt)

        # 2. 22-word caption paginates cleanly to final word with #0F172A ink (even on contrast_slate)
        words_22 = [f"Word{i}" for i in range(1, 23)]
        spoken_22 = " ".join(words_22)
        beat = {
            "start": 0.0,
            "end": 6.0,
            "cut_sec": 6.0,
            "mid": 3.0,
            "text": spoken_22,
            "words": [{"w": w, "t": round(i * 0.25, 2)} for i, w in enumerate(words_22)],
        }
        plan = SwissScenePlan(
            component_type="kinetic_checklist_stage",
            surface_mode="contrast_slate",
            headline="Checklist Demo",
            kicker="STEP 03",
        )
        compiled = compile_swiss_scene("scene3", 3, plan, beat, "", "", skin_pack="porcelain_cobalt")
        self.assertIn("Word22", compiled["html_content"])
        self.assertIn("swiss-kpage", compiled["html_content"])
        self.assertIn("color: #0F172A !important", compiled["html_content"])

        # 3. 12-second final beat is split so final CTA duration <= 6.5s
        long_words = [
            {"word": f"tok{i}", "start": round(10.0 + i * 0.5, 2), "end": round(10.5 + i * 0.5, 2)}
            for i in range(24)
        ]
        beats_long_tail = [
            {"start": 0.0, "end": 5.0, "cut_sec": 5.0, "mid": 2.5, "text": "Intro hook.", "words": [{"word": "Intro", "start": 0.0, "end": 0.5}, {"word": "hook.", "start": 0.5, "end": 1.0}], "cues": {"c1": 0.0, "c2": 2.0, "c3": 3.5}},
            {"start": 5.0, "end": 10.0, "cut_sec": 10.0, "mid": 7.5, "text": "Middle proof.", "words": [{"word": "Middle", "start": 5.0, "end": 5.5}, {"word": "proof.", "start": 5.5, "end": 6.0}], "cues": {"c1": 5.0, "c2": 7.0, "c3": 8.5}},
            {"start": 10.0, "end": 22.0, "cut_sec": 22.0, "mid": 16.0, "text": " ".join(w["word"] for w in long_words), "words": long_words, "cues": {"c1": 10.0, "c2": 14.0, "c3": 18.0}},
        ]
        with patch("worker.scene_artist.segment_narration_into_beats", return_value=beats_long_tail), \
             patch("worker.scene_artist._call_gemini_full_swiss_storyboard", return_value=None):
            sb = generate_swiss_storyboard(
                client=None,
                script_text="Intro hook. Middle proof. Final long explanation and debate question?",
                timestamps_data={"duration": 22.0, "words": []},
                title="CTA Split Check",
                recent_history=[],
            )
        cta_dur = sb.scenes[-1].end_sec - sb.scenes[-1].start_sec
        self.assertLessEqual(cta_dur, 6.5, f"Expected final CTA duration <= 6.5s, got {cta_dur:.2f}s")

    def test_founder_wise_editorial_cover_frame0_and_80s_pacing(self):
        from unittest.mock import patch
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition
        from worker.scene_artist import generate_swiss_storyboard
        from worker.thumbnail_designer import _build_archetype_html

        # 1. Verify editorial_card_cover safe-zone geometry (y: 220px..1220px) & styling
        cover_html = _build_archetype_html(
            archetype="editorial_card_cover",
            words=["$0", "CLOUD", "SQL"],
            badge="AI TOOL PLAYBOOK",
            brand_name="DuckDB",
            logo_uri="",
            capture_uris=[],
            hero_img_uri="",
            github_stars="28k",
            accent_hex="#4F46E5",
            script_text="and not one query needs a server",
        )
        self.assertIn("#F5F1E8", cover_html)
        self.assertIn("#D95D39", cover_html)
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content(cover_html, wait_until="domcontentloaded")
            bounds = page.evaluate(
                """() => ['cover-pill-top', 'cover-showcase-wrap', 'cover-headline', 'cover-subline', 'cover-pill-bottom'].map(id => {
                    const r = document.getElementById(id).getBoundingClientRect();
                    return { id, top: r.top, bottom: r.bottom };
                })"""
            )
            browser.close()
        for b in bounds:
            self.assertGreaterEqual(b["top"], 220.0, f"{b['id']} top < 220: {b}")
            self.assertLessEqual(b["bottom"], 1220.0, f"{b['id']} bottom > 1220: {b}")

        # 2. Verify 0.12s cover frame prepending in compile_composition()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_p = Path(tmp)
            hf_dir = tmp_p / "hf"
            (hf_dir / "assets").mkdir(parents=True, exist_ok=True)
            (hf_dir / "assets" / "editorial_cover.jpg").write_bytes(b"fakejpg")
            sb_p = tmp_p / "sb.json"
            ts_p = tmp_p / "ts.json"
            out_h = hf_dir / "index.html"
            sb_p.write_text(json.dumps({
                "title": "DuckDB",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "DuckDB",
                    "eyebrow": "STEP 01",
                    "visual_grammar": "kinetic_type_breather",
                    "start_sec": 0.0,
                    "end_sec": 4.0,
                    "cut_sec": 4.0,
                    "spoken_text": "DuckDB runs fast.",
                    "html_content": '<div class="if-safe-stage" id="scene1-stage"><h1>DuckDB</h1></div>',
                    "gsap_script": 'tl.set("#scene1-stage", { autoAlpha: 1 }, 0);',
                }],
            }), encoding="utf-8")
            ts_p.write_text(json.dumps({"duration": 4.0, "words": []}), encoding="utf-8")
            compile_composition(sb_p, ts_p, "", out_h, cover_image_src="assets/editorial_cover.jpg")
            compiled_txt = out_h.read_text(encoding="utf-8")
            self.assertIn('id="cover-frame-0"', compiled_txt)
            self.assertIn('tl.set("#cover-frame-0", { autoAlpha: 0, display: "none" }, 0.12);', compiled_txt)

        # 3. Verify 75-85s paradox-hook script segments into 7-8 chapters with <= 6s final CTA
        sentences = [
            "A solo developer replaced a $4,800 cloud warehouse with one local file and ran 40x faster.",
            "Traditional cloud warehouses charge you for idle clusters and slow network hops.",
            "Meet DuckDB, an embedded analytical database that runs directly inside your Python process.",
            "It reads Parquet files straight from disk using vectorized columnar execution.",
            "In our benchmark on 50 million rows, queries finished in 0.4 seconds instead of 18 seconds.",
            "The catch is simple: DuckDB is built for analytics, not high-concurrency web transactions.",
            "For data pipelines and local notebooks, nothing beats zero-server speed.",
            "Comment GUIDE and we will send you the full FetchUp setup commands today.",
        ]
        words_80 = []
        t_cur = 0.0
        for s_idx, sent in enumerate(sentences):
            s_toks = sent.split()
            dur_s = 4.8 if s_idx == len(sentences) - 1 else 10.6
            step = dur_s / len(s_toks)
            for tok in s_toks:
                words_80.append({"word": tok, "start": round(t_cur, 2), "end": round(t_cur + step * 0.9, 2)})
                t_cur += step
        with patch("worker.scene_artist._call_gemini_full_swiss_storyboard", return_value=None):
            sb_80 = generate_swiss_storyboard(
                client=None,
                script_text=" ".join(sentences),
                timestamps_data={"duration": round(t_cur, 2), "words": words_80},
                title="DuckDB 40x Faster",
                recent_history=[],
            )
        self.assertEqual(len(sb_80.scenes), 16)
        self.assertEqual(" ".join(sc.spoken_text for sc in sb_80.scenes), " ".join(sentences))
        self.assertLessEqual(sb_80.scenes[-1].end_sec - sb_80.scenes[-1].start_sec, 6.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
