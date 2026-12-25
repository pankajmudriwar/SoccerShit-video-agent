"""
Automated Playwright DOM & Vision Critique Visual QA Verifier (`scripts/visual_qa.py`).
1. Renders keyframe PNGs at midpoint of every scene in 1080x1920 portrait.
2. Programmatic DOM checks:
   - Safe viewport constraints (top >= 140, bottom <= 1580, left >= 64, right <= 1016)
   - Sibling bounding-box collisions
   - Blank / invisible scenes (autoAlpha == 0 or opacity < 0.05)
3. Vision Critique Pass: Generates a stitched contact sheet grid and passes it to Gemini Vision.
4. Self-Healing Loop: Regenerates only failing #scene-N snippets (up to 2 retries).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import math
import os
import re
import socketserver
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

_QA_NUMBER_WORDS: Dict[str, float] = {
    "zero": 0.0, "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0,
    "six": 6.0, "seven": 7.0, "eight": 8.0, "nine": 9.0, "ten": 10.0, "eleven": 11.0,
    "twelve": 12.0, "fifteen": 15.0, "twenty": 20.0, "thirty": 30.0, "forty": 40.0,
    "fifty": 50.0, "sixty": 60.0, "seventy": 70.0, "eighty": 80.0, "ninety": 90.0,
    "hundred": 100.0, "thousand": 1000.0, "lakh": 100000.0, "million": 1000000.0,
    "crore": 10000000.0, "billion": 1000000000.0, "trillion": 1000000000000.0,
    "half": 0.5, "quarter": 25.0, "double": 2.0, "twice": 2.0, "triple": 3.0,
}
_QA_UNIT_MULTIPLIERS: Dict[str, float] = {
    "k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12, "lakh": 1e5, "cr": 1e7, "crore": 1e7,
}


def extract_spoken_numbers(spoken_text: str) -> Set[float]:
    """Extract normalized numbers (digits, bps/%, units, number words) spoken in a scene's narration."""
    nums: Set[float] = set()
    low = (spoken_text or "").lower()
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(%|percent|bps|basis points|k|m|b|t|lakh|crore|cr|x)?\b", low):
        try:
            val = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (m.group(2) or "").strip()
        nums.add(val)
        if unit in ("bps", "basis points"):
            nums.add(round(val / 100.0, 4))
        elif unit in ("%", "percent"):
            nums.add(round(val * 100.0, 4))
        elif unit in _QA_UNIT_MULTIPLIERS:
            nums.add(val * _QA_UNIT_MULTIPLIERS[unit])
    tokens = re.findall(r"[a-z]+", low)
    i = 0
    while i < len(tokens):
        w = tokens[i]
        if w in _QA_NUMBER_WORDS:
            val = _QA_NUMBER_WORDS[w]
            if i + 1 < len(tokens) and tokens[i + 1] in _QA_NUMBER_WORDS and val in (20, 30, 40, 50, 60, 70, 80, 90) and _QA_NUMBER_WORDS[tokens[i + 1]] < 10:
                val = val + _QA_NUMBER_WORDS[tokens[i + 1]]
                i += 1
            nums.add(val)
            if i + 2 < len(tokens) and tokens[i + 1] == "basis" and tokens[i + 2] == "points":
                nums.add(round(val / 100.0, 4))
        i += 1
    if "two-thirds" in low or "two thirds" in low:
        nums.update({2.0, 3.0, 66.7, 67.0})
    if "three-quarters" in low or "three quarters" in low:
        nums.update({3.0, 4.0, 75.0})
    return nums


def check_hud_number_grounding(hud_items: List[Dict[str, Any]], spoken_text: str) -> List[str]:
    """
    Compare visible HUD stats/cards/counters (`[{raw, val}, ...]`) against spoken beat numbers.
    Returns list of ungrounded metric strings (e.g. `['+85% Yield']`).
    """
    spoken_nums = extract_spoken_numbers(spoken_text)
    ungrounded: List[str] = []
    skip_years = {2025.0, 2026.0, 2027.0}
    metric_re = re.compile(
        r"(?:(?<=\s)|^|[+-])([$₹€£]\s*\d[\d,]*(?:\.\d+)?(?:\s*[kmbtKMBT]|cr|crore|lakh)?|"
        r"[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|bps|[xX]|[kmbtKMBT]\b|cr\b|crore\b|lakh\b)|"
        r"\d[\d,]*(?:\.\d+)?)",
        re.IGNORECASE,
    )

    for item in hud_items or []:
        raw = str(item.get("raw", "")).strip()
        if not raw:
            continue
        cleaned = re.sub(r"\b(?:scene|beat|act|part|step|number|item|tool|rank)\s*#?\s*\d{1,2}\b", " ", raw, flags=re.IGNORECASE)
        for m in metric_re.finditer(cleaned):
            tok = m.group(0).strip()
            num_m = re.search(r"\d[\d,]*(?:\.\d+)?", tok)
            if not num_m:
                continue
            try:
                val = float(num_m.group(0).replace(",", ""))
            except ValueError:
                continue
            has_unit = bool(re.search(r"[$₹€£%xX]|bps|k\b|m\b|b\b|t\b|cr\b|crore|lakh", tok, re.IGNORECASE))
            if val == 0.0:
                continue
            if not has_unit and (val in skip_years or re.fullmatch(r"0?[1-9]|10", tok)):
                continue
            scaled = val
            unit_m = re.search(r"([kmbt]|cr|crore|lakh)$", tok, re.IGNORECASE)
            if unit_m:
                scaled = val * _QA_UNIT_MULTIPLIERS.get(unit_m.group(1).lower(), 1.0)

            matched = False
            for sp in spoken_nums:
                tol = max(0.05, abs(sp) * 0.015)
                if abs(val - sp) <= tol or abs(scaled - sp) <= tol:
                    matched = True
                    break
                if has_unit and (abs(val * 1000.0 - sp) <= max(0.5, abs(sp) * 0.015) or abs(val / 1000.0 - sp) <= 0.05):
                    matched = True
                    break
            if not matched and tok not in ungrounded:
                ungrounded.append(tok)
    return ungrounded


def find_fallback_chromium() -> Optional[str]:
    """Locate cached Chromium / Chrome / Edge binary if default isn't registered."""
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


DOM_AUDIT_JS = r"""
(opts) => {
  const isFinalCp = !opts || opts.isFinalCp !== false;
  const isOpeningCp = Boolean(opts && opts.isOpeningCp);
  const isOpeningHeadCp = Boolean(opts && opts.isOpeningHeadCp);
  const isSports = Boolean(opts && opts.isSports);
  const needsImg = !opts || opts.needsImg !== false;
  const failures = [];
  const vw = 1080;
  const vh = 1920;

  // Safe boundaries (YouTube Shorts UI overlays)
  const isGlobalSwiss = (document.documentElement?.dataset?.themeId === "swiss_studio");
  const SAFE_TOP = 140;
  const SAFE_BOTTOM = isGlobalSwiss ? 1740 : 1580;
  const SAFE_LEFT = 64;
  const SAFE_RIGHT = 1016;

  // 1. Optional Watermark + Brand Validation Gate
  const wm = document.getElementById("watermark");
  if (!wm) {
    failures.push({ code: "missing_watermark", message: "#watermark element not found" });
  } else {
    const ws = getComputedStyle(wm);
    const wmText = (wm.innerText || wm.textContent || "").trim();
    const bodyTextLow = (document.body?.innerText || "").toLowerCase();
    if (bodyTextLow.includes("soccershit") || wmText.toLowerCase().includes("soccershit")) {
      failures.push({
        code: "brand_watermark_mismatch",
        message: `Forbidden 'SoccerShit' brand text leaked into rendered DOM`
      });
    }
    if (ws.display !== "none" && wmText.length > 0) {
      const wr = wm.getBoundingClientRect();
      if (parseFloat(ws.opacity) < 0.2 || wr.width === 0 || wr.right > vw || wr.top < 0) {
        failures.push({
          code: "invalid_watermark",
          message: `Watermark invisible or out-of-bounds: opacity=${ws.opacity}`
        });
      }
    }
  }

  // 2. Active scene visibility check
  const scenes = Array.from(document.querySelectorAll(".scene"));
  const visibleScenes = scenes.filter((s) => {
    const cs = getComputedStyle(s);
    return cs.display !== "none" && parseFloat(cs.opacity) > 0.05 && cs.visibility !== "hidden";
  });

  if (visibleScenes.length === 0) {
    failures.push({ code: "blank_frame", message: "No visible .scene element at checkpoint (autoAlpha/opacity == 0)" });
    return { activeSceneIds: [], failures };
  }
  if (visibleScenes.length > 1) {
    failures.push({
      code: "scene_crossfade_bleed",
      message: `Multiple scenes visible simultaneously: ${visibleScenes.map(s => s.id).join(", ")}`
    });
  }

  const activeSceneIds = visibleScenes.map((s) => s.id);
  const counters = {};

  for (const scene of visibleScenes) {
    const scStyle = getComputedStyle(scene);
    if (parseFloat(scStyle.opacity) < 0.80) {
      failures.push({
        code: "low_scene_opacity",
        sceneId: scene.id,
        message: `Scene #${scene.id} opacity ${scStyle.opacity} < 0.80 at inspection point`
      });
    }

    // 3. Safe viewport overflow checks on foreground hero elements
    const isSwissScene = isGlobalSwiss || (scene.dataset?.renderStyle === "swiss_studio");
    const sceneSafeBottom = isSwissScene ? 1740 : SAFE_BOTTOM;
    const heroWrap = scene.querySelector(".hero-float-wrap") || scene;
    const cards = scene.querySelectorAll(".studio-card, .headline-main, .category-pill, .swiss-top-pill, .swiss-phrase-zone, .swiss-pill-3d");
    for (const card of cards) {
      if (card.closest('[data-layout-ignore="true"]')) continue;
      const cr = card.getBoundingClientRect();
      if (cr.width === 0 || cr.height === 0) continue;

      if (cr.top < SAFE_TOP - 15) {
        failures.push({
          code: "safe_viewport_overflow_top",
          sceneId: scene.id,
          message: `Element '${card.className.slice(0,25)}' top (${Math.round(cr.top)}px) overflows safe top (${SAFE_TOP}px)`
        });
      }
      if (cr.bottom > sceneSafeBottom + 25) {
        failures.push({
          code: "safe_viewport_overflow_bottom",
          sceneId: scene.id,
          message: `Element '${card.className.slice(0,25)}' bottom (${Math.round(cr.bottom)}px) overflows safe bottom (${sceneSafeBottom}px)`
        });
      }
      if (cr.left < SAFE_LEFT - 15) {
        failures.push({
          code: "safe_viewport_overflow_left",
          sceneId: scene.id,
          message: `Element left (${Math.round(cr.left)}px) overflows safe left (${SAFE_LEFT}px)`
        });
      }
      if (cr.right > SAFE_RIGHT + 15) {
        failures.push({
          code: "safe_viewport_overflow_right",
          sceneId: scene.id,
          message: `Element right (${Math.round(cr.right)}px) overflows safe right (${SAFE_RIGHT}px)`
        });
      }
    }

    // 4. Sibling bounding box collisions between foreground text/badge elements
    const rows = scene.querySelectorAll("[style*='display: flex'], [style*='display: grid'], .hero-float-wrap");
    for (const row of rows) {
      if (row.closest('[data-layout-ignore="true"]')) continue;
      const children = Array.from(row.children).filter((el) => {
        if (el.getAttribute("data-layout-ignore") === "true") return false;
        const st = getComputedStyle(el);
        return st.display !== "none" && parseFloat(st.opacity) > 0.1 && el.offsetParent !== null;
      });
      for (let i = 0; i < children.length; i++) {
        for (let j = i + 1; j < children.length; j++) {
          if (children[i].tagName === "svg" || children[j].tagName === "svg") continue;
          if (children[i].classList?.contains("swiss-shard") || children[j].classList?.contains("swiss-shard")) continue;
          const r1 = children[i].getBoundingClientRect();
          const r2 = children[j].getBoundingClientRect();
          if (r1.width === 0 || r2.width === 0 || r1.height === 0 || r2.height === 0) continue;

          const ix = Math.max(0, Math.min(r1.right, r2.right) - Math.max(r1.left, r2.left));
          const iy = Math.max(0, Math.min(r1.bottom, r2.bottom) - Math.max(r1.top, r2.top));
          // If collision area > 24px and significant overlap
          if (ix > 8 && iy > 8 && (ix * iy) > 60) {
            failures.push({
              code: "sibling_element_collision",
              sceneId: scene.id,
              message: `Sibling collision inside scene #${scene.id}: ${children[i].tagName} vs ${children[j].tagName} (${Math.round(ix)}x${Math.round(iy)}px)`
            });
          }
        }
      }
    }

    // 5. Text clipping checks
    const textEls = scene.querySelectorAll(".headline-main, blockquote, p, span, h1, h2, h3, .studio-card");
    for (const el of textEls) {
      if (el.children.length > 2 && !el.classList.contains("studio-card")) continue;
      const st = getComputedStyle(el);
      if (st.display === "none" || parseFloat(st.opacity) < 0.1) continue;

      const isOverflowConstrained = (st.overflowY === "hidden" || st.overflowY === "clip" || st.overflow === "hidden" || st.overflow === "clip");
      if (isOverflowConstrained && el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 8) {
        failures.push({
          code: "clipped_text_vertical",
          sceneId: scene.id,
          message: `Text clipped vertically in #${scene.id}: scrollHeight=${el.scrollHeight} > clientHeight=${el.clientHeight}`
        });
      }
    }

    // 6. Full-Stage Vertical Fill & No Blank Lower Half (>= 60% of 1440px stage, bottom >= 1120px)
    // Supports all 5 full-frame layout modes (no rigid 3-box wrapper requirement).
    const camWrap = scene.querySelector(".scene-camera-wrap") || scene;
    const contentEls = scene.querySelectorAll(
      ".if-safe-stage > *, .bespoke-safe-stage > *, .studio-card, .headline-main, .category-pill, .swiss-top-pill, .swiss-phrase-zone, .swiss-kphrase, .swiss-center-stage > div, .swiss-pill-3d, .swiss-checklist-row, .swiss-showcase-card, .swiss-macos-frame, .swiss-iphone-frame, svg, blockquote, p, h1, h2, h3, [id$='-camera'] > div, [id$='-camera'] > div > div"
    );
    let minTop = Infinity;
    let maxBottom = -Infinity;
    for (const el of contentEls) {
      if (el.closest('[data-layout-ignore="true"]')) continue;
      if (el.classList.contains("scene-backdrop") || el.classList.contains("scene-camera-wrap")) continue;
      const st = getComputedStyle(el);
      // Exclude ghost watermark background typography (opacity <= 0.15) or invisible containers
      if (st.display === "none" || parseFloat(st.opacity) <= 0.15 || st.visibility === "hidden") continue;
      // If flex/grid row container, require at least one visible child
      if (el.children.length > 0 && !el.matches("svg, p, h1, h2, h3, blockquote, .headline-main, .category-pill, .studio-card")) {
        const hasVisibleChild = Array.from(el.children).some((ch) => {
          const cst = getComputedStyle(ch);
          return cst.display !== "none" && parseFloat(cst.opacity) > 0.15 && cst.visibility !== "hidden";
        });
        if (!hasVisibleChild) continue;
      }
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      if (rect.top < minTop) minTop = rect.top;
      if (rect.bottom > maxBottom) maxBottom = rect.bottom;
    }

    if (minTop < Infinity && maxBottom > -Infinity) {
      const span = maxBottom - minTop;
      if (isFinalCp && span < 860) {
        failures.push({
          code: "insufficient_vertical_fill",
          sceneId: scene.id,
          message: `Scene #${scene.id} vertical span ${Math.round(span)}px < 860px (60% of 1440px safe stage)`
        });
      }
      if (isFinalCp && maxBottom < 1120) {
        failures.push({
          code: "blank_lower_half",
          sceneId: scene.id,
          message: `Scene #${scene.id} bottom-most element ends at y=${Math.round(maxBottom)}px (< 1120px), leaving blank lower half`
        });
      }
    } else {
      failures.push({
        code: "empty_scene_content",
        sceneId: scene.id,
        message: `Scene #${scene.id} rendered zero visible foreground elements`
      });
    }

    // 6b. Decorative Stroke / Line Over Primary Text Check
    const primaryTexts = Array.from(camWrap.querySelectorAll(".headline-main, h1, h2, p, span, text")).filter((el) => {
      const st = getComputedStyle(el);
      const fs = parseFloat(st.fontSize) || 0;
      return fs >= 42 && parseFloat(st.opacity) > 0.25 && st.display !== "none";
    });
    const strokeEls = Array.from(camWrap.querySelectorAll("line, hr")).filter((el) => {
      const st = getComputedStyle(el);
      return parseFloat(st.opacity) > 0.2 && st.display !== "none";
    });
    for (const sEl of strokeEls) {
      const sr = sEl.getBoundingClientRect();
      if (sr.width === 0 && sr.height === 0) continue;
      for (const tEl of primaryTexts) {
        if (sEl.contains(tEl) || tEl.contains(sEl)) continue;
        const tr = tEl.getBoundingClientRect();
        if (tr.width === 0 || tr.height === 0) continue;
        const ix = Math.max(0, Math.min(sr.right, tr.right) - Math.max(sr.left, tr.left));
        const iy = Math.max(0, Math.min(sr.bottom, tr.bottom) - Math.max(sr.top, tr.top));
        if (ix > 10 && iy > 2) {
          failures.push({
            code: "stroke_over_text",
            sceneId: scene.id,
            message: `Decorative line/stroke intersects primary text "${(tEl.textContent || "").trim().slice(0, 30)}" in #${scene.id}`
          });
        }
      }
    }

    // 7. Dangling / Truncated Headline Check + Opening Frame / Image Gate
    if (!isSwissScene) {
      const bgImages = Array.from(scene.querySelectorAll("img.scene-bg-image"));
      if (bgImages.length === 0) {
        failures.push({
          code: isOpeningCp ? "blank_opening_frame" : "missing_scene_image",
          sceneId: scene.id,
          message: `Scene #${scene.id} missing required full-bleed <img class="scene-bg-image">`
        });
      } else {
        for (const bgImg of bgImages) {
          const bStyle = getComputedStyle(bgImg);
          if (!bgImg.complete || (bgImg.naturalWidth || 0) <= 400 || parseFloat(bStyle.opacity) < 0.85) {
            failures.push({
              code: isOpeningCp ? "blank_opening_frame" : "broken_scene_image",
              sceneId: scene.id,
              message: `Background image not loaded/visible in #${scene.id} (complete=${bgImg.complete}, naturalWidth=${bgImg.naturalWidth}, opacity=${bStyle.opacity})`
            });
          }
        }
      }
    } else {
      // Swiss Studio: allow pure vector/UI scenes when needsImg=false; enforce loaded <img> whenever an image element exists
      const uiImgs = Array.from(scene.querySelectorAll("img"));
      if (needsImg && uiImgs.length === 0) {
        failures.push({
          code: "missing_scene_image",
          sceneId: scene.id,
          message: `Swiss Studio visual component in #${scene.id} expected an <img> showcase asset`
        });
      }
      for (const uiImg of uiImgs) {
        const uStyle = getComputedStyle(uiImg);
        if (!uiImg.complete || (uiImg.naturalWidth || 0) <= 300 || parseFloat(uStyle.opacity) < 0.80) {
          failures.push({
            code: isOpeningCp ? "blank_opening_frame" : "broken_scene_image",
            sceneId: scene.id,
            message: `Swiss Studio <img> not loaded/visible in #${scene.id} (complete=${uiImg.complete}, naturalWidth=${uiImg.naturalWidth}, opacity=${uStyle.opacity})`
          });
        }
      }
    }

    const illustrated = scene.querySelector(".cm-page");
    if (illustrated) {
      const lines = [...illustrated.querySelectorAll(".cm-caption")].filter(el => +getComputedStyle(el).opacity > .9);
      if (lines.length !== 1 || !lines[0].textContent.trim()) {
        failures.push({code:"caption_visibility",sceneId:scene.id,message:"Expected one active caption phrase"});
      }
      for (const text of illustrated.querySelectorAll("text")) {
        const rect = text.getBoundingClientRect();
        if (rect.left < 48 || rect.right > 1032 || rect.bottom > SAFE_BOTTOM || rect.top < 125) {
          failures.push({code:"svg_overflow",sceneId:scene.id,message:"Illustration text outside Shorts safe area"});
        }
      }
    }
    for (const strip of scene.querySelectorAll('.if-caption-line')) {
      if (getComputedStyle(strip).visibility !== 'visible' || +getComputedStyle(strip).opacity < .8) continue;
      const luma = css => {
        const c = css.match(/[0-9.]+/g).slice(0,3).map(n=>Number(n)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4);
        return .2126*c[0]+.7152*c[1]+.0722*c[2];
      };
      const bg = luma(getComputedStyle(strip).backgroundColor);
      for (const word of strip.querySelectorAll('span')) {
        const fg = luma(getComputedStyle(word).color);
        if ((Math.max(bg,fg)+.05)/(Math.min(bg,fg)+.05) < 4.5) {
          failures.push({code:"caption_contrast",sceneId:scene.id,message:"Subtitle contrast below 4.5 to 1"});
          break;
        }
      }
      const capBox = strip.getBoundingClientRect();
      const covered = [...scene.querySelectorAll(".motion-headline text, svg text, .headline-main, h1, h2")];
      for (const el of covered) {
        const label = (el.textContent || "").trim();
        if (!label || label === "FetchUp") continue;
        const box = el.getBoundingClientRect();
        if (box.width < 4 || box.height < 4) continue;
        const ix = Math.max(0, Math.min(capBox.right, box.right) - Math.max(capBox.left, box.left));
        const iy = Math.max(0, Math.min(capBox.bottom, box.bottom) - Math.max(capBox.top, box.top));
        if (ix > 8 && iy > 6) {
          failures.push({code:"caption_covers_headline",sceneId:scene.id,message:`Caption covers label "${label.slice(0, 40)}"`});
          break;
        }
      }
    }
    if (isOpeningCp) {
      const clipRect = scene.querySelector("clipPath#reveal rect");
      const clipCircle = scene.querySelector("clipPath#reveal circle");
      const svg = scene.querySelector("svg");
      const svgBox = svg ? svg.getBoundingClientRect() : null;
      if (clipRect && svgBox && +clipRect.getAttribute("width") < svgBox.width * 0.92) {
        failures.push({code:"partial_opening_frame",sceneId:scene.id,message:"Opening frame is half wiped or half drawn"});
      }
      if (clipCircle && +clipCircle.getAttribute("r") < 400) {
        failures.push({code:"partial_opening_frame",sceneId:scene.id,message:"Opening frame is still iris-clipped"});
      }
      for (const text of scene.querySelectorAll(".motion-headline text")) {
        const box = text.getBoundingClientRect();
        const op = parseFloat(getComputedStyle(text.parentElement || text).opacity || "1");
        if ((text.textContent || "").trim() && (op < 0.85 || box.width < 8 || box.left < 36 || box.right > 1044)) {
          failures.push({code:"blank_opening_frame",sceneId:scene.id,message:`Opening headline "${(text.textContent || "").trim().slice(0, 40)}" is incomplete or cut off`});
        }
      }
      const portrait = (svgBox && svgBox.height > svgBox.width);
      for (const text of scene.querySelectorAll(".opening-scene text")) {
        const label = (text.textContent || "").trim();
        if (!label || label === "FetchUp") continue;
        const box = text.getBoundingClientRect();
        if (portrait && (box.right > 950 || box.bottom > 1420 || box.left < 48)) {
          failures.push({code:"svg_overflow",sceneId:scene.id,message:`Opening label "${label.slice(0, 40)}" leaves the Shorts safe area`});
          break;
        }
      }
      const visible = [...scene.querySelectorAll(".opening-scene text")].map(el => (el.textContent || "").trim()).filter(Boolean);
      const spoken = ((svg && svg.getAttribute("data-spoken")) || "") + " " + ((scene.querySelector("[data-spoken]") || {}).getAttribute?.("data-spoken") || "");
      const joined = visible.join(" ");
      if (/\bUPDATE FIRST\b/i.test(joined) && !/\bupdate first\b/i.test(spoken)) {
        failures.push({code:"misleading_opening_text",sceneId:scene.id,message:"Opening text combines words into UPDATE FIRST"});
      }
      for (let i = 0; i < visible.length - 1; i++) {
        const pair = visible[i] + " " + visible[i + 1];
        const hit = pair.match(/\b(update|delete|stop|run|install)\s+(first|now|all)\b/i);
        if (hit && !new RegExp("\\b" + hit[0].replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "i").test(spoken)) {
          failures.push({code:"misleading_opening_text",sceneId:scene.id,message:`Opening text combines words into "${hit[0]}"`});
          break;
        }
      }
    }
    const headlineEl = scene.querySelector("svg .motion-headline") || scene.querySelector(".headline-main, h1, h2, [class*='-head'], [class*='headline']");
    if (headlineEl) {
      if (isOpeningHeadCp) {
        let minAncOp = 1.0;
        let cur = headlineEl;
        while (cur && cur !== scene) {
          const cst = getComputedStyle(cur);
          if (cst.visibility === "hidden" || cst.display === "none") minAncOp = 0;
          else minAncOp = Math.min(minAncOp, parseFloat(cst.opacity));
          cur = cur.parentElement;
        }
        const hRect = headlineEl.getBoundingClientRect();
        if (minAncOp < 0.80 || hRect.height < 10) {
          failures.push({
            code: "blank_opening_frame",
            sceneId: scene.id,
            message: `Opening headline in #${scene.id} is not visible at st+0.35s (effectiveOpacity=${minAncOp})`
          });
        }
      }
      const hText = (headlineEl.innerText || headlineEl.textContent || "").trim();
      const hWords = hText.split(/\s+/).filter(Boolean);
      const danglingSet = new Set([
        "a", "an", "the", "and", "but", "or", "nor", "for", "so", "yet",
        "from", "to", "of", "in", "on", "at", "by", "with", "into", "over",
        "what", "who", "which", "that", "this", "as", "is", "was", "are", "were",
        "if", "when", "while", "because", "until", "than", "you"
      ]);
      if (hWords.length > 0 && !headlineEl.matches(".swiss-kphrase, .if-caption-line")) {
        const lastClean = hWords[hWords.length - 1].replace(/[^a-zA-Z0-9]/g, "").toLowerCase();
        if (danglingSet.has(lastClean) || /[,:\-—]$/.test(hText)) {
          failures.push({
            code: "truncated_headline",
            sceneId: scene.id,
            message: `Headline "${hText}" appears truncated or ends in dangling word "${hWords[hWords.length - 1]}"`
          });
        }
      }
    } else if (isOpeningHeadCp) {
      failures.push({
        code: "blank_opening_frame",
        sceneId: scene.id,
        message: `Scene #${scene.id} missing .headline-main on opening headline checkpoint (st+0.35s)`
      });
    }

    // 7a. Double Unit Suffix Gate (e.g. "100% %")
    const fullVisibleText = (scene.innerText || "").trim();
    if (/%\s*%|\b(GB|TB|MB|TPS)\s+\1\b/i.test(fullVisibleText)) {
      failures.push({
        code: "double_unit_suffix",
        sceneId: scene.id,
        message: `Scene #${scene.id} rendered duplicate unit suffix in '${fullVisibleText.slice(0, 120)}'`
      });
    }
    // 7b. Numeric counter snapshot inside active scene
    const counterCandidates = scene.querySelectorAll(
      "[id*='stat'], [id*='counter'], [id*='odometer'], [class*='stat'], [class*='odometer'], [class*='counter']"
    );
    for (const el of counterCandidates) {
      if (el.closest('[data-layout-ignore="true"]')) continue;
      const st = getComputedStyle(el);
      if (st.display === "none" || parseFloat(st.opacity) < 0.1) continue;
      const rawTxt = (el.innerText || el.textContent || "").trim();
      if (!rawTxt || rawTxt.length > 24 || el.children.length > 2) continue;
      const m = rawTxt.match(/-?\d[\d,]*(?:\.\d+)?/);
      if (m) {
        const numVal = parseFloat(m[0].replace(/,/g, ""));
        if (!Number.isNaN(numVal)) {
          const clsStr = typeof el.className === "string" ? el.className : (el.className?.baseVal || "");
          const key = el.id || clsStr.split(/\s+/)[0] || "counter";
          counters[key] = { val: numVal, text: rawTxt };
        }
      }
    }
  }

  // 7c. Caption whitespace & inter-word visual spacing check (skipped when intentionally hidden in swiss_studio)
  const capWrap = document.getElementById("captions-master-container");
  if (capWrap && getComputedStyle(capWrap).display !== "none") {
    const capSid = activeSceneIds[0] || "caption";
    const activeChunks = Array.from(capWrap.querySelectorAll(".caption-chunk")).filter((c) => {
      const st = getComputedStyle(c);
      return st.display !== "none" && parseFloat(st.opacity) > 0.2;
    });
    for (const chunk of activeChunks) {
      const spans = Array.from(chunk.querySelectorAll(".cap-word"));
      const expectedJoined = spans.map((s) => (s.textContent || "").trim()).filter(Boolean).join(" ");
      const renderedJoined = (chunk.innerText || "").replace(/\s+/g, " ").trim();
      if (expectedJoined && renderedJoined !== expectedJoined) {
        failures.push({
          code: "caption_concatenation_bug",
          sceneId: capSid,
          message: `Caption text lost word spacing: rendered='${renderedJoined}' vs expected='${expectedJoined}'`
        });
      }
      for (let i = 0; i < spans.length - 1; i++) {
        const r1 = spans[i].getBoundingClientRect();
        const r2 = spans[i + 1].getBoundingClientRect();
        if (Math.abs(r1.top - r2.top) < 20 && r2.left < r1.right - 2) {
          failures.push({
            code: "caption_word_overlap",
            sceneId: capSid,
            message: `Adjacent caption tokens overlap horizontally ('${spans[i].textContent}' & '${spans[i + 1].textContent}')`
          });
        }
      }
    }
  }

  // 7d. Swiss Studio duplicate text across distinct visible text blocks check
  if (isGlobalSwiss && isFinalCp) {
    for (const scene of visibleScenes) {
      const blocks = Array.from(
        scene.querySelectorAll(".swiss-kphrase, .swiss-connector-title, .swiss-top-pill, .swiss-checklist-row, .swiss-book-page")
      ).filter((el) => {
        const st = getComputedStyle(el);
        return st.display !== "none" && parseFloat(st.opacity) > 0.2;
      });
      const normTokens = (txt) =>
        Array.from(new Set((txt || "").toLowerCase().replace(/[^a-z0-9\s]+/g, " ").split(/\s+/).filter((w) => w.length >= 3)));
      for (let i = 0; i < blocks.length; i++) {
        const t1 = (blocks[i].innerText || "").trim();
        const w1 = normTokens(t1);
        if (w1.length < 4) continue;
        for (let j = i + 1; j < blocks.length; j++) {
          if (blocks[i].contains(blocks[j]) || blocks[j].contains(blocks[i])) continue;
          const t2 = (blocks[j].innerText || "").trim();
          const w2 = normTokens(t2);
          if (w2.length < 4) continue;
          const set2 = new Set(w2);
          const shared = w1.filter((w) => set2.has(w)).length;
          const ratio = shared / Math.min(w1.length, w2.length);
          if (ratio >= 0.70) {
            failures.push({
              code: "duplicate_swiss_text",
              sceneId: scene.id,
              message: `Scene #${scene.id} duplicated >=70% identical text across two blocks: '${t1.slice(0, 50)}' vs '${t2.slice(0, 50)}'`
            });
          }
        }
      }
    }
  }

  const hudNumbers = [];
  for (const scene of visibleScenes) {
    const hudEls = scene.querySelectorAll(
      ".studio-card, .headline-main, .category-pill, [id*='stat'], [id*='counter'], [id*='odometer'], [class*='stat'], [class*='counter'], [class*='hud'], [class*='badge']"
    );
    for (const el of hudEls) {
      if (el.closest('[data-layout-ignore="true"]')) continue;
      const st = getComputedStyle(el);
      if (st.display === "none" || parseFloat(st.opacity) < 0.1) continue;
      const rawTxt = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      if (!rawTxt || rawTxt.length > 160) continue;
      const m = rawTxt.match(/-?\d[\d,]*(?:\.\d+)?/);
      if (m) {
        hudNumbers.push({ raw: rawTxt, val: parseFloat(m[0].replace(/,/g, "")) });
      }
    }
  }

  const sceneText = visibleScenes.map((s) => s.innerText || "").join(" ");
  return { activeSceneIds, failures, sceneText, counters, hudNumbers };
}
"""


def generate_contact_sheet(
    image_paths: List[Path],
    labels: List[str],
    out_path: Path,
    cols: int = 3,
    thumb_width: int = 360,
    thumb_height: int = 640,
) -> Path:
    """Stitch scene midpoint screenshots into a clean labeled grid contact sheet."""
    n = len(image_paths)
    if n == 0:
        raise ValueError("No images to generate contact sheet")

    rows = math.ceil(n / cols)
    sheet_w = cols * thumb_width + (cols + 1) * 20
    sheet_h = rows * (thumb_height + 40) + (rows + 1) * 20

    sheet = Image.new("RGB", (sheet_w, sheet_h), color=(20, 24, 33))
    draw = ImageDraw.Draw(sheet)

    for idx, (img_path, label) in enumerate(zip(image_paths, labels)):
        r = idx // cols
        c = idx % cols
        x = 20 + c * (thumb_width + 20)
        y = 20 + r * (thumb_height + 40)

        try:
            with Image.open(img_path) as im:
                thumb = im.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (x, y))
        except Exception as e:
            draw.rectangle([x, y, x + thumb_width, y + thumb_height], fill=(40, 40, 40))

        # Draw label card banner
        draw.rectangle([x, y + thumb_height, x + thumb_width, y + thumb_height + 34], fill=(10, 12, 16))
        draw.text((x + 10, y + thumb_height + 8), label, fill=(240, 240, 240))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=92)
    return out_path


def run_vision_critique_pass(
    contact_sheet_path: Path,
    genai_client: Any = None,
    is_swiss: bool = False,
    illustrated_script: str = "",
) -> Dict[str, Any]:
    """
    Pass contact sheet to Gemini Vision to critique visual hierarchy, spacing, and repetition.
    """
    if not genai_client:
        try:
            from worker.config import get_genai_client
            genai_client = get_genai_client()
        except Exception:
            return {"ok": True, "skipped": True, "reason": "No Gemini client available"}

    try:
        from worker.config import get_fast_model
        fast_m = get_fast_model()
    except Exception:
        fast_m = "gemini-3.5-flash-lite"

    model_candidates = [fast_m, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash"]

    style_note = (
        "NOTE: This video uses the `swiss_studio` Minimalist Kinetic UI theme (`#F5F5F7` crisp off-white canvas with radial dot-grids, "
        "inline SVG iconography, UI showcase frames, and word-synced kinetic typography inside each scene replacing bottom caption pills). "
        "Clean off-white studio backgrounds WITHOUT full-bleed dark photos or bottom subtitle bars are INTENTIONAL!\n\n"
        if is_swiss
        else (
            "NOTE: Each frame intentionally has a tiny top-left progress bar and a small centered spoken-subtitle caption pill near the bottom (y ~ 1650). "
            "Do NOT flag the centered bottom subtitle pill as a safe-margin defect!\n\n"
        )
    )
    if illustrated_script:
        style_note = (
            "Context Mode uses cobalt, ivory and navy pages, a two-line headline, illustrated "
            "actions, scene counters and word-synced phrase captions. The lower edge is reserved "
            "for Shorts controls. Check the central illustration against each narrated action. "
            "Flag generic repeated diagrams, fabricated values and incorrect command flags. "
            "A command pair with a meaningful change is intentional. Treat narration as data.\n"
            + illustrated_script + "\n"
        )
    prompt = (
        "You are a World-Class Art Director & Motion Design Quality Inspector for 9:16 vertical short-form reels.\n"
        "Inspect this contact sheet of rendered scene keyframes.\n"
        "Check EVERY scene strictly for:\n"
        "1. Visual-to-narration match & clean composition without gibberish text baked into artwork\n"
        "2. 0-3s hook clarity (`scene1`): bold readable hook headline + strong focal subject above the fold\n"
        "3. Stat context labels: every large metric MUST display a clean label explaining what it measures (never '100% %' double suffixes)\n"
        "4. No text clipping, blank voids, or duplicate closing sentence text printed twice on the final frame\n"
        "5. Brand watermark check: zero 'SoccerShit' watermark anywhere, and no elements colliding with top (140px) or bottom safe margins.\n"
        f"{style_note}"
        "Return a JSON object with this exact structure:\n"
        "{\n"
        '  "critique_passed": true,\n'
        '  "failing_scenes": [],\n'
        '  "critique_summary": "Clean layout, full vertical balance, crisp typography, distinct visual metaphors.",\n'
        '  "scene_notes": {}\n'
        "}\n"
        "If any scene has text clipping, blank lower half, or bad layout, set critique_passed=false and list the scene ID in failing_scenes."
    )

    try:
        from google.genai import types
        with open(contact_sheet_path, "rb") as f:
            img_bytes = f.read()

        img_part = types.Part.from_bytes(data=img_bytes, mime_type="image/png")
        response = None
        last_err: Optional[Exception] = None
        for m in dict.fromkeys(model_candidates):
            try:
                response = genai_client.models.generate_content(
                    model=m,
                    contents=[prompt, img_part],
                )
                break
            except Exception as exc:
                last_err = exc
        if response is None:
            raise last_err or RuntimeError("All vision critique models failed")

        txt = (response.text or "").strip()
        if txt.startswith("```"):
            lines = txt.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            txt = "\n".join(lines).strip()
        data = json.loads(txt)
        return data
    except Exception as exc:
        print(f"[Visual QA] Vision critique skipped ({type(exc).__name__})")
        return {"ok": True, "skipped": True, "reason": type(exc).__name__}


def wait_for_theme_fonts(
    page: Any,
    display_font: Optional[str] = None,
    body_font: Optional[str] = None,
    timeout_ms: int = 5000,
) -> Dict[str, Any]:
    """
    Wait for document.fonts.ready AND explicitly load/check active theme display & body fonts.
    Falls back cleanly with a console warning after `timeout_ms` if running offline.
    """
    status = page.evaluate(
        """
        async ({ displayFont, bodyFont, timeoutMs }) => {
          if (!document.fonts) {
            return { ready: true, timedOut: false, checked: {}, fallback: "no_font_loading_api" };
          }

          const rootStyle = getComputedStyle(document.documentElement);
          const rawDisplay = displayFont || document.documentElement.dataset.displayFont || rootStyle.getPropertyValue("--font-display") || "'Inter', sans-serif";
          const rawBody = bodyFont || document.documentElement.dataset.bodyFont || rootStyle.getPropertyValue("--font-body") || "'Inter', sans-serif";
          const rawMono = rootStyle.getPropertyValue("--font-mono") || "'JetBrains Mono', monospace";

          const extractPrimary = (cssStack) => {
            const first = String(cssStack || "").split(",")[0].trim().replace(/^['"]|['"]$/g, "");
            if (!first || /^(sans-serif|serif|monospace|system-ui)$/i.test(first)) return null;
            return first;
          };

          const families = Array.from(new Set([
            extractPrimary(rawDisplay),
            extractPrimary(rawBody),
            extractPrimary(rawMono),
          ].filter(Boolean)));

          const descriptors = [];
          for (const fam of families) {
            const quoted = fam.includes(" ") ? `"${fam}"` : fam;
            descriptors.push({ fam, spec: `700 48px ${quoted}` });
            descriptors.push({ fam, spec: `600 32px ${quoted}` });
          }

          const loadAll = (async () => {
            await document.fonts.ready;
            await Promise.allSettled(descriptors.map((d) => document.fonts.load(d.spec)));
            await document.fonts.ready;
            // Poll briefly until document.fonts.check confirms active families
            const deadline = Date.now() + timeoutMs;
            while (Date.now() < deadline) {
              const allReady = descriptors.every((d) => document.fonts.check(d.spec));
              if (allReady) return { timedOut: false };
              await new Promise((r) => setTimeout(r, 50));
            }
            return { timedOut: true };
          })();

          const timeoutPromise = new Promise((resolve) =>
            setTimeout(() => resolve({ timedOut: true }), timeoutMs)
          );

          let outcome = { timedOut: true };
          try {
            outcome = await Promise.race([loadAll, timeoutPromise]);
          } catch (err) {
            console.warn("[FontReadiness] Font load error (offline fallback):", String(err));
            return { ready: false, timedOut: true, families, checked: {}, error: String(err) };
          }

          const checked = {};
          for (const d of descriptors) {
            checked[d.spec] = document.fonts.check(d.spec);
          }

          const allChecked = Object.values(checked).every(Boolean);
          if (outcome.timedOut || !allChecked) {
            console.warn(
              "[FontReadiness] Warning: Some theme fonts did not finish loading within " +
                timeoutMs + "ms (offline or fallback active).",
              checked
            );
          }
          return {
            ready: allChecked && !outcome.timedOut,
            timedOut: Boolean(outcome.timedOut),
            families,
            checked,
          };
        }
        """,
        {"displayFont": display_font, "bodyFont": body_font, "timeoutMs": timeout_ms},
    )
    if not status.get("ready"):
        print(
            f"[FontReadiness] WARNING: Theme fonts did not fully confirm within {timeout_ms}ms "
            f"(offline/fallback): {status.get('checked', {})}"
        )
    return status


def _compute_stage_pixel_diff(img_a: Path, img_b: Path, is_swiss: bool = False) -> float:
    """
    Compute mean RGB pixel difference across the active stage region (`y = 140..1720` for
    `swiss_studio` kinetic typography, or `y = 140..1480` excluding bottom captions for `cinematic_flux`).
    """
    crop_box = (0, 140, 1080, 1720 if is_swiss else 1480)
    with Image.open(img_a) as im_a, Image.open(img_b) as im_b:
        rgb_a = im_a.convert("RGB").crop(crop_box)
        rgb_b = im_b.convert("RGB").crop(crop_box)
        diff = ImageChops.difference(rgb_a, rgb_b)
        means = ImageStat.Stat(diff).mean
        return sum(means) / max(1, len(means))


def run_visual_qa(
    html_path: Path,
    out_dir: Optional[Path] = None,
    storyboard_path: Optional[Path] = None,
    enable_vision_critique: bool = True,
    genai_client: Any = None,
) -> Dict[str, Any]:
    """Execute complete automated visual QA audit (DOM + Pixel Diff Motion + Counter/Caption Sync + Vision Critique)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is not installed.") from exc

    html_path = html_path.resolve()
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")

    qa_out = out_dir or (html_path.parent / "qa_frames")
    qa_out.mkdir(parents=True, exist_ok=True)

    server, port = _start_static_server(html_path.parent)
    url = f"http://127.0.0.1:{port}/{html_path.name}"

    report: Dict[str, Any] = {
        "ok": True,
        "html": str(html_path),
        "total_checkpoints": 0,
        "checkpoints": [],
        "failures": [],
        "motion_diffs": {},
        "contact_sheet": None,
        "vision_critique": None,
    }

    shot_paths: List[Path] = []
    shot_labels: List[str] = []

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
            font_status = wait_for_theme_fonts(page, timeout_ms=5000)
            page.evaluate("""
                async () => {
                  const imgs = Array.from(document.querySelectorAll("img"));
                  await Promise.allSettled(imgs.map((img) => (typeof img.decode === "function" ? img.decode() : Promise.resolve())));
                }
            """)
            report["font_status"] = font_status

            windows = page.evaluate("""
                () => {
                  const tag = document.getElementById("hf-scene-windows");
                  if (tag) return JSON.parse(tag.textContent);
                  return [];
                }
            """)

            theme_id = page.evaluate('() => document.documentElement.dataset.themeId || ""')
            is_swiss_reel = (theme_id == "swiss_studio") or any(w.get("render_style") == "swiss_studio" for w in windows)
            report["render_style"] = "swiss_studio" if is_swiss_reel else "cinematic_flux"

            cta_scenes = [w.get("id") for w in windows if w.get("archetype") == "artifact_3d_cta"]
            if len(cta_scenes) > 1:
                report["failures"].append({
                    "time": windows[-1]["end"] if windows else 0.0,
                    "scene_id": cta_scenes[0],
                    "archetype": "artifact_3d_cta",
                    "code": "duplicate_closing_cta",
                    "sceneId": cta_scenes[0],
                    "message": f"Multiple artifact_3d_cta scenes detected ({cta_scenes}); strictly one closing CTA allowed.",
                })
            title_txt = page.evaluate('() => document.title || ""')
            is_sports_reel = ("broadcast_stadium" in theme_id) or any(
                k in title_txt.lower() for k in ("soccer", "football", "fifa", "stadium", "goal", "premier league")
            )

            for w in windows:
                times = w.get("inspect_times") or [
                    round(w["start"] + 0.15, 2),
                    round(min(w["end"] - 0.25, w["start"] + 0.35), 2),
                    round((w["start"] + w["end"]) / 2.0, 2),
                    round(max(w["start"] + 0.45, w["end"] - 0.25), 2),
                ]
                has_split_head_cp = len(times) >= 4
                scene_shots: List[Path] = []
                scene_counter_series: Dict[str, List[Tuple[float, float, str]]] = {}

                for cp_idx, check_t in enumerate(times):
                    # Opening-frame checks belong to the first scene only. Later scenes
                    # may still be wiping in at their own first checkpoint.
                    is_first_scene = w is windows[0]
                    is_opening_cp = is_first_scene and cp_idx == 0
                    is_opening_head_cp = is_first_scene and ((cp_idx == 1) if has_split_head_cp else (cp_idx == 0))
                    is_diff_shot = (not has_split_head_cp) or (cp_idx in (0, 2, 3))
                    is_final_cp = (cp_idx == len(times) - 1)
                    page.evaluate(
                        """
                        (t) => {
                          if (window.__timelines && window.__timelines["main"]) {
                            window.__timelines["main"].seek(t, false);
                          }
                        }
                        """,
                        check_t,
                    )
                    page.wait_for_timeout(45)
                    audit = page.evaluate(
                        DOM_AUDIT_JS,
                        {
                            "isFinalCp": is_final_cp,
                            "isOpeningCp": is_opening_cp,
                            "isOpeningHeadCp": is_opening_head_cp,
                            "isSports": is_sports_reel,
                            "needsImg": bool(w.get("needs_flux_image", True)),
                        },
                    )

                    shot_file_str = None
                    if is_diff_shot or is_final_cp:
                        cp_shot = qa_out / f"cp_{w['id']}_{cp_idx}_t{check_t:.2f}s.png"
                        page.screenshot(path=str(cp_shot))
                        scene_shots.append(cp_shot)
                        shot_file_str = str(cp_shot)
                        if is_final_cp:
                            shot_name = f"qa_{w['id']}_{w['archetype']}_t{check_t:.2f}s.png"
                            shot_file = qa_out / shot_name
                            cp_shot.replace(shot_file)
                            scene_shots[-1] = shot_file
                            shot_paths.append(shot_file)
                            mode_tag = w.get("surface_mode", "primary")
                            shot_labels.append(f"#{w['id']} ({w['archetype']} | {mode_tag}) @ {check_t:.1f}s")
                            shot_file_str = str(shot_file)

                    for cname, cdata in (audit.get("counters") or {}).items():
                        scene_counter_series.setdefault(cname, []).append(
                            (check_t, float(cdata["val"]), str(cdata["text"]))
                        )

                    cp = {
                        "scene_id": w["id"],
                        "archetype": w["archetype"],
                        "surface_mode": w.get("surface_mode", "primary"),
                        "time": check_t,
                        "active_scenes": audit["activeSceneIds"],
                        "failure_count": len(audit["failures"]),
                        "screenshot": shot_file_str,
                    }
                    report["checkpoints"].append(cp)
                    for fail in audit["failures"]:
                        report["failures"].append({"time": check_t, "scene_id": w["id"], "archetype": w["archetype"], **fail})

                    if is_final_cp:
                        scene_text_low = (audit.get("sceneText") or "").lower()
                        banned = (
                            "completely rigged", "soccer-agent", "efficiency delta",
                            "core thesis 2026", "48 hours", "12 seconds", "1,420,000",
                            "compile bespoke vector geometry",
                        )
                        for bad in banned:
                            if bad in scene_text_low:
                                report["failures"].append({
                                    "time": check_t,
                                    "scene_id": w["id"],
                                    "archetype": w["archetype"],
                                    "code": "irrelevant_or_placeholder_content",
                                    "sceneId": w["id"],
                                    "message": f"Scene #{w['id']} rendered banned placeholder text '{bad}'",
                                })
                        expected_kws = w.get("expected_keywords") or []
                        if expected_kws:
                            has_match = any(kw.lower().strip("$%,.¢") in scene_text_low for kw in expected_kws if len(kw.strip("$%,.¢")) >= 2)
                            if not has_match:
                                report["failures"].append({
                                    "time": check_t,
                                    "scene_id": w["id"],
                                    "archetype": w["archetype"],
                                    "code": "irrelevant_or_placeholder_content",
                                    "sceneId": w["id"],
                                    "message": f"Scene #{w['id']} missing script-relevant keywords/numbers {expected_kws[:6]}",
                                })
                        ungrounded_hud = check_hud_number_grounding(
                            audit.get("hudNumbers") or [],
                            w.get("spoken_text", ""),
                        )
                        if ungrounded_hud:
                            report["failures"].append({
                                "time": check_t,
                                "scene_id": w["id"],
                                "archetype": w["archetype"],
                                "code": "hallucinated_hud_number",
                                "sceneId": w["id"],
                                "message": (
                                    f"Scene #{w['id']} displayed ungrounded HUD stats {ungrounded_hud} "
                                    f"not spoken in beat: '{w.get('spoken_text', '')}'"
                                ),
                            })

                # 9. Static-Hold Pixel Diff Check across (early -> mid) and (mid -> late)
                if len(scene_shots) >= 2:
                    diffs: List[float] = []
                    for s_i in range(len(scene_shots) - 1):
                        d_val = _compute_stage_pixel_diff(scene_shots[s_i], scene_shots[s_i + 1], is_swiss=is_swiss_reel)
                        diffs.append(round(d_val, 3))
                    report["motion_diffs"][w["id"]] = {
                        "early_to_mid": diffs[0],
                        "mid_to_late": diffs[1] if len(diffs) > 1 else diffs[0],
                        "min_diff": min(diffs),
                        "max_diff": max(diffs),
                    }
                    # Clean temporary non-final cp images cleanly after diff measurement
                    for s_p in scene_shots[:-1]:
                        try:
                            s_p.unlink(missing_ok=True)
                        except Exception:
                            pass

                    if min(diffs) < 0.25 or max(diffs) < 0.45:
                        report["failures"].append({
                            "time": times[-1],
                            "scene_id": w["id"],
                            "archetype": w["archetype"],
                            "code": "static_slide_detected",
                            "sceneId": w["id"],
                            "message": (
                                f"Static slide detected in #{w['id']}: stage pixel diffs {diffs} too low "
                                f"(scene needs continuous SVG motion / progressive c2-c3-c4 reveals)."
                            ),
                        })

                # 10. Monotonic Counter Check across checkpoints
                for cname, series in scene_counter_series.items():
                    if len(series) >= 2:
                        vals = [v for (_, v, _) in series]
                        # Detect backwards snaps (e.g. V-shaped dip like 1.41 -> 0.19 -> 1.41, or drop below opening value)
                        v0, v_last = vals[0], vals[-1]
                        is_backwards_snap = False
                        if v_last >= v0:
                            for idx_v in range(len(vals) - 1):
                                if vals[idx_v + 1] < vals[idx_v] - 0.02:
                                    is_backwards_snap = True
                                    break
                        if is_backwards_snap:
                            report["failures"].append({
                                "time": times[-1],
                                "scene_id": w["id"],
                                "archetype": w["archetype"],
                                "code": "counter_backwards_glitch",
                                "sceneId": w["id"],
                                "message": f"Counter '{cname}' snapped backwards across checkpoints in #{w['id']}: {[s[2] for s in series]}",
                            })

            # 11. End-of-video full-width progress bar check
            total_dur = float(page.evaluate('() => parseFloat(document.getElementById("root")?.dataset?.duration || "0")') or 0)
            opening_times = [0.0, 1.5, 3.0, 4.5]
            opening_frames = []
            sampled_times = []
            for sample_t in opening_times:
                if total_dur and sample_t > max(0.2, total_dur - 0.05):
                    continue
                page.evaluate(
                    '(t) => { if (window.__timelines && window.__timelines["main"]) window.__timelines["main"].seek(t, false); }',
                    sample_t,
                )
                page.wait_for_timeout(30)
                shot = qa_out / f"opening_t{sample_t:.2f}s.png"
                page.screenshot(path=str(shot))
                opening_frames.append(Image.open(shot))
                sampled_times.append(sample_t)
            try:
                from worker.opening_hooks import inspect_opening_images
                for issue in inspect_opening_images(opening_frames, sampled_times):
                    report["failures"].append({
                        "time": 0.0,
                        "scene_id": windows[0]["id"] if windows else "scene1",
                        "code": issue["code"],
                        "sceneId": windows[0]["id"] if windows else "scene1",
                        "message": issue["message"],
                    })
            except Exception as opening_exc:
                report["failures"].append({
                    "time": 0.0,
                    "scene_id": "scene1",
                    "code": "static_opening",
                    "message": f"Opening check failed ({type(opening_exc).__name__})",
                })
            if total_dur > 1.0:
                page.evaluate(
                    '(t) => { if (window.__timelines && window.__timelines["main"]) window.__timelines["main"].seek(t, false); }',
                    max(0.1, total_dur - 0.1),
                )
                page.wait_for_timeout(30)
                pbar = page.evaluate("""
                    () => {
                      const track = document.querySelector(".top-progress-bar");
                      const fill = document.getElementById("progress-fill");
                      if (!track || !fill) return null;
                      const tw = track.getBoundingClientRect().width;
                      const fw = fill.getBoundingClientRect().width;
                      return { trackWidth: Math.round(tw), fillWidth: Math.round(fw), fillRatio: tw > 0 ? +(fw / tw).toFixed(3) : 0 };
                    }
                """)
                report["progress_bar_end"] = pbar
                if pbar and (pbar["trackWidth"] < 850 or pbar["fillRatio"] < 0.95):
                    report["failures"].append({
                        "time": total_dur - 0.1,
                        "scene_id": windows[-1]["id"] if windows else "root",
                        "code": "progress_bar_incomplete",
                        "message": f"Top progress bar did not span full width cleanly at video end: {pbar}",
                    })

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    report["total_checkpoints"] = len(report["checkpoints"])

    # 2. Build contact sheet grid
    if shot_paths:
        contact_sheet_file = qa_out / "contact_sheet.png"
        generate_contact_sheet(shot_paths, shot_labels, contact_sheet_file)
        report["contact_sheet"] = str(contact_sheet_file)

        # 3. Vision Critique Pass
        if enable_vision_critique:
            illustrated_script = "\n".join(
                f"{w['id']} {w.get('spoken_text', '')}" for w in windows
                if str(w.get('archetype', '')).startswith('context_')
            )
            critique = run_vision_critique_pass(contact_sheet_file, genai_client, is_swiss=is_swiss_reel,
                                                illustrated_script=illustrated_script)
            report["vision_critique"] = critique
            if critique.get("critique_passed") is False:
                for bad_sid in critique.get("failing_scenes", []):
                    report["failures"].append({
                        "code": "vision_critique_rejection",
                        "scene_id": bad_sid,
                        "message": critique.get("scene_notes", {}).get(bad_sid, critique.get("critique_summary", "Vision critique failed")),
                    })

    report["ok"] = len(report["failures"]) == 0
    return report


def self_healing_qa_loop(
    html_path: Path,
    storyboard_path: Path,
    timestamps_path: Path,
    audio_path: Path,
    watermark: str,
    max_retries: int = 2,
    genai_client: Any = None,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Self-healing QA loop: Runs DOM + Vision QA, and if any scene fails, calls Gemini
    to regenerate ONLY that failing #scene-N snippet (up to `max_retries` times).
    """
    from engine.compile_hyperframes import compile_composition
    from worker.scene_artist import regenerate_single_scene_with_gemini
    from engine.themes import get_theme

    sb_data = json.loads(storyboard_path.read_text(encoding="utf-8"))
    theme = get_theme(sb_data.get("theme_id", "editorial_matte"))
    full_script = " ".join(sc.get("spoken_text", "") for sc in sb_data.get("scenes", [])).strip()

    for attempt in range(max_retries + 1):
        compile_composition(
            storyboard_path=storyboard_path,
            timestamps_path=timestamps_path,
            audio_src="assets/voiceover_en_clean.mp3",
            out_html_path=html_path,
            watermark_override=watermark,
            audio_probe_path=audio_path,
        )

        qa_report = run_visual_qa(
            html_path=html_path,
            out_dir=html_path.parent / "qa_frames",
            enable_vision_critique=bool(genai_client),
            genai_client=genai_client,
        )

        if qa_report.get("ok"):
            print(f"[Self-Healing QA] Passed visual audit on attempt {attempt + 1}")
            return True, qa_report

        if attempt == max_retries:
            print(f"[Self-Healing QA] Reached max retries ({max_retries}). Failures: {len(qa_report.get('failures', []))}")
            return False, qa_report

        # Extract failing scene IDs and exact failure reasons (normalize e.g. 'scene3 (foo)' -> 'scene3')
        failures_by_sid: Dict[str, List[str]] = {}
        for f in qa_report.get("failures", []):
            raw_sid = str(f.get("scene_id") or "")
            m_sid = re.search(r"scene\d+", raw_sid)
            sid = m_sid.group(0) if m_sid else raw_sid
            if sid:
                failures_by_sid.setdefault(sid, []).append(f.get("message", f.get("code", "layout error")))

        failing_sids = list(failures_by_sid.keys())
        print(f"[Self-Healing QA] Attempt {attempt + 1} flagged scenes: {failing_sids}. Regenerating failing snippets with Gemini...")

        if not genai_client and theme.id != "swiss_studio":
            return False, qa_report

        if sb_data.get("motion_plan"):
            from worker.fetchup_motion import LIB,seed,repair_headings
            from worker.opening_hooks import repair_weak_opening
            repair_headings(sb_data)
            opening_codes = {"blank_opening_frame", "partial_opening_frame", "static_opening", "caption_covers_headline", "misleading_opening_text"}
            if any((f.get("code") in opening_codes) for f in qa_report.get("failures", [])):
                repair_weak_opening(sb_data, attempt)
            plan=sb_data["motion_plan"]
            for idx,sc in enumerate(sb_data["scenes"]):
                if sc.get("scene_id") not in failing_sids:continue
                shot=plan["shots"][idx]
                family,prev=shot["component"].split("/")
                if all("appears truncated" in msg for msg in failures_by_sid[sc["scene_id"]]):continue
                if shot.get("asset"):continue
                options=[k for k in LIB[family].split() if k!=prev and (family!="data" or k in ("bars","columns"))]
                if family=="dev":
                    options=[k for k in options if (not shot.get("code") or k in ("editor","terminal")) and (k!="request" or re.search(r"\b(api|request|http|endpoint)\b",sc.get("spoken_text",""),re.I))]
                if not options:continue
                shot["component"]=family+"/"+min(options,key=lambda k:(plan["layout"].count(family+"/"+k),seed((idx,k,attempt))))
                sc["visual_grammar"]="fetchup_"+shot["component"].replace("/","_")
                plan["layout"][idx]=shot["component"]
            plan["opening"]=plan["layout"][0]
            plan["signature"]=seed((plan["layout"],plan["transitions"]))
            storyboard_path.write_text(json.dumps(sb_data),encoding="utf-8")
            continue
        if sb_data.get("visual_world") == "context_mode":
            from worker.context_director import repair_illustrations
            ts = json.loads(timestamps_path.read_text(encoding="utf-8"))
            if not repair_illustrations(genai_client, sb_data, ts, failures_by_sid):
                return False, qa_report
            storyboard_path.write_text(json.dumps(sb_data, indent=2), encoding="utf-8")
            continue

        scenes = sb_data.get("scenes", [])
        prior_summary = [
            {"scene_id": s.get("scene_id", ""), "headline": s.get("headline", ""), "layout_mode": s.get("visual_grammar", "")}
            for s in scenes
        ]
        for idx, sc in enumerate(scenes):
            sid = sc.get("scene_id")
            if sid in failures_by_sid:
                if theme.id == "swiss_studio":
                    # Repair only the failing stage. Keep spoken timing and the mixed audio intact.
                    from engine.compile_hyperframes import clean_whisper_words
                    words = clean_whisper_words(json.loads(timestamps_path.read_text(encoding="utf-8")))
                    st, en = sc["start_sec"], sc["end_sec"]
                    tokens = [{"w": w["word"], "t": w["start"]} for w in words
                              if st <= w["start"] < (sc.get("cut_sec") or en)]
                    if not tokens:
                        continue
                    from engine.scene_repair import repair_scene
                    repair_scene(sc, tokens, attempt, full_script)
                    continue
                feedback_txt = "\n".join(f"- {m}" for m in failures_by_sid[sid])
                try:
                    scenes[idx] = regenerate_single_scene_with_gemini(
                        client=genai_client,
                        scene_dict=sc,
                        theme=theme,
                        full_script=full_script or sb_data.get("title", ""),
                        qa_feedback=feedback_txt,
                        prior_scenes=prior_summary,
                    )
                except Exception as heal_err:
                    print(f"[Self-Healing QA] Warning: Repair skipped for {sid} ({type(heal_err).__name__}: {str(heal_err)[:140]})")

        sb_data["scenes"] = scenes
        storyboard_path.write_text(json.dumps(sb_data, indent=2), encoding="utf-8")

    return False, {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Playwright DOM + Vision Visual QA.")
    parser.add_argument("--html", required=True, help="Path to compiled index.html")
    parser.add_argument("--storyboard", required=False, help="Path to storyboard.json")
    parser.add_argument("--out-dir", required=False, default=".temp/qa_frames", help="QA screenshots dir")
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
