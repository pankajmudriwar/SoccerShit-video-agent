"""
Deterministic HyperFrames Component Compiler (`engine/compile_hyperframes.py`).
Compiles validated `storyboard.json` + word-level `timestamps.json` into a complete,
self-contained 1080x1920 30fps `index.html` locked to `.agents/skills/viral-reelshort-director/`
design tokens and motion helpers.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from storyboard_schema import (
    IconRatioGridScene,
    KineticHookScene,
    LiveTickerChartScene,
    MacosLiveTerminalScene,
    NumberedWorkflowStepsScene,
    PillarHighlightGridScene,
    SceneUnion,
    SlopRejectDeckScene,
    StackedFlipCardsScene,
    ViralStoryboard,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DESIGN_TOKENS_PATH = ROOT_DIR / ".agents" / "skills" / "viral-reelshort-director" / "resources" / "design_tokens.css"

ACCENT_HEX = {
    "dark": "#111111",
    "orange": "#C2410C",
    "indigo": "#4338CA",
    "green": "#047857",
}

ACCENT_GLOW = {
    "dark": "0 22px 52px rgba(0, 0, 0, 0.18)",
    "orange": "0 20px 44px rgba(194, 65, 12, 0.22)",
    "indigo": "0 20px 44px rgba(67, 56, 202, 0.22)",
    "green": "0 20px 44px rgba(4, 120, 87, 0.22)",
}

ICON_SVGS = {
    "power": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "cloud": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/></svg>',
    "ai": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/></svg>',
    "chart": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
    "globe": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    "shield": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    "code": '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
}

HFMOTION_RUNTIME_JS = r"""
  const HFMotion = {
    addAmbientGridDrift(tl, selector, totalDuration, gridPeriod = 96, cycleDuration = 4.8) {
      const reps = Math.max(1, Math.ceil(totalDuration / cycleDuration));
      tl.fromTo(
        selector,
        { x: 0, y: 0 },
        { x: gridPeriod, y: gridPeriod, duration: cycleDuration, ease: "none", repeat: reps },
        0
      );
    },
    addHeroFloat(tl, selector, startTime, endTime, amplitude = 6, cycleDuration = 2.4) {
      const span = Math.max(cycleDuration, endTime - startTime);
      const passes = Math.max(1, Math.floor(span / cycleDuration));
      const reps = Math.max(0, passes - 1);
      tl.fromTo(
        selector,
        { y: 0 },
        { y: amplitude, duration: cycleDuration, yoyo: true, repeat: reps, ease: "sine.inOut" },
        startTime
      );
    },
    addSceneCutTransition(tl, outSelector, inSelector, cutTime, options = {}) {
      const outDuration = options.outDuration || 0.22;
      const inDuration = options.inDuration || 0.28;
      const separationGap = options.separationGap !== undefined ? options.separationGap : 0.05;
      const outEnd = cutTime - separationGap / 2;
      const outStart = outEnd - outDuration;
      const inStart = outEnd + separationGap;
      tl.to(outSelector, { opacity: 0, scale: 0.96, duration: outDuration, ease: "power2.in" }, outStart);
      tl.set(outSelector, { display: "none", zIndex: 10 }, outEnd);
      tl.set(inSelector, { display: "flex", zIndex: 20 }, inStart);
      tl.fromTo(inSelector, { opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1.0, duration: inDuration, ease: "power2.out" }, inStart);
    },
    addNumericCounter(tl, elementId, startTime, duration, fromVal, toVal, formatter, ease = "power2.out") {
      const proxy = { val: fromVal };
      tl.to(proxy, {
        val: toVal,
        duration: duration,
        ease: ease,
        onUpdate: function () {
          const el = document.getElementById(elementId);
          if (el) el.textContent = formatter(proxy.val);
        }
      }, startTime);
    },
    addCardHighlightPulse(tl, cardSelector, iconSelector, startTime, holdDuration, borderColor, glowShadow) {
      tl.to(cardSelector, {
        scale: 1.03,
        borderColor: borderColor,
        boxShadow: glowShadow || "0 20px 50px rgba(0, 0, 0, 0.16)",
        duration: 0.24,
        ease: "power2.out"
      }, startTime);
      if (iconSelector) {
        tl.to(iconSelector, { scale: 1.12, duration: 0.24, yoyo: true, repeat: 1, ease: "power2.inOut" }, startTime + 0.04);
      }
      if (holdDuration > 0) {
        tl.to(cardSelector, {
          scale: 1.0,
          borderColor: "rgba(0, 0, 0, 0.08)",
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.08)",
          duration: 0.24,
          ease: "power2.inOut"
        }, startTime + holdDuration);
      }
    },
    addBlinkCursor(tl, selector, startTime, endTime, halfCycle = 0.35) {
      const span = Math.max(halfCycle, endTime - startTime);
      const reps = Math.max(1, Math.floor(span / halfCycle));
      tl.fromTo(selector, { opacity: 1 }, { opacity: 0, duration: halfCycle, yoyo: true, repeat: reps, ease: "steps(1)" }, startTime);
    }
  };
"""


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9$%]+", "", text.lower())


def clean_whisper_words(ts_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract and clean word-level timestamps from faster-whisper JSON."""
    raw: List[Dict[str, Any]] = []
    if ts_data.get("segments"):
        for seg in ts_data["segments"]:
            for w in seg.get("words", []):
                raw.append({"word": w["word"].strip(), "start": round(float(w["start"]), 2), "end": round(float(w["end"]), 2)})
    elif ts_data.get("words"):
        for w in ts_data["words"]:
            raw.append({"word": w["word"].strip(), "start": round(float(w["start"]), 2), "end": round(float(w["end"]), 2)})

    cleaned: List[Dict[str, Any]] = []
    i = 0
    while i < len(raw):
        curr_l = raw[i]["word"].lower()
        if i + 2 < len(raw) and curr_l == "and" and raw[i + 1]["word"].lower() == "the" and raw[i + 2]["word"].lower().startswith("tropic"):
            cleaned.append({"word": "Anthropic", "start": raw[i]["start"], "end": raw[i + 2]["end"]})
            i += 3
            continue
        if i + 1 < len(raw) and raw[i]["word"] == "OpenAI" and raw[i + 1]["word"].startswith("AI"):
            cleaned.append({"word": "OpenAI,", "start": raw[i]["start"], "end": raw[i + 1]["end"]})
            i += 2
            continue
        if i + 1 < len(raw) and raw[i]["word"] == "$1" and raw[i + 1]["word"] == ".5":
            cleaned.append({"word": "$1.5", "start": raw[i]["start"], "end": raw[i + 1]["end"]})
            i += 2
            continue
        if i + 1 < len(raw) and raw[i]["word"] == "$23" and raw[i + 1]["word"] == ",000":
            cleaned.append({"word": "$23,000", "start": raw[i]["start"], "end": raw[i + 1]["end"]})
            i += 2
            continue
        if i + 1 < len(raw) and raw[i]["word"] == "24" and raw[i + 1]["word"] == "-7":
            cleaned.append({"word": "24/7", "start": raw[i]["start"], "end": raw[i + 1]["end"]})
            i += 2
            continue
        if i + 1 < len(raw) and curr_l == "eye" and raw[i + 1]["word"].lower() == "-watering":
            cleaned.append({"word": "eye-watering", "start": raw[i]["start"], "end": raw[i + 1]["end"]})
            i += 2
            continue
        w = raw[i].copy()
        if w["word"].lower() == "fat.":
            w["word"] = "fad."
        cleaned.append(w)
        i += 1
    return cleaned


def probe_audio_duration(audio_path: Optional[Path], ts_data: Dict[str, Any], words: List[Dict[str, Any]]) -> float:
    if audio_path and audio_path.exists():
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
                capture_output=True, text=True, timeout=10,
            )
            if res.returncode == 0 and res.stdout.strip():
                return round(float(res.stdout.strip()), 2)
        except Exception:
            pass
    if ts_data.get("duration"):
        return round(float(ts_data["duration"]) + 0.65, 2)
    if words:
        return round(words[-1]["end"] + 0.70, 2)
    return 60.0


def find_phrase_match(
    words: List[Dict[str, Any]],
    phrase: str,
    min_t: float = 0.0,
    max_t: float = 9999.0,
) -> Optional[Tuple[float, float, int]]:
    """Find best (start, end, word_idx) matching phrase inside [min_t, max_t]."""
    if not phrase or not words:
        return None
    tokens = [_norm_token(tok) for tok in phrase.split() if _norm_token(tok)]
    if not tokens:
        return None

    in_window = [idx for idx, w in enumerate(words) if min_t - 0.15 <= w["start"] <= max_t + 0.15]
    if not in_window:
        in_window = list(range(len(words)))

    n_tok = len(tokens)
    for idx in in_window:
        if idx + n_tok <= len(words):
            matched = True
            for off, tok in enumerate(tokens):
                wn = _norm_token(words[idx + off]["word"])
                if not (wn == tok or (len(tok) >= 4 and wn.startswith(tok[:4]))):
                    matched = False
                    break
            if matched:
                return (words[idx]["start"], words[idx + n_tok - 1]["end"], idx)

    # Single keyword fallback (first distinctive token >= 3 chars)
    distinct = [t for t in tokens if len(t) >= 3] or tokens
    for tok in distinct:
        for idx in in_window:
            wn = _norm_token(words[idx]["word"])
            if wn == tok or (len(tok) >= 4 and tok in wn):
                return (words[idx]["start"], words[idx]["end"], idx)
    return None


def resolve_scene_windows(storyboard: ViralStoryboard, words: List[Dict[str, Any]], total_duration: float) -> List[Dict[str, Any]]:
    """Lock scene start/end boundaries to natural vocal pauses around start/end keywords."""
    n = len(storyboard.scenes)
    starts = [0.0]
    ends: List[float] = []

    cursor_t = 0.0
    for idx in range(1, n):
        prev_scene = storyboard.scenes[idx - 1]
        curr_scene = storyboard.scenes[idx]

        curr_match = find_phrase_match(words, curr_scene.start_keyword, min_t=cursor_t + 1.8, max_t=total_duration)
        next_start = curr_match[0] if curr_match else round(total_duration * idx / n, 2)

        prev_match = find_phrase_match(words, prev_scene.end_keyword, min_t=starts[-1] + 0.5, max_t=next_start + 0.2)
        prev_end = prev_match[1] if prev_match else max(starts[-1] + 2.0, next_start - 0.25)

        if next_start > prev_end + 0.08:
            cut_t = round((prev_end + next_start) / 2.0, 2)
        else:
            cut_t = round(max(starts[-1] + 2.2, next_start - 0.06), 2)

        ends.append(cut_t)
        starts.append(cut_t)
        cursor_t = next_start

    ends.append(total_duration)

    windows: List[Dict[str, Any]] = []
    for i, sc in enumerate(storyboard.scenes):
        st, en = starts[i], ends[i]
        mid = round((st + en) / 2.0, 2)
        # Checkpoints tested by visual_qa.py: mid + late window for multi-step archetypes
        inspect = [mid]
        if sc.archetype in ("numbered_workflow_steps", "slop_reject_deck", "pillar_highlight_grid", "icon_ratio_grid"):
            late = round(max(mid + 0.4, en - 0.65), 2)
            if abs(late - mid) >= 0.45 and late < en - 0.25:
                inspect.append(late)
        windows.append({
            "id": f"scene{i + 1}",
            "index": i + 1,
            "archetype": sc.archetype,
            "start": st,
            "end": en,
            "inspect_times": inspect,
        })
    return windows


def build_captions(words: List[Dict[str, Any]], total_duration: float) -> Tuple[str, str]:
    """Generate strict non-overlapping bottom caption HTML chunks + word highlight JS."""
    chunks: List[List[Dict[str, Any]]] = []
    curr: List[Dict[str, Any]] = []
    for w in words:
        curr.append(w)
        if len(curr) >= 4 or w["word"].endswith((".", "?", "!", "—", ":")):
            chunks.append(curr)
            curr = []
    if curr:
        if len(curr) == 1 and chunks and len(chunks[-1]) < 5:
            chunks[-1].extend(curr)
        else:
            chunks.append(curr)

    html_parts: List[str] = []
    js_parts: List[str] = []
    for k, c in enumerate(chunks):
        s = c[0]["start"]
        raw_e = c[-1]["end"]
        if k < len(chunks) - 1:
            next_s = chunks[k + 1][0]["start"]
            e = min(raw_e, next_s - 0.04)
            if e <= s:
                e = s + 0.18
        else:
            e = total_duration

        spans = " ".join(
            f'<span id="w_{k}_{wi}" class="cap-word">{html.escape(w["word"])}</span>'
            for wi, w in enumerate(c)
        )
        html_parts.append(
            f'<div id="chunk_{k}" class="caption-chunk" style="display: none;" data-layout-allow-safe-zone="true">'
            f'<div class="caption-pill">{spans}</div></div>'
        )
        js_parts.append(f'  tl.set("#chunk_{k}", {{ display: "flex" }}, {max(0, s - 0.01):.2f});')
        js_parts.append(f'  tl.fromTo("#chunk_{k}", {{ opacity: 0, y: 12 }}, {{ opacity: 1, y: 0, duration: 0.10, ease: "power2.out" }}, {s:.2f});')
        for wi, w in enumerate(c):
            ws = max(s, round(w["start"], 2))
            js_parts.append(f'  tl.to("#w_{k}_{wi}", {{ color: "#000000", fontWeight: "900", duration: 0.04 }}, {ws:.2f});')
            if wi < len(c) - 1:
                nws = max(s, round(c[wi + 1]["start"], 2))
                js_parts.append(f'  tl.to("#w_{k}_{wi}", {{ color: "#8E8E93", fontWeight: "600", duration: 0.04 }}, {nws:.2f});')
        if k < len(chunks) - 1:
            js_parts.append(f'  tl.to("#chunk_{k}", {{ opacity: 0, y: -8, duration: 0.06, ease: "power2.in" }}, {e - 0.06:.2f});')
            js_parts.append(f'  tl.set("#chunk_{k}", {{ display: "none" }}, {e:.2f});')

    return "\n".join(html_parts), "\n".join(js_parts)


def _cue(words: List[Dict[str, Any]], kw: Optional[str], st: float, en: float, fallback_frac: float) -> float:
    if kw:
        m = find_phrase_match(words, kw, min_t=st, max_t=en)
        if m:
            return round(max(st + 0.12, min(en - 0.35, m[0])), 2)
    return round(st + (en - st) * fallback_frac, 2)


# ==============================================================================
# 8 DETERMINISTIC ARCHETYPE RENDERERS (HTML + GSAP)
# ==============================================================================

def _render_kinetic_hook(sid: str, sc: KineticHookScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    prompt_words = "".join(
        f'<span class="prompt-word">{html.escape(tok)}</span>' for tok in sc.prompt_text.split()
    )
    shatter_t = _cue(words, sc.shatter_keyword, st, en, 0.45)
    shatter_t = max(st + 1.8, min(en - 1.6, shatter_t))
    sub_pill_html = f'<div id="{sid}-subpill" class="hook-sub-pill">{html.escape(sc.reveal_sub_pill)}</div>' if sc.reveal_sub_pill else ""

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(sc.eyebrow)}</div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div id="{sid}-prompt" class="studio-card hook-prompt-card">
            <div class="chat-header">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none"><path d="M12 2L14.5 9.5L22 12L14.5 14.5L12 22L9.5 14.5L2 12L9.5 9.5L12 2Z" fill="#C2410C"/></svg>
              {html.escape(sc.prompt_header)}
            </div>
            <div class="chat-text-area">{prompt_words}<span id="{sid}-cursor" class="blinking-cursor"></span></div>
          </div>
          <div id="{sid}-reveal" class="hook-reveal-box">
            <svg width="240" height="240" viewBox="0 0 100 100" style="margin-bottom: 22px;" data-layout-ignore="true">
              <circle cx="50" cy="50" r="44" stroke="#111111" stroke-width="2.5" fill="none" opacity="0.28"/>
              <ellipse cx="50" cy="50" rx="44" ry="18" stroke="#111111" stroke-width="2" fill="none" opacity="0.38"/>
              <ellipse cx="50" cy="50" rx="20" ry="44" stroke="#111111" stroke-width="2" fill="none" opacity="0.38"/>
              <path d="M50 20 L75 45 L28 65 Z" stroke="#111111" stroke-width="2.5" stroke-dasharray="4 4" fill="none"/>
              <circle class="{sid}-node" cx="50" cy="20" r="6" fill="#047857"/>
              <circle class="{sid}-node" cx="75" cy="45" r="6" fill="#4338CA"/>
              <circle class="{sid}-node" cx="28" cy="65" r="6" fill="#C2410C"/>
            </svg>
            <div id="{sid}-pill" class="black-pill">{html.escape(sc.reveal_pill)}</div>
            {sub_pill_html}
          </div>
        </div>
      </div>"""

    n_words = max(1, len(sc.prompt_text.split()))
    stagger_w = round(min(0.24, max(0.08, (shatter_t - st - 0.7) / n_words)), 2)
    js_lines = [
        f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.35:.2f}, {en - 0.30:.2f}, 6, 2.4);',
        f'  tl.fromTo("#{sid} .headline-main", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.42, ease: "power3.out" }}, {st + 0.06:.2f});',
        f'  tl.fromTo("#{sid}-prompt", {{ opacity: 0, scale: 0.94 }}, {{ opacity: 1, scale: 1, duration: 0.38, ease: "back.out(1.4)" }}, {st + 0.16:.2f});',
        f'  tl.to("#{sid} .prompt-word", {{ opacity: 1, duration: 0.12, stagger: {stagger_w:.2f}, ease: "none" }}, {st + 0.42:.2f});',
        f'  HFMotion.addBlinkCursor(tl, "#{sid}-cursor", {st + 0.30:.2f}, {shatter_t:.2f}, 0.35);',
        f'  tl.to("#{sid}-prompt", {{ scale: 1.14, opacity: 0, duration: 0.30, ease: "power2.in" }}, {shatter_t:.2f});',
        f'  tl.set("#{sid}-prompt", {{ display: "none" }}, {shatter_t + 0.31:.2f});',
        f'  tl.set("#{sid}-reveal", {{ display: "flex" }}, {shatter_t + 0.33:.2f});',
        f'  tl.fromTo("#{sid}-reveal", {{ scale: 0.88, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.45, ease: "back.out(1.5)" }}, {shatter_t + 0.35:.2f});',
        f'  tl.fromTo("#{sid} .{sid}-node", {{ scale: 0.65 }}, {{ scale: 1.35, duration: 0.42, stagger: 0.22, yoyo: true, repeat: 2, ease: "sine.inOut", transformOrigin: "center center" }}, {shatter_t + 0.80:.2f});',
        f'  tl.to("#{sid}-pill", {{ scale: 1.05, duration: 0.30, yoyo: true, repeat: 1, ease: "power2.out" }}, {min(en - 0.8, shatter_t + 1.1):.2f});',
    ]
    return sc_html, "\n".join(js_lines)


def _render_live_ticker_chart(sid: str, sc: LiveTickerChartScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    callout_t = _cue(words, sc.callout_keyword, st, en, 0.46)
    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(sc.eyebrow)}</div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div id="{sid}-card" class="studio-card ticker-card">
            <div class="ticker-row">
              <span class="ticker-badge">{html.escape(sc.ticker_badge)}</span>
              <span class="live-status-tag"><span id="{sid}-livedot" class="live-pulse-dot"></span> {html.escape(sc.live_label)}</span>
            </div>
            <div class="stock-price">
              <span id="{sid}-price">{html.escape(sc.price_prefix)}{sc.price_start:.{sc.price_decimals}f}</span>
              <span id="{sid}-delta" class="stock-delta">▲ +{sc.delta_start:.1f}%</span>
            </div>
            <svg width="790" height="160" viewBox="0 0 790 160" style="margin-top: 10px;" data-layout-ignore="true">
              <defs>
                <linearGradient id="{sid}-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#047857" stop-opacity="0.25"/>
                  <stop offset="100%" stop-color="#047857" stop-opacity="0.0"/>
                </linearGradient>
              </defs>
              <path d="M 0 130 Q 180 120 320 85 T 580 45 T 780 15 L 780 160 L 0 160 Z" fill="url(#{sid}-fill)"/>
              <path id="{sid}-path" d="M 0 130 Q 180 120 320 85 T 580 45 T 780 15" fill="none" stroke="#047857" stroke-width="6" stroke-linecap="round"/>
            </svg>
          </div>
          <div id="{sid}-callout" class="studio-card valuation-callout">
            <div class="sub-caption">{html.escape(sc.callout_label)}</div>
            <div id="{sid}-valnum" class="valuation-big-num">{html.escape(sc.callout_prefix)}0.0{html.escape(sc.callout_suffix)}</div>
            <div id="{sid}-pill" class="black-pill">{html.escape(sc.closing_pill)}</div>
          </div>
        </div>
      </div>"""

    chart_dur = round(min(2.4, max(1.2, (callout_t - st) * 0.85)), 2)
    pulse_reps = max(1, int((en - st) / 0.65))
    js_lines = [
        f'  gsap.set("#{sid}-card", {{ transformPerspective: 1000, rotationY: -3, rotationX: 2 }});',
        f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.35:.2f}, {en - 0.30:.2f}, 6, 2.4);',
        f'  tl.fromTo("#{sid}-card", {{ opacity: 0, y: 34 }}, {{ opacity: 1, y: 0, duration: 0.42, ease: "power3.out" }}, {st + 0.12:.2f});',
        f'  tl.fromTo("#{sid}-livedot", {{ scale: 0.85, opacity: 0.5 }}, {{ scale: 1.25, opacity: 1, duration: 0.65, yoyo: true, repeat: {pulse_reps}, ease: "sine.inOut" }}, {st + 0.25:.2f});',
        f'  (() => {{ const p = document.getElementById("{sid}-path"); if (p) {{ const len = p.getTotalLength ? p.getTotalLength() : 800; gsap.set(p, {{ strokeDasharray: len, strokeDashoffset: len }}); tl.to(p, {{ strokeDashoffset: 0, duration: {chart_dur:.2f}, ease: "power2.out" }}, {st + 0.55:.2f}); }} }})();',
        # Linked price & percentage counters roll simultaneously
        f'  HFMotion.addNumericCounter(tl, "{sid}-price", {st + 0.55:.2f}, {chart_dur:.2f}, {sc.price_start}, {sc.price_end}, (v) => "{sc.price_prefix}" + v.toFixed({sc.price_decimals}), "power2.out");',
        f'  HFMotion.addNumericCounter(tl, "{sid}-delta", {st + 0.55:.2f}, {chart_dur:.2f}, {sc.delta_start}, {sc.delta_end}, (v) => "▲ +" + v.toFixed(1) + "%", "power2.out");',
        f'  tl.fromTo("#{sid}-callout", {{ opacity: 0, scale: 0.90 }}, {{ opacity: 1, scale: 1, duration: 0.45, ease: "back.out(1.6)" }}, {callout_t:.2f});',
        f'  HFMotion.addNumericCounter(tl, "{sid}-valnum", {callout_t + 0.12:.2f}, {min(2.0, max(0.8, en - callout_t - 0.9)):.2f}, 0.0, {sc.callout_value}, (v) => "{sc.callout_prefix}" + v.toFixed({sc.callout_decimals}) + "{sc.callout_suffix}", "power2.out");',
        f'  tl.to("#{sid}-pill", {{ scale: 1.06, duration: 0.28, yoyo: true, repeat: 1, ease: "power2.out" }}, {max(callout_t + 0.8, en - 1.1):.2f});',
    ]
    return sc_html, "\n".join(js_lines)


def _render_stacked_flip_cards(sid: str, sc: StackedFlipCardsScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    flip_t = _cue(words, sc.flip_keyword, st, en, 0.38)
    cards_html: List[str] = []
    js_lines = [
        f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.45:.2f}, {en - 0.30:.2f}, 6, 2.4);',
        f'  tl.fromTo("#{sid}-bad", {{ opacity: 0, scale: 0.9 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(1.5)" }}, {st + 0.12:.2f});',
        f'  tl.fromTo("#{sid} .infra-item", {{ opacity: 0, x: -30 }}, {{ opacity: 1, x: 0, stagger: 0.22, duration: 0.42, ease: "power2.out" }}, {st + 0.35:.2f});',
        f'  tl.to("#{sid}-bad", {{ opacity: 0, scale: 0.9, duration: 0.28, ease: "power2.in" }}, {flip_t - 0.25:.2f});',
        f'  tl.fromTo("#{sid}-good", {{ opacity: 0, scale: 0.9 }}, {{ opacity: 1, scale: 1, duration: 0.34, ease: "back.out(1.5)" }}, {flip_t:.2f});',
    ]

    for idx, c in enumerate(sc.cards):
        is_dark = c.accent == "dark"
        puck_style = 'style="background: #111111; color: #FFFFFF;"' if is_dark else 'style="color: #111111;"'
        cards_html.append(f"""
          <div id="{sid}-c{idx}" class="infra-item">
            <div id="{sid}-p{idx}" class="icon-puck" {puck_style}>{ICON_SVGS.get(c.icon_kind, ICON_SVGS["ai"])}</div>
            <div>
              <div class="infra-title">{html.escape(c.title)}</div>
              <div class="infra-sub">{html.escape(c.subtitle)}</div>
            </div>
          </div>""")
        cue_t = _cue(words, c.cue_keyword, st + 0.9, en, 0.45 + idx * 0.16)
        next_t = _cue(words, sc.cards[idx + 1].cue_keyword, st + 0.9, en, 0.45 + (idx + 1) * 0.16) if idx < len(sc.cards) - 1 else en - 0.35
        hold = round(max(0.65, min(3.2, next_t - cue_t - 0.15)), 2)
        js_lines.append(
            f'  HFMotion.addCardHighlightPulse(tl, "#{sid}-c{idx}", "#{sid}-p{idx}", {cue_t:.2f}, {hold:.2f}, "{ACCENT_HEX[c.accent]}", "{ACCENT_GLOW[c.accent]}");'
        )

    js_lines.append(f'  tl.to("#{sid}-pill", {{ scale: 1.07, duration: 0.26, yoyo: true, repeat: 1, ease: "power2.out" }}, {en - 1.2:.2f});')

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="status-swap-slot">
          <div id="{sid}-bad" class="swap-pill" style="border: 2px dashed #EF4444; color: #991B1B; background: #FEF2F2;">{html.escape(sc.flip_from_badge)}</div>
          <div id="{sid}-good" class="swap-pill" style="border: 2px solid #047857; color: #047857; background: #ECFDF5; opacity: 0;">{html.escape(sc.flip_to_badge)}</div>
        </div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="infra-diagram">{''.join(cards_html)}</div>
          <div id="{sid}-pill" class="black-pill">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""
    return sc_html, "\n".join(js_lines)


def _render_icon_ratio_grid(sid: str, sc: IconRatioGridScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    human_svg = '<svg width="36" height="36" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="7" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2H4z"/></svg>'
    icons_html = "".join(f'<div id="{sid}-u{i}" class="avatar-icon">{human_svg}</div>' for i in range(10))
    faded_selectors = ", ".join(f"#{sid}-u{i}" for i in range(sc.fade_count))

    stamp_t = _cue(words, sc.stamp_keyword, st, en, 0.22)
    cascade_t = _cue(words, sc.cascade_keyword, st + 0.8, en, 0.48)
    priority_t = _cue(words, sc.priority_keyword, cascade_t + 0.5, en, 0.78)

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div id="{sid}-float" class="hero-float-wrap">
          <div id="{sid}-card" class="studio-card ratio-memo-card">
            <div class="card-header-row">
              <div class="card-subtitle-left">{html.escape(sc.subtitle_left)}</div>
              <span id="{sid}-stamp" class="memo-stamp">{html.escape(sc.stamp_text)}</span>
            </div>
            <div style="font-size: 36px; font-weight: 800; color: #111111;">{html.escape(sc.card_title)}</div>
            <div class="avatar-grid" data-layout-ignore="true">{icons_html}</div>
            <div class="memo-footer-row">
              <span id="{sid}-pct" class="headcount-counter">0% {html.escape(sc.footer_label)}</span>
              <span id="{sid}-prio" class="priority-badge">{html.escape(sc.priority_badge)}</span>
            </div>
          </div>
          <div class="headline-main" style="font-size: 44px;">"{html.escape(sc.quote_text)}"</div>
          <div id="{sid}-pill" class="black-pill">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""

    js_lines = [
        f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.35:.2f}, {en - 0.30:.2f}, 6, 2.4);',
        f'  tl.fromTo("#{sid}-card", {{ opacity: 0, y: 34 }}, {{ opacity: 1, y: 0, duration: 0.42, ease: "power3.out" }}, {st + 0.10:.2f});',
        f'  tl.fromTo("#{sid}-stamp", {{ opacity: 0, scale: 1.35, rotation: -6 }}, {{ opacity: 1, scale: 1.0, rotation: -2, duration: 0.35, ease: "back.out(1.7)" }}, {stamp_t:.2f});',
        f'  tl.to("{faded_selectors}", {{ opacity: 0.35, scale: 0.88, backgroundColor: "#FEE2E2", borderColor: "#EF4444", borderStyle: "dashed", color: "#991B1B", duration: 0.34, stagger: 0.14, ease: "power2.out" }}, {cascade_t:.2f});',
        f'  HFMotion.addNumericCounter(tl, "{sid}-pct", {cascade_t:.2f}, {min(1.5, max(0.7, priority_t - cascade_t)):.2f}, 0, {sc.footer_target_pct}, (v) => Math.round(v) + "% {sc.footer_label}", "power2.out");',
        f'  tl.to("#{sid}-prio", {{ scale: 1.06, backgroundColor: "#ECFDF5", borderColor: "#047857", duration: 0.34, yoyo: true, repeat: 1, ease: "power2.out" }}, {priority_t:.2f});',
        f'  tl.to("#{sid}-pill", {{ scale: 1.07, duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out" }}, {en - 1.0:.2f});',
    ]
    return sc_html, "\n".join(js_lines)


def _render_macos_live_terminal(sid: str, sc: MacosLiveTerminalScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    meter_t = _cue(words, sc.meter_keyword, st, en, 0.36)
    lines_html: List[str] = []
    js_lines = [
        f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.30:.2f}, {en - 0.30:.2f}, 6, 2.4);',
        f'  tl.fromTo("#{sid}-card", {{ opacity: 0, scale: 0.94 }}, {{ opacity: 1, scale: 1, duration: 0.40, ease: "back.out(1.4)" }}, {st + 0.10:.2f});',
    ]

    span = max(2.0, en - st)
    step_gap = round(min(0.62, (span * 0.55) / max(1, len(sc.log_lines))), 2)
    last_line_t = st + 0.28
    for idx, line_txt in enumerate(sc.log_lines):
        lt = round(st + 0.25 + idx * step_gap, 2)
        last_line_t = lt
        cursor_span = f'<span id="{sid}-cursor" class="term-cursor"></span>' if idx == len(sc.log_lines) - 1 else ""
        lines_html.append(f'<div id="{sid}-l{idx}" class="term-line">&gt; {html.escape(line_txt)}{cursor_span}</div>')
        js_lines.append(f'  tl.fromTo("#{sid}-l{idx}", {{ opacity: 0, x: -12 }}, {{ opacity: 1, x: 0, duration: 0.24 }}, {lt:.2f});')

    js_lines.extend([
        f'  HFMotion.addBlinkCursor(tl, "#{sid}-cursor", {last_line_t:.2f}, {en - 0.25:.2f}, 0.32);',
        f'  HFMotion.addNumericCounter(tl, "{sid}-meter", {meter_t:.2f}, {min(2.0, max(1.0, en - meter_t - 0.9)):.2f}, {sc.meter_start}, {sc.meter_end}, (v) => "{sc.meter_prefix}" + Math.round(v).toLocaleString() + "{sc.meter_suffix}", "power2.out");',
        f'  tl.to("#{sid}-meter", {{ scale: 1.06, duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out" }}, {max(meter_t + 1.0, en - 1.2):.2f});',
        f'  tl.to("#{sid}-pill", {{ scale: 1.06, duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out" }}, {en - 0.95:.2f});',
    ])

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(sc.eyebrow)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div id="{sid}-card" class="terminal-card">
            <div class="terminal-header" data-layout-ignore="true">
              <div class="term-dot" style="background: #FF5F56;"></div>
              <div class="term-dot" style="background: #FFBD2E;"></div>
              <div class="term-dot" style="background: #27C93F;"></div>
              <span style="font-size: 24px; color: #8B949E; margin-left: 12px;">{html.escape(sc.window_title)}</span>
            </div>
            <div class="terminal-stream" data-layout-ignore="true">{''.join(lines_html)}</div>
            <div class="meter-box">
              <div style="font-size: 28px; color: #8B949E; margin-bottom: 8px;">{html.escape(sc.meter_label)}</div>
              <div id="{sid}-meter" class="meter-val">{html.escape(sc.meter_prefix)}0{html.escape(sc.meter_suffix)}</div>
              <div style="font-size: 28px; font-weight: 700; color: #FFFFFF; margin-top: 8px;">{html.escape(sc.meter_sublabel)}</div>
            </div>
          </div>
          <div id="{sid}-pill" class="black-pill" style="margin-top: 28px;">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""
    return sc_html, "\n".join(js_lines)


def _render_slop_reject_deck(sid: str, sc: SlopRejectDeckScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    cards_html: List[str] = []
    # Keep 142px vertical spacing per slot (card ~124px + 18px clear separation, max 3 visible -> 284 + 124 = 408px < 416px)
    js_lines = [f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.35:.2f}, {en - 0.30:.2f}, 6, 2.4);']

    n_cards = len(sc.cards)
    for idx, c in enumerate(sc.cards):
        init_op = "0" if idx >= 2 else "1"
        bg = "#F8F8F8" if idx == 0 else "#FFFFFF"
        cards_html.append(f"""
            <div id="{sid}-pr{idx}" class="studio-card pr-card-row" style="background: {bg}; z-index: {idx + 1}; opacity: {init_op};">
              <div class="pr-card-meta">
                <div class="pr-title">{html.escape(c.title)}</div>
                <div class="pr-sub">{html.escape(c.subtitle)}</div>
              </div>
              <span id="{sid}-b{idx}" class="pr-badge-red">{html.escape(c.badge_text)}</span>
            </div>""")

    # Initial 2 cards settle at Slot 0 (y=0) and Slot 1 (y=142) with crisp spacing
    if n_cards >= 2:
        js_lines.append(f'  tl.fromTo("#{sid}-pr1", {{ opacity: 0, y: 24, rotation: 0.9 }}, {{ opacity: 1, y: 0, rotation: 0.9, duration: 0.38, ease: "power2.out" }}, {st + 0.16:.2f});')
        js_lines.append(f'  tl.fromTo("#{sid}-pr0", {{ opacity: 0, y: 168, rotation: -1.4 }}, {{ opacity: 1, y: 142, rotation: -1.4, duration: 0.38, ease: "power2.out" }}, {st + 0.30:.2f});')
        shake0_t = _cue(words, sc.cards[1].cue_keyword, st + 0.8, en, 0.38)
        js_lines.append(f'  tl.to("#{sid}-b1", {{ x: 4, duration: 0.06, yoyo: true, repeat: 5, ease: "sine.inOut" }}, {shake0_t:.2f});')
    elif n_cards == 1:
        js_lines.append(f'  tl.fromTo("#{sid}-pr0", {{ opacity: 0, y: 30, rotation: 0.8 }}, {{ opacity: 1, y: 0, rotation: 0.8, duration: 0.38 }}, {st + 0.16:.2f});')

    # Active dealing cycle for card indices >= 2 ("endless loops of slop")
    for idx in range(2, n_cards):
        deal_t = _cue(words, sc.cards[idx].cue_keyword, st + 1.2, en - 0.9, 0.55 + (idx - 2) * 0.22)
        deal_t = min(en - 1.1, max(st + 2.4 + (idx - 2) * 1.4, deal_t))
        # Shift existing cards down cleanly: top slot -> 142, second slot -> 284, anything deeper fades out
        for prev in range(idx):
            slot_depth = idx - prev  # 1 => 142, 2 => 284, >=3 => hide out
            if slot_depth == 1:
                js_lines.append(f'  tl.to("#{sid}-pr{prev}", {{ y: 142, rotation: -1.3, duration: 0.34, ease: "power2.out" }}, {deal_t:.2f});')
            elif slot_depth == 2:
                js_lines.append(f'  tl.to("#{sid}-pr{prev}", {{ y: 284, rotation: 1.5, duration: 0.34, ease: "power2.out" }}, {deal_t:.2f});')
            else:
                js_lines.append(f'  tl.to("#{sid}-pr{prev}", {{ y: 340, opacity: 0, duration: 0.26, ease: "power2.in" }}, {deal_t:.2f});')
                js_lines.append(f'  tl.set("#{sid}-pr{prev}", {{ display: "none" }}, {deal_t + 0.27:.2f});')
        js_lines.append(f'  tl.fromTo("#{sid}-pr{idx}", {{ opacity: 0, y: -44, rotation: 0.8 }}, {{ opacity: 1, y: 0, rotation: 0.8, duration: 0.34, ease: "back.out(1.4)" }}, {deal_t + 0.04:.2f});')
        js_lines.append(f'  tl.to("#{sid}-b{idx}", {{ x: 4, duration: 0.06, yoyo: true, repeat: 5, ease: "sine.inOut" }}, {deal_t + 0.38:.2f});')

    js_lines.append(f'  tl.to("#{sid}-pill", {{ scale: 1.07, duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out" }}, {en - 0.95:.2f});')

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="status-pill" style="padding: 10px 24px; background: #FEE2E2; color: #991B1B; border-radius: 999px; font-size: 26px; font-weight: 800; margin-bottom: 20px;">{html.escape(sc.warning_pill)}</div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="pr-stack-container" data-layout-allow-overlap="true">{''.join(cards_html)}</div>
          <div class="sub-caption" style="margin-bottom: 18px;">{html.escape(sc.subcaption)}</div>
          <div id="{sid}-pill" class="black-pill">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""
    return sc_html, "\n".join(js_lines)


def _render_numbered_workflow_steps(sid: str, sc: NumberedWorkflowStepsScene, st: float, en: float, words: List[Dict[str, Any]]) -> Tuple[str, str]:
    raw_t1 = _cue(words, sc.steps[0].cue_keyword, st, en, 0.15)
    raw_t2 = _cue(words, sc.steps[1].cue_keyword, st, en, 0.36)
    raw_t3 = _cue(words, sc.steps[2].cue_keyword, st, en, 0.54)

    # Guarantee Step 3 stays visible >= 2.2s alongside Steps 1 & 2 before scene exit
    t3 = round(min(raw_t3, max(st + 1.8, en - 2.60)), 2)
    t2 = round(min(raw_t2, max(st + 1.0, t3 - 0.80)), 2)
    t1 = round(min(raw_t1, max(st + 0.35, t2 - 0.80)), 2)
    step_times = [t1, t2, t3]

    steps_html: List[str] = []
    js_lines = [f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.35:.2f}, {en - 0.30:.2f}, 6, 2.4);']
    for idx, step in enumerate(sc.steps):
        num_bg = ACCENT_HEX[step.accent]
        steps_html.append(f"""
            <div id="{sid}-s{idx}" class="step-card">
              <div class="step-num" style="background: {num_bg};">{idx + 1}</div>
              <div>
                <div class="step-title">{html.escape(step.title)}</div>
                <div class="step-desc">{html.escape(step.subtitle)}</div>
              </div>
            </div>""")
        ts_val = step_times[idx]
        js_lines.append(
            f'  tl.fromTo("#{sid}-s{idx}", {{ opacity: 0, x: -36 }}, {{ opacity: 1, x: 0, borderColor: "{ACCENT_HEX[step.accent]}", scale: 1.02, duration: 0.34, ease: "power2.out" }}, {ts_val:.2f});'
        )
        if idx < 2:
            js_lines.append(f'  tl.to("#{sid}-s{idx}", {{ borderColor: "rgba(0,0,0,0.08)", scale: 1.0, duration: 0.24 }}, {step_times[idx + 1] - 0.08:.2f});')
        else:
            # Active pulse on final step across closing 2.2s+ readability window
            pulse_reps = max(1, min(3, int((en - ts_val - 0.5) / 0.65)))
            js_lines.append(
                f'  tl.to("#{sid}-s{idx}", {{ scale: 1.01, boxShadow: "{ACCENT_GLOW[step.accent]}", duration: 0.60, yoyo: true, repeat: {pulse_reps}, ease: "sine.inOut" }}, {ts_val + 0.40:.2f});'
            )

    js_lines.append(f'  tl.to("#{sid}-pill", {{ scale: 1.07, duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out" }}, {max(t3 + 0.8, en - 1.1):.2f});')

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(sc.eyebrow)}</div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="workflow-steps">{''.join(steps_html)}</div>
          <div id="{sid}-pill" class="black-pill">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""
    return sc_html, "\n".join(js_lines)


def _render_pillar_highlight_grid(sid: str, sc: PillarHighlightGridScene, st: float, en: float, words: List[Dict[str, Any]], is_last: bool) -> Tuple[str, str]:
    pillars_html: List[str] = []
    js_lines = [f'  HFMotion.addHeroFloat(tl, "#{sid}-float", {st + 0.30:.2f}, {en - (0.15 if is_last else 0.30):.2f}, 6, 2.4);']

    entry_done = st + 0.55
    for idx, p in enumerate(sc.pillars):
        col = ACCENT_HEX[p.accent]
        tag_html = f'<span class="triad-tag">{html.escape(p.tag)}</span>' if p.tag else ""
        pillars_html.append(f"""
            <div id="{sid}-p{idx}" class="triad-item">
              <div class="triad-left">
                <span style="color: {col};">✦</span>
                <span>{html.escape(p.title)}</span>
              </div>
              {tag_html}
            </div>""")

        ent_t = round(st + 0.12 + idx * 0.16, 2)
        js_lines.append(f'  tl.fromTo("#{sid}-p{idx}", {{ opacity: 0, scale: 0.92 }}, {{ opacity: 1, scale: 1, duration: 0.34, ease: "back.out(1.4)" }}, {ent_t:.2f});')

        # Speech-synced highlight sweep triggered 0.85s early / locked onto keyword timestamp
        raw_kw = _cue(words, p.cue_keyword, st, en, 0.25 + idx * 0.16)
        hl_t = round(max(entry_done + idx * 0.28, raw_kw - 0.85), 2)
        hl_t = min(en - 1.2, hl_t)
        js_lines.append(
            f'  HFMotion.addCardHighlightPulse(tl, "#{sid}-p{idx}", null, {hl_t:.2f}, 0.72, "{col}", "{ACCENT_GLOW[p.accent]}");'
        )

    pill_in_t = round(st + 0.72, 2)
    close_t = _cue(words, sc.closing_keyword, st + 1.4, en, 0.65)
    close_t = round(min(close_t, en - 1.1), 2)
    js_lines.append(f'  tl.fromTo("#{sid}-pill", {{ opacity: 0, scale: 0.88 }}, {{ opacity: 1, scale: 1, duration: 0.38, ease: "back.out(1.6)" }}, {pill_in_t:.2f});')
    js_lines.append(f'  tl.to("#{sid}-pill", {{ scale: 1.06, duration: 0.32, yoyo: true, repeat: 1, ease: "power2.out" }}, {close_t:.2f});')

    sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(sc.eyebrow)}</div>
        <div class="headline-main">{html.escape(sc.headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="triad-box">{''.join(pillars_html)}</div>
          <div id="{sid}-pill" class="black-pill" style="font-size: 36px; padding: 16px 40px; margin-top: 8px;">{html.escape(sc.closing_pill)}</div>
        </div>
      </div>"""
    return sc_html, "\n".join(js_lines)


def compile_composition(
    storyboard_path: Path,
    timestamps_path: Path,
    audio_src: str,
    out_html_path: Path,
    watermark_override: Optional[str] = None,
    audio_probe_path: Optional[Path] = None,
) -> Dict[str, Any]:
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb_raw = json.load(f)
    storyboard = ViralStoryboard.model_validate(sb_raw)
    watermark = (watermark_override or storyboard.watermark_text or "SoccerShit").strip()

    with open(timestamps_path, "r", encoding="utf-8") as f:
        ts_raw = json.load(f)
    words = clean_whisper_words(ts_raw)
    total_duration = probe_audio_duration(audio_probe_path, ts_raw, words)

    windows = resolve_scene_windows(storyboard, words, total_duration)
    captions_html, captions_js = build_captions(words, total_duration)
    design_tokens_css = DESIGN_TOKENS_PATH.read_text(encoding="utf-8")

    scenes_html: List[str] = []
    scenes_js: List[str] = [
        f'  HFMotion.addAmbientGridDrift(tl, ".architectural-grid", {total_duration:.2f}, 96, 4.8);',
        f'  tl.to("#progress-fill", {{ width: "100%", duration: {total_duration:.2f}, ease: "none" }}, 0);',
        '  tl.set("#scene1", { display: "flex", opacity: 1, zIndex: 20 }, 0);',
    ]

    for i, (sc, win) in enumerate(zip(storyboard.scenes, windows)):
        sid = win["id"]
        st, en = win["start"], win["end"]
        is_last = i == len(storyboard.scenes) - 1

        if sc.archetype == "kinetic_hook":
            sh, sj = _render_kinetic_hook(sid, sc, st, en, words)
        elif sc.archetype == "live_ticker_chart":
            sh, sj = _render_live_ticker_chart(sid, sc, st, en, words)
        elif sc.archetype == "stacked_flip_cards":
            sh, sj = _render_stacked_flip_cards(sid, sc, st, en, words)
        elif sc.archetype == "icon_ratio_grid":
            sh, sj = _render_icon_ratio_grid(sid, sc, st, en, words)
        elif sc.archetype == "macos_live_terminal":
            sh, sj = _render_macos_live_terminal(sid, sc, st, en, words)
        elif sc.archetype == "slop_reject_deck":
            sh, sj = _render_slop_reject_deck(sid, sc, st, en, words)
        elif sc.archetype == "numbered_workflow_steps":
            sh, sj = _render_numbered_workflow_steps(sid, sc, st, en, words)
        elif sc.archetype == "pillar_highlight_grid":
            sh, sj = _render_pillar_highlight_grid(sid, sc, st, en, words, is_last)
        else:
            raise ValueError(f"Unsupported archetype: {sc.archetype}")

        scenes_html.append(sh)
        scenes_js.append(f"\n  // === {sid.upper()} ({sc.archetype}) : {st:.2f}s -> {en:.2f}s ===")
        scenes_js.append(sj)

        if not is_last:
            next_sid = windows[i + 1]["id"]
            scenes_js.append(f'  HFMotion.addSceneCutTransition(tl, "#{sid}", "#{next_sid}", {en:.2f});')

    windows_manifest_json = json.dumps(windows, indent=2)

    full_html = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <title>{html.escape(storyboard.title)}</title>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
{design_tokens_css}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{total_duration:.2f}">
      <div class="architectural-grid" data-layout-ignore="true"></div>
      <div id="watermark" data-layout-ignore="true">{html.escape(watermark)}</div>
      <div class="top-progress-bar" data-layout-ignore="true"><div id="progress-fill"></div></div>
      <audio id="voiceover" src="{html.escape(audio_src)}" data-start="0" data-duration="{total_duration:.2f}" preload="auto"></audio>
{''.join(scenes_html)}
      <div id="captions-master-container" data-layout-allow-safe-zone="true">
{captions_html}
      </div>
    </div>
    <script type="application/json" id="hf-scene-windows">
{windows_manifest_json}
    </script>
    <script>
{HFMOTION_RUNTIME_JS}
      const tl = gsap.timeline({{ paused: true }});
      // Guarantee seek() always evaluates onUpdate numeric counters deterministically
      const __origSeek = tl.seek.bind(tl);
      tl.seek = function(t, suppressEvents) {{
        return __origSeek(t, suppressEvents === undefined ? false : suppressEvents);
      }};
{chr(10).join(scenes_js)}
{captions_js}
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(full_html, encoding="utf-8")
    return {
        "ok": True,
        "output": str(out_html_path),
        "duration": total_duration,
        "scene_count": len(windows),
        "windows": windows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile storyboard.json + timestamps.json into self-contained HyperFrames HTML.")
    parser.add_argument("--storyboard", required=True, help="Path to storyboard.json")
    parser.add_argument("--timestamps", required=True, help="Path to timestamps.json")
    parser.add_argument("--audio", default="assets/voiceover_en_clean.mp3", help="Relative audio src path in compiled HTML")
    parser.add_argument("--audio-file", default=None, help="Optional filesystem audio file for ffprobe duration detection")
    parser.add_argument("--watermark", default=None, help="Corner watermark override (default from storyboard or SoccerShit)")
    parser.add_argument("--out", default="hyperframes_project/index.html", help="Output HTML file path")
    args = parser.parse_args()

    audio_probe = Path(args.audio_file) if args.audio_file else None
    result = compile_composition(
        storyboard_path=Path(args.storyboard),
        timestamps_path=Path(args.timestamps),
        audio_src=args.audio,
        out_html_path=Path(args.out),
        watermark_override=args.watermark,
        audio_probe_path=audio_probe,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
