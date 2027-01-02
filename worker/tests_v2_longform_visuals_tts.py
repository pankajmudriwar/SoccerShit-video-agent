"""Focused unit tests for Worker 3 (`v2/longform-visuals-tts`).

Covers:
  1. Shared zero-dependency `worker/tts_pronunciation.py` (all 30 dev terms, URL/path safety, idempotency)
  2. Long-form countdown-to-0 ban, placeholder visual rejection, `hud/layers` spacing, and word-boundary headers
  3. Reusable screenshot sanity filter (CJK spam, crypto spam, generic homepages, GitHub owner/repo mismatch)
  4. Vision QA hallucinated "missing captions" deterministic verification (props + Pillow pixels)
"""

from __future__ import annotations

import ast
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from PIL import Image, ImageDraw

from worker.compile_micro_beats import (
    compact_chapter_header,
    compile_micro_beats,
    sanitize_no_countdown_zero,
    sanitize_scene_visual_and_screenshots,
)
from worker.longform_preflight import (
    extract_github_owner_repo,
    is_screenshot_sane,
    validate_screenshot_sanity,
)
import sys
import types

try:
    import requests  # noqa: F401
except ImportError:
    sys.modules.setdefault("requests", types.ModuleType("requests"))

from worker.longform_qa import (
    detect_caption_pixels_in_frame,
    is_caption_scheduled,
    run_gemini_vision_qa,
    verify_missing_captions_against_frames,
)
from worker.tts_pronunciation import COVERED_DEV_TERMS, normalize_for_tts

ROOT = Path(__file__).resolve().parent.parent


def _make_tile_with_caption(bg_color=(245, 242, 233), include_pill=True, include_text=True, size=(480, 270)) -> Image.Image:
    im = Image.new("RGB", size, bg_color)
    draw = ImageDraw.Draw(im)
    w, h = size
    if include_pill:
        px0, px1 = int(w * 0.22), int(w * 0.78)
        py0, py1 = int(h * 0.84), int(h * 0.945)
        draw.rounded_rectangle((px0, py0, px1, py1), radius=6, fill=(15, 23, 42))
        if include_text:
            # Draw high-contrast glyph-like vertical bars simulating crisp caption words + highlight box
            hx0 = px0 + 18
            draw.rounded_rectangle((hx0, py0 + 4, hx0 + 44, py1 - 4), radius=3, fill=(79, 70, 229))
            x = px0 + 22
            while x < px1 - 24:
                draw.rectangle((x, py0 + 7, x + 3, py1 - 7), fill=(248, 250, 252))
                x += 9
    return im


def _make_contact_sheet(tiles) -> Image.Image:
    sheet = Image.new("RGB", (1920, 540), (245, 242, 233))
    for i in range(8):
        tile = tiles[i] if i < len(tiles) else tiles[-1]
        sheet.paste(tile, ((i % 4) * 480, (i // 4) * 270))
    return sheet


class TestTTSPronunciation(unittest.TestCase):
    def test_zero_external_dependencies(self) -> None:
        src = (ROOT / "worker" / "tts_pronunciation.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        self.assertTrue(imports.issubset({"__future__", "re", "typing"}), f"Unexpected imports: {imports}")

    def test_all_30_dev_terms_covered_and_idempotent(self) -> None:
        expected_terms = [
            "idempotency", "attestation", "distro",
            "git stash -u", "git stash apply", "git stash pop",
            "Godot 4", "Kimi", "PostgreSQL", "Ollama", "n8n",
            "Supabase", "Coolify", "AppFlowy", "SaaS", "VRAM", "GiB",
            "LLM", "MCP", "CLI", "API", "SQL", "TPM", "CSS", "JWT",
            "JSON", "YAML", "LWC", "SDK", "CI/CD",
        ]
        self.assertEqual(len(expected_terms), 30)
        self.assertEqual(set(expected_terms), set(COVERED_DEV_TERMS))

        exact_expectations = {
            "idempotency": "eye-dem-poe-ten-see",
            "attestation": "at-tess-tay-shun",
            "distro": "diss-troh",
            "git stash -u": "git stash dash u",
            "git stash apply": "git stash apply",
            "git stash pop": "git stash pop",
            "Godot 4": "go-doh four",
            "Kimi": "kee-mee",
            "PostgreSQL": "Post-gress Q L",
            "Ollama": "oh-lah-mah",
            "n8n": "en-eight-en",
            "Supabase": "soo-puh-base",
            "Coolify": "koo-lih-fie",
            "AppFlowy": "app-flow-ee",
            "SaaS": "sass",
            "VRAM": "vee-ram",
            "GiB": "gibibytes",
            "LLM": "L L M",
            "MCP": "M C P",
            "CLI": "C L I",
            "API": "API",
            "SQL": "sequel",
            "TPM": "T P M",
            "CSS": "C S S",
            "JWT": "J W T",
            "JSON": "jay-sawn",
            "YAML": "yam-ul",
            "LWC": "L W C",
            "SDK": "S D K",
            "CI/CD": "C I C D",
        }
        for term, spoken in exact_expectations.items():
            once = normalize_for_tts(f"Check {term} now.")
            self.assertEqual(once, f"Check {spoken} now.", f"Term mismatch for {term!r}")
            twice = normalize_for_tts(once)
            self.assertEqual(twice, once, f"Not idempotent for {term!r}: {once!r} -> {twice!r}")

    def test_case_sensitivity_word_boundaries_and_url_path_safety(self) -> None:
        # Substrings inside regular English words must stay untouched
        self.assertEqual(
            normalize_for_tts("A rapid capital move needs access to mssql and gibberish."),
            "A rapid capital move needs access to mssql and gibberish.",
        )
        # GiB singular/plural and attached numbers
        self.assertEqual(normalize_for_tts("1 GiB cache vs 24GiB VRAM."), "1 gibibyte cache vs 24 gibibytes vee-ram.")
        # Lowercase 'gib' alone should not be corrupted
        self.assertEqual(normalize_for_tts("Check the mechanical gib."), "Check the mechanical gib.")
        # Case-insensitive uppercase headings
        self.assertEqual(
            normalize_for_tts("RUN GIT STASH -U IN CI/CD WITH OLLAMA AND POSTGRESQL"),
            "RUN git stash dash u IN C I C D WITH oh-lah-mah AND Post-gress Q L",
        )
        # URLs and config paths preserved verbatim while prose terms normalize
        mixed = "Visit https://api.supabase.com/v1/sql/json and edit docker-compose.yaml for Supabase CLI and JSON."
        expected = "Visit https://api.supabase.com/v1/sql/json and edit docker-compose.yaml for soo-puh-base C L I and jay-sawn."
        self.assertEqual(normalize_for_tts(mixed), expected)
        self.assertEqual(normalize_for_tts(expected), expected)
        # Plurals
        self.assertEqual(
            normalize_for_tts("LLMs use MCPs, SDKs, JWTs, APIs, and distros."),
            "L L Ms use M C Ps, S D Ks, J W Ts, APIs, and diss-trohs.",
        )


class TestScreenshotSanityFilter(unittest.TestCase):
    def test_extract_github_owner_repo(self) -> None:
        self.assertEqual(extract_github_owner_repo("https://github.com/n8n-io/n8n"), ("n8n-io", "n8n"))
        self.assertEqual(extract_github_owner_repo("https://github.com/n8n-io/n8n.git"), ("n8n-io", "n8n"))
        self.assertIsNone(extract_github_owner_repo("https://github.com/"))
        self.assertIsNone(extract_github_owner_repo("https://github.com/explore"))
        self.assertIsNone(extract_github_owner_repo("https://github.com/features/actions"))

    def test_rejects_cjk_spam_crypto_generic_homepages_and_repo_mismatches(self) -> None:
        # CJK spam
        ok, reasons = validate_screenshot_sanity(
            url="https://example.com/page",
            title="免费下载加密货币工具 立即领取奖励",
            ocr_text="免费领取USDT空投 点击注册获取高收益",
        )
        self.assertFalse(ok)
        self.assertIn("cjk_spam", reasons)

        # Crypto spam domain (coregold-usdt-vcc pattern)
        ok, reasons = validate_screenshot_sanity(
            url="https://coregold-usdt-vcc.shop/promo",
            title="Fast VCC Topup",
        )
        self.assertFalse(ok)
        self.assertIn("crypto_or_unrelated_spam", reasons)

        # Generic homepage
        for bad_url in ("https://github.com/", "https://github.com/explore", "https://news.ycombinator.com/"):
            ok, reasons = validate_screenshot_sanity(url=bad_url, title="Home")
            self.assertFalse(ok, f"Should reject generic homepage {bad_url}")
            self.assertIn("generic_homepage", reasons)

        # Login/404 title
        ok, reasons = validate_screenshot_sanity(url="https://docs.example.com/guide", title="404 Not Found")
        self.assertFalse(ok)
        self.assertIn("generic_homepage", reasons)

        # GitHub owner/repo mismatch
        ok, reasons = validate_screenshot_sanity(
            url="https://github.com/pytorch/pytorch",
            title="pytorch/pytorch",
            cited_source_url="https://github.com/n8n-io/n8n",
        )
        self.assertFalse(ok)
        self.assertTrue(any(r.startswith("github_repo_mismatch") for r in reasons))

        # Broken placeholder filename
        ok, reasons = validate_screenshot_sanity(
            url="https://docs.ollama.com/context-length",
            filename="evidence/preview_only_fallback.png",
        )
        self.assertFalse(ok)
        self.assertIn("placeholder_or_error_filename", reasons)

        # Legitimate captures pass
        self.assertTrue(
            is_screenshot_sane(
                url="https://github.com/n8n-io/n8n",
                title="n8n-io/n8n: Workflow automation platform",
                ocr_text="Workflow automation for technical teams",
                filename="evidence/n8n_repo.png",
                cited_source_url="https://github.com/n8n-io/n8n.git",
            )
        )
        self.assertTrue(
            is_screenshot_sane(
                url="https://docs.ollama.com/context-length",
                title="Context length - Ollama",
                ocr_text="OLLAMA_CONTEXT_LENGTH controls KV cache size.",
                filename="evidence/ollama_ctx.png",
                cited_source_url="https://docs.ollama.com/context-length",
            )
        )


class TestVisualSanitizersAndFetchup(unittest.TestCase):
    def test_countdown_zero_and_placeholder_visual_sanitization(self) -> None:
        scene = {
            "archetype": "editorial_headline_hook",
            "headline": "Why Context Length Eats VRAM",
            "start_num": "200",
            "end_num": "0",
            "unit": "%",
            "badge_text": "0 VERIFIED",
            "emphasis_text": "0 percent waste",
            "act_title": "The Hidden Mechanism of Memory Pressure",
            "stinger": {"badge": "ACT 3", "title": "The Hidden Mechanism of Memory"},
        }
        notes = sanitize_scene_visual_and_screenshots(scene)
        self.assertIn("stripped_countdown_to_zero", notes)
        self.assertNotIn("end_num", scene)
        self.assertNotIn("badge_text", scene)
        self.assertNotIn("emphasis_text", scene)
        self.assertNotIn("Mechanis ", scene["stinger"]["title"])
        self.assertFalse(scene["stinger"]["title"].endswith("Mechanis"))
        self.assertLessEqual(len(scene["stinger"]["title"]), 28)

        # Non-zero grounded hook stays intact
        real_hook = {
            "archetype": "editorial_headline_hook",
            "headline": "Memory Footprint Jumps With Context",
            "start_num": "4",
            "end_num": "32",
            "unit": "GiB",
            "badge_text": "VERIFIED DOCS",
        }
        sanitize_no_countdown_zero(real_hook)
        self.assertEqual(real_hook["start_num"], "4")
        self.assertEqual(real_hook["end_num"], "32")
        self.assertEqual(real_hook["badge_text"], "VERIFIED DOCS")

        # Abstract unlabeled yellow/red/purple placeholder SVG is rejected
        bad_svg_scene = {
            "archetype": "story_metaphor_stage",
            "svg_markup": '<svg><rect width="80" height="80" fill="yellow"/><line x1="0" y1="0" x2="90" y2="90" stroke="red"/><circle r="30" fill="purple"/></svg>',
        }
        notes = sanitize_scene_visual_and_screenshots(bad_svg_scene)
        self.assertIn("stripped_placeholder_svg", notes)
        self.assertNotIn("svg_markup", bad_svg_scene)

        # Bad screenshot is downgraded to press_quote
        bad_cap = {
            "archetype": "evidence_press_card",
            "evidence_mode": "web_capture",
            "source_url": "https://github.com/n8n-io/n8n",
            "captured_url": "https://coregold-usdt-vcc.example/deal",
            "captured_image_path": "evidence/spam.png",
            "focus_box": {"x_pct": 10, "y_pct": 10, "w_pct": 30, "h_pct": 20},
        }
        notes = sanitize_scene_visual_and_screenshots(bad_cap)
        self.assertEqual(bad_cap["evidence_mode"], "press_quote")
        self.assertNotIn("captured_image_path", bad_cap)
        self.assertIsNone(bad_cap["focus_box"])
        self.assertTrue(any(n.startswith("rejected_screenshot:") for n in notes))

        # Word-boundary compaction never cuts "Mechanism" into "Mechanis"
        compacted = compact_chapter_header("The Hidden Mechanism Explained", 18)
        self.assertLessEqual(len(compacted), 18)
        self.assertNotIn("Mechanis", compacted)

    def test_compile_micro_beats_sanitizes_countdown_and_headers(self) -> None:
        sb = {
            "title": "Ollama Memory Guide",
            "total_duration_sec": 6.0,
            "chapters": [
                {
                    "chapter_index": 1,
                    "chapter_title": "The Hidden Mechanism of VRAM Growth",
                    "short_stinger_title": "The Hidden Mechanism of VRAM",
                    "start_sec": 0.0,
                    "end_sec": 6.0,
                    "beats": [
                        {
                            "archetype": "editorial_headline_hook",
                            "headline": "Why Longer Chats Eat VRAM",
                            "spoken_text": "Longer chats push KV cache memory up fast, but you can inspect it right away.",
                            "start_sec": 0.0,
                            "end_sec": 6.0,
                            "start_num": "100",
                            "end_num": "0",
                            "unit": "percent",
                            "badge_text": "0 VERIFIED",
                        }
                    ],
                }
            ],
        }
        words = [
            {"w": "Longer", "start": 0.1, "end": 0.4},
            {"w": "but", "start": 1.8, "end": 2.1},
            {"w": "inspect", "start": 3.5, "end": 4.0},
            {"w": "now", "start": 5.2, "end": 5.6},
        ]
        props = compile_micro_beats(sb, words=words, fps=24, finale_hold_sec=0.4)
        sc0 = props["scenes"][0]
        self.assertNotIn("end_num", sc0)
        self.assertNotIn("badge_text", sc0)
        self.assertFalse(sc0.get("act_title", "").endswith("Mechanis"))

    def test_fetchup_hud_layers_spacing_counter_and_editor(self) -> None:
        script = """
import { paint } from './remotion/src/fetchup.js';
import assert from 'node:assert/strict';

// 1. hud/layers: verify clear vertical separation and left-anchored text right of circle
const svg = paint({
  component: 'hud/layers',
  labels: ['VRAM', 'Limit', 'Cache'],
  headline: 'Memory Stack',
  seed: 1,
  camera: 'drift',
  transition: 'cut',
  cue: 0.5,
  start: 2,
  duration: 4,
}, 1, true);
assert.ok(svg.includes('VRAM') && svg.includes('Limit') && svg.includes('Cache'));
const layers = [...svg.matchAll(/<g transform="translate\\(([-0-9.]+) ([-0-9.]+)\\) rotate\\(([-0-9.]+)\\) scale\\(([-0-9.]+)\\)" opacity="1"><rect[^>]*\\/><rect x="(-?[0-9.]+)" y="(-?[0-9.]+)" width="([0-9.]+)" height="([0-9.]+)"[^>]*\\/><circle cx="(-?[0-9.]+)" cy="0" r="([0-9.]+)"[^>]*\\/><text x="(-?[0-9.]+)" y="([0-9.]+)" text-anchor="start"/g)];
assert.equal(layers.length, 3, 'expected 3 hud/layers cards');
for (const m of layers) {
  const h = Number(m[8]), cx = Number(m[9]), r = Number(m[10]), tx = Number(m[11]);
  assert.ok(tx > cx + r + 10, `text overlaps circle: tx=${tx} vs circle right=${cx + r}`);
  assert.ok(h <= 140, `card too tall for clear gap: h=${h}`);
}
const ys = layers.map(m => Number(m[2])).sort((a, b) => a - b);
const hs = Number(layers[0][8]);
for (let i = 1; i < ys.length; i++) {
  assert.ok(ys[i] - ys[i - 1] >= hs + 24, `layers overlap/too close: gap=${(ys[i] - ys[i - 1] - hs).toFixed(1)}px`);
}

// 2. data/counter: never renders 0% / 0 percent / 0 VERIFIED countdown
const counterSvg = paint({
  component: 'data/counter',
  labels: ['A', 'B', 'C'],
  headline: 'Memory Check',
  source: 'Ollama Docs',
  seed: 2,
  camera: 'push',
  transition: 'cut',
  cue: 0.2,
  start: 2,
  duration: 4,
  metrics: [
    { label: '0 VERIFIED', display: '0%', value: 0 },
    { label: 'Context Limit', display: '32k', value: 32000 },
  ],
}, 0.9, true);
assert.ok(!/0 VERIFIED/i.test(counterSvg));
assert.ok(!/0 percent/i.test(counterSvg));
assert.ok(counterSvg.includes('32k'));

// 3. dev/terminal renders command + output lines cleanly
const termSvg = paint({
  component: 'dev/terminal',
  labels: ['RUN', 'OUT', 'OK'],
  headline: 'Inspect GPU Split',
  code: 'ollama ps',
  output: ['NAME     PROCESSOR', 'qwen3    100% GPU'],
  source: 'docs.ollama.com',
  seed: 3,
  camera: 'drift',
  transition: 'cut',
  cue: 0.4,
  start: 2,
  duration: 4,
}, 1, true);
assert.ok(termSvg.includes('ollama ps'));
assert.ok(termSvg.includes('100% GPU'));
assert.ok(termSvg.includes('docs.ollama.com'));

// 4. dev/editor without s.code uses grounded labels, zero fake #ad9bff colored blocks
const editorSvg = paint({
  component: 'dev/editor',
  labels: ['host', 'port', 'model'],
  headline: 'Config Fields',
  source: 'ollama docs',
  seed: 4,
  camera: 'drift',
  transition: 'cut',
  cue: 0.5,
  start: 2,
  duration: 4,
}, 1, true);
assert.ok(!editorSvg.includes('#ad9bff'));
assert.ok(editorSvg.includes('host') && editorSvg.includes('model'));

// 5. paintOpening strips literal 0 VERIFIED / 0 percent
const openSvg = paint({
  open: true,
  start: 0,
  duration: 4,
  headline: 'Check Ollama GPU Usage',
  openingScene: {
    kind: 'neutral',
    headline: '0 VERIFIED Check Ollama GPU Usage',
    spoken: 'Check Ollama GPU usage.',
    cues: [{ at: 0, state: 'show', phrase: '0 percent waste' }],
  },
}, 0.5, true);
assert.ok(!/0 VERIFIED/i.test(openSvg));
assert.ok(!/0 percent/i.test(openSvg));
console.log('FETCHUP_V2_OK');
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
        self.assertIn("FETCHUP_V2_OK", res.stdout)

    def test_insider_force_longform_guards_countdown_and_connectors(self) -> None:
        src = (ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("isCountdownToZeroHook", src)
        self.assertIn("GroundedHeadlineHook", src)
        self.assertIn("ZERO_COUNTDOWN_RE", src)
        self.assertIn("width - 48", src)
        self.assertIn("right: -40", src)
        self.assertNotIn('overflowWrap: "anywhere"', src)


class TestVisionQACaptionHardening(unittest.TestCase):
    def test_is_caption_scheduled_matches_karaoke_window(self) -> None:
        props = {
            "caption_groups": [
                {"start_sec": 1.0, "end_sec": 3.0, "words": [{"w": "hello", "start": 1.0, "end": 1.5}]},
                {"start_sec": 4.0, "end_sec": 5.0, "words": []},
            ]
        }
        self.assertFalse(is_caption_scheduled(props, 0.97))
        self.assertTrue(is_caption_scheduled(props, 1.0))
        self.assertTrue(is_caption_scheduled(props, 2.0))
        self.assertTrue(is_caption_scheduled(props, 3.12))
        self.assertFalse(is_caption_scheduled(props, 0.5))
        self.assertFalse(is_caption_scheduled(props, 4.5))  # empty words

    def test_detect_caption_pixels_distinguishes_text_from_blank_and_empty_pill(self) -> None:
        # Real caption pill with text on cream background -> True
        cream_cap = detect_caption_pixels_in_frame(_make_tile_with_caption((245, 242, 233), True, True))
        self.assertTrue(cream_cap["present"], cream_cap)

        # Real caption pill with text on obsidian background -> True
        dark_cap = detect_caption_pixels_in_frame(_make_tile_with_caption((8, 20, 38), True, True))
        self.assertTrue(dark_cap["present"], dark_cap)

        # Blank cream frame -> False
        blank_cream = detect_caption_pixels_in_frame(_make_tile_with_caption((245, 242, 233), False, False))
        self.assertFalse(blank_cream["present"], blank_cream)

        # Blank obsidian frame -> False
        blank_dark = detect_caption_pixels_in_frame(_make_tile_with_caption((8, 20, 38), False, False))
        self.assertFalse(blank_dark["present"], blank_dark)

        # Empty flat pill rectangle with NO text -> False
        empty_pill = detect_caption_pixels_in_frame(_make_tile_with_caption((245, 242, 233), True, False))
        self.assertFalse(empty_pill["present"], empty_pill)

    def test_verify_missing_captions_suppresses_only_verified_hallucinations(self) -> None:
        sample_times = [0.4, 2.5, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0]
        props = {
            "caption_groups": [
                {"start_sec": 0.0, "end_sec": 6.0, "words": [{"w": "hello", "start": 0.2, "end": 0.8}]},
                {"start_sec": 9.0, "end_sec": 26.0, "words": [{"w": "world", "start": 9.5, "end": 10.2}]},
            ]
        }
        # Tiles 0..6 have rendered captions; tile 7 is intentionally blank!
        tiles = [_make_tile_with_caption(include_pill=True, include_text=True) for _ in range(7)]
        tiles.append(_make_tile_with_caption(include_pill=False, include_text=False))
        sheet = _make_contact_sheet(tiles)

        with tempfile.TemporaryDirectory() as tmp:
            sheet_path = Path(tmp) / "sheet.jpg"
            sheet.save(sheet_path, format="JPEG", quality=92)

            # Hallucinated missing caption on Frame 2 (scheduled + pixels present) -> suppressed
            res = verify_missing_captions_against_frames(
                ["Frame 2: missing captions"],
                contact_sheet_path=sheet_path,
                sample_times=sample_times,
                props=props,
            )
            self.assertEqual(res["issues"], [])
            self.assertEqual(len(res["verified_caption_present"]), 1)
            self.assertEqual(res["verified_caption_present"][0]["note"], "verified_caption_present")

            # Truly missing / unscheduled Frame 8 (no pixels, not scheduled) -> kept!
            res_real = verify_missing_captions_against_frames(
                ["Frame 8: missing captions"],
                contact_sheet_path=sheet_path,
                sample_times=sample_times,
                props=props,
            )
            self.assertEqual(res_real["issues"], ["Frame 8: missing captions"])
            self.assertEqual(res_real["verified_caption_present"], [])

            # Real defects (clipped, overlap, placeholder, blank) are NEVER suppressed!
            real_defects = [
                "Frame 2: clipped captions at bottom edge",
                "Frame 2: overlapping text on card",
                "Frame 3: placeholder label visible",
                "Frame 4: unreadable contrast",
                "Frame 2: missing captions and clipped border",
            ]
            res_defects = verify_missing_captions_against_frames(
                real_defects,
                contact_sheet_path=sheet_path,
                sample_times=sample_times,
                props=props,
            )
            self.assertEqual(res_defects["issues"], real_defects)
            self.assertEqual(res_defects["verified_caption_present"], [])

            # run_gemini_vision_qa end-to-end with mocked API response
            fake_resp = MagicMock()
            fake_resp.status_code = 200
            fake_resp.json.return_value = {
                "candidates": [{
                    "content": {
                        "parts": [{"text": json.dumps({"pass": False, "issues": ["Panel 2 has no captions visible"]})}]
                    }
                }]
            }
            qa_out = run_gemini_vision_qa(
                sheet_path,
                api_key="test-key",
                post_fn=lambda *a, **kw: fake_resp,
                sample_times=sample_times,
                props=props,
            )
            self.assertTrue(qa_out["pass"])
            self.assertEqual(qa_out["issues"], [])
            self.assertEqual(qa_out["verified_caption_present"][0]["note"], "verified_caption_present")

            # Without sample_times/props, legacy behavior stays strictly fail-closed
            qa_legacy = run_gemini_vision_qa(
                sheet_path,
                api_key="test-key",
                post_fn=lambda *a, **kw: fake_resp,
            )
            self.assertFalse(qa_legacy["pass"])
            self.assertEqual(qa_legacy["issues"], ["Panel 2 has no captions visible"])


if __name__ == "__main__":
    unittest.main()
