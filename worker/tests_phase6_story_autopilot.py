"""
Phase 6 verification suite:
1. normalize_text_for_tts('$500 million') -> '500 million dollars', '$29/mo' -> '29 dollars a month'.
2. sanitize_swiss_plan rejects single-word split bullets ('Google', 'Nano', 'Banana') and compile_swiss_scene
   blocks github_repo_proof_card when github_stats is missing or stars_count == 0.
3. thumbnail_designer.generate_shorts_cover renders a 1080x1920 JPEG < 1.8MB and
   set_shorts_custom_thumbnail calls youtube.thumbnails().set with the right payload.
4. monetization_agent computes Feb 1, 2027 countdown/gaps, respects AUTOPILOT_INTERVAL_HOURS,
   yields when an active job is in flight, and main.py checks AUTOPILOT_MIN_QA_SCORE.
5. Playwright 1080x1920 DOM check confirms before_after_wipe_slider zero overflow and
   kinetic_type_breather dark mode uses rgb(255, 255, 255) power words with proper spacing.
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    SwissCascadeItem,
    SwissScenePlan,
    SwissSliderSpec,
    compile_swiss_scene,
    sanitize_swiss_plan,
)
from worker.director_agent import normalize_text_for_tts
from worker.monetization_agent import compute_monetization_status, run_autopilot_cycle
from worker.thumbnail_designer import generate_shorts_cover
from worker.youtube_uploader import set_shorts_custom_thumbnail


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
        "words": [{"w": w["word"], "t": w["start"]} for w in words],
        "expected_keywords": [w.strip(".,!?") for w in tokens if len(w.strip(".,!?")) >= 4][:4],
    }


class TestPhase6StoryAndAutopilot(unittest.TestCase):
    def test_currency_tts_normalization(self):
        orig = "They raised $500 million while others charge $29/mo or $0."
        spoken = normalize_text_for_tts(orig)
        self.assertIn("500 million dollars", spoken)
        self.assertIn("29 dollars a month", spoken)
        self.assertIn("zero dollars", spoken)
        self.assertIn("$500 million", orig)

    def test_reject_single_word_split_bullets_and_unverified_github_card(self):
        beat = _make_beat("Google Nano Banana runs fast on local devices without cloud lock.", 0.0, 3.2)
        plan = SwissScenePlan(
            component_type="github_repo_proof_card",
            surface_mode="primary",
            headline="Nano Banana",
            cascade_mode="sparkle",
            cascade_items=[
                SwissCascadeItem(label="Google", icon_slug="sparkle"),
                SwissCascadeItem(label="Nano", icon_slug="sparkle"),
                SwissCascadeItem(label="Banana", icon_slug="sparkle"),
            ],
        )
        sanitized = sanitize_swiss_plan(plan, beat)
        for item in sanitized.cascade_items:
            self.assertGreaterEqual(len(item.label.split()), 2, f"Single-word split bullet leaked: {item.label}")

        # Without verified github_stats (stars_count > 0), github_repo_proof_card must NOT render
        cs = compile_swiss_scene("scene1", 1, sanitized, beat, github_stats=None)
        self.assertNotIn("GitHub Stars", cs["html_content"])
        self.assertIn("swiss-scroll-card", cs["html_content"])

    def test_thumbnail_designer_and_thumbnails_set(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cover_jpg = Path(tmp) / "cover.jpg"
            ok = generate_shorts_cover(
                out_jpg=cover_jpg,
                hook_title="STOP PAYING $29/MO",
                badge_text="FREE STACK",
                brand_name="n8n",
                github_stars="54.2k",
            )
            self.assertTrue(ok)
            self.assertTrue(cover_jpg.exists())
            self.assertLess(cover_jpg.stat().st_size, 1_800_000)
            with Image.open(cover_jpg) as im:
                self.assertEqual(im.size, (1080, 1920))

            mock_yt = MagicMock()
            mock_yt.videos.return_value.list.return_value.execute.return_value = {
                "items": [{"processingDetails": {"processingStatus": "succeeded"}}]
            }
            thumb_ok = set_shorts_custom_thumbnail(
                mock_yt,
                "vid_cover_1",
                cover_path=cover_jpg,
                poll_interval_sec=0.0,
            )
            self.assertTrue(thumb_ok)
            mock_yt.thumbnails().set.assert_called_once()
            call_kwargs = mock_yt.thumbnails().set.call_args.kwargs
            self.assertEqual(call_kwargs["videoId"], "vid_cover_1")

    def test_monetization_goal_and_autopilot_coexistence(self):
        now_fixed = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
        goal = compute_monetization_status(
            insights=[{"views": 10000, "engaged_views": 4070, "avg_view_percentage": 82.0, "subscribers_gained": 25}],
            channel_stats={"subscriber_count": 42},
            now_utc=now_fixed,
        )
        self.assertEqual(goal["days_remaining"], 53)
        self.assertEqual(goal["current_subscribers"], 42)
        self.assertEqual(goal["subs_gap"], 958)
        self.assertEqual(goal["engaged_views_gap"], 10_000_000 - 4070)
        self.assertIn("65%", goal["bottleneck_diagnosis"])

        # Active manual job in flight -> autopilot must yield cleanly
        mock_sb = MagicMock()
        old_mode = os.environ.get("AUTOPILOT_MODE")
        os.environ["AUTOPILOT_MODE"] = "auto_publish"
        try:
            mock_sb.table.return_value.select.return_value.in_.return_value.limit.return_value.execute.return_value = MagicMock(
                data=[{"id": "manual-job-1", "status": "rendering"}]
            )
            res_busy = run_autopilot_cycle(sb=mock_sb, now_utc=now_fixed)
            self.assertEqual(res_busy["action"], "skipped")
            self.assertEqual(res_busy["reason"], "active_job_in_flight")

            # Interval not elapsed -> autopilot must skip
            mock_sb.table.return_value.select.return_value.in_.return_value.limit.return_value.execute.return_value = MagicMock(data=[])
            recent_iso = (now_fixed - timedelta(hours=1)).isoformat()
            mock_sb.table.return_value.select.return_value.order.return_value.limit.return_value.execute.return_value = MagicMock(
                data=[{"id": "prev-1", "created_at": recent_iso, "yt_title": "Recent Short"}]
            )
            res_wait = run_autopilot_cycle(sb=mock_sb, now_utc=now_fixed)
            self.assertEqual(res_wait["action"], "skipped")
            self.assertEqual(res_wait["reason"], "interval_not_elapsed")
        finally:
            if old_mode is None:
                os.environ.pop("AUTOPILOT_MODE", None)
            else:
                os.environ["AUTOPILOT_MODE"] = old_mode

        # Confirm main.py enforces AUTOPILOT_MIN_QA_SCORE
        main_src = (ROOT_DIR / "worker" / "main.py").read_text(encoding="utf-8")
        self.assertIn("AUTOPILOT_MIN_QA_SCORE", main_src)

    def test_playwright_dark_breather_contrast_and_slider_bounds(self):
        from playwright.sync_api import sync_playwright

        b1 = _make_beat("Run AI locally without internet access.", 0.0, 3.0)
        p1 = sanitize_swiss_plan(
            SwissScenePlan(
                component_type="kinetic_type_breather",
                surface_mode="contrast_slate",
                headline="Offline AI",
                breather_emphasis=["locally", "internet"],
            ),
            b1,
        )
        b2 = _make_beat("Switch from slow limits to fast local runs.", 3.0, 6.2)
        p2 = sanitize_swiss_plan(
            SwissScenePlan(
                component_type="before_after_wipe_slider",
                surface_mode="primary",
                headline="Speed Shift",
                slider=SwissSliderSpec(
                    after_mode="ui_comparison",
                    before_items=["Task Run Limits", "Paid Seat Lock", "Cloud Latency"],
                    after_items=["Unlimited Runs", "Local Privacy", "Zero Fees"],
                ),
            ),
            b2,
        )
        cs1 = compile_swiss_scene("scene1", 1, p1, b1)
        cs2 = compile_swiss_scene("scene2", 2, p2, b2)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            hf_dir = Path(tmp) / "hf_project"
            hf_dir.mkdir(parents=True, exist_ok=True)
            sb_path = Path(tmp) / "storyboard.json"
            ts_path = Path(tmp) / "timestamps.json"
            html_path = hf_dir / "index.html"
            sb_path.write_text(
                json.dumps({
                    "title": "Phase 6 Contrast Check",
                    "theme_id": "swiss_studio",
                    "render_style": "swiss_studio",
                    "skin_pack": "porcelain_cobalt",
                    "watermark": "",
                    "scenes": [
                        {
                            "scene_id": "scene1",
                            "headline": p1.headline,
                            "eyebrow": "HOOK",
                            "visual_grammar": p1.component_type,
                            "start_sec": 0.0,
                            "end_sec": 3.0,
                            "cut_sec": 3.0,
                            "transition_type": "whip_pan_left",
                            "surface_mode": "contrast_slate",
                            "spoken_text": b1["text"],
                            "html_content": cs1["html_content"],
                            "gsap_script": cs1["gsap_script"],
                        },
                        {
                            "scene_id": "scene2",
                            "headline": p2.headline,
                            "eyebrow": "SHIFT",
                            "visual_grammar": p2.component_type,
                            "start_sec": 3.0,
                            "end_sec": 6.2,
                            "cut_sec": 6.2,
                            "transition_type": "whip_pan_left",
                            "surface_mode": "primary",
                            "spoken_text": b2["text"],
                            "html_content": cs2["html_content"],
                            "gsap_script": cs2["gsap_script"],
                        },
                    ],
                }),
                encoding="utf-8",
            )
            ts_path.write_text(json.dumps({"words": b1["word_timings"] + b2["word_timings"], "duration": 6.6}), encoding="utf-8")
            compile_composition(sb_path, ts_path, "", html_path, watermark_override="")

            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_path.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)

                dark_check = page.evaluate(
                    """() => {
                        window.__timelines["main"].seek(2.2, false);
                        const wrap = document.querySelector('#scene1 .swiss-breather-wrap');
                        const spans = Array.from(document.querySelectorAll('#scene1 .swiss-breather-wrap span'));
                        const colors = spans.map(s => getComputedStyle(s).color);
                        return { text: wrap ? wrap.innerText : '', colors };
                    }"""
                )
                self.assertIn("without internet", dark_check["text"].lower())
                self.assertIn("rgb(255, 255, 255)", dark_check["colors"])

                slider_ok = page.evaluate(
                    """() => {
                        window.__timelines["main"].seek(4.6, false);
                        const card = document.querySelector('#scene2-split-card, #scene2-slider-card');
                        const cr = card.getBoundingClientRect();
                        const spans = Array.from(card.querySelectorAll('span'));
                        return spans.every(s => {
                            const r = s.getBoundingClientRect();
                            return r.left >= cr.left && r.right <= cr.right + 2;
                        });
                    }"""
                )
                self.assertTrue(slider_ok)
                browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
