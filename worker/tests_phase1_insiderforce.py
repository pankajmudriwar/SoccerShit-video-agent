"""
Phase 1 InsiderForce Visual Engine verification suite:
1. Real-asset harvester: harvest_logo (built-ins + SimpleIcons/GitHub + monogram fallback) & capture_scroll_card
2. 4 new InsiderForce primitives compile cleanly with HFMotion.blurReveal and zero top-pill/bottom-strip chrome
3. Playwright 1080x1920 DOM check: zero overflow across all 4 new primitives, dark legible contrast on
   before_after_wipe_slider After rows, and zero dangling stop-word UI labels.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    SWISS_COMPONENT_TYPES,
    SwissCascadeItem,
    SwissPriceZoomSpec,
    SwissScenePlan,
    SwissSliderSpec,
    _clean_ui_label,
    compile_swiss_scene,
    sanitize_swiss_plan,
)
from worker.asset_harvester import capture_scroll_card, harvest_logo


def _make_beat(text: str, start: float, end: float):
    tokens = text.split()
    step = (end - start) / max(1, len(tokens))
    words = [
        {"word": tok, "start": round(start + i * step, 2), "end": round(start + (i + 1) * step, 2)}
        for i, tok in enumerate(tokens)
    ]
    return {
        "text": text,
        "start": start,
        "end": end,
        "word_timings": words,
        "expected_keywords": [w.strip(".,!?") for w in tokens if len(w.strip(".,!?")) >= 4][:4],
    }


class TestPhase1InsiderForce(unittest.TestCase):
    def test_asset_harvester_logos_and_scroll_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            logos_dir = tmp_path / "logos"
            for slug in ("github", "notion", "windows", "n8n"):
                res = harvest_logo(slug, logos_dir)
                self.assertTrue(res["ok"], f"Logo failed for {slug}: {res}")
                self.assertTrue(Path(res["path"]).exists(), f"Missing logo file for {slug}")
                self.assertGreater(Path(res["path"]).stat().st_size, 50)

            # Invalid domain falls back cleanly to monogram SVG
            fallback = harvest_logo("NonExistentToolXYZ", logos_dir, domain="invalid.example.invalid")
            self.assertTrue(fallback["ok"])
            self.assertTrue(Path(fallback["path"]).exists())

            # Real tall-page scroll capture (graceful skip only if offline/blocked)
            cap_path = tmp_path / "captures" / "n8n_scroll.jpg"
            captured = capture_scroll_card("https://github.com/n8n-io/n8n", cap_path, timeout_ms=15000, reuse_existing=False)
            if captured is not None:
                self.assertTrue(Path(captured).exists())
                self.assertGreater(Path(captured).stat().st_size, 10_000)

    def test_four_new_primitives_compile_with_blur_reveal_and_no_duplicate_chrome(self):
        self.assertNotIn("persistent_hub_chapter", SWISS_COMPONENT_TYPES)
        for g in (
            "hub_spoke_intro",
            "live_media_plus_cascade",
            "kinetic_type_breather",
            "price_zoom_highlighter",
        ):
            self.assertIn(g, SWISS_COMPONENT_TYPES)

        logos = {
            "brand": "./assets/logos/n8n.svg",
            "competitor": "./assets/logos/notion.svg",
            "cascade:0": "./assets/logos/windows.svg",
            "cascade:1": "./assets/logos/apple.svg",
        }

        plans_and_beats = [
            (
                "scene1",
                1,
                SwissScenePlan(
                    component_type="persistent_hub_chapter",
                    surface_mode="primary",
                    kicker="Number 01",
                    headline="AppFlowy",
                    highlight_words=["AppFlowy", "Notion"],
                    item_number="01",
                    brand_name="AppFlowy",
                    competitor_name="Notion",
                ),
                _make_beat("Number one is AppFlowy, a free open-source replacement for Notion.", 0.0, 3.6),
                "",
            ),
            (
                "scene2",
                2,
                SwissScenePlan(
                    component_type="live_media_plus_cascade",
                    surface_mode="elevated_white",
                    kicker="FEATURES",
                    headline="Local First",
                    highlight_words=["subscription", "cloud"],
                    brand_name="AppFlowy",
                    cascade_mode="cross",
                    cascade_items=[
                        SwissCascadeItem(label="No subscription", icon="x"),
                        SwissCascadeItem(label="No cloud lock", icon="x"),
                        SwissCascadeItem(label="No size limit", icon="x"),
                    ],
                ),
                _make_beat("No subscription, no cloud lock, and no file size limit.", 3.6, 7.2),
                "./assets/captures/scene2.jpg",
            ),
            (
                "scene3",
                3,
                SwissScenePlan(
                    component_type="kinetic_type_breather",
                    surface_mode="primary",
                    kicker="TRUTH",
                    headline="Private Data",
                    highlight_words=["data", "device"],
                    breather_emphasis=["data", "device"],
                ),
                _make_beat("Your data never leaves your device.", 7.2, 10.2),
                "",
            ),
            (
                "scene4",
                4,
                SwissScenePlan(
                    component_type="price_zoom_highlighter",
                    surface_mode="elevated_white",
                    kicker="PRICING",
                    headline="Notion Plus",
                    highlight_words=["$12", "month"],
                    brand_name="Notion",
                    price_callout=SwissPriceZoomSpec(
                        competitor="Notion Plus",
                        price_text="$12/mo",
                        subtitle="Per user billed annually",
                    ),
                ),
                _make_beat("Compare that to paying $12 per month forever.", 10.2, 13.5),
                "",
            ),
        ]

        for sid, idx, plan, beat, cap_rel in plans_and_beats:
            compiled = compile_swiss_scene(
                sid=sid,
                idx=idx,
                plan=sanitize_swiss_plan(plan, beat),
                beat=beat,
                resolved_logos=logos,
                scroll_capture_rel=cap_rel,
            )
            html = compiled["html_content"]
            gsap = compiled["gsap_script"]
            self.assertNotIn("swiss-top-pill", html, f"{sid} must omit top eyebrow pill")
            self.assertNotIn("swiss-phrase-zone", html, f"{sid} must omit bottom subtitle strip")
            self.assertIn("blurReveal", gsap, f"{sid} should use HFMotion.blurReveal")

    def test_clean_ui_label_blocks_dangling_stop_words(self):
        self.assertEqual(_clean_ui_label("AppFlowy is a to"), "AppFlowy")
        self.assertEqual(_clean_ui_label("Local AI for the"), "Local AI")
        self.assertEqual(_clean_ui_label("Zero Monthly Fee"), "Zero Monthly Fee")

    def test_playwright_1080x1920_overflow_and_slider_contrast(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            hf_dir = Path(tmp) / "hf_project"
            logos_dir = hf_dir / "assets" / "logos"
            for slug in ("github", "notion", "windows", "apple", "n8n"):
                harvest_logo(slug, logos_dir)

            logos = {
                "brand": "./assets/logos/n8n.svg",
                "competitor": "./assets/logos/notion.svg",
                "orbit:0": "./assets/logos/github.svg",
                "orbit:1": "./assets/logos/notion.svg",
                "orbit:2": "./assets/logos/windows.svg",
                "cascade:0": "./assets/logos/windows.svg",
                "cascade:1": "./assets/logos/apple.svg",
            }

            raw_scenes = [
                (
                    "scene1",
                    1,
                    SwissScenePlan(
                        component_type="persistent_hub_chapter",
                        surface_mode="primary",
                        headline="AppFlowy",
                        item_number="01",
                        brand_name="n8n",
                        competitor_name="Notion",
                    ),
                    _make_beat("Number one is AppFlowy, a free open-source replacement for Notion.", 0.0, 3.2),
                ),
                (
                    "scene2",
                    2,
                    SwissScenePlan(
                        component_type="live_media_plus_cascade",
                        surface_mode="elevated_white",
                        headline="Cross Platform",
                        brand_name="n8n",
                        cascade_mode="brands",
                        cascade_items=[
                            SwissCascadeItem(label="Windows", brand_slug="windows"),
                            SwissCascadeItem(label="Mac", brand_slug="apple"),
                        ],
                    ),
                    _make_beat("Runs natively on Windows and Mac.", 3.2, 6.2),
                ),
                (
                    "scene3",
                    3,
                    SwissScenePlan(
                        component_type="kinetic_type_breather",
                        surface_mode="primary",
                        headline="Private Data",
                        breather_emphasis=["data", "device"],
                    ),
                    _make_beat("Your data never leaves your device.", 6.2, 9.0),
                ),
                (
                    "scene4",
                    4,
                    SwissScenePlan(
                        component_type="price_zoom_highlighter",
                        surface_mode="elevated_white",
                        headline="Notion Plus",
                        brand_name="Notion",
                        price_callout=SwissPriceZoomSpec(
                            competitor="Notion Plus",
                            price_text="$12/mo",
                            subtitle="Billed per seat",
                        ),
                    ),
                    _make_beat("Stop paying $12 every month per seat.", 9.0, 12.0),
                ),
                (
                    "scene5",
                    5,
                    SwissScenePlan(
                        component_type="before_after_wipe_slider",
                        surface_mode="contrast_slate",
                        headline="Local Stack",
                        slider=SwissSliderSpec(
                            after_mode="ui_comparison",
                            before_items=["Task Limits", "Paid Seat Lock", "Cloud Latency"],
                            after_items=["Unlimited Runs", "Local Privacy", "Zero Fees"],
                        ),
                    ),
                    _make_beat("Switch from task limits to unlimited local runs.", 12.0, 15.2),
                ),
            ]

            compiled_scenes = []
            all_words = []
            for sid, idx, plan, beat in raw_scenes:
                cs = compile_swiss_scene(
                    sid=sid,
                    idx=idx,
                    plan=sanitize_swiss_plan(plan, beat),
                    beat=beat,
                    resolved_logos=logos,
                )
                all_words.extend(beat["word_timings"])
                compiled_scenes.append(
                    {
                        "scene_id": sid,
                        "headline": plan.headline,
                        "eyebrow": plan.kicker or f"STEP {idx:02d}",
                        "visual_grammar": plan.component_type,
                        "start_sec": beat["start"],
                        "end_sec": beat["end"],
                        "cut_sec": beat["end"],
                        "transition_type": "whip_pan_left",
                        "surface_mode": plan.surface_mode,
                        "spoken_text": beat["text"],
                        "html_content": cs["html_content"],
                        "gsap_script": cs["gsap_script"],
                    }
                )

            import json
            sb_path = Path(tmp) / "storyboard.json"
            ts_path = Path(tmp) / "timestamps.json"
            html_path = hf_dir / "index.html"
            sb_path.write_text(
                json.dumps(
                    {
                        "title": "InsiderForce Phase 1 Test",
                        "theme_id": "swiss_studio",
                        "render_style": "swiss_studio",
                        "skin_pack": "porcelain_cobalt",
                        "watermark": "",
                        "scenes": compiled_scenes,
                    }
                ),
                encoding="utf-8",
            )
            ts_path.write_text(json.dumps({"words": all_words, "duration": 15.8}), encoding="utf-8")
            compile_composition(
                storyboard_path=sb_path,
                timestamps_path=ts_path,
                audio_src="",
                out_html_path=html_path,
                watermark_override="",
            )

            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_path.as_uri(), wait_until="load")
                page.wait_for_function(
                    '() => Boolean(window.__timelines && window.__timelines["main"])',
                    timeout=15000,
                )

                for t_check in (1.5, 4.5, 7.6, 10.5):
                    metrics = page.evaluate(
                        """(t) => {
                            window.__timelines["main"].seek(t, false);
                            const active = Array.from(document.querySelectorAll('.scene')).find(
                                el => parseFloat(getComputedStyle(el).opacity) > 0.5
                            );
                            if (!active) return { found: false };
                            const r = active.getBoundingClientRect();
                            const offenders = Array.from(active.querySelectorAll('*'))
                                .filter(el => {
                                    const cls = String(el.className || '');
                                    return !cls.includes('scene-backdrop') && !cls.includes('scene-bg-image-wrap');
                                })
                                .map(el => ({
                                    tag: el.tagName,
                                    cls: String(el.className || ''),
                                    id: el.id,
                                    right: Math.round(el.getBoundingClientRect().right),
                                    left: Math.round(el.getBoundingClientRect().left),
                                    bottom: Math.round(el.getBoundingClientRect().bottom),
                                }))
                                .filter(x => x.right > 1082 || x.left < -2 || x.bottom > 1922)
                                .slice(0, 5);
                            return {
                                found: true,
                                id: active.id,
                                clientW: active.clientWidth,
                                rightOverflow: r.right > 1082,
                                bottomOverflow: r.bottom > 1922,
                                offenders,
                            };
                        }""",
                        t_check,
                    )
                    self.assertTrue(metrics["found"], f"No active scene at t={t_check}")
                    self.assertEqual(metrics["offenders"], [], f"Content overflow in {metrics}")
                    self.assertFalse(metrics["rightOverflow"], f"Right overflow in {metrics}")
                    self.assertFalse(metrics["bottomOverflow"], f"Bottom overflow in {metrics}")

                # Verify dark legible contrast on before_after_wipe_slider After rows
                after_color = page.evaluate(
                    """() => {
                        window.__timelines["main"].seek(13.6, false);
                        const row = document.querySelector('#scene5-after-panel span, #scene5-after-wrap span');
                        return row ? getComputedStyle(row).color : '';
                    }"""
                )
                self.assertEqual(after_color, "rgb(15, 23, 42)", f"Expected dark ink #0F172A, got {after_color}")
                browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
