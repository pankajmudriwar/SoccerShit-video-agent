"""
High-CTR 1080x1920 YouTube Shorts Cover Designer (`worker/thumbnail_designer.py`).
Renders a bespoke, safe-zone-locked (`y: 380px..1540px`) cover JPEG (< 1.8 MB) via Playwright
Chromium with attention badge, 2-4 word oversized hook, and elevated real brand logo medallion.
"""

from __future__ import annotations

import base64
import html
import io
import re
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont


def _short_cover_hook(raw_title: str) -> list[str]:
    cleaned = re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", raw_title or "").strip()
    words = [w for w in cleaned.split() if w][:4]
    if not words:
        words = ["STOP", "PAYING", "FOR", "SAAS"]
    return words


def _file_to_data_uri(path: Optional[Path]) -> str:
    if not path or not path.exists():
        return ""
    raw = path.read_bytes()
    ext = path.suffix.lower()
    mime = "image/svg+xml" if ext == ".svg" else ("image/png" if ext == ".png" else "image/jpeg")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def generate_shorts_cover(
    out_jpg: Path,
    hook_title: str,
    badge_text: str = "",
    brand_name: str = "",
    logo_path: Optional[Path] = None,
    github_stars: str = "",
    accent_hex: str = "#2563EB",
) -> bool:
    """Render a 1080x1920 high-CTR Shorts cover JPEG (< 1.8 MB) with safe center-zone typography."""
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)

    words = _short_cover_hook(hook_title)
    power_idx = next(
        (i for i, w in enumerate(words) if any(ch.isdigit() or ch in "$%+" for ch in w)),
        len(words) - 1,
    )
    hook_spans = " ".join(
        f'<span style="color:{accent_hex if i == power_idx else "#FFFFFF"};">{html.escape(w.upper())}</span>'
        for i, w in enumerate(words)
    )
    badge = (badge_text or "2026 BREAKDOWN").strip().upper()[:24]
    logo_uri = _file_to_data_uri(logo_path)
    if logo_uri:
        logo_html = f'<img src="{logo_uri}" alt="" style="width:150px;height:150px;object-fit:contain;" />'
    else:
        monogram = (brand_name or words[0] or "AI")[:2].upper()
        logo_html = f'<span style="font-size:68px;font-weight:900;color:#111114;letter-spacing:-0.03em;">{html.escape(monogram)}</span>'

    stars_html = (
        f'<div style="margin-top:20px;display:inline-flex;align-items:center;gap:10px;padding:12px 26px;'
        f'border-radius:999px;background:#FEF3C7;color:#92400E;font-size:30px;font-weight:900;">'
        f'<span>★ {html.escape(github_stars)} ON GITHUB</span></div>'
        if github_stars
        else ""
    )

    cover_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 42%, rgba(37,99,235,0.28), transparent 58%), #0B0D14;
    font-family: 'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .safe-zone {{
    width: 940px;
    height: 1120px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    gap: 40px;
  }}
</style>
</head>
<body>
  <div class="safe-zone">
    <div style="display:inline-flex;padding:14px 34px;border-radius:999px;background:{accent_hex};color:#FFFFFF;font-size:30px;font-weight:900;letter-spacing:0.08em;box-shadow:0 16px 40px rgba(0,0,0,0.45);">
      {html.escape(badge)}
    </div>
    <div style="font-size:108px;font-weight:900;line-height:1.03;letter-spacing:-0.035em;text-shadow:0 12px 32px rgba(0,0,0,0.55);max-width:920px;">
      {hook_spans}
    </div>
    <div style="display:flex;flex-direction:column;align-items:center;">
      <div style="width:260px;height:260px;border-radius:64px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;box-shadow:0 30px 90px rgba(37,99,235,0.38),0 12px 32px rgba(0,0,0,0.4);">
        {logo_html}
      </div>
      {stars_html}
    </div>
  </div>
</body>
</html>"""

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content(cover_html, wait_until="load")
            raw_bytes = page.screenshot(type="jpeg", quality=88)
            browser.close()

        # Ensure strictly under 1.8 MB
        if len(raw_bytes) > 1_800_000:
            with Image.open(io.BytesIO(raw_bytes)) as im:
                buf = io.BytesIO()
                im.convert("RGB").save(buf, format="JPEG", quality=78, optimize=True)
                raw_bytes = buf.getvalue()
        out_jpg.write_bytes(raw_bytes)
        return out_jpg.exists() and out_jpg.stat().st_size > 10_000
    except Exception:
        # Clean Pillow fallback so cover generation never crashes a job
        im = Image.new("RGB", (1080, 1920), (11, 13, 20))
        draw = ImageDraw.Draw(im)
        font = ImageFont.load_default()
        draw.rounded_rectangle([140, 460, 940, 1460], radius=48, fill=(24, 27, 40), outline=(59, 130, 246), width=6)
        draw.text((220, 620), badge, fill=(255, 255, 255), font=font)
        draw.text((220, 740), " ".join(words).upper(), fill=(255, 255, 255), font=font)
        im.save(out_jpg, format="JPEG", quality=85)
        return out_jpg.exists()
