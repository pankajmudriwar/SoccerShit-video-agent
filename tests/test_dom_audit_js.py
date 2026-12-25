"""DOM_AUDIT_JS must stay valid JavaScript and keep its word-boundary checks."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.visual_qa import DOM_AUDIT_JS, find_fallback_chromium


def _launch(playwright):
    try:
        return playwright.chromium.launch(headless=True, args=["--no-sandbox"])
    except Exception:
        exe = os.environ.get("CHROME_EXECUTABLE_PATH") or find_fallback_chromium()
        if not exe:
            for candidate in ("/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/local/bin/google-chrome"):
                if Path(candidate).exists():
                    exe = candidate
                    break
        if not exe:
            raise
        return playwright.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox"])


class DomAuditJsTests(unittest.TestCase):
    def test_dom_audit_js_has_no_backspace_characters(self):
        self.assertNotIn("\x08", DOM_AUDIT_JS)
        self.assertNotIn("\x01", DOM_AUDIT_JS)
        self.assertIn(r"\bUPDATE FIRST\b", DOM_AUDIT_JS)
        self.assertIn(r"\b(GB|TB|MB|TPS)\s+\1\b", DOM_AUDIT_JS)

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
            page.set_content(bad.replace('data-spoken="Do not update first. Back up the Immich library."',
                                         'data-spoken="Don\'t hit update on Immich v4 just yet. Back up first."'))
            misleading = page.evaluate(DOM_AUDIT_JS, opts)
            browser.close()

        self.assertFalse(any(f.get("code") == "misleading_opening_text" for f in good["failures"]), good["failures"])
        self.assertTrue(any(f.get("code") == "misleading_opening_text" for f in misleading["failures"]), misleading["failures"])


if __name__ == "__main__":
    unittest.main()
