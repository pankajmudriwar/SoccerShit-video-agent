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

    def test_shorts_audio_mix_bgm_rms_and_true_peak(self) -> None:
        from worker.audio_mix import mix_studio_audio
        from worker.longform_audio import measure_audio_levels
        from worker.sfx_synth import ensure_bgm_loops

        ensure_bgm_loops(ROOT / "assets" / "bgm")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            vo_mp3 = td / "voice.mp3"
            out_mp3 = td / "voiceover_master.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=215:duration=5.0:sample_rate=48000",
                    "-af", "volume=-11dB,afade=t=in:st=0:d=0.05,afade=t=out:st=4.0:d=0.25,pan=stereo|c0=c0|c1=c0",
                    "-b:a", "128k",
                    str(vo_mp3),
                ],
                check=True,
                capture_output=True,
            )
            buf = []
            with patch("builtins.print", side_effect=lambda *a, **k: buf.append(" ".join(str(x) for x in a))):
                mixed = mix_studio_audio(
                    vo_mp3,
                    cut_times=[1.5, 3.0],
                    pop_times=[0.8, 2.4],
                    work_dir=td / "work",
                    out_path=out_mp3,
                    render_style="swiss_studio",
                    bgm_preset="minimal_marimba",
                    job_id="shorts-bgm-test",
                )
            self.assertTrue(mixed.exists())
            log_line = "\n".join(buf)
            import re as _re
            m = _re.search(r"bgm_rms=(-?\d+(?:\.\d+)?)\s*dBFS", log_line)
            self.assertIsNotNone(m, f"Missing bgm_rms log in: {log_line}")
            bgm_rms = float(m.group(1))
            self.assertGreater(bgm_rms, -45.0)
            levels = measure_audio_levels(mixed)
            self.assertLessEqual(levels["true_peak_dbfs"], -1.0)
            print(f"[SHORTS_BGM_VERIFIED] bgm_rms_dbfs={bgm_rms:.2f} true_peak_dbfs={levels['true_peak_dbfs']:.2f} integrated_lufs={levels['integrated_lufs']:.2f}")

    def test_director_auto_recovers_stopword_and_visual_diversity_before_abort(self) -> None:
        from worker.longform_director import (
            CuePhraseSchema,
            LongformActBeatsV5Schema,
            LongformBeatV5Schema,
            LongformBlueprintAct,
            LongformBlueprintSchema,
            direct_longform_storyboard,
        )
        from worker.longform_resilience import assert_no_storyboard_corruption

        with self.assertRaises(ValueError):
            assert_no_storyboard_corruption({"chapters": []})
        with self.assertRaises(ValueError):
            assert_no_storyboard_corruption({"chapters": [{"beats": [{"headline": "Preview only", "spoken_text": "bad"}]}]})

        bp = LongformBlueprintSchema(
            title="How Cloud Outages Cascade Globally",
            hero_tool_name="Cloudflare BGP",
            hero_domain="cloudflare.com",
            thumbnail_metric="60 SEC OUTAGE",
            thumbnail_circled_word="GLOBAL",
            thumbnail_category="OUTAGE",
            yt_title="How One Config Update Can Take Down Major Apps Worldwide",
            yt_description="Verified mechanism.",
            yt_tags=["Outage", "Infrastructure"],
            acts=[
                LongformBlueprintAct(act_title=f"Act {i}", short_stinger_title=f"Act {i}", story_focus="Mechanism", assigned_source_url="", takeaway_rule="Verify routes.")
                for i in range(1, 7)
            ],
        )

        def _fake_llm(sys_p, user_p, schema_cls, attempts=2):
            if schema_cls is LongformBlueprintSchema:
                return bp
            act_num = 1
            for tok in range(1, 7):
                if f"Act {tok} of" in user_p:
                    act_num = tok
                    break
            beats = [
                LongformBeatV5Schema(
                    archetype="mechanism_flow",
                    headline="The",  # deliberately triggers stopword check
                    sublabel="And...",  # deliberately triggers clamped copy
                    spoken_text=f"In act {act_num} beat {k}, routing tables propagate an unverified update across regional backbone routers forcing retries.",
                    cue_phrases=[
                        CuePhraseSchema(phrase="routing tables", action="reveal_cue", target_index=0),
                        CuePhraseSchema(phrase="regional backbone", action="reveal_cue", target_index=1),
                    ],
                )
                for k in range(1, 4)
            ]
            return LongformActBeatsV5Schema(beats=beats)

        calls = {"n": 0}

        def _inject_director_crash(chapters, src):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError(
                    "Long-form director produced scene validation errors: "
                    "stopword_or_clamped_copy; requires 6+ distinct visual elements without layout duplication"
                )

        with (
            patch("worker.longform_director._call_llm_with_retry", side_effect=_fake_llm),
            patch("worker.longform_director._validate_directed_geometry", side_effect=_inject_director_crash),
        ):
            sb = direct_longform_storyboard(None, source_text="BGP routing incident report across cloud providers.")

        all_beats = [b for ch in sb["chapters"] for b in ch["beats"]]
        distinct_archs = {b["archetype"] for b in all_beats}
        self.assertGreaterEqual(len(distinct_archs), 6)
        self.assertIn("director_recovery_note", sb)
        self.assertNotIn("Preview only", json.dumps(sb))
        self.assertTrue(all(b["headline"].lower() not in ("the", "and") and not b["headline"].endswith("...") for b in all_beats))

    def test_playwright_evaluate_js_syntax_and_dom_audit_edge_cases(self) -> None:
        import ast
        import shutil
        from playwright.sync_api import sync_playwright
        from scripts.visual_qa import DOM_AUDIT_JS

        scan_dirs = [ROOT / "worker", ROOT / "scripts", ROOT / ".agents" / "skills"]
        js_snippets: list[tuple[str, str]] = []

        for base in scan_dirs:
            if not base.exists():
                continue
            for py in sorted(base.rglob("*.py")):
                src = py.read_text(encoding="utf-8")
                tree = ast.parse(src, filename=str(py))
                const_nodes: dict[str, ast.Constant] = {}
                for stmt in tree.body:
                    if (
                        isinstance(stmt, ast.Assign)
                        and len(stmt.targets) == 1
                        and isinstance(stmt.targets[0], ast.Name)
                        and isinstance(stmt.value, ast.Constant)
                        and isinstance(stmt.value.value, str)
                    ):
                        const_nodes[stmt.targets[0].id] = stmt.value

                for node in ast.walk(tree):
                    if not (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "evaluate"
                        and node.args
                    ):
                        continue
                    rel = f"{py.relative_to(ROOT)}:{node.lineno}"
                    arg0 = node.args[0]
                    self.assertFalse(
                        isinstance(arg0, ast.JoinedStr),
                        f"Playwright evaluate() uses disallowed f-string interpolation at {rel}",
                    )
                    if isinstance(arg0, ast.Call) and isinstance(arg0.func, ast.Attribute):
                        self.assertNotEqual(
                            arg0.func.attr,
                            "format",
                            f"Playwright evaluate() uses disallowed .format() interpolation at {rel}",
                        )
                    self.assertFalse(
                        isinstance(arg0, ast.BinOp),
                        f"Playwright evaluate() uses disallowed string concatenation/% formatting at {rel}",
                    )
                    lit_node = None
                    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                        lit_node = arg0
                    elif isinstance(arg0, ast.Name) and arg0.id in const_nodes:
                        lit_node = const_nodes[arg0.id]
                    if lit_node is not None:
                        seg = ast.get_source_segment(src, lit_node) or ""
                        if "\\" in seg:
                            self.assertTrue(
                                seg.startswith(("r", "R")),
                                f"Playwright evaluate() JS with backslashes must use a raw string literal at {rel}",
                            )
                        js_snippets.append((rel, lit_node.value))

        self.assertGreater(len(js_snippets), 10)
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "node CLI is required to syntax-check Playwright evaluate() JS")

        bundled_js = "\n".join(f"const _eval_{idx} = ({code});" for idx, (_, code) in enumerate(js_snippets))
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write(bundled_js)
            tmp_js = Path(tf.name)
        try:
            chk = subprocess.run([node_bin, "--check", str(tmp_js)], capture_output=True, text=True)
            if chk.returncode != 0:
                for rel, code in js_snippets:
                    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as sf:
                        sf.write(f"const _fn = ({code});\n")
                        sp = Path(sf.name)
                    try:
                        one = subprocess.run([node_bin, "--check", str(sp)], capture_output=True, text=True)
                        self.assertEqual(one.returncode, 0, f"Invalid JS in {rel}: {one.stderr}")
                    finally:
                        sp.unlink(missing_ok=True)
                self.fail(f"Combined JS check failed: {chk.stderr}")
        finally:
            tmp_js.unlink(missing_ok=True)

        # Runtime Playwright verification with slashes, quotes, regex chars, and newlines in DOM text
        html_probe = r"""<!doctype html>
<html><body style="margin:0;background:#fff;width:1080px;height:1920px">
  <div id="watermark" style="display:none"></div>
  <div id="scene1" class="scene opening-scene" style="position:relative;width:1080px;height:1920px;opacity:1">
    <h1 class="headline-main" style="position:absolute;top:240px;left:80px;font-size:64px;color:#0f172a">
      C++/Rust Engine
    </h1>
    <svg data-spoken="Run C++/Rust don't stop update &quot;first&quot; (v1) [ok]" width="400" height="200">
      <text x="20" y="60">update</text>
      <text x="20" y="120">C++/Rust 'fast' &quot;first&quot;\n[100%]</text>
    </svg>
  </div>
</body></html>"""
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")
            try:
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.set_content(html_probe, wait_until="domcontentloaded")
                res = page.evaluate(
                    DOM_AUDIT_JS,
                    {"isOpeningCp": True, "isOpeningHeadCp": True, "isFinalCp": True, "needsImg": False},
                )
            finally:
                browser.close()
        self.assertIsInstance(res, dict)
        self.assertIn("scene1", res.get("activeSceneIds", []))

    def test_preflight_severity_tiering_allows_ollama_shorthand_and_analogies(self) -> None:
        from worker.longform_semantic import (
            FACT_CHECK_PROMPT,
            Finding,
            Review,
            classify_finding_severity,
            repair_reviewed_narration,
            review_story,
        )

        self.assertIn("'critical'", FACT_CHECK_PROMPT)
        self.assertIn("'minor'", FACT_CHECK_PROMPT)
        self.assertIn("Chat A vs. Chat B", FACT_CHECK_PROMPT)

        ollama_evidence = (
            "Ollama documentation on context length.\n"
            "Ollama defaults to the following context lengths based on VRAM: "
            "< 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context.\n"
            "Increasing context length increases KV cache memory allocation on the GPU."
        )

        def _beat(spoken: str, headline: str) -> dict:
            return {
                "headline": headline,
                "spoken_text": spoken,
                "archetype": "mechanism_flow",
                "cue_phrases": [
                    {"phrase": spoken.split()[0], "target_index": 0},
                    {"phrase": spoken.split()[-1].strip("."), "target_index": 1},
                ],
            }

        def _make_ollama_story() -> dict:
            return {
                "chapters": [
                    {
                        "chapter_title": "Defaults",
                        "beats": [
                            _beat("Imagine Chat A vs. Chat B running the exact same local prompt side by side.", "Chat A vs Chat B"),
                            _beat("Think of the prompt as a textbook and GPU memory as your desk space.", "Desk space analogy"),
                            _beat("Ollama picks default context sizes from available VRAM before generation starts.", "VRAM defaults"),
                            _beat("Ollama's context defaults help protect the GPU from a sudden overflow.", "Overflow safeguard"),
                        ],
                    },
                    {
                        "chapter_title": "Scaling",
                        "beats": [
                            _beat("Raise context too aggressively and total memory balloons when context is increased.", "Memory growth"),
                            _beat("Cards with 24 to 48 GiB act as mid-tier cards between 8 GB entry GPUs and high-end GPUs.", "GPU tiers"),
                        ],
                    },
                ]
            }

        # Verify defensive classifier treats pedantic Ollama/analogy/tiering objections as minor
        # while keeping real contradictions strictly critical.
        self.assertEqual(
            classify_finding_severity(Finding(beat=3, severity="critical", problem="The assertion that Ollama's context defaults are intended to protect the GPU from a 'sudden overflow' is an unsupported causal claim.")),
            "minor",
        )
        self.assertEqual(
            classify_finding_severity(Finding(beat=4, severity="critical", problem="The claim that the model 'balloons' when context is increased is unsupported; the evidence shows model size and context as separate metrics.")),
            "minor",
        )
        self.assertEqual(
            classify_finding_severity(Finding(beat=5, severity="critical", problem="The classification of GPUs with 24 to 48 GiB of VRAM as 'mid-tier cards' is an unsupported entity classification.")),
            "minor",
        )
        self.assertEqual(
            classify_finding_severity(Finding(beat=1, severity="critical", problem="Unsupported factual assertion using the textbook and desk space analogy.")),
            "minor",
        )
        self.assertEqual(
            classify_finding_severity(Finding(beat=0, severity="critical", problem="Unsupported factual assertion comparing Chat A and Chat B.")),
            "minor",
        )
        self.assertEqual(
            classify_finding_severity(Finding(beat=5, severity="critical", problem="The absolute claim that 'limits vanish' at 48 GiB is unsupported and contradicted by the evidence, which specifies a 256k context limit.")),
            "critical",
        )

        # Minor flags auto-polish cleanly in 1 pass AND still pass even when minor warnings remain.
        story = _make_ollama_story()
        minor_findings = [
            Finding(beat=0, severity="minor", problem="Hypothetical Chat A vs. Chat B framing."),
            Finding(beat=1, severity="minor", problem="Textbook and desk space analogy is figurative."),
            Finding(beat=3, severity="minor", problem="Reasonable causal framing about sudden overflow."),
            Finding(beat=4, severity="minor", problem="Colloquial verb 'balloons' when context is increased."),
            Finding(beat=5, severity="minor", problem="GPU tier classification wording (entry/mid-tier/high-end)."),
        ]
        review_calls = {"n": 0}
        rewrite_payloads = []
        logs: list[str] = []

        def fake_llm_minor(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                review_calls["n"] += 1
                if review_calls["n"] == 1:
                    return Review(issues=minor_findings)
                # Even if 2 minor stylistic warnings survive recheck, pipeline must NOT abort!
                return Review(issues=minor_findings[:2])
            if name == "BeatRewrites":
                req = json.loads(user)
                rewrite_payloads.append(req)
                return schema(rewrites=[
                    {"beat": 3, "spoken_text": "Ollama's context defaults help avoid sudden VRAM overflow on smaller GPUs."},
                    {"beat": 4, "spoken_text": "Raise context aggressively and total VRAM usage rises quickly when context grows."},
                    # Beats 0, 1, 5 intentionally omitted to verify minor beats are NEVER dropped!
                ])
            raise AssertionError(name)

        with (
            patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm_minor),
            patch("builtins.print", side_effect=lambda *a, **k: logs.append(" ".join(str(x) for x in a))),
        ):
            repaired = repair_reviewed_narration(story, ollama_evidence)

        self.assertEqual(len(rewrite_payloads), 1)  # minor-only polish runs at most 1 pass
        self.assertEqual(len(repaired["chapters"][0]["beats"]), 4)
        self.assertEqual(len(repaired["chapters"][1]["beats"]), 2)
        self.assertIn("total VRAM usage rises", repaired["chapters"][1]["beats"][0]["spoken_text"])
        self.assertIn("Chat A vs. Chat B", repaired["chapters"][0]["beats"][0]["spoken_text"])
        # Exact beat text, objection, and relevant source snippets passed into BeatRewrites
        b3 = next(item for item in rewrite_payloads[0]["beats"] if item["beat"] == 3)
        self.assertEqual(b3["severity"], "minor")
        self.assertTrue(any("4k context" in sn for sn in b3["relevant_source_snippets"]))
        pf_meta = (repaired.get("meta") or {}).get("preflight") or {}
        self.assertEqual(pf_meta.get("preflight_critical_count"), 0)
        self.assertEqual(pf_meta.get("preflight_minor_count"), 2)
        self.assertTrue(any("preflight_critical_count=0 preflight_minor_count=2" in line for line in logs))

        # review_story must also pass when only minor findings exist
        with patch("worker.longform_director._call_llm_with_retry", return_value=Review(issues=minor_findings[:2])):
            review_story(story, ollama_evidence)

    def test_preflight_critical_fabrications_must_repair_or_fail_closed(self) -> None:
        from worker.longform_pipeline import finalize_longform_script
        from worker.longform_semantic import Finding, Review, repair_reviewed_narration

        ollama_evidence = (
            "Ollama defaults to the following context lengths based on VRAM: "
            "< 24 GiB VRAM: 4k context, 24-48 GiB VRAM: 32k context, >= 48 GiB VRAM: 256k context."
        )
        fabricated_claim = "Ollama released v9.4 yesterday with a 10M default context window that uses 500 MB VRAM."

        def _beat(spoken: str, headline: str) -> dict:
            return {
                "headline": headline,
                "spoken_text": spoken,
                "archetype": "mechanism_flow",
                "cue_phrases": [
                    {"phrase": spoken.split()[0], "target_index": 0},
                    {"phrase": spoken.split()[-1].strip("."), "target_index": 1},
                ],
            }

        def _make_story() -> dict:
            beats = [
                _beat(f"Open act sentence {i} keeps context sizing clear and accurate for local GPUs.", f"Open {i}")
                for i in range(12)
            ]
            beats[3] = _beat("Ollama's context defaults help protect the GPU from a sudden overflow.", "Overflow safeguard")
            beats[5] = _beat("Total memory balloons when context is increased for long conversations.", "Memory balloons")
            beats[9] = _beat("Cards with 24 to 48 GiB fit mid-tier cards at a 32k context default.", "GPU tiers")
            beats[10] = _beat(fabricated_claim, "Fabricated release")
            return {
                "chapters": [
                    {"chapter_title": "Act 1", "beats": beats[:4]},
                    {"chapter_title": "Act 2", "beats": beats[4:8]},
                    {"chapter_title": "Act 3", "beats": beats[8:]},
                ]
            }

        # 1. Mixed critical + minor across 2 targeted passes:
        #    Round 1 softens minor beats + tries beat 10; Round 2 targets ONLY beat 10 and resolves critical claim.
        story_conv = _make_story()
        reviews_conv = [
            Review(issues=[
                Finding(beat=3, severity="minor", problem="Causal claim about sudden overflow."),
                Finding(beat=5, severity="minor", problem="Colloquial verb 'balloons'."),
                Finding(beat=9, severity="minor", problem="GPU tier label 'mid-tier cards'."),
                Finding(beat=10, severity="critical", problem="Fabricated v9.4 release date, 10M default context, and 500 MB VRAM contradict the 4k/32k/256k table."),
            ]),
            Review(issues=[
                Finding(beat=9, severity="minor", problem="GPU tier label 'mid-tier cards'."),
                Finding(beat=10, severity="critical", problem="Still claims 10M context limit missing from source."),
            ]),
            Review(issues=[]),
        ]
        rewrite_batches = []

        def fake_llm_conv(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                return reviews_conv.pop(0)
            if name == "BeatRewrites":
                req = json.loads(user)
                rewrite_batches.append(req)
                if len(rewrite_batches) == 1:
                    return schema(rewrites=[
                        {"beat": 3, "spoken_text": "Ollama's context defaults help avoid GPU memory overflow."},
                        {"beat": 5, "spoken_text": "Total VRAM usage rises as context length grows."},
                        {"beat": 10, "spoken_text": "Ollama supports up to a 10M default context limit on workstation cards."},
                    ])
                return schema(rewrites=[
                    {"beat": 10, "spoken_text": "With 48 GiB VRAM or more, Ollama sets the default to 256k context."},
                ])
            raise AssertionError(name)

        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm_conv):
            repaired = repair_reviewed_narration(story_conv, ollama_evidence, rounds=2)

        self.assertEqual(len(rewrite_batches), 2)
        # Round 2 targeted ONLY the unresolved critical beat (beat 10), not minor beat 9!
        self.assertEqual([b["beat"] for b in rewrite_batches[1]["beats"]], [10])
        self.assertTrue(rewrite_batches[1]["beats"][0].get("previous_repair_still_failed"))
        self.assertIn("256k context", repaired["chapters"][2]["beats"][2]["spoken_text"])
        self.assertEqual(repaired["chapters"][0]["beats"][0]["spoken_text"], "Open act sentence 0 keeps context sizing clear and accurate for local GPUs.")

        # 2. Unresolved critical fabrication MUST fail closed after 2 targeted repair passes!
        story_fail = _make_story()
        fail_logs: list[str] = []

        def fake_llm_fail(system, user, schema, attempts=2):
            name = getattr(schema, "__name__", "")
            if name == "Review":
                return Review(issues=[
                    Finding(
                        beat=10,
                        severity="critical",
                        problem="Fabricated Ollama v9.4 release with 10M default context window and 500 MB VRAM is absent from and contradicts evidence.",
                    )
                ])
            if name == "BeatRewrites":
                return schema(rewrites=[{"beat": 10, "spoken_text": fabricated_claim}])
            raise AssertionError(name)

        with (
            patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm_fail),
            patch("builtins.print", side_effect=lambda *a, **k: fail_logs.append(" ".join(str(x) for x in a))),
        ):
            with self.assertRaisesRegex(ValueError, "Narration still unsupported after fact repair: beat 10:"):
                repair_reviewed_narration(story_fail, ollama_evidence, rounds=2)
        self.assertTrue(any("preflight_critical_count=1" in line for line in fail_logs))

        # 3. finalize_longform_script falls back to source_text when companion research evidence_excerpt is empty
        seen_evidence = []

        def fake_llm_fallback(system, user, schema, attempts=2):
            seen_evidence.append(json.loads(user).get("evidence"))
            return Review(issues=[])

        long_chapters = {
            "chapters": [
                {
                    "chapter_title": f"Act {c + 1}",
                    "beats": [
                        _beat(f"Chapter {c + 1} beat {b + 1} walks through explicit Ollama context limits cleanly across local GPU VRAM tiers without repeating lines.", f"Act {c + 1} beat {b + 1}")
                        for b in range(5)
                    ],
                }
                for c in range(6)
            ]
        }
        with patch("worker.longform_director._call_llm_with_retry", side_effect=fake_llm_fallback):
            finalize_longform_script(long_chapters, ollama_evidence, "", "")
        self.assertTrue(seen_evidence and ollama_evidence in seen_evidence[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
