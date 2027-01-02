"""
Multi-Archetype 1280x720 Long-Form Thumbnail Generator (`worker/longform_thumbnail.py`).
Completely isolated from 9:16 Shorts (`thumbnail_designer.py`).
Generates and ranks 3 substantially distinct widescreen thumbnail candidates per video across:
  1. human_portrait_product
  2. human_portrait_metric
  3. two_subject_comparison
  4. cinematic_hardware_reveal
  5. technical_demo
  6. documentary_evidence
  7. minimal_typography_led
  8. editorial_ivory_card (warm ivory #F5F1E8 dot-grid option; ZERO static fake bars)

Zero hardcoded fake prices, labels, or fabricated chart widths.
"""

from __future__ import annotations

import base64
import html as _html
import io
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

LONGFORM_COVER_ARCHETYPES: Tuple[str, ...] = (
    "human_portrait_product",
    "human_portrait_metric",
    "two_subject_comparison",
    "cinematic_hardware_reveal",
    "technical_demo",
    "documentary_evidence",
    "minimal_typography_led",
    "editorial_ivory_card",
)

_METRIC_RE = re.compile(
    r"(?:\$\s?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:k|m|b|mo|yr|/mo|/yr))?|"
    r"₹\s?\d+(?:,\d{3})*(?:\.\d+)?|"
    r"\d+(?:\.\d+)?%|"
    r"\d+(?:\.\d+)?x\b|"
    r"\d+(?:\.\d+)?\s*(?:ms|s|sec|GB|GiB|MB|MiB|TB|k)\b)",
    re.I,
)
_LF_PALETTES: Tuple[Dict[str, Any], ...] = (
    {"name": "obsidian_cyan", "bg": "#090D16", "surface": "#121A2B", "text": "#F8FAFC", "muted": "#94A3B8", "accent": "#38BDF8", "is_dark": True},
    {"name": "warm_ivory_terracotta", "bg": "#F5F1E8", "surface": "#FFFFFF", "text": "#0F172A", "muted": "#475569", "accent": "#C2410C", "is_dark": False},
    {"name": "deep_slate_emerald", "bg": "#0A1514", "surface": "#132624", "text": "#F0FDF4", "muted": "#A7F3D0", "accent": "#10B981", "is_dark": True},
    {"name": "archival_paper_ink", "bg": "#F2ECE1", "surface": "#FFFDF8", "text": "#18181B", "muted": "#52525B", "accent": "#B45309", "is_dark": False},
    {"name": "cobalt_swiss", "bg": "#0F2D5E", "surface": "#163B78", "text": "#FFFFFF", "muted": "#BFDBFE", "accent": "#FBBF24", "is_dark": True},
    {"name": "charcoal_crimson", "bg": "#111114", "surface": "#1C1C22", "text": "#FAF8F5", "muted": "#D1D5DB", "accent": "#EF4444", "is_dark": True},
)


def _file_to_data_uri(path: Optional[Path]) -> str:
    if not path or not Path(path).exists():
        return ""
    p = Path(path)
    raw = p.read_bytes()
    ext = p.suffix.lower()
    mime = "image/svg+xml" if ext == ".svg" else ("image/png" if ext == ".png" else "image/jpeg")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _extract_verified_metrics(text: str) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for m in _METRIC_RE.finditer(str(text or "")):
        tok = re.sub(r"\s+", " ", m.group(0)).strip()
        key = tok.lower()
        if key not in seen:
            seen.add(key)
            out.append(tok)
    return out


def _concise_headline(raw: str, max_words: int = 5) -> str:
    cleaned = re.sub(r"[^\w$₹%+\-'/ ]+", " ", str(raw or "")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned or "Deep Dive"
    return " ".join(words[:max_words]).rstrip(" ,;:-")


def _extract_evidence_excerpt(source_text: str, storyboard: Optional[Dict[str, Any]] = None) -> str:
    for raw in re.split(r"[\n\r]+", str(source_text or "")):
        s = re.sub(r"\s+", " ", raw).strip(" -•*\t")
        if 35 <= len(s) <= 180:
            return s
    chapters = (storyboard or {}).get("chapters") or []
    if chapters and isinstance(chapters[0], dict):
        beats = chapters[0].get("beats") or []
        if beats and isinstance(beats[0], dict):
            spoken = str(beats[0].get("spoken_text") or "").strip()
            if spoken:
                return spoken[:150]
    title = str((storyboard or {}).get("title") or "").strip()
    return title[:120] if title else "Verified technical notes"


def _extract_chapter_labels(storyboard: Optional[Dict[str, Any]]) -> List[str]:
    labels: List[str] = []
    for ch in (storyboard or {}).get("chapters") or []:
        if not isinstance(ch, dict):
            continue
        lbl = str(ch.get("title") or ch.get("chapter_title") or ch.get("label") or "").strip()
        if lbl:
            labels.append(lbl[:34])
        if len(labels) >= 3:
            break
    if not labels:
        for sc in (storyboard or {}).get("scenes") or []:
            if not isinstance(sc, dict):
                continue
            lbl = str(sc.get("headline") or "").strip()
            if lbl and lbl not in labels:
                labels.append(lbl[:34])
            if len(labels) >= 3:
                break
    return labels


def fetch_recent_longform_cover_archetypes(sb: Any, exclude_job_id: str = "", limit: int = 6) -> List[str]:
    """Query recent long_16x9 video_jobs cover_archetype values for anti-repetition."""
    if sb is None:
        return []
    fetch_n = min(40, max(limit * 4, 16))
    rows: List[Dict[str, Any]] = []
    try:
        res = (
            sb.table("video_jobs")
            .select("id, format_mode, storyboard_json")
            .in_("status", ["awaiting_review", "uploading", "published"])
            .order("created_at", desc=True)
            .limit(fetch_n)
            .execute()
        )
        rows = res.data or []
    except Exception:
        try:
            res = (
                sb.table("video_jobs")
                .select("id, storyboard_json")
                .in_("status", ["awaiting_review", "uploading", "published"])
                .order("created_at", desc=True)
                .limit(fetch_n)
                .execute()
            )
            rows = res.data or []
        except Exception:
            return []

    out: List[str] = []
    for row in rows:
        if exclude_job_id and str(row.get("id") or "") == str(exclude_job_id):
            continue
        sb_json = row.get("storyboard_json") if isinstance(row.get("storyboard_json"), dict) else {}
        meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
        row_fmt = str(row.get("format_mode") or meta.get("format_mode") or "").strip()
        if row_fmt != "long_16x9":
            continue
        arch = str(meta.get("cover_archetype") or "").strip()
        if arch:
            out.append(arch)
            if len(out) >= limit:
                break
    return out


def build_longform_thumbnail_html(
    metric_text: str,
    circled_word: str = "",
    category_badge: str = "TECHNICAL BRIEF",
    tool_name: str = "Deep Dive",
    card_subtitle: str = "Verified Breakdown",
    *,
    archetype: str = "editorial_ivory_card",
    headline: str = "",
    human_uri: str = "",
    subject_name: str = "",
    subject_role: str = "",
    capture_uri: str = "",
    logo_uri: str = "",
    secondary_uri: str = "",
    evidence_excerpt: str = "",
    chapter_labels: Optional[List[str]] = None,
    palette: Optional[Dict[str, Any]] = None,
) -> str:
    """Build a 1280x720 HTML composition for the requested long-form archetype (zero hardcoded fake metrics or bars)."""
    pal = palette or _LF_PALETTES[1 if archetype in {"editorial_ivory_card", "documentary_evidence"} else 0]
    bg = pal["bg"]
    surface = pal["surface"]
    text = pal["text"]
    muted = pal["muted"]
    accent = pal["accent"]

    safe_cat = _html.escape((category_badge or "TECHNICAL BRIEF")[:24].upper())
    safe_tool = _html.escape((tool_name or "Deep Dive")[:26])
    safe_sub = _html.escape((card_subtitle or "Verified Breakdown")[:54])
    safe_headline = _html.escape((headline or metric_text or tool_name or "Deep Dive")[:42])
    safe_metric = _html.escape((metric_text or "").strip()[:22])
    safe_word = _html.escape((circled_word or "").strip()[:18].upper())
    initial = _html.escape((tool_name or "F").strip()[:1].upper())

    logo_block = (
        f'<img src="{logo_uri}" alt="" style="width:72px;height:72px;object-fit:contain;" />'
        if logo_uri
        else f'<span style="font-size:48px;font-weight:900;color:#FFFFFF;">{initial}</span>'
    )
    portrait_img = (
        f'<img src="{human_uri}" alt="" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
        if human_uri
        else f'<div style="width:100%;height:100%;background:linear-gradient(155deg,{accent}44,{surface});display:flex;align-items:center;justify-content:center;">{logo_block}</div>'
    )
    capture_img = (
        f'<img src="{capture_uri}" alt="" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />'
        if capture_uri
        else (
            f'<div style="width:100%;height:100%;background:linear-gradient(145deg,#1E293B,#0F172A);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;padding:28px;">'
            f'<div style="width:92px;height:92px;border-radius:24px;background:{accent};display:flex;align-items:center;justify-content:center;">{logo_block}</div>'
            f'<div style="font-size:32px;font-weight:900;color:#F8FAFC;text-align:center;">{safe_tool}</div>'
            f'</div>'
        )
    )

    if archetype == "human_portrait_product":
        sub_tag = _html.escape((f"{subject_name} • {subject_role}".strip(" •") if (subject_name or subject_role) else category_badge)[:32].upper())
        body = f"""
        <div class="canvas" style="background:{bg};color:{text};padding:48px 56px;display:grid;grid-template-columns:460px 1fr;gap:44px;align-items:center;">
          <div style="position:relative;height:624px;border-radius:30px;overflow:hidden;border:3px solid {accent};box-shadow:0 28px 64px rgba(0,0,0,0.45);">
            {portrait_img}
            <div style="position:absolute;left:20px;bottom:20px;padding:8px 16px;border-radius:999px;background:rgba(9,13,22,0.82);color:#F8FAFC;font-size:16px;font-weight:800;letter-spacing:0.06em;">{sub_tag}</div>
          </div>
          <div style="display:flex;flex-direction:column;justify-content:space-between;height:600px;padding:12px 0;">
            <div style="display:flex;flex-direction:column;gap:22px;">
              <div style="width:fit-content;padding:10px 22px;border-radius:999px;background:{accent};color:#090D16;font-size:19px;font-weight:900;letter-spacing:0.1em;">{safe_cat}</div>
              <div style="font-size:74px;font-weight:900;line-height:1.02;letter-spacing:-0.035em;">{safe_headline}</div>
            </div>
            <div style="height:260px;border-radius:26px;overflow:hidden;border:2px solid rgba(255,255,255,0.16);box-shadow:0 20px 44px rgba(0,0,0,0.35);">
              {capture_img}
            </div>
          </div>
        </div>"""

    elif archetype == "human_portrait_metric":
        metric_html = (
            f'<div style="font-size:120px;font-weight:900;line-height:0.95;color:{accent};letter-spacing:-0.045em;">{safe_metric}</div>'
            if safe_metric
            else f'<div style="font-size:80px;font-weight:900;line-height:1.0;color:{accent};letter-spacing:-0.035em;">{safe_headline}</div>'
        )
        body = f"""
        <div class="canvas" style="background:{bg};color:{text};padding:52px 60px;display:grid;grid-template-columns:1.15fr 0.85fr;gap:40px;align-items:center;">
          <div style="display:flex;flex-direction:column;gap:24px;">
            <div style="width:fit-content;padding:10px 20px;border-radius:10px;background:{surface};border:2px solid {accent};color:{accent};font-size:19px;font-weight:900;letter-spacing:0.1em;">{safe_cat}</div>
            {metric_html}
            <div style="font-size:44px;font-weight:800;line-height:1.15;color:{text};">{safe_headline if safe_metric else safe_sub}</div>
            {f'<div style="font-size:24px;font-weight:700;color:{muted};">{_html.escape(subject_name)}</div>' if subject_name else ''}
          </div>
          <div style="height:616px;border-radius:30px;overflow:hidden;border:3px solid rgba(255,255,255,0.18);box-shadow:0 28px 64px rgba(0,0,0,0.42);">
            {portrait_img}
          </div>
        </div>"""

    elif archetype == "two_subject_comparison":
        left_lbl = _html.escape((subject_name or "BASELINE")[:20].upper())
        right_lbl = _html.escape((tool_name or "NEW STACK")[:20].upper())
        right_media = secondary_uri and f'<img src="{secondary_uri}" alt="" style="width:100%;height:100%;object-fit:cover;object-position:top center;" />' or capture_img
        body = f"""
        <div class="canvas" style="position:relative;background:{bg};color:{text};display:grid;grid-template-columns:1fr 1fr;">
          <div style="position:relative;overflow:hidden;border-right:4px solid #FFFFFF;">
            {portrait_img}
            <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(9,13,22,0.18),rgba(9,13,22,0.72));"></div>
            <div style="position:absolute;left:36px;bottom:34px;padding:10px 22px;border-radius:12px;background:#111827;color:#FFFFFF;font-size:24px;font-weight:900;">{left_lbl}</div>
          </div>
          <div style="position:relative;overflow:hidden;border-left:4px solid #FFFFFF;">
            {right_media}
            <div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(9,13,22,0.18),rgba(9,13,22,0.72));"></div>
            <div style="position:absolute;right:36px;bottom:34px;padding:10px 22px;border-radius:12px;background:{accent};color:#090D16;font-size:24px;font-weight:900;">{right_lbl}</div>
          </div>
          <div style="position:absolute;left:50%;top:42px;transform:translateX(-50%);padding:12px 30px;border-radius:999px;background:rgba(9,13,22,0.92);color:#FFFFFF;border:2px solid rgba(255,255,255,0.28);font-size:34px;font-weight:900;white-space:nowrap;">{safe_headline}</div>
          <div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:86px;height:86px;border-radius:999px;background:#FFFFFF;color:#0F172A;font-size:30px;font-weight:900;display:flex;align-items:center;justify-content:center;box-shadow:0 16px 40px rgba(0,0,0,0.45);">VS</div>
        </div>"""

    elif archetype == "cinematic_hardware_reveal":
        body = f"""
        <div class="canvas" style="position:relative;background:radial-gradient(circle at 72% 46%, {accent}33 0%, #090C12 58%);color:#F8FAFC;padding:60px 68px;display:flex;flex-direction:column;justify-content:space-between;">
          <div style="display:flex;justify-content:space-between;align-items:center;z-index:2;">
            <span style="padding:10px 22px;border-radius:999px;background:rgba(255,255,255,0.12);border:1px solid rgba(255,255,255,0.24);font-size:18px;font-weight:800;letter-spacing:0.12em;">{safe_cat}</span>
            {f'<span style="font-size:28px;font-weight:900;color:{accent};">{safe_metric}</span>' if safe_metric else ''}
          </div>
          <div style="position:absolute;right:56px;top:96px;width:540px;height:520px;border-radius:32px;overflow:hidden;border:2px solid {accent}88;box-shadow:0 0 90px {accent}33;">
            {capture_img if capture_uri else portrait_img}
          </div>
          <div style="position:relative;z-index:3;max-width:640px;display:flex;flex-direction:column;gap:18px;">
            <div style="font-size:80px;font-weight:900;line-height:1.02;letter-spacing:-0.04em;">{safe_headline}</div>
            <div style="font-size:26px;font-weight:600;color:#CBD5E1;">{safe_sub}</div>
          </div>
        </div>"""

    elif archetype == "technical_demo":
        body = f"""
        <div class="canvas" style="background:{bg};color:{text};padding:52px 58px;display:grid;grid-template-columns:460px 1fr;gap:38px;align-items:center;">
          <div style="display:flex;flex-direction:column;gap:22px;">
            <span style="width:fit-content;padding:9px 18px;border-radius:8px;background:{accent};color:#090D16;font-size:18px;font-weight:900;letter-spacing:0.08em;">{safe_cat}</span>
            <div style="font-size:66px;font-weight:900;line-height:1.04;letter-spacing:-0.03em;">{safe_headline}</div>
            <div style="font-size:23px;font-weight:600;color:{muted};">{safe_sub}</div>
          </div>
          <div style="height:560px;border-radius:22px;overflow:hidden;background:#0F172A;border:2px solid rgba(255,255,255,0.16);box-shadow:0 28px 70px rgba(0,0,0,0.45);display:flex;flex-direction:column;">
            <div style="height:44px;background:#1E293B;padding:0 18px;display:flex;align-items:center;gap:10px;">
              <span style="width:12px;height:12px;border-radius:999px;background:#EF4444;"></span>
              <span style="width:12px;height:12px;border-radius:999px;background:#F59E0B;"></span>
              <span style="width:12px;height:12px;border-radius:999px;background:#10B981;"></span>
              <span style="margin-left:10px;font-size:15px;font-weight:700;color:#CBD5E1;">{safe_tool}</span>
            </div>
            <div style="flex:1;overflow:hidden;">{capture_img}</div>
          </div>
        </div>"""

    elif archetype == "documentary_evidence":
        safe_excerpt = _html.escape((evidence_excerpt or card_subtitle or tool_name)[:160])
        body = f"""
        <div class="canvas" style="background:{bg};color:{text};padding:56px 64px;display:grid;grid-template-columns:1.05fr 0.95fr;gap:46px;align-items:center;background-image:linear-gradient(rgba(24,24,27,0.04) 1px,transparent 1px),linear-gradient(90deg,rgba(24,24,27,0.04) 1px,transparent 1px);background-size:32px 32px;">
          <div style="display:flex;flex-direction:column;gap:24px;">
            <span style="width:fit-content;padding:8px 18px;background:{text};color:{surface};font-size:18px;font-weight:900;letter-spacing:0.12em;">{safe_cat}</span>
            <div style="font-size:70px;font-weight:900;line-height:1.04;letter-spacing:-0.03em;">{safe_headline}</div>
            {f'<div style="display:inline-block;width:fit-content;padding:8px 20px;border:4px solid {accent};color:{accent};font-size:40px;font-weight:900;">{safe_metric}</div>' if safe_metric else ''}
          </div>
          <div style="background:{surface};border:2px solid rgba(24,24,27,0.18);border-radius:16px;padding:38px;transform:rotate(-2deg);box-shadow:0 28px 56px rgba(24,24,27,0.16);display:flex;flex-direction:column;gap:20px;">
            <div style="font-size:16px;font-weight:900;letter-spacing:0.14em;color:{accent};">SOURCE RECORD</div>
            <div style="font-size:28px;font-weight:700;line-height:1.35;color:{text};font-family:Georgia,serif;">&ldquo;{safe_excerpt}&rdquo;</div>
            <div style="height:2px;background:rgba(24,24,27,0.14);"></div>
            <div style="font-size:18px;font-weight:800;color:{muted};">{safe_tool}</div>
          </div>
        </div>"""

    elif archetype == "minimal_typography_led":
        body = f"""
        <div class="canvas" style="background:{bg};color:{text};padding:72px 80px;display:flex;flex-direction:column;justify-content:space-between;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:22px;font-weight:900;letter-spacing:0.16em;color:{accent};">{safe_cat}</span>
            <span style="font-size:22px;font-weight:800;color:{muted};">{safe_tool}</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:22px;">
            <div style="width:96px;height:10px;background:{accent};border-radius:999px;"></div>
            <div style="font-size:104px;font-weight:900;line-height:0.96;letter-spacing:-0.045em;max-width:1040px;">{safe_headline}</div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:30px;font-weight:700;color:{muted};">{safe_sub}</span>
            {f'<span style="padding:14px 30px;border-radius:999px;background:{accent};color:#090D16;font-size:38px;font-weight:900;">{safe_metric}</span>' if safe_metric else ''}
          </div>
        </div>"""

    else:
        # editorial_ivory_card — warm ivory dot-grid option with real capture/outline (no static fake bars).
        ch_rows = chapter_labels or []
        if capture_uri:
            card_body = f'<div style="width:100%;height:260px;border-radius:18px;overflow:hidden;border:1px solid rgba(15,23,42,0.12);">{capture_img}</div>'
        elif ch_rows:
            items_html = "".join(
                f'<div style="padding:14px 18px;border-radius:14px;background:#F8FAFC;border:1px solid rgba(15,23,42,0.10);font-size:20px;font-weight:700;color:#0F172A;">'
                f'<span style="color:#C2410C;font-weight:900;margin-right:10px;">0{i + 1}</span>{_html.escape(lbl)}</div>'
                for i, lbl in enumerate(ch_rows[:3])
            )
            card_body = f'<div style="display:flex;flex-direction:column;gap:12px;">{items_html}</div>'
        else:
            card_body = (
                f'<div style="padding:24px;border-radius:18px;background:#F8FAFC;border:1px solid rgba(15,23,42,0.10);'
                f'font-size:22px;font-weight:700;color:#334155;line-height:1.4;">{safe_sub}</div>'
            )
        accent_word_html = (
            f'<div style="position:relative;display:inline-block;padding:10px 26px;">'
            f'<div style="position:absolute;inset:-4px -10px;border:6px solid #C2410C;border-radius:999px;transform:rotate(-1.8deg);"></div>'
            f'<div style="position:relative;font-size:66px;font-weight:900;color:#9A3412;letter-spacing:-0.03em;">{safe_word}</div>'
            f'</div>'
            if safe_word
            else ""
        )
        primary_display = safe_metric if safe_metric else safe_headline
        body = f"""
        <div class="canvas" style="background:#F5F1E8;color:#111827;padding:58px 64px;display:grid;grid-template-columns:1.1fr 0.9fr;gap:40px;align-items:center;background-image:radial-gradient(rgba(17,24,39,0.06) 1.5px,transparent 1.5px);background-size:22px 22px;">
          <div style="display:flex;flex-direction:column;align-items:flex-start;gap:28px;">
            <div style="background:#111827;color:#F9FAFB;font-size:20px;font-weight:800;letter-spacing:0.1em;padding:10px 22px;border-radius:999px;">{safe_cat}</div>
            <div style="font-size:88px;font-weight:900;line-height:0.98;letter-spacing:-0.04em;color:#0F172A;">{primary_display}</div>
            {accent_word_html}
          </div>
          <div style="position:relative;display:flex;justify-content:center;align-items:center;">
            <div style="width:450px;min-height:460px;background:#FFFFFF;border:2px solid rgba(17,24,39,0.12);border-radius:32px;padding:34px;transform:rotate(2.8deg);box-shadow:0 32px 64px rgba(17,24,39,0.14);display:flex;flex-direction:column;justify-content:space-between;gap:20px;">
              <div style="display:flex;flex-direction:column;gap:10px;">
                <div style="width:fit-content;background:#EFF6FF;color:#1D4ED8;font-size:15px;font-weight:800;padding:6px 14px;border-radius:999px;">{safe_cat}</div>
                <div style="font-size:34px;font-weight:900;color:#0F172A;line-height:1.12;">{safe_tool}</div>
              </div>
              {card_body}
            </div>
            <div style="position:absolute;left:-14px;bottom:-18px;width:96px;height:96px;border-radius:26px;background:#0F172A;color:#FFFFFF;font-size:44px;font-weight:900;display:flex;align-items:center;justify-content:center;box-shadow:0 20px 40px rgba(15,23,42,0.28);border:4px solid #F5F1E8;transform:rotate(-4deg);">{logo_block}</div>
          </div>
        </div>"""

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
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .canvas {{ width: 1280px; height: 720px; overflow: hidden; }}
  </style>
</head>
<body>
  {body}
</body>
</html>"""


def _score_longform_candidate(
    archetype: str,
    headline: str,
    *,
    title: str = "",
    source_text: str = "",
    recent_archetypes: Optional[List[str]] = None,
    has_human_asset: bool = False,
    has_capture: bool = False,
    has_metric: bool = False,
) -> Dict[str, Any]:
    rejected: List[str] = []
    words = headline.split()
    readability = 20 if 2 <= len(words) <= 5 and len(headline) <= 38 else (16 if len(words) <= 7 else 11)

    src_low = f"{title} {source_text}".lower()
    rel_toks = [w.lower().strip(".,!?") for w in words if len(w) >= 3]
    hits = sum(1 for t in rel_toks if t in src_low)
    relevance = min(20, 8 + hits * 3) if rel_toks else 6

    visual_hierarchy = 15
    if archetype in {"human_portrait_product", "human_portrait_metric"} and has_human_asset:
        visual_hierarchy = 20
    elif archetype == "technical_demo" and has_capture:
        visual_hierarchy = 19
    elif archetype in {"cinematic_hardware_reveal", "documentary_evidence"}:
        visual_hierarchy = 18
    elif archetype == "two_subject_comparison":
        visual_hierarchy = 18 if (has_human_asset or has_capture) else 16
    elif archetype == "editorial_ivory_card":
        visual_hierarchy = 17
    elif archetype == "minimal_typography_led":
        visual_hierarchy = 16

    emotional_interest = 13
    if has_human_asset and archetype in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"}:
        emotional_interest += 5
    if has_metric and archetype in {"human_portrait_metric", "cinematic_hardware_reveal", "editorial_ivory_card"}:
        emotional_interest += 2
    if archetype in {"two_subject_comparison", "documentary_evidence"}:
        emotional_interest += 2
    emotional_interest = min(20, emotional_interest)

    factual_accuracy = 20
    src_digits = src_low.replace(",", "")
    for num in re.findall(r"\d+", headline.replace(",", "")):
        if num not in src_digits:
            factual_accuracy = 0
            rejected.append(f"ungrounded_number:{num}")
            break

    penalty = 0
    rec = list(recent_archetypes or [])
    if archetype in rec[:5]:
        idx = rec[:5].index(archetype)
        penalty = (26, 20, 15, 11, 8)[min(idx, 4)]

    total = max(0, min(100, readability + relevance + visual_hierarchy + emotional_interest + factual_accuracy - penalty))
    if rejected:
        total = min(total, 25)
    return {
        "score": total,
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


def _select_three_longform_archetypes(
    recent_archetypes: List[str],
    has_human: bool,
    has_metric: bool,
    has_capture: bool,
) -> List[str]:
    eligible: List[str] = []
    for arch in LONGFORM_COVER_ARCHETYPES:
        if arch == "human_portrait_product" and not has_human:
            continue
        if arch == "human_portrait_metric" and not (has_human and has_metric):
            continue
        if arch == "technical_demo" and not has_capture:
            # Allow technical_demo even without capture when pool is tight? Keep eligible as secondary fallback.
            pass
        eligible.append(arch)
    recent_set = set(recent_archetypes[:5])
    fresh = [a for a in eligible if a not in recent_set]
    stale = sorted(
        [a for a in eligible if a in recent_set],
        key=lambda a: recent_archetypes.index(a) if a in recent_archetypes else 999,
        reverse=True,
    )
    pool = fresh + stale
    chosen: List[str] = []
    for arch in pool:
        if arch not in chosen:
            chosen.append(arch)
        if len(chosen) >= 3:
            break
    return chosen[:3]


def _render_longform_batch(items: List[Tuple[str, Path, str, str]]) -> List[bool]:
    out_flags: List[bool] = [False] * len(items)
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
                page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
                for idx, (html_str, dest_path, _hl, _cat) in enumerate(items):
                    page.set_content(html_str, wait_until="domcontentloaded")
                    img_type = "jpeg" if dest_path.suffix.lower() in {".jpg", ".jpeg"} else "png"
                    kwargs: Dict[str, Any] = {"path": str(dest_path), "type": img_type}
                    if img_type == "jpeg":
                        kwargs["quality"] = 88
                    page.screenshot(**kwargs)
                    out_flags[idx] = dest_path.exists() and dest_path.stat().st_size > 5_000
            finally:
                browser.close()
        return out_flags
    except Exception:
        fb_order = (0, 1, 4)
        for idx, (_html_str, dest_path, headline, category) in enumerate(items):
            pal = _LF_PALETTES[fb_order[idx % len(fb_order)]]
            bg_rgb = tuple(int(pal["bg"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            acc_rgb = tuple(int(pal["accent"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            fg_rgb = tuple(int(pal["text"].lstrip("#")[j:j + 2], 16) for j in (0, 2, 4))
            im = Image.new("RGB", (1280, 720), bg_rgb)
            draw = ImageDraw.Draw(im)
            font = ImageFont.load_default()
            if idx % 3 == 0:
                draw.rectangle([48, 48, 1232, 672], outline=acc_rgb, width=8)
            elif idx % 3 == 1:
                draw.rectangle([0, 0, 1280, 140], fill=acc_rgb)
                draw.rectangle([48, 180, 1232, 672], outline=fg_rgb, width=6)
            else:
                draw.rectangle([760, 0, 1280, 720], fill=acc_rgb)
                draw.rectangle([48, 48, 712, 672], outline=fg_rgb, width=6)
            draw.text((96, 120), category, fill=acc_rgb if idx % 3 != 1 else fg_rgb, font=font)
            draw.text((96, 240), headline, fill=fg_rgb, font=font)
            fmt = "JPEG" if dest_path.suffix.lower() in {".jpg", ".jpeg"} else "PNG"
            im.save(dest_path, format=fmt)
            out_flags[idx] = dest_path.exists()
        return out_flags


def generate_longform_thumbnail_candidates(
    out_path: Path,
    storyboard: Dict[str, Any],
    source_text: str = "",
    logo_path: Optional[Path] = None,
    capture_paths: Optional[List[Path]] = None,
    sb: Any = None,
    recent_archetypes: Optional[List[str]] = None,
    human_asset: Optional[Dict[str, Any]] = None,
    allow_image_gen: bool = False,
    approved_assets_dir: Optional[Path] = None,
    allow_network: Optional[bool] = None,
) -> Dict[str, Any]:
    """Render 3 distinct 1280x720 long-form thumbnails, rank them, write winner to out_path, and return metadata."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    title = str(storyboard.get("title") or storyboard.get("hero_tool_name") or "Deep Dive").strip()
    tool_name = str(storyboard.get("hero_tool_name") or title or "Deep Dive").strip()
    category_badge = str(storyboard.get("thumbnail_category") or "TECHNICAL BRIEF").strip().upper()
    explicit_metric = str(storyboard.get("thumbnail_metric") or "").strip()
    explicit_circled = str(storyboard.get("thumbnail_circled_word") or "").strip()
    src_blob = (source_text or str(storyboard.get("source_text") or "")).strip()
    verified_metrics = _extract_verified_metrics(f"{explicit_metric} {title} {src_blob}")
    metric_text = explicit_metric or (verified_metrics[0] if verified_metrics else "")

    exclude_job_id = str(storyboard.get("job_id") or (storyboard.get("meta") or {}).get("job_id") or "")
    recent = list(recent_archetypes) if recent_archetypes is not None else fetch_recent_longform_cover_archetypes(sb, exclude_job_id=exclude_job_id)

    cap_list = [Path(p) for p in (capture_paths or []) if p and Path(p).exists()]
    capture_uri = _file_to_data_uri(cap_list[0]) if cap_list else ""
    secondary_uri = _file_to_data_uri(cap_list[1]) if len(cap_list) > 1 else ""
    logo_uri = _file_to_data_uri(logo_path)

    should_fetch_network = bool(src_blob) if allow_network is None else bool(allow_network)
    resolved_asset: Dict[str, Any] = dict(human_asset) if isinstance(human_asset, dict) else {}
    if not resolved_asset and (approved_assets_dir or src_blob):
        try:
            from worker.thumbnail_assets import resolve_thumbnail_subject_asset
            resolved_asset = resolve_thumbnail_subject_asset(
                source_text=src_blob,
                title=title,
                out_dir=out_path.parent,
                orientation="landscape",
                approved_assets_dir=approved_assets_dir,
                allow_network=should_fetch_network,
                allow_image_gen=allow_image_gen,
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

    chosen_archetypes = _select_three_longform_archetypes(recent, has_human, bool(metric_text), bool(capture_uri))
    headline_treatments = [
        _concise_headline(title, 5),
        _concise_headline(f"{tool_name} {metric_text}".strip() if metric_text else f"How {tool_name} Works", 5),
        _concise_headline(storyboard.get("thumbnail_headline") or title, 4),
    ]
    chapter_labels = _extract_chapter_labels(storyboard)
    excerpt = _extract_evidence_excerpt(src_blob, storyboard)

    palettes: List[Dict[str, Any]] = []
    for idx, arch in enumerate(chosen_archetypes):
        if arch == "editorial_ivory_card":
            palettes.append(_LF_PALETTES[1])
        elif arch == "documentary_evidence":
            palettes.append(_LF_PALETTES[3])
        else:
            avail = [p for p in _LF_PALETTES if p not in palettes and p["name"] not in {"warm_ivory_terracotta", "archival_paper_ink"}]
            palettes.append(avail[idx % len(avail)] if avail else _LF_PALETTES[idx % len(_LF_PALETTES)])

    render_items: List[Tuple[str, Path, str, str]] = []
    cand_paths: List[Path] = []
    cand_meta: List[Dict[str, Any]] = []

    for idx, arch in enumerate(chosen_archetypes):
        cand_path = out_path.parent / f"thumb_cand_{idx + 1}.jpg"
        cand_paths.append(cand_path)
        hl = headline_treatments[idx]
        pal = palettes[idx]
        html_str = build_longform_thumbnail_html(
            metric_text=metric_text,
            circled_word=explicit_circled,
            category_badge=category_badge,
            tool_name=tool_name,
            card_subtitle=title,
            archetype=arch,
            headline=hl,
            human_uri=human_uri,
            subject_name=subject_name,
            subject_role=subject_role,
            capture_uri=capture_uri,
            logo_uri=logo_uri,
            secondary_uri=secondary_uri,
            evidence_excerpt=excerpt,
            chapter_labels=chapter_labels,
            palette=pal,
        )
        sc = _score_longform_candidate(
            arch,
            hl,
            title=title,
            source_text=src_blob,
            recent_archetypes=recent,
            has_human_asset=has_human,
            has_capture=bool(capture_uri),
            has_metric=bool(metric_text),
        )
        is_human_arch = arch in {"human_portrait_product", "human_portrait_metric", "two_subject_comparison"}
        render_items.append((html_str, cand_path, hl, category_badge))
        cand_meta.append({
            "index": idx + 1,
            "archetype": arch,
            "cover_model": "playwright_html",
            "headline": hl,
            "palette": pal["name"],
            "path": str(cand_path),
            "score": sc["score"],
            "breakdown": sc["breakdown"],
            "rejected_reasons": sc["rejected_reasons"],
            "asset_license": asset_license if is_human_arch else "",
            "subject_name": subject_name if is_human_arch else "",
            "asset_source": asset_source if is_human_arch else "",
            "asset_credit": asset_credit if is_human_arch else "",
        })

    flags = _render_longform_batch(render_items)
    for meta, ok_flag in zip(cand_meta, flags):
        meta["ok"] = bool(ok_flag)

    valid = [m for m in cand_meta if m["ok"]]
    winner = max(
        valid or cand_meta,
        key=lambda m: (0 if m["rejected_reasons"] else 1, m["score"], -m["index"]),
    )
    winner_path = Path(winner["path"])
    if winner_path.exists():
        if out_path.suffix.lower() == ".png":
            with Image.open(winner_path) as im:
                im.convert("RGB").save(out_path, format="PNG")
        else:
            shutil.copy2(winner_path, out_path)

    return {
        "ok": out_path.exists() and out_path.stat().st_size > 5_000,
        "width": 1280,
        "height": 720,
        "path": str(out_path),
        "cover_archetype": winner["archetype"],
        "cover_model": winner["cover_model"],
        "candidates_meta": cand_meta,
        "candidate_paths": [str(p) for p in cand_paths],
        "asset_license": winner.get("asset_license", ""),
        "subject_name": winner.get("subject_name", ""),
        "asset_source": winner.get("asset_source", ""),
        "asset_credit": winner.get("asset_credit", ""),
    }


def generate_longform_thumbnail(
    out_path: Path,
    storyboard: Dict[str, Any],
    source_text: str = "",
    logo_path: Optional[Path] = None,
    capture_paths: Optional[List[Path]] = None,
    sb: Any = None,
    recent_archetypes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Backwards-compatible wrapper delegating to generate_longform_thumbnail_candidates()."""
    return generate_longform_thumbnail_candidates(
        out_path=out_path,
        storyboard=storyboard,
        source_text=source_text,
        logo_path=logo_path,
        capture_paths=capture_paths,
        sb=sb,
        recent_archetypes=recent_archetypes,
    )
