"""
6-Archetype High-CTR 1080x1920 Shorts Cover Engine (`worker/thumbnail_designer.py`).
Rotates across 6 visually distinct cover archetypes without repeating the last 4 jobs:
  1. floating_app_collage
  2. nano_banana_editorial_hero (Nano Banana 3 -> 2.1 -> 3.1-flash-image cascade)
  3. versus_clash_split
  4. live_product_zoom_highlight
  5. github_starburst_proof (eligible ONLY when verified stars_count > 0)
  6. swiss_magazine_minimal
All headlines & focal visuals are locked inside the dual-platform 960x1080 safe box (y: 420px..1500px).
"""

from __future__ import annotations

import base64
import html
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont

COVER_ARCHETYPES: tuple[str, ...] = (
    "editorial_card_cover",
    "nano_banana_editorial_hero",
    "versus_clash_split",
    "live_product_zoom_highlight",
    "github_starburst_proof",
    "swiss_magazine_minimal",
)


def _short_cover_hook(raw_title: str) -> list[str]:
    cleaned = re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", raw_title or "").strip()
    stop = {"the", "a", "an", "to", "for", "of", "in", "on", "with", "how", "why", "this", "that", "your", "and", "is"}
    tokens = [w for w in cleaned.split() if w]
    punchy = [w for w in tokens if w.lower() not in stop]
    words = (punchy or tokens)[:3]
    if not words:
        words = ["KILL", "CLOUD", "BILLS"]
    return words


def generate_cover_hook_3_words(
    raw_title: str,
    script_text: str = "",
    client: Any = None,
) -> list[str]:
    """Generate a punchy 3-word high-CTR cover hook via fast_utility LLM, with deterministic fallback."""
    if not script_text and client is None:
        return _short_cover_hook(raw_title)
    try:
        from worker.llm_router import call_with_fallback

        sys_p = (
            "You write viral 3-word YouTube Shorts cover hooks (e.g. 'KILL CLOUD BILLS', '$0 LOCAL SQL', '100X FASTER'). "
            "Output ONLY 3 uppercase words (no quotes, no punctuation except $ % + x)."
        )
        usr_p = f"TITLE: {raw_title}\nSCRIPT: {script_text[:400]}"
        res = call_with_fallback("fast_utility", sys_p, usr_p, client=client, timeout_sec=10.0)
        raw = str(getattr(res, "text", res) or "").strip()
        cleaned = re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", raw).strip()
        words = [w.upper() for w in cleaned.split() if w][:3]
        if len(words) >= 2:
            return words
    except Exception:
        pass
    return _short_cover_hook(raw_title)


def _file_to_data_uri(path: Optional[Path]) -> str:
    if not path or not path.exists():
        return ""
    raw = path.read_bytes()
    ext = path.suffix.lower()
    mime = "image/svg+xml" if ext == ".svg" else ("image/png" if ext == ".png" else "image/jpeg")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def fetch_recent_cover_archetypes(limit: int = 4) -> List[str]:
    """Read recent cover_archetype values from Supabase video_jobs.storyboard_json.meta."""
    try:
        from worker.config import get_supabase_admin

        sb = get_supabase_admin()
        res = (
            sb.table("video_jobs")
            .select("storyboard_json")
            .in_("status", ["awaiting_review", "uploading", "published"])
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        out: List[str] = []
        for row in res.data or []:
            sb_json = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
            meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
            arch = str(meta.get("cover_archetype") or "").strip()
            if arch:
                out.append(arch)
        return out
    except Exception:
        return []


def choose_cover_archetype(
    recent_archetypes: List[str],
    has_github_stars: bool = False,
    has_captures: bool = False,
    allow_image_gen: bool = True,
    capture_count: Optional[int] = None,
) -> str:
    """Pick a cover archetype not used in `recent_archetypes`, respecting eligibility rules."""
    eligible: List[str] = []
    for arch in COVER_ARCHETYPES:
        if arch == "github_starburst_proof" and not has_github_stars:
            continue
        if arch == "nano_banana_editorial_hero" and not allow_image_gen:
            continue
        if arch == "live_product_zoom_highlight" and not has_captures:
            continue
        eligible.append(arch)

    if not eligible:
        eligible = ["swiss_magazine_minimal", "versus_clash_split"]

    recent_set = set(recent_archetypes[:4])
    fresh = [a for a in eligible if a not in recent_set]
    return fresh[0] if fresh else eligible[0]


def _build_archetype_html(
    archetype: str,
    words: List[str],
    badge: str,
    brand_name: str,
    logo_uri: str,
    capture_uris: List[str],
    hero_img_uri: str,
    github_stars: str,
    accent_hex: str,
    visual_world: str = "",
    script_text: str = "",
) -> str:
    from worker.generative_scene_coder import get_visual_world_tokens

    tokens = get_visual_world_tokens(visual_world) if visual_world else {
        "bg": "#0D0E12",
        "surface": "#181A20",
        "text": "#FAF7F0",
        "muted": "#94A3B8",
        "accent": accent_hex or "#2563EB",
        "is_dark": True,
    }
    world_accent = tokens.get("accent") or accent_hex or "#2563EB"
    world_bg = tokens["bg"] if visual_world else "#F5F5F7"
    world_text = tokens["text"] if visual_world else "#111114"
    world_is_dark = bool(tokens.get("is_dark")) if visual_world else False

    power_idx = next(
        (i for i, w in enumerate(words) if any(ch.isdigit() or ch in "$%+" for ch in w)),
        len(words) - 1,
    )
    dark_hook_spans = " ".join(
        f'<span style="color:{world_accent if i == power_idx else "#FFFFFF"};">{html.escape(w.upper())}</span>'
        for i, w in enumerate(words)
    )
    light_hook_spans = " ".join(
        (
            f'<span style="display:inline-block;padding:4px 20px;border-radius:16px;background:{world_accent};color:#FFFFFF;">{html.escape(w.upper())}</span>'
            if i == power_idx
            else f'<span style="color:{world_text};">{html.escape(w.upper())}</span>'
        )
        for i, w in enumerate(words)
    )
    hook_spans = dark_hook_spans if world_is_dark else light_hook_spans
    monogram = (brand_name or words[0] or "AI")[:2].upper()
    logo_el = (
        f'<img src="{logo_uri}" alt="" style="width:128px;height:128px;object-fit:contain;" />'
        if logo_uri
        else f'<span style="font-size:60px;font-weight:900;color:#111114;">{html.escape(monogram)}</span>'
    )

    if archetype == "editorial_card_cover":
        bg = "#F5F1E8"
        pill_tag = badge if badge in ("AI TOOL PLAYBOOK", "OPEN SOURCE AI", "DEV WORKFLOW") else (
            "OPEN SOURCE AI" if github_stars else ("DEV WORKFLOW" if capture_uris else "AI TOOL PLAYBOOK")
        )
        uri = capture_uris[0] if capture_uris else hero_img_uri
        card_inner = (
            f'<img src="{uri}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if uri
            else (
                '<div style="width:100%;height:100%;background:linear-gradient(155deg,#FFFFFF 0%,#EEF2FF 100%);'
                'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;padding:32px;">'
                '<svg width="260" height="160" viewBox="0 0 260 160" fill="none">'
                '<rect x="14" y="20" width="96" height="44" rx="12" fill="#0F172A"/>'
                '<rect x="150" y="20" width="96" height="44" rx="12" fill="#4F46E5"/>'
                '<path d="M110 42 H150" stroke="#D95D39" stroke-width="5" stroke-linecap="round"/>'
                '<rect x="44" y="96" width="172" height="44" rx="12" fill="#047857"/>'
                '<path d="M130 64 V96" stroke="#0F172A" stroke-width="4" stroke-dasharray="6 6"/>'
                '</svg>'
                f'<span style="font-size:28px;font-weight:900;color:#0F172A;letter-spacing:-0.02em;">{html.escape((brand_name or "LOCAL ENGINE").upper()[:18])}</span>'
                '</div>'
            )
        )
        small_logo_el = (
            f'<img src="{logo_uri}" alt="" style="width:72px;height:72px;object-fit:contain;" />'
            if logo_uri
            else f'<span style="font-size:38px;font-weight:900;color:#0F172A;">{html.escape(monogram)}</span>'
        )
        sub_source = (script_text or " ".join(words) or "and not one query needs a server").strip()
        sub_words = [w for w in re.sub(r"[^\w$₹%+\-' ]+", " ", sub_source).split() if w][:7]
        if len(sub_words) < 3:
            sub_words = ["and", "not", "one", "query", "needs", "a", "server"]
        circle_idx = max(0, len(sub_words) - 1)
        for ci, sw in enumerate(sub_words):
            if any(ch.isdigit() or ch in "$%+" for ch in sw):
                circle_idx = ci
                break
        sub_parts: List[str] = []
        for si, sw in enumerate(sub_words):
            esc_sw = html.escape(sw)
            if si == circle_idx:
                sub_parts.append(
                    '<span style="position:relative;display:inline-block;padding:4px 18px;margin:0 4px;font-weight:800;color:#0F172A;">'
                    f'{esc_sw}'
                    '<svg viewBox="0 0 140 56" preserveAspectRatio="none" style="position:absolute;inset:-4px -8px;width:calc(100% + 16px);height:calc(100% + 8px);pointer-events:none;">'
                    '<ellipse cx="70" cy="28" rx="65" ry="23" transform="rotate(-2 70 28)" fill="rgba(217, 93, 57, 0.08)" stroke="#D95D39" stroke-width="4" />'
                    '</svg></span>'
                )
            else:
                sub_parts.append(f'<span>{esc_sw}</span>')
        headline_str = " ".join(w.upper() for w in words[:3])
        tool_tag = re.sub(r"[^A-Z0-9]+", "", (brand_name or words[0] or "TECH").upper())[:14] or "TECH"
        full_editorial_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    position: relative;
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background-color: #F5F1E8;
    background-image: radial-gradient(rgba(15, 23, 42, 0.04) 1.5px, transparent 1.5px);
    background-size: 24px 24px;
    font-family: 'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, sans-serif;
  }}
</style>
</head>
<body>
  <div id="cover-pill-top" style="position:absolute;top:230px;left:50%;transform:translateX(-50%);padding:12px 30px;border-radius:999px;background:#111827;color:#FFFFFF;font-size:24px;font-weight:900;letter-spacing:0.12em;white-space:nowrap;">
    {html.escape(pill_tag)}
  </div>
  <div id="cover-showcase-wrap" style="position:absolute;top:330px;left:310px;width:460px;height:460px;">
    <div id="cover-showcase-card" style="width:460px;height:460px;border-radius:36px;overflow:hidden;transform:rotate(-2.5deg);background:#FFFFFF;border:3px solid rgba(15,23,42,0.10);box-shadow:0 28px 64px rgba(15,23,42,0.16);">
      {card_inner}
    </div>
    <div id="cover-logo-squircle" style="position:absolute;right:-26px;bottom:-22px;width:112px;height:112px;border-radius:28px;background:#FFFFFF;transform:rotate(6deg);display:flex;align-items:center;justify-content:center;border:2px solid rgba(15,23,42,0.08);box-shadow:0 18px 40px rgba(15,23,42,0.20);">
      {small_logo_el}
    </div>
  </div>
  <div id="cover-headline" style="position:absolute;top:845px;left:60px;width:960px;height:130px;display:flex;align-items:center;justify-content:center;text-align:center;font-size:98px;font-weight:900;line-height:1.04;letter-spacing:-0.035em;color:#0F172A;white-space:nowrap;">
    {html.escape(headline_str)}
  </div>
  <div id="cover-subline" style="position:absolute;top:1005px;left:80px;width:920px;height:95px;display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:8px;text-align:center;font-size:40px;font-weight:600;line-height:1.25;color:#1E293B;">
    {" ".join(sub_parts)}
  </div>
  <div id="cover-pill-bottom" style="position:absolute;top:1150px;left:50%;transform:translateX(-50%);padding:10px 26px;border-radius:999px;background:rgba(15,23,42,0.08);color:#0F172A;font-size:22px;font-weight:800;letter-spacing:0.08em;white-space:nowrap;">
    #{html.escape(tool_tag)} &bull; @OPENSTACKDAILY
  </div>
</body>
</html>"""
        return full_editorial_html

    elif archetype == "nano_banana_editorial_hero" and hero_img_uri:
        bg = "#0B0D14"
        safe_inner = f"""
        <div style="position:relative;width:920px;height:1040px;border-radius:42px;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,0.45);display:flex;flex-direction:column;align-items:center;justify-content:flex-end;padding:54px 42px;gap:26px;">
          <img src="{hero_img_uri}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;" />
          <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(11,13,20,0.15) 0%,rgba(11,13,20,0.88) 78%);"></div>
          <span style="position:relative;z-index:4;padding:12px 28px;border-radius:999px;background:{accent_hex};color:#FFFFFF;font-size:26px;font-weight:900;">{html.escape(badge)}</span>
          <div style="position:relative;z-index:4;font-size:96px;font-weight:900;line-height:1.05;letter-spacing:-0.03em;text-align:center;">{dark_hook_spans}</div>
        </div>"""

    elif archetype == "versus_clash_split":
        bg = world_bg
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;">
          <div style="font-size:94px;font-weight:900;line-height:1.04;letter-spacing:-0.03em;text-align:center;">{hook_spans}</div>
          <div style="width:880px;display:grid;grid-template-columns:1fr 1fr;gap:24px;">
            <div style="border-radius:32px;background:#FEE2E2;padding:42px 26px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;border:3px solid #EF4444;">
              <span style="font-size:24px;font-weight:900;color:#991B1B;">CLOUD TAX</span>
              <span style="font-size:64px;font-weight:900;color:#DC2626;text-decoration:line-through;">$5,000/mo</span>
            </div>
            <div style="border-radius:32px;background:#111114;padding:42px 26px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;border:3px solid {world_accent};box-shadow:0 24px 60px rgba(16,185,129,0.28);">
              <div style="width:128px;height:128px;border-radius:32px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;padding:12px;">{logo_el}</div>
              <span style="font-size:24px;font-weight:900;color:#E2E8F0;">{html.escape(brand_name.upper() or "LOCAL STACK")}</span>
              <span style="font-size:84px;font-weight:900;color:{world_accent};text-shadow:0 0 28px {world_accent}55;">$0</span>
            </div>
          </div>
        </div>"""

    elif archetype == "live_product_zoom_highlight":
        uri = capture_uris[0] if capture_uris else ""
        cap_bg = (
            f'<img src="{uri}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if uri
            else f'<div style="width:100%;height:100%;background:linear-gradient(155deg,#1E293B,#0F172A);display:flex;align-items:center;justify-content:center;">{logo_el}</div>'
        )
        bg = "#F5F5F7"
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;">
          <div style="font-size:88px;font-weight:900;line-height:1.06;letter-spacing:-0.03em;text-align:center;">{light_hook_spans}</div>
          <div style="position:relative;width:880px;height:540px;border-radius:32px;overflow:hidden;border:2px solid rgba(255,255,255,0.9);box-shadow:0 28px 70px rgba(15,23,42,0.16);">
            {cap_bg}
            <div style="position:absolute;left:36px;right:36px;bottom:34px;padding:18px 28px;border-radius:18px;background:rgba(250,204,21,0.94);color:#111114;font-size:34px;font-weight:900;text-align:center;">
              {html.escape(badge)}
            </div>
          </div>
        </div>"""

    elif archetype == "github_starburst_proof" and github_stars:
        bg = "#0B0D14"
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:38px;">
          <span style="padding:12px 30px;border-radius:999px;background:{accent_hex};color:#FFFFFF;font-size:28px;font-weight:900;">VERIFIED GITHUB REPO</span>
          <div style="font-size:96px;font-weight:900;line-height:1.05;letter-spacing:-0.03em;text-align:center;">{dark_hook_spans}</div>
          <div style="width:230px;height:230px;border-radius:58px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;box-shadow:0 28px 80px rgba(37,99,235,0.4);">
            {logo_el}
          </div>
          <div style="padding:16px 38px;border-radius:999px;background:#FEF3C7;color:#92400E;font-size:44px;font-weight:900;">
            ★ {html.escape(github_stars)} STARS
          </div>
        </div>"""

    else:
        # swiss_magazine_minimal (default fallback)
        bg = world_bg if visual_world else "#FAF8F5"
        badge_col = tokens["muted"] if visual_world else "#6B7280"
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:42px;">
          <span style="font-size:26px;font-weight:800;letter-spacing:0.18em;color:{badge_col};text-transform:uppercase;">{html.escape(badge)}</span>
          <div style="font-size:96px;font-weight:900;line-height:1.05;letter-spacing:-0.035em;text-align:center;">{hook_spans}</div>
          <div style="width:220px;height:220px;border-radius:56px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;border:3px solid {world_accent};box-shadow:0 24px 64px rgba(15,23,42,0.18);">
            {logo_el}
          </div>
        </div>"""

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: {bg};
    font-family: 'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .dual-safe-box {{
    width: 960px;
    height: 1080px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
</style>
</head>
<body>
  <div class="dual-safe-box">
    {safe_inner}
  </div>
</body>
</html>"""


def generate_shorts_cover_with_meta(
    out_jpg: Path,
    hook_title: str,
    badge_text: str = "",
    brand_name: str = "",
    logo_path: Optional[Path] = None,
    capture_paths: Optional[List[Path]] = None,
    github_stars: str = "",
    accent_hex: str = "#2563EB",
    recent_archetypes: Optional[List[str]] = None,
    allow_image_gen: bool = True,
    visual_world: str = "",
    script_text: str = "",
    hook_subline: str = "",
) -> Dict[str, Any]:
    """Render a unique 1080x1920 high-CTR Shorts cover JPEG (< 1.8 MB) and return archetype metadata."""
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    words = generate_cover_hook_3_words(hook_title, script_text=script_text) if script_text else _short_cover_hook(hook_title)
    badge = (badge_text or "2026 BREAKDOWN").strip().upper()[:24]

    recent = recent_archetypes if recent_archetypes is not None else fetch_recent_cover_archetypes(limit=4)
    cap_uris = [_file_to_data_uri(p) for p in (capture_paths or []) if p and p.exists()]
    cap_uris = [u for u in cap_uris if u]
    logo_uri = _file_to_data_uri(logo_path)

    archetype = choose_cover_archetype(
        recent_archetypes=recent,
        has_github_stars=bool(github_stars),
        has_captures=bool(cap_uris),
        allow_image_gen=allow_image_gen,
        capture_count=len(cap_uris),
    )

    hero_img_uri = ""
    cover_model = "playwright_html"
    if archetype == "nano_banana_editorial_hero":
        try:
            from worker.llm_router import generate_image_with_fallback

            hero_dest = out_jpg.parent / f"{out_jpg.stem}_hero.jpg"
            prompt = (
                f"Clean dramatic 3D editorial studio visual metaphor representing '{hook_title}' ({brand_name or 'AI tool'}). "
                "Minimalist dark obsidian & glowing cobalt studio lighting, high contrast, strictly NO text, NO letters, NO numbers."
            )
            gen_res = generate_image_with_fallback(prompt, hero_dest, aspect_ratio="1:1")
            if gen_res and Path(gen_res["path"]).exists():
                hero_img_uri = _file_to_data_uri(Path(gen_res["path"]))
                cover_model = str(gen_res.get("model") or "nano-banana")
            else:
                archetype = choose_cover_archetype(
                    recent_archetypes=recent + ["nano_banana_editorial_hero"],
                    has_github_stars=bool(github_stars),
                    has_captures=bool(cap_uris),
                    allow_image_gen=False,
                )
        except Exception:
            archetype = "swiss_magazine_minimal"

    cover_html = _build_archetype_html(
        archetype=archetype,
        words=words,
        badge=badge,
        brand_name=brand_name,
        logo_uri=logo_uri,
        capture_uris=cap_uris,
        hero_img_uri=hero_img_uri,
        github_stars=github_stars,
        accent_hex=accent_hex,
        visual_world=visual_world,
        script_text=(hook_subline or script_text),
    )

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.set_content(cover_html, wait_until="domcontentloaded")
            raw_bytes = page.screenshot(type="jpeg", quality=88)
            browser.close()

        if len(raw_bytes) > 1_800_000:
            with Image.open(io.BytesIO(raw_bytes)) as im:
                buf = io.BytesIO()
                im.convert("RGB").save(buf, format="JPEG", quality=78, optimize=True)
                raw_bytes = buf.getvalue()
        out_jpg.write_bytes(raw_bytes)
        ok = out_jpg.exists() and out_jpg.stat().st_size > 10_000
        return {"ok": ok, "cover_archetype": archetype, "cover_model": cover_model}
    except Exception:
        im = Image.new("RGB", (1080, 1920), (245, 245, 247))
        draw = ImageDraw.Draw(im)
        font = ImageFont.load_default()
        draw.rounded_rectangle([80, 440, 1000, 1480], radius=48, fill=(255, 255, 255), outline=(37, 99, 235), width=6)
        draw.text((160, 620), badge, fill=(17, 17, 20), font=font)
        draw.text((160, 740), " ".join(words).upper(), fill=(17, 17, 20), font=font)
        im.save(out_jpg, format="JPEG", quality=85)
        return {"ok": out_jpg.exists(), "cover_archetype": archetype, "cover_model": "pillow_fallback"}


def generate_shorts_cover(
    out_jpg: Path,
    hook_title: str,
    badge_text: str = "",
    brand_name: str = "",
    logo_path: Optional[Path] = None,
    github_stars: str = "",
    accent_hex: str = "#2563EB",
) -> bool:
    """Backwards-compatible boolean wrapper for generate_shorts_cover_with_meta."""
    res = generate_shorts_cover_with_meta(
        out_jpg=out_jpg,
        hook_title=hook_title,
        badge_text=badge_text,
        brand_name=brand_name,
        logo_path=logo_path,
        github_stars=github_stars,
        accent_hex=accent_hex,
    )
    return bool(res.get("ok"))
