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


if __name__ == "__main__":
    unittest.main(verbosity=2)
