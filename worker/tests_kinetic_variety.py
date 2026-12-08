"""
Verification suite for Script/TTS normalization, 17 Kinetic UI primitives, 5 Skin Packs,
zero-repeat choreography, placeholder banning, and 1080x1920 Playwright DOM overflow checks.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ROOT_DIR / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "worker"))

from worker.director_agent import normalize_text_for_tts
from worker.scene_artist import generate_swiss_storyboard
from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    SWISS_COMPONENT_TYPES,
    SWISS_SKIN_PACKS,
    SwissPricingSpec,
    SwissScenePlan,
    SwissSliderSpec,
    SwissWindowSpec,
)

FORBIDDEN_STRINGS = (
    "cross-app context",
    "automated triage",
    "verified output",
    "instant sync",
    "key step 03",
    "stack ready",
)


def _make_fake_timestamps(sentences: list[str], step_sec: float = 3.2) -> tuple[str, dict]:
    words = []
    t = 0.0
    for sent in sentences:
        toks = sent.split()
        dt = max(0.20, (step_sec - 0.35) / max(1, len(toks)))
        for tok in toks:
            st = round(t, 2)
            en = round(t + dt * 0.85, 2)
            words.append({"word": tok, "start": st, "end": en})
            t += dt
        t += 0.35
    script_text = " ".join(sentences)
    return script_text, {"words": words, "duration": round(t + 0.4, 2)}


class TestKineticVarietyAndTTS(unittest.TestCase):
    def test_tts_pronunciation_normalization_preserves_original(self):
        original = "NetworkChuck showed how n8n replaces SaaS APIs with Ollama, Postgres, PostgreSQL, SQL, CLI, GitHub, and Docker."
        spoken = normalize_text_for_tts(original)
        self.assertIn("en eight en", spoken)
        self.assertIn("sass", spoken)
        self.assertIn("oh-lah-mah", spoken)
        self.assertIn("Post gress Q L", spoken)
        self.assertIn("Post gress", spoken)
        self.assertIn("sequel", spoken)
        self.assertIn("C L I", spoken)
        self.assertIn("A P I s", spoken)
        self.assertIn("Git Hub", spoken)
        self.assertIn("Network Chuck", spoken)
        # Original string stays untouched for captions & timestamps
        self.assertIn("n8n", original)
        self.assertIn("Postgres", original)
        self.assertIn("NetworkChuck", original)
        self.assertNotIn("en eight en", original)

    def test_zero_repeat_and_cross_video_dna_rotation(self):
        s1_sentences = [
            "Open-source n8n just dropped autonomous AI agents that crush SaaS fees.",
            "Teams pay $100 a month for Zapier task limits.",
            "Self-hosting on Docker drops your monthly automation cost to $0.",
            "Connect Ollama models, Slack bots, and Postgres DB across mobile apps.",
            "Run docker compose up in one command to boot local workers.",
            "Your workflow routes triggers through custom nodes before sending replies.",
            "Compare cloud rate limits vs private local execution in seconds.",
            "Benchmark speeds jump 3x faster without external rate queues.",
            "Would you pay $100/mo or self-host your own AI stack?",
        ]
        script1, ts1 = _make_fake_timestamps(s1_sentences)
        sb1 = generate_swiss_storyboard(
            client=None,
            script_text=script1,
            timestamps_data=ts1,
            recent_history=[],
        )

        grammars1 = [s.visual_grammar for s in sb1.scenes]
        self.assertEqual(len(grammars1), len(set(grammars1)), f"Duplicate grammar in Video 1: {grammars1}")

        s2_sentences = [
            "New GitHub local agent benchmarks beat paid cloud suites this week.",
            "Monthly seat licenses drain $99 per developer every single month.",
            "Switch to an open CLI stack running privately on your laptop.",
            "Wire automated pull request checks, alert notifications, and Postgres state.",
            "Spotlight search triggers any script from a single bar.",
            "Track local throughput gauges live inside your dashboard.",
            "Before vs after latency drops from minutes to instant runs.",
            "Would you trust cloud seats or run local CLI agents?",
        ]
        script2, ts2 = _make_fake_timestamps(s2_sentences)
        sb2 = generate_swiss_storyboard(
            client=None,
            script_text=script2,
            timestamps_data=ts2,
            recent_history=[{
                "skin_pack": sb1.skin_pack,
                "opening_grammar": sb1.opening_grammar,
                "grammar_sequence": grammars1,
            }],
        )

        grammars2 = [s.visual_grammar for s in sb2.scenes]
        self.assertEqual(len(grammars2), len(set(grammars2)), f"Duplicate grammar in Video 2: {grammars2}")
        self.assertNotEqual(sb1.skin_pack, sb2.skin_pack, "Video 2 repeated Video 1 skin_pack!")
        self.assertNotEqual(sb1.opening_grammar, sb2.opening_grammar, "Video 2 repeated Video 1 opening_grammar!")
        self.assertGreaterEqual(len(SWISS_COMPONENT_TYPES), 14)
        self.assertEqual(len(SWISS_SKIN_PACKS), 5)

        for sb in (sb1, sb2):
            for sc in sb.scenes:
                low_html = sc.html_content.lower()
                for forbidden in FORBIDDEN_STRINGS:
                    self.assertNotIn(forbidden, low_html, f"Found forbidden token '{forbidden}' in {sc.scene_id}")
                if "-price-badge" in low_html and "paid tier" in low_html:
                    import re as _re
                    badge_m = _re.search(r"-price-badge[^>]*>(.*?)</div>", low_html, _re.S)
                    if badge_m:
                        self.assertNotIn("$0", badge_m.group(1), f"Found PAID TIER with $0 price badge in {sc.scene_id}")
                        self.assertNotIn("free", badge_m.group(1), f"Found PAID TIER with free price badge in {sc.scene_id}")
                if sc.visual_grammar == "shatter_pricing_card" and sc.sfx_shatter_times:
                    dur = float(sc.end_sec) - float(sc.start_sec)
                    shatter_t = float(sc.sfx_shatter_times[0])
                    self.assertGreaterEqual(
                        shatter_t,
                        float(sc.start_sec) + dur * 0.55,
                        f"shatter_pricing_card exploded too early ({shatter_t}s vs start={sc.start_sec}, dur={dur})",
                    )
                if sc.visual_grammar == "debate_poll_cta":
                    self.assertIn(">A</span>", sc.html_content, "Missing A badge in debate_poll_cta")
                    self.assertIn(">B</span>", sc.html_content, "Missing B badge in debate_poll_cta")

        # Verify final scene cut_sec includes >= 0.5s tail padding past last spoken word
        self.assertGreaterEqual(sb1.scenes[-1].cut_sec, ts1["words"][-1]["end"] + 0.50)
        self.assertGreaterEqual(sb2.scenes[-1].cut_sec, ts2["words"][-1]["end"] + 0.50)

    def test_sanitizer_blocks_bad_overrides_and_playwright_overflow(self):
        # Deliberately pass hostile/buggy overrides to prove guardrails strip placeholders & $0 shatter
        sentences = [
            "Open-source workflows cut $100 monthly cloud bills to $0 forever.",
            "Compare manual cloud queues against local Docker node routing.",
            "Run three synced mobile apps with zero rate limits today.",
            "Check your benchmark speed inside the live workflow table.",
            "Type one command to spin up your private local AI node.",
            "Track every notification alert across Slack and Postgres instantly.",
            "Read the terminal status before shipping production changes.",
            "Ask your AI chat agent to summarize tickets automatically.",
            "Watch your KPI gauge climb as task latency drops.",
            "Compare cloud limits vs self-hosted freedom right now.",
            "Pick your side: pay SaaS monthly or self-host for free?",
        ]
        script, ts = _make_fake_timestamps(sentences, step_sec=2.9)

        overrides = [
            SwissScenePlan(component_type="hub_spoke_intro", headline="Open Source Agents", kicker="OVERVIEW"),
            SwissScenePlan(
                component_type="shatter_pricing_card",
                headline="Zero Monthly Bill",
                pricing=SwissPricingSpec(plan_name="Free Tier", price="$0/mo", tier_badge="PAID TIER"),
            ),
            SwissScenePlan(component_type="multi_phone_showcase", headline="Three Connected Apps"),
            SwissScenePlan(component_type="live_node_canvas", headline="Live Workflow Graph"),
            SwissScenePlan(component_type="terminal_command_runner", headline="Boot Local Stack"),
            SwissScenePlan(component_type="notification_stack_cascade", headline="Live System Alerts"),
            SwissScenePlan(component_type="benchmark_bar_race", headline="Benchmark Race"),
            SwissScenePlan(component_type="chat_agent_thread", headline="Agent Reply Thread"),
            SwissScenePlan(component_type="bento_metric_grid", headline="Telemetry Bento Grid"),
            SwissScenePlan(
                component_type="before_after_wipe_slider",
                headline="Cost Shift",
                slider=SwissSliderSpec(
                    after_mode="ui_comparison",
                    before_items=["Cloud Task Limits vs Slow Queues"],
                    after_items=["Limits vs Unlimited Runs"],
                ),
            ),
            SwissScenePlan(component_type="debate_poll_cta", headline="Your Choice"),
        ]

        sb = generate_swiss_storyboard(
            client=None,
            script_text=script,
            timestamps_data=ts,
            planned_overrides=overrides,
            recent_history=[{"skin_pack": "porcelain_cobalt", "opening_grammar": "spotlight_command_bar"}],
        )

        # Verify sanitizer converted $0 shatter -> price_odometer_drop and stripped all placeholders / X vs Y
        self.assertEqual(sb.scenes[1].visual_grammar, "price_odometer_drop")
        grammars = [s.visual_grammar for s in sb.scenes]
        self.assertEqual(len(grammars), len(set(grammars)))

        for sc in sb.scenes:
            low = sc.html_content.lower()
            for forbidden in FORBIDDEN_STRINGS:
                self.assertNotIn(forbidden, low)
            self.assertNotIn("limits vs unlimited", low)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sb_path = tmp_dir / "storyboard.json"
            ts_path = tmp_dir / "timestamps.json"
            html_path = tmp_dir / "index.html"
            sb_path.write_text(json.dumps(sb.model_dump(), indent=2), encoding="utf-8")
            ts_path.write_text(json.dumps(ts, indent=2), encoding="utf-8")

            compile_composition(
                storyboard_path=sb_path,
                timestamps_path=ts_path,
                audio_src="",
                out_html_path=html_path,
            )
            self.assertTrue(html_path.exists())

            # Lightweight Playwright DOM layout/overflow check at 1080x1920
            from playwright.sync_api import sync_playwright

            overflows = []
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
                page.wait_for_function("() => window.__timelines && window.__timelines['main'] !== undefined", timeout=10000)

                for sc in sb.scenes:
                    sample_t = round(float(sc.start_sec) + 0.85, 2)
                    page.evaluate(f"() => {{ window.__timelines['main'].seek({sample_t}); }}")
                    page.wait_for_timeout(30)
                    err = page.evaluate("""(sid) => {
                        const root = document.getElementById('root');
                        if (!root) return 'missing #root';
                        const scene = document.getElementById(sid);
                        if (!scene) return 'missing ' + sid;
                        const items = scene.querySelectorAll('.swiss-card, .swiss-showcase-card, .swiss-macos-frame, .swiss-checklist-row, .swiss-kphrase');
                        for (const el of items) {
                            const cs = getComputedStyle(el);
                            if (cs.opacity === '0' || cs.visibility === 'hidden') continue;
                            const r = el.getBoundingClientRect();
                            if (r.width === 0) continue;
                            if (r.left < -8 || r.right > 1088) {
                                return sid + ' overflow: left=' + r.left + ' right=' + r.right;
                            }
                        }
                        return '';
                    }""", sc.scene_id)
                    if err:
                        overflows.append(err)
                browser.close()
            self.assertEqual(overflows, [], f"Playwright 1080x1920 overflows detected: {overflows}")
            print(f"PLAYWRIGHT_DOM_OVERFLOW_CHECK=OK ({len(sb.scenes)} scenes checked, skin_pack={sb.skin_pack})")


if __name__ == "__main__":
    unittest.main(verbosity=2)
