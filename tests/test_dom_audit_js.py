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


if __name__ == "__main__":
    unittest.main()
