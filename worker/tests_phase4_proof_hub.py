"""
Phase 4 verification suite:
1. fetch_github_repo_stats parses owner/repo URLs & formats stars/license (mocked HTTP + optional live smoke).
2. Frame-0 scroll-stopper rule: Scene 1 hero medallion is visible at seek(0.05) in Playwright,
   and qa_gate.py catches solid-black Frame 0 MP4s.
3. github_repo_proof_card + resource_bundle + post_cta_comment appending /r/{job_id} when PUBLIC_APP_URL is set.
4. build_channel_performance_digest computes dna_performance_notes safely even when older jobs lack meta.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import SwissScenePlan, compile_swiss_scene, sanitize_swiss_plan
from worker.asset_harvester import fetch_github_repo_stats, harvest_logo
from worker.qa_gate import run_pre_publish_qa
from worker.scene_artist import generate_swiss_storyboard
from worker.trend_strategist import build_channel_performance_digest
from worker.youtube_uploader import post_cta_comment


def _make_ts(sentences):
    words = []
    t = 0.0
    for sent in sentences:
        for tok in sent.split():
            words.append({"word": tok, "start": round(t, 2), "end": round(t + 0.25, 2)})
            t += 0.28
        t += 0.20
    return " ".join(sentences), {"words": words, "duration": round(t + 0.5, 2)}


class TestPhase4ProofAndHub(unittest.TestCase):
    def test_fetch_github_repo_stats_mocked_and_live(self):
        fake_resp = MagicMock()
        fake_resp.ok = True
        fake_resp.json.return_value = {
            "full_name": "n8n-io/n8n",
            "stargazers_count": 54210,
            "language": "TypeScript",
            "license": {"spdx_id": "MIT"},
            "description": "Fair-code workflow automation platform with native AI capabilities.",
            "owner": {"avatar_url": "https://avatars.githubusercontent.com/u/45487711?v=4"},
            "html_url": "https://github.com/n8n-io/n8n",
        }
        with patch("requests.get", return_value=fake_resp):
            stats = fetch_github_repo_stats("https://github.com/n8n-io/n8n")
        self.assertIsNotNone(stats)
        self.assertEqual(stats["full_name"], "n8n-io/n8n")
        self.assertEqual(stats["stars_formatted"], "54.2k")
        self.assertEqual(stats["license"], "MIT")
        self.assertIsNone(fetch_github_repo_stats("not-a-repo"))

    def test_frame0_visibility_playwright_and_qa_gate_blank_guard(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            hf_dir = Path(tmp) / "hf_project"
            logos_dir = hf_dir / "assets" / "logos"
            harvest_logo("github", logos_dir)
            logos = {"brand": "./assets/logos/github.svg", "github": "./assets/logos/github.svg"}
            beat = {
                "text": "Stop paying for SaaS when open-source tools do it free.",
                "start": 0.0,
                "end": 3.0,
                "word_timings": [{"word": "Stop", "start": 0.0, "end": 0.3}],
                "words": [{"w": "Stop", "t": 0.0}],
                "expected_keywords": ["SaaS", "open-source"],
            }
            plan = sanitize_swiss_plan(
                SwissScenePlan(
                    component_type="hub_spoke_intro",
                    surface_mode="primary",
                    headline="Free Stack",
                    brand_name="github",
                ),
                beat,
            )
            cs = compile_swiss_scene("scene1", 1, plan, beat, resolved_logos=logos)
            sb_path = Path(tmp) / "storyboard.json"
            ts_path = Path(tmp) / "timestamps.json"
            html_path = hf_dir / "index.html"
            sb_path.write_text(
                json.dumps({
                    "title": "Frame0 Check",
                    "theme_id": "swiss_studio",
                    "render_style": "swiss_studio",
                    "skin_pack": "porcelain_cobalt",
                    "watermark": "",
                    "scenes": [{
                        "scene_id": "scene1",
                        "headline": "Free Stack",
                        "eyebrow": "HOOK",
                        "visual_grammar": "hub_spoke_intro",
                        "start_sec": 0.0,
                        "end_sec": 3.0,
                        "cut_sec": 3.0,
                        "transition_type": "whip_pan_left",
                        "surface_mode": "primary",
                        "spoken_text": beat["text"],
                        "html_content": cs["html_content"],
                        "gsap_script": cs["gsap_script"],
                    }],
                }),
                encoding="utf-8",
            )
            ts_path.write_text(json.dumps({"words": beat["word_timings"], "duration": 3.2}), encoding="utf-8")
            compile_composition(sb_path, ts_path, "", html_path, watermark_override="")

            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_path.as_uri(), wait_until="load")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)
                hub_opacity = page.evaluate(
                    """() => {
                        window.__timelines["main"].seek(0.05, false);
                        const el = document.querySelector('#scene1-hub-center');
                        return el ? parseFloat(getComputedStyle(el).opacity) : 0;
                    }"""
                )
                self.assertGreaterEqual(hub_opacity, 0.9, f"Frame 0 hub medallion not visible: opacity={hub_opacity}")
                browser.close()

            # qa_gate must reject solid-black Frame 0 MP4
            black_mp4 = Path(tmp) / "black.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "color=c=black:s=360x640:r=15:d=3.5",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3.5:sample_rate=48000",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=7",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(black_mp4),
                ],
                check=True,
                capture_output=True,
            )
            with self.assertRaises(RuntimeError):
                run_pre_publish_qa(black_mp4, min_dur=2.0, max_dur=10.0)

    def test_resource_bundle_github_proof_card_and_cta_link(self):
        script, ts = _make_ts([
            "Open-source n8n automates complex developer workflows without expensive monthly SaaS fees.",
            "Number one is AppFlowy replacing Notion locally with complete data privacy.",
            "Number two is Ollama running large language models locally on your laptop.",
            "Comment STACK and subscribe right now for the complete free setup list.",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            sb = generate_swiss_storyboard(
                client=None,
                script_text=script,
                timestamps_data=ts,
                title="Free Open-Source Stack",
                assets_dir=Path(tmp) / "assets",
                planned_overrides=[
                    {"component_type": "hub_spoke_intro", "headline": "Free Stack", "brand_name": "github"},
                    {"component_type": "github_repo_proof_card", "headline": "n8n Repo", "brand_name": "n8n", "github_repo": "n8n-io/n8n", "capture_url": "https://github.com/n8n-io/n8n"},
                    {"component_type": "artifact_3d_cta", "headline": "Get Stack"},
                ],
            )
            self.assertTrue(sb.resource_bundle.get("items"))
            self.assertEqual(sb.resource_bundle.get("keyword"), "STACK")

            mock_yt = MagicMock()
            old_pub = os.environ.get("PUBLIC_APP_URL")
            os.environ["PUBLIC_APP_URL"] = "https://studio.example.vercel.app"
            try:
                ok = post_cta_comment(
                    mock_yt,
                    "vid_999",
                    "Here is the free stack!",
                    job_id="job-abc-1234",
                    resource_bundle=sb.resource_bundle,
                )
                self.assertTrue(ok)
                sent_body = mock_yt.commentThreads().insert.call_args.kwargs["body"]
                sent_text = sent_body["snippet"]["topLevelComment"]["snippet"]["textOriginal"]
                self.assertIn("https://studio.example.vercel.app/r/job-abc-1234", sent_text)
            finally:
                if old_pub is None:
                    os.environ.pop("PUBLIC_APP_URL", None)
                else:
                    os.environ["PUBLIC_APP_URL"] = old_pub

    def test_closed_loop_dna_attribution_handles_missing_meta(self):
        insights = [
            {"video_job_id": "j1", "title": "Fast Swiss", "render_style": "swiss_studio", "views": 5000, "engaged_views": 3200, "avg_view_percentage": 88.5, "duration_sec": 41},
            {"video_job_id": "j2", "title": "Legacy Job", "render_style": "cinematic_flux", "views": 1200, "engaged_views": 500, "avg_view_percentage": 52.0, "duration_sec": 56},
        ]
        jobs_by_id = {
            "j1": {"id": "j1", "storyboard_json": {"scenes": [{"visual_grammar": "hub_spoke_intro"}, {"visual_grammar": "artifact_3d_cta"}]}},
            "j2": {"id": "j2", "storyboard_json": {}},
        }
        digest = build_channel_performance_digest(insights, jobs_by_id=jobs_by_id)
        notes = digest.get("dna_performance_notes") or []
        self.assertTrue(any("hub_spoke_intro" in n for n in notes))
        self.assertTrue(any("35-46s" in n for n in notes))


if __name__ == "__main__":
    unittest.main(verbosity=2)
