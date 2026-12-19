"""
Founder-Wise Widescreen 1280x720 Thumbnail Generator (`worker/longform_thumbnail.py`).
Completely isolated from 9:16 Shorts (`thumbnail_designer.py`).
Renders a warm ivory (#F5F1E8) editorial thumbnail in Playwright with massive metric,
terracotta-circled keyword, dark category badge, tilted showcase card, and tool squircle.
"""

from __future__ import annotations

import html as _html
from pathlib import Path
from typing import Any, Dict, Optional

from playwright.sync_api import sync_playwright


def build_longform_thumbnail_html(
    metric_text: str,
    circled_word: str,
    category_badge: str = "ARCHITECTURE",
    tool_name: str = "Local Stack",
    card_subtitle: str = "Complete Benchmark & Setup",
) -> str:
    safe_metric = _html.escape((metric_text or "$600 → $0")[:24])
    safe_word = _html.escape((circled_word or "REPLACED")[:18].upper())
    safe_cat = _html.escape((category_badge or "ARCHITECTURE")[:22].upper())
    safe_tool = _html.escape((tool_name or "Local Stack")[:24])
    safe_sub = _html.escape((card_subtitle or "Complete Benchmark & Setup")[:48])
    initial = _html.escape((tool_name or "A").strip()[:1].upper())

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1280, height=720, initial-scale=1.0" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1280px;
      height: 720px;
      overflow: hidden;
      background: #F5F1E8;
      color: #111827;
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .canvas {{
      position: relative;
      width: 1280px;
      height: 720px;
      padding: 58px 64px;
      display: grid;
      grid-template-columns: 1.12fr 0.88fr;
      gap: 40px;
      align-items: center;
      background-image: radial-gradient(rgba(17, 24, 39, 0.06) 1.5px, transparent 1.5px);
      background-size: 22px 22px;
    }}
    .left {{
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 28px;
    }}
    .cat-badge {{
      background: #111827;
      color: #F9FAFB;
      font-size: 20px;
      font-weight: 800;
      letter-spacing: 0.1em;
      padding: 10px 22px;
      border-radius: 999px;
    }}
    .metric {{
      font-size: 98px;
      font-weight: 900;
      line-height: 0.98;
      letter-spacing: -0.04em;
      color: #0F172A;
    }}
    .circled-wrap {{
      position: relative;
      display: inline-block;
      padding: 10px 26px;
    }}
    .circled-word {{
      font-size: 74px;
      font-weight: 900;
      letter-spacing: -0.03em;
      color: #9A3412;
      position: relative;
      z-index: 2;
    }}
    .circled-ring {{
      position: absolute;
      inset: -4px -10px;
      border: 6px solid #C2410C;
      border-radius: 999px;
      transform: rotate(-1.8deg);
      z-index: 1;
    }}
    .right {{
      position: relative;
      display: flex;
      justify-content: center;
      align-items: center;
    }}
    .showcase-card {{
      width: 440px;
      height: 460px;
      background: #FFFFFF;
      border: 2px solid rgba(17, 24, 39, 0.12);
      border-radius: 32px;
      padding: 36px;
      transform: rotate(3.2deg);
      box-shadow: 0 32px 64px rgba(17, 24, 39, 0.14);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .card-top {{
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .card-pill {{
      width: fit-content;
      background: #EFF6FF;
      color: #1D4ED8;
      font-size: 16px;
      font-weight: 800;
      padding: 6px 14px;
      border-radius: 999px;
    }}
    .card-title {{
      font-size: 38px;
      font-weight: 900;
      color: #0F172A;
      line-height: 1.15;
    }}
    .card-sub {{
      font-size: 20px;
      font-weight: 600;
      color: #475569;
    }}
    .bars {{
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .bar {{
      height: 22px;
      border-radius: 999px;
      background: #E2E8F0;
      overflow: hidden;
    }}
    .bar-fill {{
      height: 100%;
      border-radius: 999px;
      background: #111827;
    }}
    .squircle {{
      position: absolute;
      left: -14px;
      bottom: -18px;
      width: 108px;
      height: 108px;
      border-radius: 28px;
      background: #0F172A;
      color: #FFFFFF;
      font-size: 52px;
      font-weight: 900;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 20px 40px rgba(15, 23, 42, 0.28);
      border: 4px solid #F5F1E8;
      transform: rotate(-4deg);
    }}
  </style>
</head>
<body>
  <div class="canvas" id="lf-thumb-canvas">
    <div class="left">
      <div class="cat-badge">{safe_cat}</div>
      <div class="metric">{safe_metric}</div>
      <div class="circled-wrap">
        <div class="circled-ring"></div>
        <div class="circled-word">{safe_word}</div>
      </div>
    </div>
    <div class="right">
      <div class="showcase-card">
        <div class="card-top">
          <div class="card-pill">DEEP DIVE</div>
          <div class="card-title">{safe_tool}</div>
          <div class="card-sub">{safe_sub}</div>
        </div>
        <div class="bars">
          <div class="bar"><div class="bar-fill" style="width:92%; background:#C2410C;"></div></div>
          <div class="bar"><div class="bar-fill" style="width:68%;"></div></div>
          <div class="bar"><div class="bar-fill" style="width:34%;"></div></div>
        </div>
      </div>
      <div class="squircle">{initial}</div>
    </div>
  </div>
</body>
</html>"""


def generate_longform_thumbnail(
    out_path: Path,
    storyboard: Dict[str, Any],
) -> Dict[str, Any]:
    """Render 1280x720 warm ivory Founder-Wise thumbnail PNG/JPG via Playwright."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = build_longform_thumbnail_html(
        metric_text=str(storyboard.get("thumbnail_metric") or storyboard.get("hero_tool_name") or "Deep dive"),
        circled_word=str(storyboard.get("thumbnail_circled_word") or "EXPOSED"),
        category_badge=str(storyboard.get("thumbnail_category") or "INVESTIGATION"),
        tool_name=str(storyboard.get("hero_tool_name") or storyboard.get("title") or "Deep Dive"),
        card_subtitle=str(storyboard.get("title") or "Investigative Breakdown"),
    )
    tmp_html = out_path.parent / f"{out_path.stem}_thumb.html"
    tmp_html.write_text(html_str, encoding="utf-8")

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True, channel="chrome")
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page.goto(tmp_html.resolve().as_uri(), wait_until="domcontentloaded")
            img_type = "jpeg" if out_path.suffix.lower() in {".jpg", ".jpeg"} else "png"
            page.screenshot(path=str(out_path), type=img_type)
        finally:
            browser.close()

    return {
        "ok": out_path.exists() and out_path.stat().st_size > 5000,
        "width": 1280,
        "height": 720,
        "path": str(out_path),
    }
