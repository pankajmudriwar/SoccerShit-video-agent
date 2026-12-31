"""DOM_AUDIT_JS and page.evaluate JS snippets must stay valid JavaScript with intact escapes."""
from __future__ import annotations

import ast
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.visual_qa import DOM_AUDIT_JS, find_fallback_chromium


def _load_skill_dom_audit_js() -> str:
    path = ROOT / ".agents" / "skills" / "viral-reelshort-director" / "scripts" / "visual_qa.py"
    spec = importlib.util.spec_from_file_location("skill_visual_qa", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.DOM_AUDIT_JS


def _iter_literal_page_evaluate_snippets() -> list[tuple[str, str]]:
    snippets: list[tuple[str, str]] = []
    for folder in ("worker", "scripts"):
        base = ROOT / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "evaluate"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id in ("page", "ev_page")
                    and node.args
                ):
                    arg0 = node.args[0]
                    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                        rel = path.relative_to(ROOT)
                        snippets.append((f"{rel}:{node.lineno}", arg0.value))
    return snippets


def _node_check_expression(label: str, js_expr: str) -> None:
    if not shutil.which("node"):
        raise unittest.SkipTest("node is required for JS syntax checks")
    wrapped = f"const __expr = (\n{js_expr}\n);\n"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(wrapped)
        tmp_path = Path(tf.name)
    try:
        proc = subprocess.run(
            ["node", "--check", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise AssertionError(f"node --check failed for {label}:\n{proc.stderr.strip()}")


def _launch(playwright):
    try:
        return playwright.chromium.launch(headless=True, args=["--no-sandbox"])
    except Exception:
        exe = os.environ.get("CHROME_EXECUTABLE_PATH") or find_fallback_chromium()
        if not exe:
            for candidate in (
                "/usr/bin/google-chrome",
                "/usr/bin/google-chrome-stable",
                "/usr/local/bin/google-chrome",
            ):
                if Path(candidate).exists():
                    exe = candidate
                    break
        if not exe:
            raise
        return playwright.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox"])


class DomAuditJsTests(unittest.TestCase):
    def test_dom_audit_js_has_no_backspace_characters_or_corrupted_escapes(self):
        self.assertNotIn("\x08", DOM_AUDIT_JS)
        self.assertNotIn("\x01", DOM_AUDIT_JS)
        self.assertIn(r"\bUPDATE FIRST\b", DOM_AUDIT_JS)
        self.assertIn(r"\b(GB|TB|MB|TPS)\s+\1\b", DOM_AUDIT_JS)
        self.assertIn(
            r'new RegExp("\\b" + hit[0].replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "i")',
            DOM_AUDIT_JS,
        )

        skill_js = _load_skill_dom_audit_js()
        self.assertNotIn("\x08", skill_js)
        self.assertNotIn("\x01", skill_js)
        self.assertIn(r"\b(GB|TB|MB|TPS)\s+\1\b", skill_js)

    def test_dom_audit_js_passes_node_check(self):
        _node_check_expression("scripts/visual_qa.py:DOM_AUDIT_JS", DOM_AUDIT_JS)
        _node_check_expression(
            ".agents/skills/viral-reelshort-director/scripts/visual_qa.py:DOM_AUDIT_JS",
            _load_skill_dom_audit_js(),
        )

    def test_all_literal_page_evaluate_snippets_pass_node_check(self):
        snippets = _iter_literal_page_evaluate_snippets()
        self.assertGreater(len(snippets), 0, "Expected literal page.evaluate JS snippets")
        failures: list[str] = []
        for label, code in snippets:
            try:
                _node_check_expression(label, code)
            except AssertionError as exc:
                failures.append(str(exc))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_opening_checkpoint_guard_only_applies_to_first_scene(self):
        for rel in (
            "scripts/visual_qa.py",
            ".agents/skills/viral-reelshort-director/scripts/visual_qa.py",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("is_first_scene = w is windows[0]", src, rel)
            self.assertIn("is_opening_cp = is_first_scene and cp_idx == 0", src, rel)
            self.assertIn(
                "is_opening_head_cp = is_first_scene and ((cp_idx == 1) if has_split_head_cp else (cp_idx == 0))",
                src,
                rel,
            )

    def test_dom_audit_js_runs_in_chromium(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is required")

        html = """
        <html data-theme-id="swiss_studio">
          <body>
            <div id="watermark">FetchUp</div>
            <div id="scene1" class="scene" style="opacity:1">
              <svg class="opening-scene" data-spoken="Backed up your Immich photos? That's only half.">
                <g class="motion-headline"><text>Backed up your Immich photos?</text></g>
                <text>backed up</text>
                <text>database</text>
              </svg>
            </div>
          </body>
        </html>
        """
        with sync_playwright() as pw:
            browser = _launch(pw)
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content(html)
            result = page.evaluate(
                DOM_AUDIT_JS,
                {
                    "isFinalCp": True,
                    "isOpeningCp": True,
                    "isOpeningHeadCp": True,
                    "isSports": False,
                    "needsImg": False,
                },
            )
            browser.close()

        self.assertIsInstance(result, dict)
        self.assertIn("failures", result)
        self.assertIn("scene1", result.get("activeSceneIds") or ["scene1"])

    def test_line_broken_spoken_labels_are_not_treated_as_a_new_instruction(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is required")

        html = """
        <html data-theme-id="swiss_studio">
          <body>
            <div id="watermark">FetchUp</div>
            <div id="scene1" class="scene" style="opacity:1">
              <svg data-spoken="Do not update first. Back up the Immich library.">
                <g class="opening-scene">
                  <g class="motion-headline"><text>Do not update</text><text>first.</text></g>
                  <text>Do not update first.</text>
                </g>
              </svg>
            </div>
          </body>
        </html>
        """
        bad = html.replace("Do not update first.</text>", "UPDATE</text><text>FIRST")
        with sync_playwright() as pw:
            browser = _launch(pw)
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            opts = {
                "isFinalCp": True,
                "isOpeningCp": True,
                "isOpeningHeadCp": False,
                "isSports": False,
                "needsImg": False,
            }
            page.set_content(html)
            good = page.evaluate(DOM_AUDIT_JS, opts)
            page.set_content(
                bad.replace(
                    'data-spoken="Do not update first. Back up the Immich library."',
                    'data-spoken="Don\'t hit update on Immich v4 just yet. Back up first."',
                )
            )
            misleading = page.evaluate(DOM_AUDIT_JS, opts)
            browser.close()

        self.assertFalse(
            any(f.get("code") == "misleading_opening_text" for f in good["failures"]),
            good["failures"],
        )
        self.assertTrue(
            any(f.get("code") == "misleading_opening_text" for f in misleading["failures"]),
            misleading["failures"],
        )


def _node_check_script(label: str, js_code: str) -> None:
    if not shutil.which("node"):
        raise unittest.SkipTest("node is required for JS syntax checks")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(js_code)
        tmp_path = Path(tf.name)
    try:
        proc = subprocess.run(
            ["node", "--check", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise AssertionError(f"node --check failed for {label}:\n{proc.stderr.strip()}")


class ShortsMotionV2Tests(unittest.TestCase):
    def test_motion_lib_and_stage_shell_inline_js_pass_node_check(self):
        import re

        motion_js = (ROOT / "engine" / "motion_lib.js").read_text(encoding="utf-8")
        _node_check_script("engine/motion_lib.js", motion_js)

        shell_html = (ROOT / "engine" / "stage_shell.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", shell_html, flags=re.S)
        self.assertGreaterEqual(len(scripts), 1, "Expected inline <script> in engine/stage_shell.html")
        inline_js = scripts[-1]
        replacements = {
            "{{ MOTION_LIB_JS }}": motion_js,
            "{{ TOTAL_DURATION }}": "12.00",
            "{{ SCENES_JS }}": "",
            "{{ CAPTIONS_JS }}": "",
        }
        for key, val in replacements.items():
            inline_js = inline_js.replace(key, val)
        self.assertNotIn("{{", inline_js, "Unreplaced template placeholder left in inline script")
        _node_check_script("engine/stage_shell.html:<script>", inline_js)

    def test_no_backdrop_filter_or_mix_blend_mode_inside_preserve_3d(self):
        import re

        shell_html = (ROOT / "engine" / "stage_shell.html").read_text(encoding="utf-8")
        style_match = re.search(r"<style>(.*?)</style>", shell_html, flags=re.S)
        self.assertIsNotNone(style_match)
        css = style_match.group(1)

        # Check no single CSS rule mixes preserve-3d with backdrop-filter or mix-blend-mode.
        for block in re.finditer(r"([^{}]+)\{([^{}]+)\}", css):
            selector = block.group(1).strip()
            body = block.group(2).lower()
            if "preserve-3d" in body:
                self.assertNotIn("backdrop-filter", body, f"{selector} mixes preserve-3d and backdrop-filter")
                self.assertNotIn("mix-blend-mode", body, f"{selector} mixes preserve-3d and mix-blend-mode")

        # All SHORTS_MOTION_V2 additions must be strictly scoped and free of preserve-3d/backdrop/blend.
        v2_marker = "SHORTS_MOTION_V2"
        self.assertIn(v2_marker, css)
        v2_css_raw = css.split(v2_marker, 1)[1]
        v2_css = re.sub(r"/\*.*?\*/", "", v2_css_raw, flags=re.S)
        # Drop the leading comment tail from the split marker line.
        v2_css = v2_css.split("*/", 1)[-1]
        self.assertNotIn("preserve-3d", v2_css.lower())
        self.assertNotIn("backdrop-filter", v2_css.lower())
        self.assertNotIn("mix-blend-mode", v2_css.lower())
        for block in re.finditer(r"([^{}]+)\{[^{}]+\}", v2_css):
            sel_group = block.group(1).strip()
            for part in sel_group.split(","):
                cleaned = part.strip()
                if cleaned:
                    self.assertTrue(
                        cleaned.startswith('html[data-shorts-motion="v2"]'),
                        f"Unscoped V2 CSS selector: {cleaned!r}",
                    )

        # Verify scene_artist.py never emits preserve-3d or backdrop-filter in our V2 helper.
        sa_src = (ROOT / "worker" / "scene_artist.py").read_text(encoding="utf-8")
        self.assertIn("def _is_shorts_motion_v2_enabled()", sa_src)
        self.assertIn("HFMotion.addBeatCamera", sa_src)
        self.assertIn('HFMotion.addCameraPush(tl, "#{sid}-camera", st, en, 1.045);', sa_src)

    def test_shorts_motion_v2_rollback_guard_across_compile_modes(self):
        import json
        import re
        from unittest import mock
        from engine.compile_hyperframes import compile_composition, is_shorts_motion_v2_enabled

        words = [
            {"word": "First", "start": 0.0, "end": 0.4},
            {"word": "scene", "start": 0.45, "end": 0.9},
            {"word": "works", "start": 0.95, "end": 1.4},
            {"word": "fast.", "start": 1.45, "end": 2.0},
            {"word": "Second", "start": 2.2, "end": 2.7},
            {"word": "scene", "start": 2.75, "end": 3.2},
            {"word": "pops", "start": 3.25, "end": 3.7},
            {"word": "cleanly.", "start": 3.75, "end": 4.4},
        ]
        cinematic_sb = {
            "title": "Motion V2 Test",
            "theme_id": "obsidian_kinetic",
            "render_style": "cinematic_flux",
            "watermark": "FetchUp",
            "scenes": [
                {
                    "scene_id": "scene1",
                    "headline": "First Scene Fast",
                    "visual_grammar": "hero_image_headline",
                    "surface_mode": "primary",
                    "start_sec": 0.0,
                    "end_sec": 2.0,
                    "cut_sec": 2.2,
                    "transition_type": "whip_pan_left",
                    "html_content": (
                        '<div class="scene-bg-image-wrap" data-layout-ignore="true">'
                        '<img id="scene1-bg" class="scene-bg-image" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" /></div>'
                        '<div id="scene1-camera" class="scene-camera-wrap">'
                        '<div class="headline-main">First Scene Fast</div>'
                        '<div class="studio-card" style="padding:20px;"><span>Metric A</span></div></div>'
                    ),
                    "gsap_script": 'HFMotion.addCameraPush(tl, "#scene1-camera", st, en, 1.02);',
                },
                {
                    "scene_id": "scene2",
                    "headline": "Second Scene Clean",
                    "visual_grammar": "kinetic_hud_callout",
                    "surface_mode": "bold_accent",
                    "start_sec": 2.2,
                    "end_sec": 4.8,
                    "cut_sec": 5.0,
                    "transition_type": "fade_zoom",
                    "html_content": (
                        '<div class="scene-bg-image-wrap" data-layout-ignore="true">'
                        '<img id="scene2-bg" class="scene-bg-image" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" /></div>'
                        '<div id="scene2-camera" class="scene-camera-wrap">'
                        '<div class="headline-main">Second Scene Clean</div>'
                        '<div class="studio-card" style="padding:20px;"><span>Metric B</span></div></div>'
                    ),
                    "gsap_script": 'HFMotion.addCameraPush(tl, "#scene2-camera", st, en, 1.02);',
                },
            ],
        }
        planned_sb = {
            "title": "Planned V2 Test",
            "theme_id": "swiss_studio",
            "render_style": "swiss_studio",
            "visual_world": "fetchup_motion",
            "watermark": "FetchUp",
            "motion_plan": {
                "shots": [
                    {
                        "component": "type/poster",
                        "labels": ["Fast", "Clean", "Safe"],
                        "headline": "First Scene Fast",
                        "purpose": "hook",
                        "camera": "push",
                        "transition": "cut",
                        "emphasis": "Fast",
                        "seed": 11,
                        "cue": 0.3,
                        "start": 0.0,
                        "duration": 2.2,
                        "open": True,
                    },
                    {
                        "component": "hud/radar",
                        "labels": ["Second", "Scene", "Pop"],
                        "headline": "Second Scene Pop",
                        "purpose": "process",
                        "camera": "drift",
                        "transition": "slide",
                        "emphasis": "Pop",
                        "seed": 19,
                        "cue": 0.4,
                        "start": 2.2,
                        "duration": 2.8,
                        "open": False,
                    },
                ]
            },
            "scenes": [
                {"scene_id": "scene1", "start_sec": 0.0, "end_sec": 2.0, "cut_sec": 2.2, "spoken_text": "First scene works fast."},
                {"scene_id": "scene2", "start_sec": 2.2, "end_sec": 4.8, "cut_sec": 5.0, "spoken_text": "Second scene pops cleanly."},
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            ts_path = td / "ts.json"
            ts_path.write_text(json.dumps({"duration": 4.4, "words": words}), encoding="utf-8")

            for sb_name, sb_obj in (("cinematic", cinematic_sb), ("planned", planned_sb)):
                sb_path = td / f"{sb_name}.json"
                sb_path.write_text(json.dumps(sb_obj), encoding="utf-8")

                with mock.patch.dict(os.environ, {"SHORTS_MOTION_V2": "true"}):
                    self.assertTrue(is_shorts_motion_v2_enabled())
                    out_v2 = td / f"{sb_name}_v2.html"
                    res_v2 = compile_composition(sb_path, ts_path, out_html_path=out_v2)
                    html_v2 = out_v2.read_text(encoding="utf-8")
                    self.assertTrue(res_v2["shorts_motion_v2"])
                    self.assertIn('data-shorts-motion="v2"', html_v2)
                    if sb_name == "cinematic":
                        self.assertIn("HFMotion.addDepthReveal", html_v2)
                        self.assertIn("y: -3", html_v2)
                    else:
                        self.assertIn("HFMotion.addContextTransition", html_v2)
                        self.assertIn("HFMotion.addBeatCamera", html_v2)
                        self.assertIn("scale:1.05,y:-2", html_v2)
                    scripts_v2 = re.findall(r"<script>(.*?)</script>", html_v2, flags=re.S)
                    _node_check_script(f"{sb_name}_v2.html:<script>", scripts_v2[-1])

                with mock.patch.dict(os.environ, {"SHORTS_MOTION_V2": "false"}):
                    self.assertFalse(is_shorts_motion_v2_enabled())
                    out_leg = td / f"{sb_name}_legacy.html"
                    res_leg = compile_composition(sb_path, ts_path, out_html_path=out_leg)
                    html_leg = out_leg.read_text(encoding="utf-8")
                    self.assertFalse(res_leg["shorts_motion_v2"])
                    self.assertIn('data-shorts-motion="legacy"', html_leg)
                    timeline_leg = html_leg.split("HFMotion.addLivingAmbientMotion", 1)[1]
                    self.assertNotIn("HFMotion.addDepthReveal(", timeline_leg)
                    self.assertNotIn("HFMotion.addContextTransition(", timeline_leg)
                    self.assertNotIn("HFMotion.addBeatCamera(", timeline_leg)
                    if sb_name == "planned":
                        self.assertIn('tl.set("#scene1",{display:"none",autoAlpha:0},2.2);', timeline_leg)
                    else:
                        self.assertNotIn("y: -3", timeline_leg)
                    scripts_leg = re.findall(r"<script>(.*?)</script>", html_leg, flags=re.S)
                    _node_check_script(f"{sb_name}_legacy.html:<script>", scripts_leg[-1])

    def test_shorts_motion_v2_dom_audit_no_clipping_or_overlap(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is required")

        shell_html = (ROOT / "engine" / "stage_shell.html").read_text(encoding="utf-8")
        # Extract only style tag so test stays fast and 100% offline.
        import re

        style_html = re.search(r"<style>.*?</style>", shell_html, flags=re.S).group(0)
        html = f"""
        <html lang="en" data-theme-id="obsidian_kinetic" data-shorts-motion="v2">
          <head>
            {style_html}
          </head>
          <body>
            <div id="root" data-width="1080" data-height="1920">
              <div class="film-grain-overlay" data-layout-ignore="true"></div>
              <div id="cinematic-light-leak" data-layout-ignore="true"></div>
              <div id="watermark" data-layout-ignore="true">FetchUp</div>
              <div class="top-progress-bar" data-layout-ignore="true"><div id="progress-fill" style="width:45%;"></div></div>
              <div id="scene1" class="scene" data-render-style="cinematic_flux" style="display:flex;opacity:1;">
                <div class="scene-bg-image-wrap" data-layout-ignore="true">
                  <img id="scene1-bg" class="scene-bg-image" src="data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1920'><rect width='1080' height='1920' fill='%23101827'/></svg>" style="opacity:1;" />
                </div>
                <div id="scene1-camera" class="scene-camera-wrap" style="transform:scale(1.026) translateY(-5px);">
                  <div class="category-pill">TECH UPDATE</div>
                  <div class="headline-main" style="transform:perspective(1100px) rotateX(0deg) rotateY(0deg);">Big Typography Depth Pop</div>
                  <div class="studio-card" style="padding:26px 32px;">
                    <div style="font-size:36px;font-weight:800;">Card settled cleanly</div>
                  </div>
                </div>
              </div>
              <div id="captions-master-container" data-layout-allow-safe-zone="true">
                <div id="chunk_0" class="caption-chunk" style="display:flex;opacity:1;">
                  <div class="caption-pill">
                    <span class="cap-word" style="opacity:0.84;">Jumping</span>
                    <span class="cap-word" style="opacity:1;color:#22D3EE;transform:translateY(-3px) scale(1.06);font-weight:900;">typography</span>
                    <span class="cap-word" style="opacity:0.84;">stays</span>
                    <span class="cap-word" style="opacity:0.84;">crisp</span>
                  </div>
                </div>
              </div>
            </div>
          </body>
        </html>
        """
        ctx_html = f"""
        <html lang="en" data-theme-id="swiss_studio" data-shorts-motion="v2">
          <head>
            {style_html}
          </head>
          <body>
            <div id="root" data-width="1080" data-height="1920">
              <div id="watermark" data-layout-ignore="true" style="display:none;">FetchUp</div>
              <div class="top-progress-bar" data-layout-ignore="true"><div id="progress-fill" style="width:50%;background:#ff603b;"></div></div>
              <div id="scene2" class="scene" data-render-style="swiss_studio" style="display:block;opacity:1;z-index:21;">
                <div id="fu1" style="position:absolute;inset:0;background:#0b1120;transform:scale(1.0169) translateY(-3.2px);">
                  <svg viewBox="0 0 1080 1920" width="100%" height="100%">
                    <g class="motion-headline"><text x="92" y="347" font-size="88" fill="#ffffff">Second Scene</text></g>
                  </svg>
                </div>
                <div id="fu1cap0" class="if-caption-line" style="position:absolute;word-spacing:10px;top:1424px;left:88px;width:814px;text-align:center;font:bold 42px/1.15 Arial;color:white;background:#0b1120;border-radius:18px;padding:14px;overflow-wrap:anywhere;visibility:visible;opacity:1;z-index:5">
                  <span style="color:#6ce4ff;transform:translateY(-2px) scale(1.05);">Jumping</span>&nbsp;<span style="color:#fff;">typography</span>&nbsp;<span style="color:#fff;">stays</span>&nbsp;<span style="color:#fff;">crisp</span>
                </div>
              </div>
            </div>
          </body>
        </html>
        """

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                page.set_content(html)
                audit = page.evaluate(
                    DOM_AUDIT_JS,
                    {"isFinalCp": True, "isOpeningCp": False, "isOpeningHeadCp": False, "isSports": False, "needsImg": True},
                )
                compositing = page.evaluate(
                    """() => {
                      const bad = [];
                      document.querySelectorAll('*').forEach((el) => {
                        const cs = getComputedStyle(el);
                        const bf = cs.backdropFilter || cs.webkitBackdropFilter || 'none';
                        const mb = cs.mixBlendMode || 'normal';
                        if ((bf && bf !== 'none') || (mb && mb !== 'normal')) {
                          let p = el.parentElement;
                          while (p) {
                            if (getComputedStyle(p).transformStyle === 'preserve-3d') {
                              bad.push({ tag: el.tagName, cls: String(el.className), anc: p.tagName });
                              break;
                            }
                            p = p.parentElement;
                          }
                        }
                      });
                      return bad;
                    }"""
                )
                page.set_content(ctx_html)
                ctx_audit = page.evaluate(
                    DOM_AUDIT_JS,
                    {"isFinalCp": True, "isOpeningCp": False, "isOpeningHeadCp": False, "isSports": False, "needsImg": False},
                )
                ctx_span_gap = page.evaluate(
                    """() => {
                      const spans = Array.from(document.querySelectorAll('#fu1cap0 span'));
                      let minGap = Infinity;
                      for (let i = 0; i < spans.length - 1; i++) {
                        const r1 = spans[i].getBoundingClientRect();
                        const r2 = spans[i + 1].getBoundingClientRect();
                        if (Math.abs(r1.top - r2.top) < 20) {
                          minGap = Math.min(minGap, r2.left - r1.right);
                        }
                      }
                      return minGap;
                    }"""
                )
                browser.close()
        except Exception as exc:
            if "Executable doesn't exist" in str(exc) or "browserType.launch" in str(exc):
                self.skipTest(f"Chromium binary unavailable: {exc}")
            raise

        self.assertEqual(compositing, [], f"Found backdrop-filter/mix-blend-mode inside preserve-3d: {compositing}")
        self.assertGreater(ctx_span_gap, 4.0, f"fetchup_motion caption words too close after V2 pop: gap={ctx_span_gap}")
        blocked_codes = {
            "safe_viewport_overflow_top",
            "safe_viewport_overflow_bottom",
            "safe_viewport_overflow_left",
            "safe_viewport_overflow_right",
            "clipped_text_vertical",
            "caption_word_overlap",
            "caption_concatenation_bug",
            "caption_contrast",
            "caption_covers_headline",
            "sibling_element_collision",
            "scene_crossfade_bleed",
        }
        regressions = [f for f in audit["failures"] if f.get("code") in blocked_codes]
        self.assertEqual(regressions, [], f"DOM_AUDIT_JS regressions: {regressions}")
        ctx_regressions = [f for f in ctx_audit["failures"] if f.get("code") in blocked_codes]
        self.assertEqual(ctx_regressions, [], f"fetchup_motion DOM_AUDIT_JS regressions: {ctx_regressions}")


    def test_dom_audit_js_detects_overlapping_cards_and_passes_clean_stack(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is required")

        clean_html = """
        <html data-theme-id="swiss_studio">
          <body style="margin:0;width:1080px;height:1920px;">
            <div id="watermark">FetchUp</div>
            <div id="scene1" class="scene" data-render-style="swiss_studio" style="position:absolute;inset:0;opacity:1;">
              <div style="position:absolute;top:260px;left:80px;width:820px;display: flex;flex-direction:column;gap:24px;">
                <div class="swiss-card" style="padding:28px;height:120px;">Card One</div>
                <div class="swiss-card" style="padding:28px;height:120px;">Card Two</div>
              </div>
            </div>
          </body>
        </html>
        """
        overlap_html = """
        <html data-theme-id="swiss_studio">
          <body style="margin:0;width:1080px;height:1920px;">
            <div id="watermark">FetchUp</div>
            <div id="scene1" class="scene" data-render-style="swiss_studio" style="position:absolute;inset:0;opacity:1;">
              <div style="position:absolute;top:260px;left:80px;width:820px;display: flex;flex-direction:column;">
                <div class="swiss-card" style="padding:28px;height:160px;">Card One</div>
                <div class="swiss-card" style="padding:28px;height:160px;margin-top:-60px;">Card Two</div>
              </div>
            </div>
          </body>
        </html>
        """
        opts = {
            "isFinalCp": False,
            "isOpeningCp": False,
            "isOpeningHeadCp": False,
            "isSports": False,
            "needsImg": False,
        }
        with sync_playwright() as pw:
            browser = _launch(pw)
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content(clean_html)
            clean_res = page.evaluate(DOM_AUDIT_JS, opts)
            page.set_content(overlap_html)
            overlap_res = page.evaluate(DOM_AUDIT_JS, opts)
            browser.close()

        self.assertFalse(
            any(f.get("code") == "sibling_element_collision" for f in clean_res["failures"]),
            clean_res["failures"],
        )
        self.assertTrue(
            any(f.get("code") == "sibling_element_collision" for f in overlap_res["failures"]),
            overlap_res["failures"],
        )


if __name__ == "__main__":
    unittest.main()
