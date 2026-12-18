"""
Phase 3 verification suite:
1. HFMotion.livingCamera, persistent_hub_chapter anchor continuity + progress dots, and glass fracture SVG/GSAP
   on shatter_pricing_card compile cleanly without Playwright 1080x1920 DOM overflow.
2. asset_harvester._is_blocked_capture_page rejects Cloudflare/bot-challenge titles ('Just a moment...', 'Attention Required').
3. worker/qa_gate.py passes on a valid synthetic test MP4 and flags silent/solid-blank inputs accurately.
4. youtube_uploader.post_cta_comment builds the exact commentThreads().insert payload and handles errors gracefully.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    SwissPricingSpec,
    SwissScenePlan,
    compile_swiss_scene,
    sanitize_swiss_plan,
)
from worker.asset_harvester import _is_blocked_capture_page
from worker.qa_gate import run_pre_publish_qa
from worker.youtube_uploader import post_cta_comment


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


class TestPhase3ContinuityAndQA(unittest.TestCase):
    def test_living_camera_hub_continuity_and_glass_fracture_dom(self):
        from playwright.sync_api import sync_playwright

        logos = {"brand": "./assets/logos/n8n.svg", "competitor": "./assets/logos/notion.svg"}
        plans_beats = [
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
                _make_beat("Number one is AppFlowy, replacing Notion.", 0.0, 2.8),
            ),
            (
                "scene2",
                2,
                SwissScenePlan(
                    component_type="persistent_hub_chapter",
                    surface_mode="elevated_white",
                    headline="Ollama",
                    item_number="02",
                    brand_name="Ollama",
                    competitor_name="OpenAI",
                ),
                _make_beat("Number two is Ollama running locally.", 2.8, 5.6),
            ),
            (
                "scene3",
                3,
                SwissScenePlan(
                    component_type="shatter_pricing_card",
                    surface_mode="primary",
                    headline="Cost Trap",
                    pricing=SwissPricingSpec(
                        plan_name="Cloud SaaS",
                        price="$99/mo",
                        tier_badge="PAID TIER",
                        features=["Task Caps", "Seat Fees", "Cloud Lock"],
                        cta_label="Pay Monthly",
                        effect_mode="shatter_break",
                        replacement_pill="OPEN SOURCE $0",
                    ),
                ),
                _make_beat("Stop paying $99 per month for cloud lock-in.", 5.6, 9.2),
            ),
        ]

        compiled_scenes = []
        all_words = []
        for sid, idx, plan, beat in plans_beats:
            cs = compile_swiss_scene(
                sid=sid,
                idx=idx,
                plan=sanitize_swiss_plan(plan, beat),
                beat=beat,
                resolved_logos=logos,
            )
            self.assertIn("HFMotion.livingCamera", cs["gsap_script"])
            if plan.component_type == "shatter_pricing_card":
                self.assertIn(f"{sid}-crack-svg", cs["html_content"])
                self.assertIn("strokeDashoffset: 0", cs["gsap_script"])
            if idx == 2 and plan.component_type == "persistent_hub_chapter":
                self.assertIn('tl.set("#scene2-ch-base", { autoAlpha: 1 }', cs["gsap_script"])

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
                    "transition_type": "whip_pan_up" if plan.component_type == "persistent_hub_chapter" else "whip_pan_left",
                    "surface_mode": plan.surface_mode,
                    "spoken_text": beat["text"],
                    "html_content": cs["html_content"],
                    "gsap_script": cs["gsap_script"],
                }
            )

        with tempfile.TemporaryDirectory() as tmp:
            hf_dir = Path(tmp) / "hf_project"
            hf_dir.mkdir(parents=True, exist_ok=True)
            sb_path = Path(tmp) / "storyboard.json"
            ts_path = Path(tmp) / "timestamps.json"
            html_path = hf_dir / "index.html"
            sb_path.write_text(
                json.dumps(
                    {
                        "title": "Phase 3 Continuity Check",
                        "theme_id": "swiss_studio",
                        "render_style": "swiss_studio",
                        "skin_pack": "porcelain_cobalt",
                        "watermark": "",
                        "scenes": compiled_scenes,
                    }
                ),
                encoding="utf-8",
            )
            ts_path.write_text(json.dumps({"words": all_words, "duration": 9.8}), encoding="utf-8")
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
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)

                for t_check in (1.4, 4.2, 7.0):
                    offenders = page.evaluate(
                        """(t) => {
                            window.__timelines["main"].seek(t, false);
                            const active = Array.from(document.querySelectorAll('.scene')).find(
                                el => parseFloat(getComputedStyle(el).opacity) > 0.5
                            );
                            if (!active) return ['NO_ACTIVE_SCENE'];
                            return Array.from(active.querySelectorAll('*'))
                                .filter(el => {
                                    const cls = String(el.className || '');
                                    return !cls.includes('scene-backdrop') && !cls.includes('swiss-shard');
                                })
                                .map(el => ({
                                    id: el.id,
                                    right: Math.round(el.getBoundingClientRect().right),
                                    left: Math.round(el.getBoundingClientRect().left),
                                    bottom: Math.round(el.getBoundingClientRect().bottom),
                                }))
                                .filter(x => x.right > 1082 || x.left < -2 || x.bottom > 1922);
                        }""",
                        t_check,
                    )
                    self.assertEqual(offenders, [], f"Overflow at t={t_check}: {offenders}")
                browser.close()

    def test_cloudflare_challenge_blocker(self):
        self.assertTrue(_is_blocked_capture_page("https://example.com", "Just a moment...", "Checking your browser"))
        self.assertTrue(_is_blocked_capture_page("https://example.com", "Attention Required! | Cloudflare", ""))
        self.assertFalse(_is_blocked_capture_page("https://github.com/n8n-io/n8n", "n8n-io/n8n: Free and source-available workflow automation", "Workflow automation tool"))

    def test_qa_gate_valid_and_broken_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            good_mp4 = tmp_dir / "good.mp4"
            # Generate 4s textured testsrc2 + -14 LUFS tone MP4
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=15:duration=4.0",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=4.0:sample_rate=48000",
                    "-af", "volume=-10dB,loudnorm=I=-14:TP=-1.5:LRA=7",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(good_mp4),
                ],
                check=True,
                capture_output=True,
            )
            rep = run_pre_publish_qa(good_mp4, tts_engine="gemini-3.8-flash-tts:Charon", min_dur=3.0, max_dur=10.0)
            self.assertTrue(rep["passed"])
            self.assertGreaterEqual(rep["score"], 85)
            self.assertEqual(rep["tts_engine"], "gemini-3.8-flash-tts:Charon")

            # Silent audio MP4 must raise RuntimeError
            silent_mp4 = tmp_dir / "silent.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=15:duration=3.5",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=3.5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(silent_mp4),
                ],
                check=True,
                capture_output=True,
            )
            with self.assertRaises(RuntimeError):
                run_pre_publish_qa(silent_mp4, min_dur=2.0, max_dur=10.0)

    def test_post_cta_comment_payload_and_error_handling(self):
        mock_yt = MagicMock()
        ok = post_cta_comment(mock_yt, "vid_123", 'Comment "STACK" for the free setup list!')
        self.assertTrue(ok)
        mock_yt.commentThreads().insert.assert_called_once_with(
            part="snippet",
            body={
                "snippet": {
                    "videoId": "vid_123",
                    "topLevelComment": {"snippet": {"textOriginal": 'Comment "STACK" for the free setup list!'}},
                }
            },
        )

        # API error must not raise
        mock_yt.commentThreads().insert.side_effect = RuntimeError("quotaExceeded")
        self.assertFalse(post_cta_comment(mock_yt, "vid_123", "Test comment"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
