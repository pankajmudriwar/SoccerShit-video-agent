"""
9-Archetype High-CTR 1080x1920 Shorts Cover Engine (`worker/thumbnail_designer.py`).
Generates and ranks 3 substantially distinct cover candidates per job across:
  1. editorial_card_cover (warm ivory #F5F1E8 + terracotta #D95D39 accent, safe y: 220..1220)
  2. nano_banana_editorial_hero (image-gen cascade hero when available)
  3. versus_clash_split (strictly source-grounded contrast; zero hardcoded prices)
  4. live_product_zoom_highlight (eligible when real product captures exist)
  5. github_starburst_proof (eligible ONLY when verified stars_count > 0)
  6. swiss_magazine_minimal
  7. human_portrait_product (verified rights-cleared portrait + product card)
  8. human_portrait_metric (verified portrait + verified metric)
  9. two_subject_comparison (side-by-side comparison of two grounded subjects/states)

All headlines & focal visuals remain inside safe vertical zones. Zero invented stats.
"""

from __future__ import annotations

import base64
import html
import io
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

COVER_ARCHETYPES: tuple[str, ...] = (
    "editorial_card_cover",
    "nano_banana_editorial_hero",
    "versus_clash_split",
    "live_product_zoom_highlight",
    "github_starburst_proof",
    "swiss_magazine_minimal",
    "human_portrait_product",
    "human_portrait_metric",
    "two_subject_comparison",
)

_METRIC_RE = re.compile(
    r"(?:\$\s?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:k|m|b|mo|yr|/mo|/yr))?|"
    r"₹\s?\d+(?:,\d{3})*(?:\.\d+)?|"
    r"\d+(?:\.\d+)?%|"
    r"\d+(?:\.\d+)?x\b|"
    r"\d+(?:\.\d+)?\s*(?:ms|s|sec|GB|GiB|MB|MiB|TB|k)\b)",
    re.I,
)
_PALETTE_VARIANTS: Tuple[Dict[str, Any], ...] = (
    {"name": "obsidian_cobalt", "bg": "#0B0F1A", "surface": "#141B2D", "text": "#F8FAFC", "muted": "#94A3B8", "accent": "#3B82F6", "is_dark": True},
    {"name": "warm_ivory_terracotta", "bg": "#F5F1E8", "surface": "#FFFFFF", "text": "#0F172A", "muted": "#475569", "accent": "#D95D39", "is_dark": False},
    {"name": "deep_forest_mint", "bg": "#0A1714", "surface": "#122620", "text": "#F0FDF4", "muted": "#86EFAC", "accent": "#10B981", "is_dark": True},
    {"name": "swiss_chalk_crimson", "bg": "#FAF8F5", "surface": "#FFFFFF", "text": "#111827", "muted": "#4B5563", "accent": "#DC2626", "is_dark": False},
    {"name": "midnight_amber", "bg": "#111318", "surface": "#1C2029", "text": "#FAF7F0", "muted": "#CBD5E1", "accent": "#F59E0B", "is_dark": True},
    {"name": "cobalt_editorial", "bg": "#0F2547", "surface": "#173461", "text": "#FFFFFF", "muted": "#BFDBFE", "accent": "#38BDF8", "is_dark": True},
)


def _short_cover_hook(raw_title: str) -> list[str]:
    cleaned = re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", raw_title or "").strip()
    stop = {"the", "a", "an", "to", "for", "of", "in", "on", "with", "how", "why", "this", "that", "your", "and", "is", "are", "from"}
    tokens = [w for w in cleaned.split() if w]
    punchy = [w for w in tokens if w.lower() not in stop]
    words = (punchy or tokens)[:3]
    if not words:
        words = ["TECH", "DEEP", "DIVE"]
    return words


def _extract_verified_metrics(text: str) -> List[str]:
    found: List[str] = []
    seen: set[str] = set()
    for m in _METRIC_RE.finditer(str(text or "")):
        tok = re.sub(r"\s+", " ", m.group(0)).strip()
        key = tok.lower()
        if key not in seen:
            seen.add(key)
            found.append(tok)
    return found


def _headline_variants(base_words: List[str], hook_title: str, brand_name: str, badge: str) -> List[List[str]]:
    """Build 3 distinct, grounded headline treatments from supplied copy (zero invented numbers)."""
    v1 = [w.upper() for w in (base_words or _short_cover_hook(hook_title))[:3]]
    title_words = [w for w in re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", hook_title or "").split() if w]
    v2 = [w.upper() for w in title_words[:3]] if len(title_words) >= 2 and [x.upper() for x in title_words[:3]] != v1 else (
        [w.upper() for w in (title_words[1:4] or v1)]
    )
    if brand_name:
        b_tok = brand_name.split()[0].upper()
        tail = [w for w in v1 if w != b_tok][:2]
        v3 = [b_tok, *tail][:3]
    else:
        badge_toks = [w.upper() for w in badge.split() if w][:1]
        v3 = (badge_toks + v1[:2])[:3]
    return [v1 or ["TECH", "DEEP", "DIVE"], v2 or v1, v3 or v1]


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
            "You write grounded 3-word YouTube Shorts cover hooks using ONLY facts in the input. "
            "Never invent dollar prices or statistics. Output ONLY 3 uppercase words (no quotes, no punctuation except $ % + x)."
        )
        usr_p = f"TITLE: {raw_title}\nSCRIPT: {script_text[:400]}"
        res = call_with_fallback("fast_utility", sys_p, usr_p, client=client, timeout_sec=10.0)
        raw = str(getattr(res, "text", res) or "").strip()
        cleaned = re.sub(r"[^A-Za-z0-9$₹%+\- ]+", " ", raw).strip()
        words = [w.upper() for w in cleaned.split() if w][:3]
        if len(words) >= 2:
            # Guard against hallucinated numbers absent from source input.
            src_low = f"{raw_title} {script_text}".lower().replace(",", "")
            if any(num not in src_low for num in re.findall(r"\d+", " ".join(words).replace(",", ""))):
                return _short_cover_hook(raw_title)
            return words
    except Exception:
        pass
    return _short_cover_hook(raw_title)


def _file_to_data_uri(path: Optional[Path]) -> str:
    if not path or not Path(path).exists():
        return ""
    p = Path(path)
    raw = p.read_bytes()
    ext = p.suffix.lower()
    mime = "image/svg+xml" if ext == ".svg" else ("image/png" if ext == ".png" else "image/jpeg")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _safe_world_tokens(visual_world: str, accent_hex: str) -> Dict[str, Any]:
    if visual_world:
        try:
            from worker.generative_scene_coder import get_visual_world_tokens
            tok = get_visual_world_tokens(visual_world)
            if isinstance(tok, dict) and tok.get("bg"):
                return tok
        except Exception:
            pass
    return {
        "bg": "#0D0E12",
        "surface": "#181A20",
        "text": "#FAF7F0",
        "muted": "#94A3B8",
        "accent": accent_hex or "#2563EB",
        "is_dark": True,
    }


def fetch_recent_cover_archetypes(limit: int = 4, format_mode: str = "short_9x16") -> List[str]:
    """Read recent cover_archetype values for matching format_mode from Supabase video_jobs."""
    try:
        from worker.config import get_supabase_admin

        sb = get_supabase_admin()
        fetch_n = min(32, max(limit * 4, 12))
        res = (
            sb.table("video_jobs")
            .select("storyboard_json, format_mode")
            .in_("status", ["awaiting_review", "uploading", "published"])
            .order("created_at", desc=True)
            .limit(fetch_n)
            .execute()
        )
        out: List[str] = []
        for row in res.data or []:
            sb_json = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
            meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
            row_fmt = str(row.get("format_mode") or meta.get("format_mode") or "short_9x16").strip()
            if row_fmt != format_mode:
                continue
            arch = str(meta.get("cover_archetype") or "").strip()
            if arch:
                out.append(arch)
                if len(out) >= limit:
                    break
        return out
    except Exception:
        # Fallback if format_mode column does not exist yet in older schemas.
        try:
            from worker.config import get_supabase_admin

            sb = get_supabase_admin()
            res = (
                sb.table("video_jobs")
                .select("storyboard_json")
                .in_("status", ["awaiting_review", "uploading", "published"])
                .order("created_at", desc=True)
                .limit(min(32, max(limit * 4, 12)))
                .execute()
            )
            out = []
            for row in res.data or []:
                sb_json = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
                meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
                row_fmt = str(meta.get("format_mode") or "short_9x16").strip()
                if row_fmt != format_mode:
                    continue
                arch = str(meta.get("cover_archetype") or "").strip()
                if arch:
                    out.append(arch)
                    if len(out) >= limit:
                        break
            return out
        except Exception:
            return []


def _eligible_cover_archetypes(
    *,
    has_github_stars: bool = False,
    has_captures: bool = False,
    allow_image_gen: bool = True,
    has_human_asset: bool = False,
    has_metric: bool = False,
) -> List[str]:
    eligible: List[str] = []
    for arch in COVER_ARCHETYPES:
        if arch == "github_starburst_proof" and not has_github_stars:
            continue
        if arch == "nano_banana_editorial_hero" and not allow_image_gen:
            continue
        if arch == "live_product_zoom_highlight" and not has_captures:
            continue
        if arch == "human_portrait_product" and not has_human_asset:
            continue
        if arch == "human_portrait_metric" and not (has_human_asset and has_metric):
            continue
        eligible.append(arch)
    if not eligible:
        eligible = ["swiss_magazine_minimal", "versus_clash_split", "editorial_card_cover"]
    return eligible


def choose_cover_archetype(
    recent_archetypes: List[str],
    has_github_stars: bool = False,
    has_captures: bool = False,
    allow_image_gen: bool = True,
    capture_count: Optional[int] = None,
    has_human_asset: bool = False,
    has_metric: bool = False,
) -> str:
    """Pick an eligible archetype not used recently; rotates least-recently-used when all were used."""
    eligible = _eligible_cover_archetypes(
        has_github_stars=has_github_stars,
        has_captures=has_captures or bool(capture_count and capture_count > 0),
        allow_image_gen=allow_image_gen,
        has_human_asset=has_human_asset,
        has_metric=has_metric,
    )
    recent_window = list(recent_archetypes or [])
    recent_set = set(recent_window[:4])
    fresh = [a for a in eligible if a not in recent_set]
    if fresh:
        return fresh[0]

    # Least-recently-used rotation (highest index in recent_window = oldest use).
    def _last_used_rank(arch: str) -> int:
        try:
            return recent_window.index(arch)
        except ValueError:
            return len(recent_window) + 1

    return max(eligible, key=_last_used_rank)


def _grounded_subline_words(script_text: str, words: List[str], brand_name: str, badge: str) -> List[str]:
    source = (script_text or "").strip()
    if source:
        toks = [w for w in re.sub(r"[^\w$₹%+\-' ]+", " ", source).split() if w][:7]
        if len(toks) >= 3:
            return toks
    fallback_parts = [p for p in [brand_name, badge.lower() if badge else "", *words] if p]
    toks = [w for w in re.sub(r"[^\w$₹%+\-' ]+", " ", " ".join(fallback_parts)).split() if w][:6]
    return toks if toks else ["Verified", "workflow", "breakdown"]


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
    *,
    human_uri: str = "",
    subject_name: str = "",
    subject_role: str = "",
    metric_value: str = "",
    metric_label: str = "",
    before_label: str = "",
    before_metric: str = "",
    after_label: str = "",
    after_metric: str = "",
    palette: Optional[Dict[str, Any]] = None,
    headline_style: str = "standard",
) -> str:
    tokens = dict(palette) if palette else _safe_world_tokens(visual_world, accent_hex)
    world_accent = tokens.get("accent") or accent_hex or "#2563EB"
    world_bg = tokens["bg"] if (palette or visual_world) else "#F5F5F7"
    world_surface = tokens.get("surface") or ("#181A20" if tokens.get("is_dark") else "#FFFFFF")
    world_text = tokens["text"] if (palette or visual_world) else "#111114"
    world_muted = tokens.get("muted") or ("#94A3B8" if tokens.get("is_dark") else "#475569")
    world_is_dark = bool(tokens.get("is_dark")) if (palette or visual_world) else False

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
    if headline_style == "stacked":
        hook_spans = "<br/>".join(
            f'<span style="color:{world_accent if i == power_idx else world_text};">{html.escape(w.upper())}</span>'
            for i, w in enumerate(words)
        )
    else:
        hook_spans = dark_hook_spans if world_is_dark else light_hook_spans

    monogram = (brand_name or (words[0] if words else "AI"))[:2].upper()
    logo_el = (
        f'<img src="{logo_uri}" alt="" style="width:128px;height:128px;object-fit:contain;" />'
        if logo_uri
        else f'<span style="font-size:60px;font-weight:900;color:#111114;">{html.escape(monogram)}</span>'
    )

    if archetype == "editorial_card_cover":
        pill_tag = badge if badge in ("AI TOOL PLAYBOOK", "OPEN SOURCE AI", "DEV WORKFLOW") else (
            "OPEN SOURCE AI" if github_stars else ("DEV WORKFLOW" if capture_uris else (badge or "AI TOOL PLAYBOOK"))
        )
        uri = capture_uris[0] if capture_uris else (human_uri or hero_img_uri)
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
                f'<span style="font-size:28px;font-weight:900;color:#0F172A;letter-spacing:-0.02em;">{html.escape((brand_name or "TECH BRIEF").upper()[:18])}</span>'
                '</div>'
            )
        )
        small_logo_el = (
            f'<img src="{logo_uri}" alt="" style="width:72px;height:72px;object-fit:contain;" />'
            if logo_uri
            else f'<span style="font-size:38px;font-weight:900;color:#0F172A;">{html.escape(monogram)}</span>'
        )
        sub_words = _grounded_subline_words(script_text, words, brand_name, badge)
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
        tool_tag = re.sub(r"[^A-Z0-9]+", "", (brand_name or (words[0] if words else "TECH")).upper())[:14] or "TECH"
        return f"""<!doctype html>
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
    #{html.escape(tool_tag)} &bull; FetchUp
  </div>
</body>
</html>"""

    elif archetype == "human_portrait_product":
        bg = world_bg if palette else "#0C1220"
        portrait_el = (
            f'<img src="{human_uri}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if human_uri
            else f'<div style="width:100%;height:100%;background:linear-gradient(160deg,{world_accent},#0F172A);display:flex;align-items:center;justify-content:center;">{logo_el}</div>'
        )
        prod_el = (
            f'<img src="{capture_uris[0]}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if capture_uris
            else f'<div style="width:100%;height:100%;background:#FFFFFF;display:flex;align-items:center;justify-content:center;">{logo_el}</div>'
        )
        tag = f"{subject_name} • {subject_role}".strip(" •") if (subject_name or subject_role) else badge
        safe_inner = f"""
        <div style="position:relative;width:920px;height:1040px;display:flex;flex-direction:column;justify-content:space-between;gap:24px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="padding:10px 24px;border-radius:999px;background:{world_accent};color:#FFFFFF;font-size:22px;font-weight:900;letter-spacing:0.08em;">{html.escape(tag[:30].upper())}</span>
          </div>
          <div style="position:relative;width:920px;height:620px;border-radius:38px;overflow:hidden;border:3px solid rgba(255,255,255,0.16);box-shadow:0 32px 72px rgba(0,0,0,0.45);">
            {portrait_el}
            <div style="position:absolute;inset:0;background:linear-gradient(180deg,transparent 55%,rgba(12,18,32,0.86) 100%);"></div>
            <div style="position:absolute;right:28px;bottom:28px;width:270px;height:190px;border-radius:24px;overflow:hidden;border:4px solid #FFFFFF;box-shadow:0 20px 44px rgba(0,0,0,0.48);">
              {prod_el}
            </div>
          </div>
          <div style="font-size:94px;font-weight:900;line-height:1.02;letter-spacing:-0.035em;text-align:left;color:{world_text};">
            {dark_hook_spans if world_is_dark else light_hook_spans}
          </div>
        </div>"""

    elif archetype == "human_portrait_metric":
        bg = world_bg if palette else "#101828"
        verified_vals = _extract_verified_metrics(f"{metric_value} {script_text}")
        display_metric = (metric_value or (verified_vals[0] if verified_vals else "")).strip()
        m_label = (metric_label or badge or "VERIFIED").upper()[:24]
        portrait_el = (
            f'<img src="{human_uri}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if human_uri
            else f'<div style="width:100%;height:100%;background:linear-gradient(145deg,#1E293B,#0F172A);display:flex;align-items:center;justify-content:center;">{logo_el}</div>'
        )
        metric_block = (
            f'<div style="font-size:112px;font-weight:900;line-height:0.95;color:{world_accent};letter-spacing:-0.04em;">{html.escape(display_metric[:14])}</div>'
            if display_metric
            else f'<div style="font-size:74px;font-weight:900;line-height:1.0;color:{world_accent};">{html.escape(" ".join(words[:2]).upper())}</div>'
        )
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:grid;grid-template-rows:1fr 560px;gap:28px;align-items:end;">
          <div style="display:flex;flex-direction:column;gap:14px;padding:12px 6px;">
            <span style="width:fit-content;padding:10px 22px;border-radius:12px;background:rgba(255,255,255,0.12);color:{world_muted};font-size:22px;font-weight:800;letter-spacing:0.12em;">{html.escape(m_label)}</span>
            {metric_block}
            <div style="font-size:66px;font-weight:900;line-height:1.05;color:{world_text};letter-spacing:-0.03em;">{html.escape(" ".join(words[:3]).upper())}</div>
          </div>
          <div style="width:920px;height:560px;border-radius:38px;overflow:hidden;border:3px solid {world_accent};box-shadow:0 30px 70px rgba(0,0,0,0.42);">
            {portrait_el}
          </div>
        </div>"""

    elif archetype == "two_subject_comparison":
        bg = world_bg if palette else "#0F172A"
        left_media = (
            f'<img src="{human_uri}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if human_uri
            else f'<div style="width:100%;height:100%;background:linear-gradient(155deg,#334155,#0F172A);display:flex;align-items:center;justify-content:center;font-size:52px;font-weight:900;color:#E2E8F0;">{html.escape((before_label or "BEFORE").upper()[:12])}</div>'
        )
        right_media = (
            f'<img src="{capture_uris[0]}" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
            if capture_uris
            else f'<div style="width:100%;height:100%;background:#FFFFFF;display:flex;align-items:center;justify-content:center;">{logo_el}</div>'
        )
        left_lbl = (subject_name or before_label or "BASELINE")[:18].upper()
        right_lbl = (brand_name or after_label or "NEW APPROACH")[:18].upper()
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;justify-content:center;gap:34px;">
          <div style="text-align:center;font-size:90px;font-weight:900;line-height:1.02;letter-spacing:-0.03em;color:{world_text};">{hook_spans}</div>
          <div style="position:relative;display:grid;grid-template-columns:1fr 1fr;gap:20px;height:600px;">
            <div style="border-radius:30px;overflow:hidden;border:3px solid rgba(255,255,255,0.22);background:{world_surface};display:flex;flex-direction:column;">
              <div style="flex:1;overflow:hidden;">{left_media}</div>
              <div style="padding:18px;text-align:center;font-size:26px;font-weight:900;color:{world_text};background:rgba(15,23,42,0.88);">{html.escape(left_lbl)}</div>
            </div>
            <div style="border-radius:30px;overflow:hidden;border:3px solid {world_accent};background:{world_surface};display:flex;flex-direction:column;">
              <div style="flex:1;overflow:hidden;">{right_media}</div>
              <div style="padding:18px;text-align:center;font-size:26px;font-weight:900;color:#FFFFFF;background:{world_accent};">{html.escape(right_lbl)}</div>
            </div>
            <div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:82px;height:82px;border-radius:999px;background:#FFFFFF;color:#0F172A;font-size:32px;font-weight:900;display:flex;align-items:center;justify-content:center;box-shadow:0 16px 36px rgba(0,0,0,0.4);">VS</div>
          </div>
        </div>"""

    elif archetype == "nano_banana_editorial_hero" and hero_img_uri:
        bg = "#0B0D14"
        safe_inner = f"""
        <div style="position:relative;width:920px;height:1040px;border-radius:42px;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,0.45);display:flex;flex-direction:column;align-items:center;justify-content:flex-end;padding:54px 42px;gap:26px;">
          <img src="{hero_img_uri}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;" />
          <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(11,13,20,0.15) 0%,rgba(11,13,20,0.88) 78%);"></div>
          <span style="position:relative;z-index:4;padding:12px 28px;border-radius:999px;background:{world_accent};color:#FFFFFF;font-size:26px;font-weight:900;">{html.escape(badge)}</span>
          <div style="position:relative;z-index:4;font-size:96px;font-weight:900;line-height:1.05;letter-spacing:-0.03em;text-align:center;">{dark_hook_spans}</div>
        </div>"""

    elif archetype == "versus_clash_split":
        # Strictly source-grounded contrast; zero invented pricing or labels.
        bg = world_bg
        metrics_found = _extract_verified_metrics(f"{' '.join(words)} {script_text}")
        left_tag = (before_label or "LEGACY PATH").upper()[:20]
        right_tag = (after_label or brand_name or "NEW APPROACH").upper()[:20]
        left_val = (before_metric or (metrics_found[0] if len(metrics_found) >= 2 else "")).strip()
        right_val = (after_metric or (metrics_found[1] if len(metrics_found) >= 2 else (metrics_found[0] if len(metrics_found) == 1 else ""))).strip()
        left_val_html = (
            f'<span style="font-size:66px;font-weight:900;color:#DC2626;text-decoration:line-through;">{html.escape(left_val)}</span>'
            if left_val
            else '<span style="font-size:44px;font-weight:800;color:#991B1B;text-align:center;">OLD WORKFLOW</span>'
        )
        right_val_html = (
            f'<span style="font-size:76px;font-weight:900;color:{world_accent};">{html.escape(right_val)}</span>'
            if right_val
            else f'<span style="font-size:44px;font-weight:900;color:{world_accent};text-align:center;">{html.escape(badge[:18])}</span>'
        )
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;">
          <div style="font-size:94px;font-weight:900;line-height:1.04;letter-spacing:-0.03em;text-align:center;">{hook_spans}</div>
          <div style="width:880px;display:grid;grid-template-columns:1fr 1fr;gap:24px;">
            <div style="border-radius:32px;background:#FEE2E2;padding:42px 26px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;border:3px solid #EF4444;">
              <span style="font-size:24px;font-weight:900;color:#991B1B;text-align:center;">{html.escape(left_tag)}</span>
              {left_val_html}
            </div>
            <div style="border-radius:32px;background:#111114;padding:42px 26px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;border:3px solid {world_accent};box-shadow:0 24px 60px rgba(15,23,42,0.28);">
              <div style="width:128px;height:128px;border-radius:32px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;padding:12px;">{logo_el}</div>
              <span style="font-size:24px;font-weight:900;color:#E2E8F0;text-align:center;">{html.escape(right_tag)}</span>
              {right_val_html}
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
        bg = world_bg if palette else "#F5F5F7"
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;">
          <div style="font-size:88px;font-weight:900;line-height:1.06;letter-spacing:-0.03em;text-align:center;">{hook_spans}</div>
          <div style="position:relative;width:880px;height:540px;border-radius:32px;overflow:hidden;border:2px solid rgba(255,255,255,0.9);box-shadow:0 28px 70px rgba(15,23,42,0.16);">
            {cap_bg}
            <div style="position:absolute;left:36px;right:36px;bottom:34px;padding:18px 28px;border-radius:18px;background:{world_accent};color:#FFFFFF;font-size:34px;font-weight:900;text-align:center;">
              {html.escape(badge)}
            </div>
          </div>
        </div>"""

    elif archetype == "github_starburst_proof" and github_stars:
        bg = world_bg if palette else "#0B0D14"
        safe_inner = f"""
        <div style="width:920px;height:1040px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:38px;">
          <span style="padding:12px 30px;border-radius:999px;background:{world_accent};color:#FFFFFF;font-size:28px;font-weight:900;">VERIFIED GITHUB REPO</span>
          <div style="font-size:96px;font-weight:900;line-height:1.05;letter-spacing:-0.03em;text-align:center;">{dark_hook_spans if world_is_dark else light_hook_spans}</div>
          <div style="width:230px;height:230px;border-radius:58px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;box-shadow:0 28px 80px rgba(37,99,235,0.4);">
            {logo_el}
          </div>
          <div style="padding:16px 38px;border-radius:999px;background:#FEF3C7;color:#92400E;font-size:44px;font-weight:900;">
            ★ {html.escape(github_stars)} STARS
          </div>
        </div>"""

    else:
        bg = world_bg if (palette or visual_world) else "#FAF8F5"
        badge_col = world_muted if (palette or visual_world) else "#6B7280"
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


def score_cover_candidate(
    archetype: str,
    words: List[str],
    *,
    source_text: str = "",
    hook_title: str = "",
    recent_archetypes: Optional[List[str]] = None,
    has_human_asset: bool = False,
    has_captures: bool = False,
    has_github_stars: bool = False,
    has_verified_metric: bool = False,
) -> Dict[str, Any]:
    """Score a thumbnail candidate (0..100) across CTR & factual dimensions plus anti-repetition penalty."""
    joined = " ".join(words).strip()
    rejected: List[str] = []

    # Readability (0..20): short punchy 2-3 words read fast on mobile feeds.
    wc = len(words)
    readability = 20 if 2 <= wc <= 3 and len(joined) <= 22 else (16 if wc <= 4 and len(joined) <= 30 else 10)

    # Relevance (0..20): overlap with title/source tokens.
    src_low = f"{hook_title} {source_text}".lower()
    content_w = [w.lower().strip(".,!?") for w in words if len(w) >= 2]
    hits = sum(1 for w in content_w if w in src_low)
    relevance = min(20, 8 + hits * 4) if content_w else 6

    # Visual hierarchy (0..20): reward high-signal visual assets matching archetype.
    visual_hierarchy = 14
    if archetype in {"human_portrait_product", "human_portrait_metric"} and has_human_asset:
        visual_hierarchy = 20
    elif archetype == "live_product_zoom_highlight" and has_captures:
        visual_hierarchy = 19
    elif archetype == "github_starburst_proof" and has_github_stars:
        visual_hierarchy = 19
    elif archetype == "editorial_card_cover":
        visual_hierarchy = 18
    elif archetype == "nano_banana_editorial_hero":
        visual_hierarchy = 18
    elif archetype == "two_subject_comparison":
        visual_hierarchy = 17 if (has_human_asset or has_captures) else 15
    elif archetype == "versus_clash_split":
        visual_hierarchy = 17

    # Emotional interest (0..20).
    emotional_interest = 13
    if has_human_asset and archetype in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"}:
        emotional_interest += 5
    if has_verified_metric and (any(ch.isdigit() or ch in "$%+" for ch in joined) or archetype == "human_portrait_metric"):
        emotional_interest += 2
    if archetype in {"versus_clash_split", "two_subject_comparison"}:
        emotional_interest += 2
    emotional_interest = min(20, emotional_interest)

    # Factual accuracy (0..20): reject ungrounded numbers not present in title/source.
    factual_accuracy = 20
    src_digits = src_low.replace(",", "")
    for num in re.findall(r"\d+", joined.replace(",", "")):
        if num not in src_digits:
            factual_accuracy = 0
            rejected.append(f"ungrounded_number:{num}")
            break

    # Anti-repetition penalty (0..30).
    penalty = 0
    rec = list(recent_archetypes or [])
    if archetype in rec[:4]:
        idx = rec[:4].index(archetype)
        penalty = (26, 20, 14, 10)[min(idx, 3)]

    raw_score = readability + relevance + visual_hierarchy + emotional_interest + factual_accuracy - penalty
    final_score = max(0, min(100, raw_score))
    if rejected:
        final_score = min(final_score, 25)
    return {
        "score": final_score,
        "breakdown": {
            "readability": readability,
            "relevance": relevance,
            "visual_hierarchy": visual_hierarchy,
            "emotional_interest": emotional_interest,
            "factual_accuracy": factual_accuracy,
            "anti_repetition_penalty": penalty,
        },
        "rejected_reasons": rejected,
    }


def _render_html_list_to_jpegs(items: List[Tuple[str, Path, List[str], str]]) -> List[bool]:
    """Render (html, dest_jpg, words, badge) entries inside a single Chromium session with Pillow fallback."""
    results: List[bool] = [False] * len(items)
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                try:
                    browser = p.chromium.launch(headless=True, executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
            try:
                page = browser.new_page(viewport={"width": 1080, "height": 1920})
                for idx, (html_str, dest_jpg, _words, _badge) in enumerate(items):
                    page.set_content(html_str, wait_until="domcontentloaded")
                    raw_bytes = page.screenshot(type="jpeg", quality=88)
                    if len(raw_bytes) > 1_800_000:
                        with Image.open(io.BytesIO(raw_bytes)) as im:
                            buf = io.BytesIO()
                            im.convert("RGB").save(buf, format="JPEG", quality=78, optimize=True)
                            raw_bytes = buf.getvalue()
                    dest_jpg.write_bytes(raw_bytes)
                    results[idx] = dest_jpg.exists() and dest_jpg.stat().st_size > 10_000
            finally:
                browser.close()
        return results
    except Exception:
        fb_order = (0, 1, 5)
        for idx, (_html_str, dest_jpg, words, badge) in enumerate(items):
            pal = _PALETTE_VARIANTS[fb_order[idx % len(fb_order)]]
            bg_rgb = tuple(int(pal["bg"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            acc_rgb = tuple(int(pal["accent"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            fg_rgb = tuple(int(pal["text"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            im = Image.new("RGB", (1080, 1920), bg_rgb)
            draw = ImageDraw.Draw(im)
            font = ImageFont.load_default()
            if idx % 3 == 0:
                draw.rounded_rectangle([80, 440, 1000, 1480], radius=48, fill=bg_rgb, outline=acc_rgb, width=10)
            elif idx % 3 == 1:
                draw.rectangle([0, 0, 1080, 260], fill=acc_rgb)
                draw.rectangle([90, 520, 990, 1380], outline=fg_rgb, width=8)
            else:
                draw.polygon([(0, 0), (1080, 0), (1080, 760), (0, 1020)], fill=acc_rgb)
                draw.rounded_rectangle([110, 640, 970, 1420], radius=36, fill=bg_rgb, outline=fg_rgb, width=6)
            draw.text((160, 620), badge, fill=fg_rgb, font=font)
            draw.text((160, 740), " ".join(words).upper(), fill=fg_rgb, font=font)
            im.save(dest_jpg, format="JPEG", quality=85)
            results[idx] = dest_jpg.exists()
        return results


def _select_three_distinct_archetypes(
    eligible: List[str],
    recent_archetypes: List[str],
) -> List[str]:
    """Pick 3 distinct archetypes preferring fresh ones not in recent_archetypes[:4]."""
    recent_set = set(recent_archetypes[:4])
    fresh = [a for a in eligible if a not in recent_set]
    stale = [a for a in eligible if a in recent_set]
    stale_sorted = sorted(
        stale,
        key=lambda a: recent_archetypes.index(a) if a in recent_archetypes else 999,
        reverse=True,
    )
    pool = fresh + stale_sorted
    chosen: List[str] = []
    for arch in pool:
        if arch not in chosen:
            chosen.append(arch)
        if len(chosen) >= 3:
            break
    for fallback in ("swiss_magazine_minimal", "versus_clash_split", "editorial_card_cover"):
        if len(chosen) >= 3:
            break
        if fallback not in chosen:
            chosen.append(fallback)
    return chosen[:3]


def generate_shorts_cover_candidates(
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
    source_text: str = "",
    human_asset: Optional[Dict[str, Any]] = None,
    approved_assets_dir: Optional[Path] = None,
    allow_network: Optional[bool] = None,
) -> Dict[str, Any]:
    """Render 3 genuinely distinct 1080x1920 Shorts cover candidates, rank them, and copy winner to out_jpg."""
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    words = generate_cover_hook_3_words(hook_title, script_text=script_text) if script_text else _short_cover_hook(hook_title)
    badge = (badge_text or "TECH BREAKDOWN").strip().upper()[:24]
    source_blob = (source_text or script_text or hook_title).strip()
    verified_metrics = _extract_verified_metrics(f"{hook_title} {source_blob}")

    recent = list(recent_archetypes) if recent_archetypes is not None else fetch_recent_cover_archetypes(limit=4)
    cap_uris = [u for u in (_file_to_data_uri(p) for p in (capture_paths or []) if p and Path(p).exists()) if u]
    logo_uri = _file_to_data_uri(logo_path)

    should_fetch_network = bool(source_text.strip()) if allow_network is None else bool(allow_network)
    resolved_asset: Dict[str, Any] = dict(human_asset) if isinstance(human_asset, dict) else {}
    if not resolved_asset and (approved_assets_dir or source_blob):
        try:
            from worker.thumbnail_assets import resolve_thumbnail_subject_asset
            resolved_asset = resolve_thumbnail_subject_asset(
                source_text=source_blob,
                title=hook_title,
                out_dir=out_jpg.parent,
                orientation="portrait",
                approved_assets_dir=approved_assets_dir,
                allow_network=should_fetch_network,
                allow_image_gen=False,
            )
        except Exception:
            resolved_asset = {}

    human_uri = str(resolved_asset.get("data_uri") or "")
    if not human_uri and resolved_asset.get("path") and Path(resolved_asset["path"]).exists():
        human_uri = _file_to_data_uri(Path(resolved_asset["path"]))
    has_human = bool(human_uri)
    subject_name = str(resolved_asset.get("subject_name") or "")
    subject_role = str(resolved_asset.get("subject_role") or "")
    asset_license = str(resolved_asset.get("license") or "")
    asset_source = str(resolved_asset.get("source") or "")
    asset_credit = str(resolved_asset.get("credit") or "")

    # Optional hero image generation only when explicitly allowed and attempted once.
    hero_img_uri = ""
    hero_model = "playwright_html"
    if allow_image_gen:
        try:
            from worker.llm_router import generate_image_with_fallback

            hero_dest = out_jpg.parent / f"{out_jpg.stem}_hero.jpg"
            prompt = (
                f"Clean dramatic 3D editorial studio visual metaphor representing '{hook_title}' ({brand_name or 'software topic'}). "
                "Minimalist studio lighting, high contrast, strictly NO text, NO letters, NO numbers, NO watermarks."
            )
            gen_res = generate_image_with_fallback(prompt, hero_dest, aspect_ratio="1:1")
            if gen_res and gen_res.get("path") and Path(gen_res["path"]).exists():
                hero_img_uri = _file_to_data_uri(Path(gen_res["path"]))
                hero_model = str(gen_res.get("model") or "nano-banana")
        except Exception:
            hero_img_uri = ""

    eligible = _eligible_cover_archetypes(
        has_github_stars=bool(github_stars),
        has_captures=bool(cap_uris),
        allow_image_gen=bool(hero_img_uri),
        has_human_asset=has_human,
        has_metric=bool(verified_metrics),
    )
    chosen_archetypes = _select_three_distinct_archetypes(eligible, recent)
    h_variants = _headline_variants(words, hook_title, brand_name, badge)
    headline_styles = ("standard", "stacked", "standard")
    # Pick 3 distinct palettes (skip warm ivory for non-editorial if already used by editorial_card_cover).
    palettes: List[Dict[str, Any]] = []
    for idx, arch in enumerate(chosen_archetypes):
        if arch == "editorial_card_cover":
            palettes.append(_PALETTE_VARIANTS[1])  # warm_ivory_terracotta
        else:
            candidates_p = [p for p in _PALETTE_VARIANTS if p not in palettes and not (arch != "editorial_card_cover" and p["name"] == "warm_ivory_terracotta")]
            palettes.append(candidates_p[idx % len(candidates_p)] if candidates_p else _PALETTE_VARIANTS[idx % len(_PALETTE_VARIANTS)])

    render_jobs: List[Tuple[str, Path, List[str], str]] = []
    cand_paths: List[Path] = []
    cand_meta_draft: List[Dict[str, Any]] = []

    for idx, arch in enumerate(chosen_archetypes):
        cand_path = out_jpg.parent / f"cover_cand_{idx + 1}.jpg"
        cand_paths.append(cand_path)
        c_words = h_variants[idx]
        c_pal = palettes[idx]
        c_model = hero_model if arch == "nano_banana_editorial_hero" and hero_img_uri else "playwright_html"
        html_str = _build_archetype_html(
            archetype=arch,
            words=c_words,
            badge=badge,
            brand_name=brand_name,
            logo_uri=logo_uri,
            capture_uris=cap_uris,
            hero_img_uri=hero_img_uri,
            github_stars=github_stars,
            accent_hex=accent_hex,
            visual_world="" if idx > 0 else visual_world,
            script_text=(hook_subline or script_text),
            human_uri=human_uri,
            subject_name=subject_name,
            subject_role=subject_role,
            metric_value=verified_metrics[0] if verified_metrics else "",
            metric_label=badge,
            palette=c_pal,
            headline_style=headline_styles[idx],
        )
        sc = score_cover_candidate(
            arch,
            c_words,
            source_text=source_blob,
            hook_title=hook_title,
            recent_archetypes=recent,
            has_human_asset=has_human,
            has_captures=bool(cap_uris),
            has_github_stars=bool(github_stars),
            has_verified_metric=bool(verified_metrics),
        )
        render_jobs.append((html_str, cand_path, c_words, badge))
        cand_meta_draft.append({
            "index": idx + 1,
            "archetype": arch,
            "cover_model": c_model,
            "headline": " ".join(c_words),
            "palette": c_pal["name"],
            "headline_style": headline_styles[idx],
            "path": str(cand_path),
            "score": sc["score"],
            "breakdown": sc["breakdown"],
            "rejected_reasons": sc["rejected_reasons"],
            "asset_license": asset_license if arch in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"} else "",
            "subject_name": subject_name if arch in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"} else "",
            "asset_source": asset_source if arch in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"} else "",
            "asset_credit": asset_credit if arch in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"} else "",
        })

    rendered_flags = _render_html_list_to_jpegs(render_jobs)
    for meta, ok_flag in zip(cand_meta_draft, rendered_flags):
        meta["ok"] = bool(ok_flag)

    valid_cands = [m for m in cand_meta_draft if m["ok"]]
    winner = max(
        valid_cands or cand_meta_draft,
        key=lambda m: (0 if m["rejected_reasons"] else 1, m["score"], -m["index"]),
    )
    winner_path = Path(winner["path"])
    if winner_path.exists():
        shutil.copy2(winner_path, out_jpg)

    return {
        "ok": out_jpg.exists() and out_jpg.stat().st_size > 10_000,
        "path": str(out_jpg),
        "cover_archetype": winner["archetype"],
        "cover_model": winner["cover_model"],
        "candidates_meta": cand_meta_draft,
        "candidate_paths": [str(p) for p in cand_paths],
        "asset_license": winner.get("asset_license", ""),
        "subject_name": winner.get("subject_name", ""),
        "asset_source": winner.get("asset_source", ""),
        "asset_credit": winner.get("asset_credit", ""),
    }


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
    source_text: str = "",
    human_asset: Optional[Dict[str, Any]] = None,
    approved_assets_dir: Optional[Path] = None,
    allow_network: Optional[bool] = None,
) -> Dict[str, Any]:
    """Render 3 distinct 1080x1920 Shorts cover candidates (<1.8 MB), save winner to out_jpg, return full meta."""
    return generate_shorts_cover_candidates(
        out_jpg=out_jpg,
        hook_title=hook_title,
        badge_text=badge_text,
        brand_name=brand_name,
        logo_path=logo_path,
        capture_paths=capture_paths,
        github_stars=github_stars,
        accent_hex=accent_hex,
        recent_archetypes=recent_archetypes,
        allow_image_gen=allow_image_gen,
        visual_world=visual_world,
        script_text=script_text,
        hook_subline=hook_subline,
        source_text=source_text,
        human_asset=human_asset,
        approved_assets_dir=approved_assets_dir,
        allow_network=allow_network,
    )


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
