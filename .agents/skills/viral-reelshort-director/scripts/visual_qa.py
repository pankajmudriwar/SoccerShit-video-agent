"""
Automated Playwright DOM & Bounding-Box Visual QA Verifier for Compiled HyperFrames Reels.
Scrubs `window.__timelines["main"]` to every scene midpoint (plus late step checkpoints),
verifies zero overlapping text/badges, zero clipped text, zero blank/zero-opacity frames,
and watermark presence, returning a structured JSON report and PNG verification frames.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional


def find_fallback_chromium() -> Optional[str]:
    """Locate cached Chromium / Chrome binary if Playwright's default browser isn't installed."""
    candidates: List[Path] = []
    env_exe = os.environ.get("CHROME_EXECUTABLE_PATH")
    if env_exe:
        candidates.append(Path(env_exe))

    home = Path.home()
    hf_chrome_dir = home / ".cache" / "hyperframes" / "chrome"
    if hf_chrome_dir.exists():
        for exe in hf_chrome_dir.rglob("chrome-headless-shell.exe"):
            candidates.append(exe)
        for exe in hf_chrome_dir.rglob("chrome.exe"):
            candidates.append(exe)
        for exe in hf_chrome_dir.rglob("chrome"):
            if exe.is_file():
                candidates.append(exe)

    win_paths = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]
    candidates.extend(win_paths)

    for c in candidates:
        if c.exists() and c.is_file():
            return str(c)
    return None


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def _start_static_server(root_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


DOM_AUDIT_JS = """
() => {
  const failures = [];
  const vw = 1080;
  const vh = 1920;

  // 1. Watermark check
  const wm = document.getElementById("watermark");
  if (!wm) {
    failures.push({ code: "missing_watermark", message: "#watermark element not found" });
  } else {
    const ws = getComputedStyle(wm);
    const wr = wm.getBoundingClientRect();
    if (parseFloat(ws.opacity) < 0.2 || wr.width === 0 || wr.right > vw || wr.top < 0) {
      failures.push({
        code: "invalid_watermark",
        message: `Watermark invisible or out-of-bounds: opacity=${ws.opacity}, rect=${JSON.stringify(wr)}`
      });
    }
  }

  // 2. Active scene non-blank / opacity check
  const scenes = Array.from(document.querySelectorAll(".scene"));
  const visibleScenes = scenes.filter((s) => {
    const cs = getComputedStyle(s);
    return cs.display !== "none" && parseFloat(cs.opacity) > 0.05;
  });

  if (visibleScenes.length === 0) {
    failures.push({ code: "blank_frame", message: "No visible .scene element at checkpoint" });
    return { activeSceneIds: [], failures };
  }
  if (visibleScenes.length > 1) {
    failures.push({
      code: "scene_crossfade_bleed",
      message: `Multiple scenes visible simultaneously: ${visibleScenes.map(s => s.id).join(", ")}`
    });
  }

  const activeSceneIds = visibleScenes.map((s) => s.id);

  // Caption container rect for collision checks
  const capEl = document.getElementById("captions-master-container");
  const capRect = capEl ? capEl.getBoundingClientRect() : null;

  for (const scene of visibleScenes) {
    const scStyle = getComputedStyle(scene);
    if (parseFloat(scStyle.opacity) < 0.85) {
      failures.push({
        code: "low_scene_opacity",
        selector: `#${scene.id}`,
        message: `Scene #${scene.id} opacity ${scStyle.opacity} < 0.85 at inspection point`
      });
    }

    // Helper: check leaf text/badge boxes inside structured containers for overlaps
    const overlapContainers = scene.querySelectorAll(
      ".card-header-row, .memo-footer-row, .ticker-row, .pr-card-row, .infra-item, .step-card, .triad-item, .terminal-header"
    );
    for (const container of overlapContainers) {
      const cStyle = getComputedStyle(container);
      if (cStyle.display === "none" || parseFloat(cStyle.opacity) < 0.05) continue;
      if (container.closest('[data-layout-ignore="true"]')) continue;

      const children = Array.from(container.children).filter((el) => {
        const st = getComputedStyle(el);
        return st.display !== "none" && parseFloat(st.opacity) > 0.05;
      });
      for (let i = 0; i < children.length; i++) {
        for (let j = i + 1; j < children.length; j++) {
          const r1 = children[i].getBoundingClientRect();
          const r2 = children[j].getBoundingClientRect();
          if (r1.width === 0 || r2.width === 0 || r1.height === 0 || r2.height === 0) continue;
          const ix = Math.max(0, Math.min(r1.right, r2.right) - Math.max(r1.left, r2.left));
          const iy = Math.max(0, Math.min(r1.bottom, r2.bottom) - Math.max(r1.top, r2.top));
          if (ix * iy > 4) {
            failures.push({
              code: "sibling_text_overlap",
              sceneId: scene.id,
              message: `Sibling elements overlap inside .${container.className}: "${children[i].innerText.trim().slice(0,25)}" vs "${children[j].innerText.trim().slice(0,25)}" (${Math.round(ix)}x${Math.round(iy)}px)`
            });
          }
        }
      }
    }

    // Non-ignored deck sibling collision check inside stacked containers (ensure badges don't get covered)
    const decks = scene.querySelectorAll(".pr-stack-container");
    for (const deck of decks) {
      const cards = Array.from(deck.querySelectorAll(".pr-card-row")).filter((c) => {
        const st = getComputedStyle(c);
        return st.display !== "none" && parseFloat(st.opacity) > 0.05;
      });
      for (let i = 0; i < cards.length; i++) {
        for (let j = i + 1; j < cards.length; j++) {
          const r1 = cards[i].getBoundingClientRect();
          const r2 = cards[j].getBoundingClientRect();
          const iy = Math.max(0, Math.min(r1.bottom, r2.bottom) - Math.max(r1.top, r2.top));
          if (iy > 6) {
            failures.push({
              code: "stacked_card_vertical_clip",
              sceneId: scene.id,
              message: `Stacked PR cards overlap vertically by ${Math.round(iy)}px (${cards[i].id} vs ${cards[j].id})`
            });
          }
        }
      }
    }

    // Text clipping & overflow checks + single-line pill enforcement
    const textEls = scene.querySelectorAll(
      ".headline-main, .sub-caption, .card-subtitle-left, .memo-stamp, .pr-title, .pr-sub, .pr-badge-red, .status-pill, .black-pill, .category-pill, .infra-title, .infra-sub, .step-title, .step-desc, .triad-item, .meter-val, .valuation-big-num, .stock-price"
    );
    for (const el of textEls) {
      const st = getComputedStyle(el);
      if (st.display === "none" || parseFloat(st.opacity) < 0.05) continue;
      if (el.closest('[data-layout-ignore="true"]')) continue;

      if (el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 2) {
        failures.push({
          code: "clipped_text_vertical",
          sceneId: scene.id,
          text: el.innerText.trim().slice(0, 40),
          message: `Vertical clipping on "${el.innerText.trim().slice(0, 40)}": scrollHeight=${el.scrollHeight} > clientHeight=${el.clientHeight}`
        });
      }
      if (el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2) {
        failures.push({
          code: "clipped_text_horizontal",
          sceneId: scene.id,
          text: el.innerText.trim().slice(0, 40),
          message: `Horizontal clipping on "${el.innerText.trim().slice(0, 40)}": scrollWidth=${el.scrollWidth} > clientWidth=${el.clientWidth}`
        });
      }

      // Enforce single-line on status pills via actual glyph line bands
      if (el.classList.contains("pr-badge-red") || el.classList.contains("memo-stamp") || el.classList.contains("status-pill")) {
        const fontSize = parseFloat(st.fontSize) || 16;
        const range = document.createRange();
        range.selectNodeContents(el);
        const lineRects = Array.from(range.getClientRects()).filter(r => r.width > 1 && r.height > 1);
        const distinctBands = [];
        for (const lr of lineRects) {
          if (!distinctBands.some(y => Math.abs(y - lr.top) < fontSize * 0.75)) {
            distinctBands.push(lr.top);
          }
        }
        if (distinctBands.length > 1) {
          failures.push({
            code: "badge_line_wrap",
            sceneId: scene.id,
            text: el.innerText.trim(),
            message: `Badge "${el.innerText.trim()}" wrapped onto ${distinctBands.length} lines`
          });
        }
      }
    }

    // Verify scene foreground cards don't invade active caption zone bottom area
    if (capRect) {
      const floatWrap = scene.querySelector(".hero-float-wrap");
      if (floatWrap) {
        const fwRect = floatWrap.getBoundingClientRect();
        if (fwRect.bottom > capRect.top - 10) {
          failures.push({
            code: "caption_zone_intrusion",
            sceneId: scene.id,
            message: `Hero content bottom (${Math.round(fwRect.bottom)}px) intrudes into caption safe zone (top=${Math.round(capRect.top)}px)`
          });
        }
      }
    }
  }

  return { activeSceneIds, failures };
}
"""


def run_visual_qa(
    html_path: Path,
    out_dir: Optional[Path] = None,
    storyboard_path: Optional[Path] = None,
) -> Dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed in this Python environment. Install with: pip install playwright"
        ) from exc

    html_path = html_path.resolve()
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    server, port = _start_static_server(html_path.parent)
    url = f"http://127.0.0.1:{port}/{html_path.name}"

    report: Dict[str, Any] = {
        "ok": True,
        "html": str(html_path),
        "total_checkpoints": 0,
        "checkpoints": [],
        "failures": [],
    }

    try:
        with sync_playwright() as p:
            launch_kwargs: Dict[str, Any] = {"headless": True}
            try:
                browser = p.chromium.launch(**launch_kwargs)
            except Exception:
                fallback = find_fallback_chromium()
                if not fallback:
                    raise
                launch_kwargs["executable_path"] = fallback
                browser = p.chromium.launch(**launch_kwargs)

            page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page.goto(url, wait_until="networkidle")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")

            # Extract embedded scene schedule from compiled HTML
            windows = page.evaluate("""
                () => {
                  const tag = document.getElementById("hf-scene-windows");
                  if (tag) return JSON.parse(tag.textContent);
                  const root = document.getElementById("root");
                  const dur = parseFloat(root?.getAttribute("data-duration") || "60");
                  const out = [];
                  for (let t = 2.0; t < dur - 1.0; t += 6.0) {
                    out.push({ id: "sample_" + Math.round(t), archetype: "unknown", start: t - 1, end: t + 1, inspect_times: [t] });
                  }
                  return out;
                }
            """)

            for w in windows:
                times = w.get("inspect_times") or [round((w["start"] + w["end"]) / 2.0, 2)]
                for t in times:
                    page.evaluate(
                        """
                        (t) => {
                          if (window.__timelines && window.__timelines["main"]) {
                            window.__timelines["main"].seek(t, false);
                          }
                        }
                        """,
                        t,
                    )
                    page.wait_for_timeout(40)
                    audit = page.evaluate(DOM_AUDIT_JS)

                    shot_path = None
                    if out_dir:
                        shot_name = f"qa_{w['id']}_{w['archetype']}_t{t:.2f}s.png"
                        shot_file = out_dir / shot_name
                        page.screenshot(path=str(shot_file))
                        shot_path = str(shot_file)

                    cp = {
                        "scene_id": w["id"],
                        "archetype": w["archetype"],
                        "time": t,
                        "active_scenes": audit["activeSceneIds"],
                        "failure_count": len(audit["failures"]),
                        "screenshot": shot_path,
                    }
                    report["checkpoints"].append(cp)
                    for fail in audit["failures"]:
                        fail_entry = {"time": t, "scene_id": w["id"], "archetype": w["archetype"], **fail}
                        report["failures"].append(fail_entry)

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    report["total_checkpoints"] = len(report["checkpoints"])
    report["ok"] = len(report["failures"]) == 0
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Playwright DOM + visual QA on HyperFrames composition.")
    parser.add_argument("--html", required=True, help="Path to compiled index.html")
    parser.add_argument("--storyboard", required=False, help="Optional storyboard.json path")
    parser.add_argument("--out-dir", required=False, default=".temp/qa_frames", help="Directory for QA screenshots")
    args = parser.parse_args()

    result = run_visual_qa(
        html_path=Path(args.html),
        out_dir=Path(args.out_dir) if args.out_dir else None,
        storyboard_path=Path(args.storyboard) if args.storyboard else None,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
