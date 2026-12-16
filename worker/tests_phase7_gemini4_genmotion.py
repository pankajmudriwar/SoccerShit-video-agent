"""
Phase 7 verification suite (`worker/tests_phase7_gemini4_genmotion.py`):
1. llm_router uses zero gemini-2.5-* or gemini-4-argon, skips 403 tier-locked models for the rest of
   the process, and cascades gemini-4-neon -> gemini-4-hydrogen -> gemini-3.8-flash -> gemini-3.5-flash-lite on 429.
2. validate_generated_scene catches JS syntax errors, external CDN URLs, and overlapping text boxes in
   Playwright (1080x1920), triggers self-healing retry in generate_bespoke_swiss_scene, and passes valid scenes.
3. thumbnail_designer rotates across distinct archetypes without repeating the previous 3, locks content inside
   the 960x1080 YouTube+Instagram safe box, handles image-model 403/429 fallback cleanly, and outputs JPEG < 1.8MB.
4. asset_harvester never attaches a GitHub logo to a non-GitHub product like 'Claude Explore'.
"""
import json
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

from worker.asset_harvester import harvest_logo
from worker.generative_scene_coder import (
    GeneratedBespokeScene,
    generate_bespoke_swiss_scene,
    validate_generated_scene,
)
from worker.llm_router import (
    ROLE_CASCADES,
    ROLE_CASCADES_FREE,
    call_with_fallback,
    generate_image_with_fallback,
    get_model_telemetry,
    get_role_cascade,
    get_thinking_level,
    reset_router_state,
)
from worker.thumbnail_designer import choose_cover_archetype, generate_shorts_cover_with_meta


class TestPhase7Gemini4AndGenMotion(unittest.TestCase):
    def setUp(self):
        reset_router_state()

    def test_llm_router_cascades_and_no_retired_models(self):
        for table in (ROLE_CASCADES, ROLE_CASCADES_FREE):
            for role, models in table.items():
                for m in models:
                    self.assertFalse(m.startswith("gemini-2.5"), f"Retired model {m} in {role}")
                    self.assertNotEqual(m, "gemini-4-argon", f"Deprecated model {m} in {role}")

        self.assertEqual(get_thinking_level("gemini-4-neon", role="motion_coder"), "medium")
        self.assertEqual(get_thinking_level("gemini-4-hydrogen", role="story_writer"), "medium")
        self.assertEqual(get_thinking_level("gemini-3.5-flash-lite"), "minimal")

        # Simulate 403 on gemini-4-neon and 429 on gemini-4-hydrogen -> should succeed on gemini-3.8-flash
        mock_client = MagicMock()
        call_models = []

        def _fake_create(**kwargs):
            m = kwargs["model"]
            call_models.append(m)
            if m == "gemini-4-neon":
                err = RuntimeError("403 PERMISSION_DENIED")
                err.status_code = 403  # type: ignore[attr-defined]
                raise err
            if m == "gemini-4-hydrogen":
                err = RuntimeError("429 RESOURCE_EXHAUSTED")
                err.status_code = 429  # type: ignore[attr-defined]
                raise err
            resp = MagicMock()
            resp.output_text = "OK_FROM_3_8_FLASH"
            return resp

        mock_client.interactions.create.side_effect = _fake_create
        with patch.dict(os.environ, {"GEMINI_ENABLE_PAID_MODELS": "true"}):
            out = call_with_fallback("motion_coder", "sys", "usr", client=mock_client)
            self.assertEqual(out, "OK_FROM_3_8_FLASH")
            self.assertEqual(call_models, ["gemini-4-neon", "gemini-4-hydrogen", "gemini-3.8-flash"])

            # Subsequent call in same process must skip 403-locked gemini-4-neon immediately
            call_models.clear()
            def _fake_create_2(**kwargs):
                m = kwargs["model"]
                call_models.append(m)
                resp = MagicMock()
                resp.output_text = "OK_SKIPPED_403"
                return resp

            mock_client.interactions.create.side_effect = _fake_create_2
            out2 = call_with_fallback("motion_coder", "sys", "usr", client=mock_client)
            self.assertEqual(out2, "OK_SKIPPED_403")
            self.assertNotIn("gemini-4-neon", call_models)

        tele = get_model_telemetry()
        self.assertIn("gemini-3.8-flash", tele["models_used"])
        self.assertGreaterEqual(len(tele["fallback_events"]), 2)

    def test_free_tier_hydrogen_defaults_and_grounded_search_routing(self):
        with patch.dict(os.environ, {"GEMINI_ENABLE_PAID_MODELS": "false"}):
            self.assertEqual(get_role_cascade("motion_coder")[0], "gemini-4-hydrogen")
            self.assertEqual(get_role_cascade("story_writer")[0], "gemini-4-hydrogen")
            self.assertEqual(get_role_cascade("deep_strategist")[0], "gemini-4-hydrogen")
            self.assertEqual(
                get_role_cascade("grounded_search"),
                ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
            )
            self.assertEqual(get_role_cascade("image_gen"), [])

            # image_gen skips immediately on free tier with zero API calls
            img_client = MagicMock()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                self.assertIsNone(generate_image_with_fallback("hero", Path(tmp) / "x.png", client=img_client))
            self.assertEqual(img_client.models.generate_content.call_count, 0)

            # Verify generate_content on gemini-4-hydrogen never passes thinking_budget, minimal, or max_output_tokens
            mock_client = MagicMock()
            mock_client.interactions.create.side_effect = RuntimeError("use generate_content")
            captured_cfg = {}

            def _fake_gen(**kwargs):
                captured_cfg["model"] = kwargs["model"]
                captured_cfg["config"] = kwargs["config"]
                r = MagicMock()
                r.text = "HYDROGEN_OK"
                return r

            mock_client.models.generate_content.side_effect = _fake_gen
            res = call_with_fallback("motion_coder", "sys", "usr", client=mock_client)
            self.assertEqual(res, "HYDROGEN_OK")
            self.assertEqual(captured_cfg["model"], "gemini-4-hydrogen")
            cfg = captured_cfg["config"]
            self.assertIsNone(getattr(cfg, "max_output_tokens", None))
            tcfg = getattr(cfg, "thinking_config", None)
            self.assertIsNotNone(tcfg)
            self.assertEqual(str(getattr(tcfg, "thinking_level", "")).lower().split(".")[-1], "medium")
            self.assertIsNone(getattr(tcfg, "thinking_budget", None))

            # Free-tier grounded_search routes directly to gemini-3.8-flash
            search_models = []
            def _fake_search(**kwargs):
                search_models.append(kwargs["model"])
                r = MagicMock()
                r.text = "SEARCH_OK"
                return r

            mock_client.models.generate_content.side_effect = _fake_search
            call_with_fallback("grounded_search", "sys", "usr", client=mock_client, use_google_search=True)
            self.assertEqual(search_models, ["gemini-3.8-flash"])

        # Paid-tier grounded_search tries gemini-4-hydrogen and falls back cleanly on 400 grounding error
        with patch.dict(os.environ, {"GEMINI_ENABLE_PAID_MODELS": "true"}):
            paid_client = MagicMock()
            paid_models = []

            def _fake_paid_search(**kwargs):
                m = kwargs["model"]
                paid_models.append(m)
                if m == "gemini-4-hydrogen":
                    err = RuntimeError("400 INVALID_ARGUMENT: google_search not supported")
                    err.status_code = 400  # type: ignore[attr-defined]
                    raise err
                r = MagicMock()
                r.text = "FALLBACK_3_8_OK"
                return r

            paid_client.models.generate_content.side_effect = _fake_paid_search
            out_paid = call_with_fallback("grounded_search", "sys", "usr", client=paid_client, use_google_search=True)
            self.assertEqual(getattr(out_paid, "text", ""), "FALLBACK_3_8_OK")
            self.assertEqual(paid_models, ["gemini-4-hydrogen", "gemini-3.8-flash"])

    def test_generative_scene_validator_and_self_healing_retry(self):
        # 1. External CDN URL caught immediately
        bad_cdn = GeneratedBespokeScene(
            layout_metaphor="CDN Leak",
            html='<div id="scene1-box"><img src="https://evil.example.com/a.png" /></div>',
            css="",
            gsap_code='tl.set("#scene1-box", { autoAlpha: 1 }, st);',
        )
        v_cdn = validate_generated_scene(1, bad_cdn, 0.0, 3.0)
        self.assertFalse(v_cdn["ok"])

        # 2. Severe viewport cutoff caught in Playwright 1080x1920
        bad_clip = GeneratedBespokeScene(
            layout_metaphor="Clipped Text",
            html=(
                '<div id="scene1-wrap" style="position:relative;width:900px;height:600px;">'
                '<h1 id="scene1-t1" style="position:absolute;left:-120px;top:200px;font-size:48px;color:#111114;">Clipped Left</h1>'
                '</div>'
            ),
            css="",
            gsap_code='tl.set("#scene1-wrap", { autoAlpha: 1 }, st);',
        )
        v_ov = validate_generated_scene(1, bad_clip, 0.0, 3.0)
        self.assertFalse(v_ov["ok"])
        self.assertTrue(any("overflow" in e.lower() for e in v_ov["errors"]))

        # 3. Self-healing retry fixes bad output -> passes cleanly
        good_scene = GeneratedBespokeScene(
            layout_metaphor="Matte Stack Card",
            html=(
                '<div id="scene1-wrap" class="bespoke-safe-stage" style="width:740px;height:640px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:28px;">'
                '<div id="scene1-pill" style="padding:14px 32px;border-radius:999px;background:#111114;color:#FFFFFF;font-size:32px;font-weight:800;">CLAUDE EXPLORE</div>'
                '<div id="scene1-title" style="font-size:68px;font-weight:900;color:#111114;text-align:center;">Runs Locally Today</div>'
                '</div>'
            ),
            css="#scene1-pill { letter-spacing: 0.04em; }",
            gsap_code=(
                'tl.set("#scene1-pill", { autoAlpha: 1 }, 0); '
                'HFMotion.blurReveal(tl, "#scene1-title", 0.2, { blur: 6, sceneStart: st }); '
                'tl.to("#scene1-title", { scale: 1.06, y: -18, duration: 1.1 }, st + 1.2);'
            ),
            sfx_events=[{"t": 0.2, "type": "tick"}],
        )
        beat = {"text": "Claude Explore runs locally today.", "start": 0.0, "end": 3.0, "words": [{"w": "Claude", "t": 0.0}]}
        with patch("worker.generative_scene_coder.call_with_fallback", side_effect=[bad_clip, good_scene]) as mock_llm:
            out = generate_bespoke_swiss_scene(
                client=MagicMock(),
                scene_idx=1,
                beat=beat,
                beat_role="hook",
                prior_metaphors=[],
                recent_openings=[],
            )
        self.assertEqual(mock_llm.call_count, 2)
        self.assertIsNotNone(out)
        self.assertEqual(out["layout_metaphor"], "Matte Stack Card")

    def test_6_archetype_cover_rotation_and_safe_fallback(self):
        a1 = choose_cover_archetype([], has_github_stars=False, has_captures=False, allow_image_gen=False)
        a2 = choose_cover_archetype([a1], has_github_stars=False, has_captures=False, allow_image_gen=False)
        a3 = choose_cover_archetype([a1, a2], has_github_stars=False, has_captures=False, allow_image_gen=False)
        self.assertEqual(len({a1, a2, a3}), 3)

        # If Nano Banana 3 image_gen fails/returns None, smoothly falls back to unused Playwright archetype
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cover_jpg = Path(tmp) / "cover.jpg"
            with patch("worker.llm_router.generate_image_with_fallback", return_value=None):
                res = generate_shorts_cover_with_meta(
                    out_jpg=cover_jpg,
                    hook_title="STOP PAYING $99/MO",
                    badge_text="OPEN STACK",
                    brand_name="Coolify",
                    recent_archetypes=["editorial_card_cover"],
                    allow_image_gen=True,
                )
            self.assertTrue(res["ok"])
            self.assertNotEqual(res["cover_archetype"], "editorial_card_cover")
            self.assertNotEqual(res["cover_archetype"], "nano_banana_editorial_hero")
            self.assertLess(cover_jpg.stat().st_size, 1_800_000)
            with Image.open(cover_jpg) as im:
                self.assertEqual(im.size, (1080, 1920))

    def test_claude_explore_never_gets_github_logo(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            res = harvest_logo("Claude Explore", Path(tmp) / "logos")
            self.assertTrue(res["ok"])
            self.assertNotEqual(res["slug"], "github")
            self.assertNotIn("github", res["rel_path"].lower())

    def test_phase72_503_six_model_cascade_backoff_sampling_and_groq(self):
        expected_free_6 = [
            "gemini-4-hydrogen",
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3-flash-preview",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
        ]
        with patch.dict(os.environ, {"GEMINI_ENABLE_PAID_MODELS": "false", "LLM_BACKOFF_SCALE": "1.0"}):
            self.assertEqual(get_role_cascade("story_writer"), expected_free_6)
            self.assertEqual(get_role_cascade("motion_coder"), expected_free_6)
            self.assertEqual(get_role_cascade("deep_strategist"), expected_free_6)

            # 1. Pass 1 hits 503 on all 6 models; Pass 2 succeeds on gemini-4-hydrogen (proving 503 does not ban)
            # Also verify sampling_params (temperature/top_p/top_k) are stripped on 3.6+, 3.8, and 4.
            attempts = []
            sleeps = []
            seen_sampling_models = []

            def _fake_503_then_recover(**kwargs):
                m = kwargs["model"]
                attempts.append(m)
                if any(k in kwargs for k in ("temperature", "top_p", "top_k")):
                    seen_sampling_models.append(m)
                if len(attempts) <= 6:
                    err = RuntimeError("503 UNAVAILABLE: currently experiencing high demand")
                    err.status_code = 503  # type: ignore[attr-defined]
                    raise err
                resp = MagicMock()
                resp.output_text = "RECOVERED_ROUND_2_HYDROGEN"
                return resp

            c1 = MagicMock()
            c1.interactions.create.side_effect = _fake_503_then_recover
            out = call_with_fallback(
                "story_writer",
                "sys",
                "usr",
                client=c1,
                sampling_params={"temperature": 0.7, "top_p": 0.9, "top_k": 40},
                sleep_fn=sleeps.append,
            )
            self.assertEqual(out, "RECOVERED_ROUND_2_HYDROGEN")
            self.assertEqual(attempts[:6], expected_free_6)
            self.assertEqual(attempts[6], "gemini-4-hydrogen")
            # 5 per-model jitter sleeps (0.8..1.8) + 1 round backoff sleep (6.0..10.0)
            self.assertEqual(len(sleeps), 6)
            self.assertTrue(6.0 <= sleeps[-1] <= 10.0)
            # Only pre-3.6 models (3-flash-preview, 3.5-flash-lite, 3.1-flash-lite) could ever receive sampling params
            for bad_m in ("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash"):
                self.assertNotIn(bad_m, seen_sampling_models)

            # 2. If all 3 rounds exhaust on 503 and GROQ_API_KEY is set, fallback to groq:llama-3.3-70b-versatile
            reset_router_state()
            c2 = MagicMock()
            def _always_503(**kwargs):
                err = RuntimeError("503 UNAVAILABLE")
                err.status_code = 503  # type: ignore[attr-defined]
                raise err
            c2.interactions.create.side_effect = _always_503

            mock_groq_resp = MagicMock()
            mock_groq_resp.raise_for_status.return_value = None
            mock_groq_resp.json.return_value = {"choices": [{"message": {"content": "GROQ_BACKUP_OK"}}]}

            with patch.dict(os.environ, {"GROQ_API_KEY": "gsk_test_123"}):
                with patch("requests.post", return_value=mock_groq_resp) as mock_post:
                    groq_out = call_with_fallback("story_writer", "sys", "usr", client=c2, sleep_fn=lambda _: None)
            self.assertEqual(groq_out, "GROQ_BACKUP_OK")
            self.assertEqual(c2.interactions.create.call_count, 18)  # 6 models x 3 rounds before Groq
            mock_post.assert_called_once()
            self.assertIn("groq:llama-3.3-70b-versatile", get_model_telemetry()["models_used"])

    def test_v1beta_client_batched_swiss_and_503_graceful_fallback(self):
        from worker.config import get_genai_client
        from worker.scene_artist import generate_swiss_storyboard

        # 1. Verify get_genai_client passes api_version="v1beta"
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test_key"}):
            with patch("google.genai.Client") as mock_ctor:
                get_genai_client()
                mock_ctor.assert_called_once()
                http_opts = mock_ctor.call_args.kwargs.get("http_options", {})
                self.assertEqual(http_opts.get("api_version"), "v1beta")

        # 2. Verify generate_swiss_storyboard batches & recovers gracefully when ALL Gemini models raise 503
        reset_router_state()
        mock_client = MagicMock()
        def _all_503(**kwargs):
            err = RuntimeError("503 UNAVAILABLE: high demand")
            err.status_code = 503  # type: ignore[attr-defined]
            raise err
        mock_client.interactions.create.side_effect = _all_503
        mock_client.models.generate_content.side_effect = _all_503

        ts_data = {
            "duration": 10.5,
            "words": [
                {"word": w, "start": i * 0.35, "end": (i + 1) * 0.35}
                for i, w in enumerate(
                    "Stop paying ninety nine dollars monthly for remote desktop tools. "
                    "RustDesk is free open source and self hosted on your server. "
                    "Comment STACK below to get the repo link right now.".split()
                )
            ],
        }
        script_txt = (
            "Stop paying ninety nine dollars monthly for remote desktop tools. "
            "RustDesk is free open source and self hosted on your server. "
            "Comment STACK below to get the repo link right now."
        )
        with patch.dict(os.environ, {"LLM_BACKOFF_SCALE": "0", "LLM_MAX_503_ROUNDS": "1", "LLM_SCENE_PACING_SEC": "0"}):
            with patch("worker.generative_scene_coder.fetch_recent_opening_metaphors", return_value=[]):
                sb = generate_swiss_storyboard(
                    client=mock_client,
                    script_text=script_txt,
                    timestamps_data=ts_data,
                    title="Free RustDesk Remote Tool",
                    recent_history=[],
                )
        self.assertGreaterEqual(len(sb.scenes), 3)
        grammars = [s.visual_grammar for s in sb.scenes]
        self.assertEqual(len(grammars), len(set(grammars)), f"Duplicate grammars in fallback: {grammars}")
        events = get_model_telemetry()["fallback_events"]
        self.assertTrue(any(e.get("reason") == "503_exhausted_local_swiss_fallback" for e in events))

    def test_phase73_purge_saas_placeholders_qa_gate_and_caption_spacing(self):
        from engine.compile_hyperframes import compile_composition
        from engine.swiss_components import SWISS_COMPONENT_TYPES, SwissScenePlan, compile_swiss_scene
        from worker.qa_gate import evaluate_storyboard_semantics
        from worker.scene_artist import generate_swiss_storyboard

        banned = (
            "Open-Source Stack",
            "Local Execution",
            "Zero Cloud Lock",
            "Direct Tool Access",
            "Task Run Limits",
            "Paid Seat Lock",
            "Cloud Latency",
            "Pay Cloud SaaS",
            "Self-Host Security",
            "OPEN SOURCE $0",
        )
        # 1. Zero legacy SaaS placeholder strings in swiss_components.py or scene_artist.py
        for fpath in (ROOT_DIR / "engine" / "swiss_components.py", ROOT_DIR / "worker" / "scene_artist.py"):
            src = fpath.read_text(encoding="utf-8")
            for b in banned:
                self.assertNotIn(b, src, f"Banned SaaS placeholder '{b}' found in {fpath.name}")

        # 2. before_after_wipe_slider retired from selection
        self.assertNotIn("before_after_wipe_slider", SWISS_COMPONENT_TYPES)

        # 3. Non-SaaS Apple news topic with failing LLM yields zero SaaS placeholders & no wipe slider
        ts_apple = {
            "duration": 12.0,
            "words": [
                {"word": w, "start": i * 0.32, "end": (i + 1) * 0.32}
                for i, w in enumerate(
                    "Apple Managed Financing locks apps on missed payments. "
                    "Instagram YouTube and Safari show App Not Allowed immediately. "
                    "Is this a fair security measure or corporate overreach?".split()
                )
            ],
        }
        apple_script = (
            "Apple Managed Financing locks apps on missed payments. "
            "Instagram YouTube and Safari show App Not Allowed immediately. "
            "Is this a fair security measure or corporate overreach?"
        )
        sb = generate_swiss_storyboard(
            client=None,
            script_text=apple_script,
            timestamps_data=ts_apple,
            title="Apple Managed Financing",
            recent_history=[],
        )
        all_html = "\n".join(s.html_content for s in sb.scenes)
        for b in banned:
            self.assertNotIn(b, all_html, f"Apple storyboard leaked '{b}'")
        for s in sb.scenes:
            self.assertNotEqual(s.visual_grammar, "before_after_wipe_slider")

        # 4. qa_gate semantic check drops score < 65 & sets passed=False on leaked placeholder
        sem_bad = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 0, "emergency_fallback_count": 3},
            "scenes": [
                {"spoken_text": "Apple Managed Financing locks apps.", "html_content": "<div>Pay Cloud SaaS</div><div>OPEN SOURCE $0</div>"}
            ],
        })
        self.assertFalse(sem_bad["passed"])
        self.assertLess(100 - sem_bad["penalty"], 65)

        # 5. Playwright innerText check confirms spaces between words ("corporate overreach?", never "corporateoverreach?")
        plan = SwissScenePlan(
            component_type="kinetic_type_breather",
            surface_mode="contrast_slate",
            headline="Corporate Overreach",
            highlight_words=["corporate", "overreach?"],
            breather_emphasis=["corporate", "overreach?"],
        )
        beat = {
            "start": 0.0,
            "end": 3.0,
            "mid": 1.5,
            "cut_sec": 3.0,
            "text": "Is this corporate overreach?",
            "words": [
                {"w": "Is", "t": 0.0},
                {"w": "this", "t": 0.4},
                {"w": "corporate", "t": 0.8},
                {"w": "overreach?", "t": 1.4},
            ],
            "cues": {"c1": 0.0, "c2": 0.8, "c3": 1.4},
        }
        comp = compile_swiss_scene("scene1", 1, plan, beat)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tp = Path(tmp)
            sbp = tp / "sb.json"
            tsp = tp / "ts.json"
            hp = tp / "index.html"
            sbp.write_text(json.dumps({
                "title": "Caption Space Check",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "skin_pack": "porcelain_cobalt",
                "watermark": "",
                "scenes": [{
                    "scene_id": "scene1",
                    "headline": "Corporate Overreach",
                    "eyebrow": "POLL",
                    "visual_grammar": "kinetic_type_breather",
                    "start_sec": 0.0,
                    "end_sec": 3.0,
                    "cut_sec": 3.0,
                    "surface_mode": "contrast_slate",
                    "spoken_text": beat["text"],
                    "html_content": comp["html_content"],
                    "gsap_script": comp["gsap_script"],
                }],
            }), encoding="utf-8")
            tsp.write_text(json.dumps({"words": [], "duration": 3.2}), encoding="utf-8")
            compile_composition(sbp, tsp, "", hp, watermark_override="")
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(hp.as_uri(), wait_until="domcontentloaded")
                page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)
                txt = page.evaluate('() => { window.__timelines["main"].seek(2.2, false); return document.getElementById("scene1").innerText; }')
                browser.close()
            self.assertIn("corporate overreach?", " ".join(txt.lower().split()))
            self.assertNotIn("corporateoverreach?", txt.lower())

    def test_phase74_hub_dedup_tts_allcaps_debate_routing_and_ngram_qa(self):
        from engine.swiss_components import SwissScenePlan, compile_swiss_scene
        from worker.director_agent import normalize_text_for_tts
        from worker.qa_gate import evaluate_storyboard_semantics
        from worker.scene_artist import generate_swiss_storyboard

        # 1. ALL-CAPS CTA words lowercased for Kokoro while preserving real acronyms
        self.assertEqual(normalize_text_for_tts("Comment OWN about AI on iOS"), "Comment own about AI on iOS")
        self.assertEqual(normalize_text_for_tts("Comment STACK for the API"), "Comment stack for the API")

        # 2. persistent_hub_chapter on non-GitHub Apple story has zero GitHub Octocat SVG
        apple_hub_plan = SwissScenePlan(
            component_type="persistent_hub_chapter",
            surface_mode="primary",
            headline="Apple Financing",
            brand_name="Apple",
            competitor_name="Standard Loan",
        )
        beat = {"start": 0.0, "end": 3.0, "mid": 1.5, "cut_sec": 3.0, "text": "Apple Financing locks missed payments.", "words": [], "cues": {"c1": 0.0, "c2": 1.0, "c3": 2.0}}
        hub_comp = compile_swiss_scene("scene2", 2, apple_hub_plan, beat, resolved_logos={"apple": "./assets/logos/apple.png"})
        self.assertNotIn("M12 .297", hub_comp["html_content"])  # Octocat SVG path must not appear

        # 3. hub_spoke_intro deduplicates identical satellite logo src
        spoke_plan = SwissScenePlan(
            component_type="hub_spoke_intro",
            surface_mode="primary",
            headline="Apple Lock",
            brand_name="Apple",
            orbit_brands=["apple", "apple", "apple"],
        )
        spoke_comp = compile_swiss_scene(
            "scene1",
            1,
            spoke_plan,
            beat,
            resolved_logos={"apple": "./assets/logos/apple.png", "orbit:0": "./assets/logos/apple.png", "orbit:1": "./assets/logos/apple.png", "orbit:2": "./assets/logos/apple.png"},
        )
        self.assertEqual(spoke_comp["html_content"].count("./assets/logos/apple.png"), 1)

        # 4. Closing debate question routes to debate_poll_cta even if spotlight_command_bar was suggested
        debate_txt = (
            "Apple Managed Financing locks apps on missed payments. "
            "Instagram YouTube and Safari stop opening immediately on your phone. "
            "Collectors no longer need a tow truck to lock you out. "
            "Is this fair security or a massive privacy violation?"
        )
        ts_debate = {
            "duration": 14.0,
            "words": [
                {"word": w, "start": i * 0.35, "end": (i + 1) * 0.35}
                for i, w in enumerate(debate_txt.split())
            ],
        }
        sb = generate_swiss_storyboard(
            client=None,
            script_text=debate_txt,
            timestamps_data=ts_debate,
            title="Apple Lock Debate",
            recent_history=[],
        )
        self.assertEqual(sb.scenes[-1].visual_grammar, "debate_poll_cta")

        # 5. qa_gate catches chopped overlapping/dangling bullets (-15 pts)
        sem_chop = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 2, "emergency_fallback_count": 0},
            "scenes": [{
                "spoken_text": "This is the ultimate test of ownership.",
                "html_content": '<div class="swiss-check-row">This Is The Ultimate</div><div class="swiss-check-row">The Ultimate Test Of</div>',
            }],
        })
        self.assertTrue(any("chopped_ngram_bullets" in w for w in sem_chop["warnings"]))
        self.assertGreaterEqual(sem_chop["penalty"], 15)

    def test_llm_router_503_circuit_breaker_skips_for_120s(self):
        from worker.llm_router import call_with_fallback, reset_router_state

        reset_router_state()
        calls = []

        def fake_gen(**kwargs):
            m = kwargs["model"]
            calls.append(m)
            if m == "gemini-4-hydrogen":
                raise RuntimeError("503 UNAVAILABLE: high demand")
            r = MagicMock()
            r.text = "FALLBACK_OK"
            return r

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = AttributeError("interactions unsupported")
        mock_client.models.generate_content.side_effect = fake_gen

        with patch.dict(os.environ, {
            "GEMINI_ENABLE_PAID_MODELS": "false",
            "LLM_MAX_503_ROUNDS": "1",
            "LLM_BACKOFF_SCALE": "0",
        }):
            # Call 1 & 2: gemini-4-hydrogen hits 503 twice -> trips 120s circuit breaker
            self.assertEqual(call_with_fallback("story_writer", "sys", "u1", client=mock_client, sleep_fn=lambda _: None), "FALLBACK_OK")
            self.assertEqual(call_with_fallback("story_writer", "sys", "u2", client=mock_client, sleep_fn=lambda _: None), "FALLBACK_OK")
            # Call 3: gemini-4-hydrogen must be skipped immediately
            calls.clear()
            self.assertEqual(call_with_fallback("story_writer", "sys", "u3", client=mock_client, sleep_fn=lambda _: None), "FALLBACK_OK")
            self.assertNotIn("gemini-4-hydrogen", calls)
            self.assertEqual(calls[0], "gemini-3.8-flash")

    def test_swiss_storyboard_handles_beat_missing_start_kw(self):
        from worker.scene_artist import generate_swiss_storyboard

        beats_without_start_kw = [
            {
                "start": 0.0,
                "end": 3.5,
                "cut_sec": 3.5,
                "mid": 1.75,
                "text": "DuckDB runs analytics locally in milliseconds.",
                "words": [
                    {"word": "DuckDB", "start": 0.0, "end": 0.5},
                    {"word": "runs", "start": 0.5, "end": 1.0},
                    {"word": "locally", "start": 1.0, "end": 1.8},
                ],
                "cues": {"c1": 0.0, "c2": 1.2, "c3": 2.4},
            },
            {
                "start": 3.5,
                "end": 7.0,
                "cut_sec": 7.0,
                "mid": 5.25,
                "text": "Cloud warehouses cost hundreds every month.",
                "words": [
                    {"word": "Cloud", "start": 3.5, "end": 4.2},
                    {"word": "warehouses", "start": 4.2, "end": 5.2},
                    {"word": "cost", "start": 5.2, "end": 6.0},
                ],
                "cues": {"c1": 3.5, "c2": 4.5, "c3": 5.8},
            },
            {
                "start": 7.0,
                "end": 10.5,
                "cut_sec": 10.5,
                "mid": 8.75,
                "text": "Would you switch to local SQL today?",
                "words": [
                    {"word": "Would", "start": 7.0, "end": 7.5},
                    {"word": "you", "start": 7.5, "end": 8.0},
                    {"word": "switch", "start": 8.0, "end": 8.8},
                ],
                "cues": {"c1": 7.0, "c2": 8.0, "c3": 9.3},
            },
        ]
        with patch("worker.scene_artist.segment_narration_into_beats", return_value=beats_without_start_kw), \
             patch("worker.scene_artist._call_gemini_full_swiss_storyboard", return_value=None):
            sb = generate_swiss_storyboard(
                client=None,
                script_text="DuckDB runs analytics locally in milliseconds. Would you switch to local SQL today?",
                timestamps_data={"duration": 7.0, "words": []},
                title="DuckDB Local SQL",
                recent_history=[],
            )
        self.assertGreaterEqual(len(sb.scenes), 2)
        self.assertEqual(sb.scenes[0].start_keyword, "DuckDB")


if __name__ == "__main__":
    unittest.main(verbosity=2)
