"""Unit tests for long-form resilience, 5-pillar recommendations, BGM audio RMS, and WordPress publishing."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


class RegressionTests(unittest.TestCase):
    def test_zero_workflow_schedules_anywhere(self) -> None:
        import yaml

        for yml in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
            on_block = data.get("on") if "on" in data else data.get(True, {})
            if isinstance(on_block, dict):
                self.assertNotIn("schedule", on_block, f"{yml.name} still has schedule trigger")

    def test_longform_resilience_repairs_and_swaps_full_canvas(self) -> None:
        from worker.longform_resilience import (
            assert_no_prop_corruption,
            repair_repeated_chapters,
            validate_and_repair_scene_visuals,
        )
        from worker.longform_illustrations import repeated_lines
        from worker.longform_toolkit import direct_toolkit

        # Corrupt props fail closed
        with self.assertRaises(ValueError):
            assert_no_prop_corruption({"scenes": []})
        with self.assertRaises(ValueError):
            assert_no_prop_corruption({"scenes": [{"headline": "Preview only", "spoken_text": "hi"}]})

        # Repeated narration recovers deterministically without crashing
        dup = "Legacy cloud pipelines burn huge API margins on every screenshot frame."
        sb = {
            "chapters": [
                {"chapter_title": "Act 1", "beats": [{"headline": "Hook", "spoken_text": dup}]},
                {"chapter_title": "Act 2", "beats": [{"headline": "Catch", "spoken_text": dup}]},
            ]
        }
        with patch("worker.longform_resilience.call_with_fallback", side_effect=RuntimeError("offline")):
            repaired = repair_repeated_chapters(sb, max_retries=1)
        all_beats = [b for ch in repaired["chapters"] for b in ch["beats"]]
        self.assertFalse(repeated_lines(all_beats, []))

        # Scene validation failure swaps offending scene to clean full-canvas fallback instead of crashing
        props = {
            "scenes": [
                {"archetype": "waffle_grid", "headline": "Broken scene", "spoken_text": "Hardware silicon bottleneck.", "totalCount": -5},
            ]
        }

        def _fake_validate(p):
            sc = p["scenes"][0]
            if sc.get("archetype") == "waffle_grid":
                raise ValueError("Scene 0 has invalid waffle_grid")

        fixed, warns = validate_and_repair_scene_visuals(props, validate_fn=_fake_validate, max_retries=1)
        self.assertEqual(fixed["scenes"][0]["archetype"], "story_metaphor_stage")
        self.assertTrue(fixed["scenes"][0].get("fallback_swapped"))
        self.assertTrue(warns)

        # Dynamic themePreset covers all 4 themes across 5 pillars & rotates past themes
        p1 = {"scenes": [], "motion": []}
        direct_toolkit(p1, "Apple M5 Chip Architecture", "", [])
        self.assertEqual(p1["themePreset"], "orchard")
        p2 = {"scenes": [], "motion": []}
        direct_toolkit(p2, "Cloudflare BGP Outage Analysis", "", [{"primary": "marine"}])
        self.assertNotEqual(p2["themePreset"], "marine")

    def test_five_pillar_audience_and_scout_fallback(self) -> None:
        from worker.audience import EXCLUDE, topic
        from worker.longform_trend_scout import scout_longform_trends

        self.assertEqual(topic("NVIDIA Blackwell GPU chip thermal limits"), "Consumer Hardware & Chips")
        self.assertEqual(topic("CrowdStrike outage triggers cloud downtime"), "Big Tech Business & Outages")
        self.assertEqual(topic("Windows 11 OS update & browser engine shifts"), "AI, Software & OS Shifts")
        self.assertEqual(topic("Passkeys block SMS phishing ransomware attacks"), "Cybersecurity & Privacy")
        self.assertEqual(topic("Steam Deck gaming OLED battery & EV smart home"), "EVs, Smart Home, Gaming Tech & Infrastructure")
        self.assertTrue(EXCLUDE.search("Best makeup and skin care routine"))

        fake_rss = [
            {"title": "Apple Silicon M5 GPU thermal shift", "description": "Apple M5 chip hardware architecture", "url": "https://example.com/a1", "score": 82},
            {"title": "Cloudflare BGP outage takes apps offline", "description": "Outage across global cloud network", "url": "https://example.com/a2", "score": 85},
            {"title": "FIDO passkeys replace SMS 2FA security", "description": "Cybersecurity encryption privacy passkeys", "url": "https://example.com/a3", "score": 88},
            {"title": "Windows Linux OS desktop kernel update", "description": "Open source OS performance", "url": "https://example.com/a4", "score": 79},
            {"title": "Steam Deck OLED gaming battery teardown", "description": "Gaming handheld battery efficiency", "url": "https://example.com/a5", "score": 81},
            {"title": "Undersea fiber cable data center expansion", "description": "Telecom infrastructure power grid", "url": "https://example.com/a6", "score": 80},
        ]
        with (
            patch("worker.longform_trend_scout.fetch_github_trending_repos", return_value=[]),
            patch("worker.longform_trend_scout.fetch_hacker_news_top", return_value=[]),
            patch("worker.longform_trend_scout.fetch_general_tech_feeds", return_value=fake_rss),
            patch("worker.story_examples.verified_examples", return_value=([], [])),
            patch("worker.longform_trend_scout.call_with_fallback", side_effect=RuntimeError("mock offline")),
        ):
            res = scout_longform_trends(sb=None, persist_to_supabase=False)
        self.assertGreaterEqual(len(res["pitches"]), 6)
        self.assertLessEqual(len(res["pitches"]), 8)

    def test_longform_audio_bgm_rms_and_true_peak(self) -> None:
        from worker.longform_audio import compute_bgm_drop_gain, mix_longform_master_audio

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            vo = td / "voice.wav"
            out = td / "master.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=210:duration=5.0:sample_rate=48000",
                    "-af", "volume=-12dB,afade=t=in:st=0:d=0.05,afade=t=out:st=3.8:d=0.25,pan=stereo|c0=c0|c1=c0",
                    str(vo),
                ],
                check=True,
                capture_output=True,
            )
            props = {
                "total_duration_sec": 5.65,
                "themePreset": "marine",
                "act_bounds": [[0.0, 2.8], [2.8, 5.65]],
                "scenes": [{"archetype": "editorial_headline_hook", "micro_beats": [{"t_sec": 0.2, "sfx": "soft_thud"}]}],
                "audio_cues": {"tension_riser_targets": [2.8], "bgm_drop_times": [1.85]},
            }
            meta = mix_longform_master_audio(vo, props, out, td / "work", bgm_preset="investigative_pulse")
            self.assertGreater(meta["bgm_rms_dbfs"], -45.0)
            self.assertLessEqual(meta["true_peak_dbfs"], -1.0)
            # bgm_drop restores smoothly to 1.0 after 0.7s hold + 0.25s release
            self.assertAlmostEqual(compute_bgm_drop_gain(1.0, [1.85]), 1.0, places=3)
            self.assertLess(compute_bgm_drop_gain(2.1, [1.85]), 0.05)
            self.assertAlmostEqual(compute_bgm_drop_gain(2.9, [1.85]), 1.0, places=3)

    def test_wordpress_publisher_201_401_403_and_invalid_category_fallback(self) -> None:
        from worker.wp_blog_publisher import publish_to_fetchup_wordpress, resolve_category_ids

        env = {
            "WP_URL": " https://www.fetchup.xyz/ ",
            "WP_USERNAME": " 'editor_user' ",
            "WP_APP_PASSWORD": ' "abcd 1234 efgh 5678" ',
            "WP_TLS_INSECURE": "false",
        }
        expected_tok = base64.b64encode(b"editor_user:abcd 1234 efgh 5678").decode("ascii")

        def _resp(status: int, payload, text: str = "", url: str = "https://www.fetchup.xyz/wp-json/"):
            return SimpleNamespace(
                status_code=status,
                ok=(200 <= status < 300),
                text=text or (json.dumps(payload) if not isinstance(payload, str) else payload),
                headers={},
                url=url,
                json=lambda: payload,
            )

        # 1. 403 on POST /categories falls back cleanly to default [1] and 201 creates post with clean Basic auth
        post_calls = []

        def _fake_get_403(url, headers=None, **kw):
            if "wp-json/" in url and url.endswith("/wp-json/"):
                return _resp(200, {"name": "FetchUp"})
            if "categories" in url:
                return _resp(200, [])
            return _resp(200, [])

        def _fake_post_403_cat_then_201(url, headers=None, json=None, **kw):
            post_calls.append((url, headers, json))
            if "/categories" in url:
                return _resp(403, {"code": "rest_cannot_create", "message": "Forbidden"})
            if "/posts" in url:
                self.assertEqual(headers["Authorization"], f"Basic {expected_tok}")
                self.assertEqual(json["categories"], [1])
                return _resp(201, {"id": 9001, "slug": "m5-chip-limits", "status": "draft", "link": "https://www.fetchup.xyz/m5-chip-limits/"})
            return _resp(404, {})

        with (
            patch.dict(os.environ, env, clear=False),
            patch("worker.wp_blog_publisher.requests.get", side_effect=_fake_get_403),
            patch("worker.wp_blog_publisher.requests.post", side_effect=_fake_post_403_cat_then_201),
        ):
            cats = resolve_category_ids(["Technology"], wp_url_override="https://www.fetchup.xyz")
            self.assertEqual(cats, [1])
            pub = publish_to_fetchup_wordpress(
                title="Apple M5 Thermal Limits",
                content='<div class="fetchup-article-container"><h2>Overview</h2><p>Hardware thermal throttling explained.</p></div>',
                excerpt="Hardware thermal throttling explained.",
                slug="m5-chip-limits",
                status="draft",
            )
            self.assertEqual(pub["wp_post_id"], 9001)

        # 2. 401 unauthorized raises explicit WP status + code + body without crashing silently
        def _fake_get_auth(url, headers=None, **kw):
            if "categories" in url:
                return _resp(200, [{"id": 7, "name": "Technology", "slug": "technology"}])
            return _resp(200, [])

        with (
            patch.dict(os.environ, env, clear=False),
            patch("worker.wp_blog_publisher.requests.get", side_effect=_fake_get_auth),
            patch("worker.wp_blog_publisher.requests.post", return_value=_resp(401, {"code": "rest_unauthorized", "message": "Bad token"}, text='{"code":"rest_unauthorized","message":"Bad token"}')),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                publish_to_fetchup_wordpress(
                    title="Auth Test",
                    content='<div class="fetchup-article-container"><h2>Auth</h2><p>Body</p></div>',
                    excerpt="Body",
                    slug="auth-test",
                )
            self.assertIn("401", str(ctx.exception))
            self.assertIn("rest_unauthorized", str(ctx.exception))

        # 3. Invalid category ID (400 rest_invalid_param) automatically retries with category [1] and succeeds
        attempts = []

        def _fake_get_invalid_cat(url, headers=None, **kw):
            if "categories" in url:
                return _resp(200, [{"id": 999, "name": "Technology", "slug": "technology"}])
            return _resp(200, [])

        def _fake_post_retry_cat(url, headers=None, json=None, **kw):
            if "/posts" in url:
                attempts.append(list(json.get("categories") or []))
                if json.get("categories") == [999]:
                    return _resp(400, {"code": "rest_invalid_param", "message": "Invalid categories"}, text="Invalid parameter(s): categories")
                return _resp(201, {"id": 9002, "slug": "retry-ok", "status": "draft", "link": "https://www.fetchup.xyz/retry-ok/"})
            return _resp(200, [])

        with (
            patch.dict(os.environ, env, clear=False),
            patch("worker.wp_blog_publisher.requests.get", side_effect=_fake_get_invalid_cat),
            patch("worker.wp_blog_publisher.requests.post", side_effect=_fake_post_retry_cat),
        ):
            res2 = publish_to_fetchup_wordpress(
                title="Category Recovery",
                content='<div class="fetchup-article-container"><h2>Recovery</h2><p>Body</p></div>',
                excerpt="Body",
                slug="retry-ok",
            )
            self.assertEqual(attempts, [[999], [1]])
            self.assertEqual(res2["wp_post_id"], 9002)


if __name__ == "__main__":
    unittest.main(verbosity=2)
