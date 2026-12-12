"""
V2 Bespoke Motion Architecture Reset verification suite (`worker/tests_v2_bespoke_motion.py`):
1. Delimiter parser (`parse_bespoke_response`) extracts HTML with nested double quotes, CSS, and GSAP JS cleanly.
2. Any bespoke failure records exact `error_stage: error_detail` instead of `"bespoke coder returned None"`.
3. A 5-6 chapter storyboard targets ALL scenes for bespoke coding (not 3 of 12) and passes Playwright validation.
4. `qa_gate.py` scores < 50 and sets `passed=False` when `bespoke_count == 0` OR when `benchmark.local` /
   `Main Takeaway` / `Core Highlight` / `Key Shift` leaks into HTML.
5. `render_press_clipping_card` generates an authentic editorial clipping image.
"""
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

from worker.asset_harvester import render_press_clipping_card
from worker.generative_scene_coder import (
    generate_bespoke_swiss_scene_result,
    parse_bespoke_response,
)
from worker.qa_gate import evaluate_storyboard_semantics
from worker.scene_artist import generate_swiss_storyboard


class TestV2BespokeMotionReset(unittest.TestCase):
    def test_delimited_parser_handles_nested_quotes_and_newlines(self):
        raw = """<<<META>>>
{"layout_metaphor": "Press Cutout", "sfx_events": [{"t": 0.15, "type": "tick"}]}
<<<END_META>>>
<<<HTML>>>
<div id="scene1-card" class="card hero" data-x="1" data-quote='hello "world"'>
  <h2 id="scene1-title" style="font-size:56px;color:#111114;">Cellebrite Unlocked It</h2>
</div>
<<<END_HTML>>>
<<<CSS>>>
#scene1-card { background: #FFFFFF; padding: 32px; border-radius: 24px; }
<<<END_CSS>>>
<<<GSAP>>>
tl.set("#scene1-card", { autoAlpha: 1 }, st);
tl.fromTo("#scene1-title", { y: 18, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.25 }, st + 0.1);
<<<END_GSAP>>>"""
        parsed = parse_bespoke_response(raw)
        self.assertEqual(parsed.layout_metaphor, "Press Cutout")
        self.assertIn('data-x="1"', parsed.html)
        self.assertIn("Cellebrite Unlocked It", parsed.html)
        self.assertIn("#scene1-card", parsed.css)
        self.assertIn("tl.fromTo", parsed.gsap_code)
        self.assertEqual(len(parsed.sfx_events), 1)

    def test_bespoke_failure_reports_exact_error_stage_and_detail(self):
        beat = {"text": "Cellebrite extracts data.", "start": 0.0, "end": 6.0, "words": []}
        with patch("worker.generative_scene_coder.call_with_fallback", return_value="garbage not delimited or json"):
            res = generate_bespoke_swiss_scene_result(
                client=MagicMock(),
                scene_idx=1,
                beat=beat,
                beat_role="hook",
                prior_metaphors=[],
                recent_openings=[],
            )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_stage"], "parse")
        self.assertTrue(len(res["error_detail"]) > 5)

    def test_five_chapter_storyboard_targets_all_scenes_bespoke_and_passes_playwright(self):
        # 5 sentences * ~6.4s = ~32s -> 5 chapters of 5.5-8.5s
        words = []
        sentences = [
            "Police unlocked a locked iPhone in minutes using Cellebrite forensic hardware.",
            "Apple tried to patch USB ports with Restricted Mode in iOS updates.",
            "GrayKey and Cellebrite still bypass older bootloaders in active investigations.",
            "Court filings confirm local departments pay thousands per device extraction.",
            "Should phone makers keep emergency backdoors closed or allow warrants?",
        ]
        t = 0.0
        for sent in sentences:
            s_words = sent.split()
            step = 6.4 / len(s_words)
            for w in s_words:
                words.append({"word": w, "start": round(t, 2), "end": round(t + step, 2)})
                t += step
        ts_data = {"duration": round(t, 2), "words": words}

        def _fake_llm(role, system_instruction, user_input, **kwargs):
            if role == "story_writer" and "Art Director" in system_instruction:
                m = MagicMock()
                m.model_dump.return_value = {
                    "visual_world": "Investigative Press & Dark UI Noir",
                    "palette": {"bg": "#0B0D12", "ink": "#FFFFFF", "accent": "#EAB308"},
                    "opening_metaphor": "USB Forensic Lockscreen",
                    "chapter_visual_briefs": ["Lockscreen", "USB Patch", "GrayKey Box", "Invoice", "Gavel Poll"],
                }
                return m
            if "<<<META>>>" in system_instruction:
                # Return valid delimited bespoke scene for whichever sceneN is requested
                import re
                sid_m = re.search(r"ID: #(scene\d+)", system_instruction)
                sid = sid_m.group(1) if sid_m else "scene1"
                return (
                    f'<<<META>>>{{"layout_metaphor": "Forensic {sid}", "sfx_events": [{{"t": 0.2, "type": "tick"}}]}}<<<END_META>>>\n'
                    f'<<<HTML>>>\n<div id="{sid}-wrap" style="width:880px;margin:auto;padding:40px;border-radius:28px;background:#111114;color:#FFFFFF;">'
                    f'<div id="{sid}-hl" style="font-size:58px;font-weight:900;">Cellebrite &amp; GrayKey {sid}</div></div>\n<<<END_HTML>>>\n'
                    f'<<<CSS>>>\n#{sid}-wrap {{ box-shadow: 0 24px 60px rgba(0,0,0,0.22); }}\n<<<END_CSS>>>\n'
                    f'<<<GSAP>>>\ntl.set("#{sid}-wrap", {{ autoAlpha: 1 }}, st);\ntl.fromTo("#{sid}-hl", {{ y: 16, autoAlpha: 0 }}, {{ y: 0, autoAlpha: 1, duration: 0.25 }}, st + 0.05);\n<<<END_GSAP>>>'
                )
            return None

        with patch.dict(os.environ, {"LLM_SCENE_PACING_SEC": "0"}):
            with patch("worker.generative_scene_coder.call_with_fallback", side_effect=_fake_llm):
                with patch("worker.scene_artist._generate_art_direction_brief", return_value={"visual_world": "Dark UI Noir"}):
                    with patch("worker.scene_artist._call_gemini_full_swiss_storyboard", return_value=None):
                        with patch("worker.generative_scene_coder.fetch_recent_opening_metaphors", return_value=[]):
                            sb = generate_swiss_storyboard(
                                client=MagicMock(),
                                script_text=" ".join(sentences),
                                timestamps_data=ts_data,
                                title="Cellebrite vs iPhone Security",
                                recent_history=[],
                            )
        self.assertEqual(len(sb.scenes), 5)
        self.assertEqual(sb.gen_motion_report["bespoke_count"], 5)
        self.assertEqual(sb.gen_motion_report["swiss_count"], 0)
        self.assertEqual(sb.gen_motion_report["rejection_reasons"], [])

    def test_qa_gate_fails_on_zero_bespoke_or_benchmark_leaks(self):
        res_zero = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 0, "swiss_count": 6, "emergency_fallback_count": 0},
            "scenes": [{"spoken_text": "Cellebrite tools.", "html_content": "<div>Clean text</div>"}],
        })
        self.assertFalse(res_zero["passed"])
        self.assertLess(100 - res_zero["penalty"], 51)

        res_leak = evaluate_storyboard_semantics({
            "render_style": "swiss_studio",
            "gen_motion_report": {"bespoke_count": 5, "swiss_count": 0, "emergency_fallback_count": 0},
            "scenes": [{"spoken_text": "Apple iOS news.", "html_content": "<div>benchmark.local/stack-compare</div><div>Main Takeaway</div><div>Core Highlight</div>"}],
        })
        self.assertFalse(res_leak["passed"])
        self.assertLess(100 - res_leak["penalty"], 51)

    def test_render_press_clipping_card(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = Path(tmp) / "clip.jpg"
            hit = render_press_clipping_card("Apple Locks Apps on Missed Financing Payments", "9to5Mac", "Dec 2026", out)
            self.assertIsNotNone(hit)
            self.assertTrue(out.exists())
            with Image.open(out) as im:
                self.assertEqual(im.size, (960, 520))


if __name__ == "__main__":
    unittest.main(verbosity=2)
