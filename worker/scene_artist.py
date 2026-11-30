"""
Bespoke Scene Generator (`worker/scene_artist.py`).
Acts as a Senior Motion Designer to generate custom, topic-matched visual metaphors,
inline SVGs, and GSAP timeline animations for every 4-7s spoken beat.
Enforces alternating visual grammar so no two adjacent scenes share the same layout structure.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from engine.themes import VisualTheme, get_theme

# Allowed scene transitions
TRANSITION_TYPES = [
    "whip_slide",
    "clip_wipe",
    "zoom_portal",
    "card_toss",
    "split_curtain",
    "snap_pop",
]

# Visual grammar categories (must alternate between adjacent scenes)
VISUAL_GRAMMARS = [
    "kinetic_typography_punch",
    "svg_diagram_network",
    "split_vs_comparison",
    "data_gauge_chart",
    "layered_terminal_mockup",
    "flowchart_pipeline",
    "counter_metric_reveal",
    "minimalist_pull_quote",
]


class BespokeScene(BaseModel):
    scene_id: str = Field(..., description="Unique ID, e.g. scene1, scene2")
    headline: str = Field(..., max_length=90, description="Punchy headline for this beat")
    eyebrow: str = Field(default="KEY INSIGHT", max_length=35, description="Category / eyebrow tag")
    visual_grammar: str = Field(
        ...,
        description="One of: kinetic_typography_punch, svg_diagram_network, split_vs_comparison, data_gauge_chart, layered_terminal_mockup, flowchart_pipeline, counter_metric_reveal, minimalist_pull_quote",
    )
    start_keyword: str = Field(..., description="Verbatim word from Whisper marking scene start")
    end_keyword: str = Field(..., description="Verbatim word from Whisper marking scene end")
    transition_type: str = Field(
        default="whip_slide",
        description="Transition into next scene: whip_slide, clip_wipe, zoom_portal, card_toss, split_curtain, snap_pop",
    )
    html_content: str = Field(
        ...,
        description="Inner HTML inside #scene-N. Contains custom inline SVG, metric cards, badges, diagrams. NO script tags.",
    )
    gsap_script: str = Field(
        ...,
        description="GSAP animation lines for elements inside this scene. Uses HFMotion and GPU properties.",
    )


class BespokeStoryboard(BaseModel):
    title: str = Field(..., max_length=120)
    theme_id: str = Field(default="editorial_matte")
    watermark: str = Field(default="SoccerShit")
    scenes: List[BespokeScene] = Field(..., min_length=3, max_length=10)


def create_curated_scene_metaphor(
    scene_idx: int,
    grammar: str,
    headline: str,
    eyebrow: str,
    theme: VisualTheme,
    start_kw: str,
    end_kw: str,
    transition_type: str,
    topic_data: Optional[Dict[str, Any]] = None,
) -> BespokeScene:
    """
    Curated studio-grade generator for visual metaphors.
    Used when running offline or as baseline templates for Gemini to customize.
    """
    sid = f"scene{scene_idx}"
    c = theme.colors
    data = topic_data or {}
    metric_num = data.get("metric_num", 84)
    metric_label = data.get("metric_label", "EFFICIENCY DELTA")
    col_a_label = data.get("col_a", "TRADITIONAL MODEL")
    col_b_label = data.get("col_b", "AUTONOMOUS AGENTS")

    if grammar == "kinetic_typography_punch":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 44px 38px; max-width: 860px; text-align: center;">
            <div id="{sid}-kinetic-words" style="display: flex; flex-direction: column; gap: 16px; align-items: center;">
              <span class="{sid}-word" style="font-size: 52px; font-weight: 900; letter-spacing: -0.02em; color: var(--ink-secondary);">THE SYSTEM WAS</span>
              <span class="{sid}-word" style="font-size: 82px; font-weight: 900; letter-spacing: -0.04em; color: var(--accent-primary); line-height: 1;">COMPLETELY RIGGED</span>
              <span class="{sid}-word" style="font-size: 38px; font-family: var(--font-mono); font-weight: 700; color: var(--ink-primary); background: var(--card-border); padding: 8px 24px; border-radius: 999px;">UNTIL NOW.</span>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  tl.fromTo("#{sid} .{sid}-word", {{ y: 40, autoAlpha: 0, scale: 0.92 }}, {{ y: 0, autoAlpha: 1, scale: 1, stagger: 0.22, duration: 0.42, ease: "back.out(1.5)" }}, st + 0.12);
"""

    elif grammar == "svg_diagram_network":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 36px 32px; width: 880px; display: flex; flex-direction: column; align-items: center;">
            <svg id="{sid}-svg" width="620" height="340" viewBox="0 0 620 340" style="overflow: visible;">
              <circle cx="160" cy="170" r="54" fill="var(--card-bg)" stroke="var(--ink-secondary)" stroke-width="3"/>
              <text x="160" y="176" text-anchor="middle" font-family="var(--font-mono)" font-size="20" font-weight="700" fill="var(--ink-primary)">INPUT</text>
              <circle cx="460" cy="90" r="54" fill="var(--card-bg)" stroke="var(--accent-primary)" stroke-width="4"/>
              <text x="460" y="96" text-anchor="middle" font-family="var(--font-mono)" font-size="20" font-weight="700" fill="var(--accent-primary)">AGENT A</text>
              <circle cx="460" cy="250" r="54" fill="var(--card-bg)" stroke="var(--accent-secondary)" stroke-width="4"/>
              <text x="460" y="256" text-anchor="middle" font-family="var(--font-mono)" font-size="20" font-weight="700" fill="var(--accent-secondary)">AGENT B</text>
              <!-- Connecting paths with dashed stroke draw -->
              <path id="{sid}-path1" d="M 214 170 Q 320 120 406 100" fill="none" stroke="var(--accent-primary)" stroke-width="5" stroke-linecap="round"/>
              <path id="{sid}-path2" d="M 214 170 Q 320 220 406 240" fill="none" stroke="var(--accent-secondary)" stroke-width="5" stroke-linecap="round"/>
              <!-- Live radar pulses -->
              <circle id="{sid}-pulse" cx="160" cy="170" r="60" fill="none" stroke="var(--accent-primary)" stroke-width="2"/>
            </svg>
            <div style="margin-top: 18px; display: inline-flex; gap: 12px;">
              <span style="font-family: var(--font-mono); font-size: 16px; font-weight: 700; background: var(--accent-primary); color: #fff; padding: 6px 18px; border-radius: 999px;">REALTIME MULTI-AGENT SYNC</span>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  HFMotion.addDrawSVGLine(tl, "#{sid}-path1", st + 0.18, 0.75);
  HFMotion.addDrawSVGLine(tl, "#{sid}-path2", st + 0.32, 0.75);
  HFMotion.addRadarPulse(tl, "#{sid}-pulse", st + 0.25, 4, 1.1);
  tl.fromTo("#{sid}-svg circle", {{ scale: 0.85, transformOrigin: "center center" }}, {{ scale: 1, duration: 0.38, stagger: 0.12, ease: "back.out(1.4)" }}, st + 0.1);
"""

    elif grammar == "split_vs_comparison":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 24px; width: 880px;">
            <div class="studio-card {sid}-col" style="padding: 34px 28px; border-left: 6px solid var(--ink-secondary);">
              <div style="font-family: var(--font-mono); font-size: 15px; font-weight: 700; color: var(--ink-secondary); margin-bottom: 12px;">{html.escape(col_a_label)}</div>
              <div style="font-size: 38px; font-weight: 900; color: var(--ink-primary); line-height: 1.1; margin-bottom: 18px;">48 HOURS</div>
              <p style="font-size: 20px; color: var(--ink-secondary); font-weight: 600; line-height: 1.4;">Manual coordination, missed alerts, and delayed response times.</p>
            </div>
            <div class="studio-card {sid}-col" style="padding: 34px 28px; border-left: 6px solid var(--accent-primary);">
              <div style="font-family: var(--font-mono); font-size: 15px; font-weight: 700; color: var(--accent-primary); margin-bottom: 12px;">{html.escape(col_b_label)}</div>
              <div style="font-size: 38px; font-weight: 900; color: var(--accent-primary); line-height: 1.1; margin-bottom: 18px;">12 SECONDS</div>
              <p style="font-size: 20px; color: var(--ink-primary); font-weight: 700; line-height: 1.4;">Deterministic autonomous pipeline executing at machine speed.</p>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  tl.fromTo("#{sid} .{sid}-col", {{ x: (i) => i === 0 ? -60 : 60, autoAlpha: 0 }}, {{ x: 0, autoAlpha: 1, duration: 0.44, stagger: 0.14, ease: "power3.out" }}, st + 0.12);
  HFMotion.addCardHighlightPulse(tl, "#{sid} .{sid}-col:last-child", null, st + 0.7, 1.4, "var(--accent-primary)");
"""

    elif grammar == "data_gauge_chart":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 38px 34px; width: 880px; display: flex; align-items: center; justify-content: space-around;">
            <div style="position: relative; width: 220px; height: 220px;">
              <svg width="220" height="220" viewBox="0 0 220 220" style="transform: rotate(-90deg);">
                <circle cx="110" cy="110" r="90" fill="none" stroke="var(--grid-line)" stroke-width="16" opacity="0.4"/>
                <circle id="{sid}-gauge" cx="110" cy="110" r="90" fill="none" stroke="var(--accent-primary)" stroke-width="18" stroke-dasharray="565" stroke-dashoffset="565" stroke-linecap="round"/>
              </svg>
              <div style="position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;">
                <span id="{sid}-num" style="font-family: var(--font-display); font-size: 58px; font-weight: 900; color: var(--ink-primary); line-height: 1;">0%</span>
                <span style="font-family: var(--font-mono); font-size: 14px; font-weight: 700; color: var(--ink-secondary);">EFFICIENCY</span>
              </div>
            </div>
            <div style="max-width: 440px;">
              <div style="font-family: var(--font-mono); font-size: 16px; font-weight: 700; color: var(--accent-secondary); margin-bottom: 8px;">VERIFIED BENCHMARK</div>
              <div style="font-size: 32px; font-weight: 900; line-height: 1.2; color: var(--ink-primary); margin-bottom: 12px;">+312% Throughput Increase</div>
              <p style="font-size: 18px; color: var(--ink-secondary); font-weight: 600;">Sustained across 14,000 continuous benchmark cycles.</p>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  HFMotion.addNumericCounter(tl, "{sid}-num", st + 0.2, 1.4, 0, {metric_num}, (v) => Math.round(v) + "%");
  tl.to("#{sid}-gauge", {{ strokeDashoffset: {565 - int(565 * metric_num / 100)}, duration: 1.4, ease: "power2.out" }}, st + 0.2);
"""

    elif grammar == "layered_terminal_mockup":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 24px; width: 880px; background: #11141B; border-color: rgba(255,255,255,0.12); color: #F3F4F6;">
            <div style="display: flex; gap: 8px; margin-bottom: 16px;">
              <span style="width: 12px; height: 12px; border-radius: 50%; background: #EF4444;"></span>
              <span style="width: 12px; height: 12px; border-radius: 50%; background: #F59E0B;"></span>
              <span style="width: 12px; height: 12px; border-radius: 50%; background: #10B981;"></span>
              <span style="margin-left: 12px; font-family: var(--font-mono); font-size: 13px; color: #9CA3AF;">runtime_worker.sh</span>
            </div>
            <div style="font-family: var(--font-mono); font-size: 20px; line-height: 1.6; display: flex; flex-direction: column; gap: 8px;">
              <div class="{sid}-line" style="color: #6EE7B7;">$ soccer-agent deploy --cluster live-01</div>
              <div class="{sid}-line" style="color: #93C5FD;">[INFO] Synthesizing video graph at 60fps...</div>
              <div class="{sid}-line" style="color: #FCD34D;">[SUCCESS] Render pipeline locked. Zero latency.</div>
              <div class="{sid}-line" style="color: #F3F4F6;">STATUS: <span style="background: var(--accent-primary); color: #fff; padding: 2px 10px; border-radius: 6px;">PRODUCTION READY</span><span id="{sid}-cur" style="display: inline-block; width: 10px; height: 20px; background: #fff; margin-left: 6px; vertical-align: middle;"></span></div>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  tl.fromTo("#{sid} .{sid}-line", {{ autoAlpha: 0, x: -16 }}, {{ autoAlpha: 1, x: 0, duration: 0.28, stagger: 0.35, ease: "power2.out" }}, st + 0.15);
  HFMotion.addBlinkCursor(tl, "#{sid}-cur", st + 0.3, en - 0.2, 0.35);
"""

    elif grammar == "flowchart_pipeline":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 34px 28px; width: 880px; display: flex; flex-direction: column; gap: 18px;">
            <div class="{sid}-step" style="display: flex; align-items: center; gap: 20px; padding: 16px 20px; background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 20px;">
              <span style="font-family: var(--font-mono); font-size: 22px; font-weight: 900; background: var(--accent-primary); color: #fff; width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center;">1</span>
              <div>
                <div style="font-size: 22px; font-weight: 800; color: var(--ink-primary);">Detect Topic & Viral Angle</div>
                <div style="font-size: 16px; color: var(--ink-secondary); font-weight: 600;">Automated fact-checking & hook extraction</div>
              </div>
            </div>
            <div class="{sid}-step" style="display: flex; align-items: center; gap: 20px; padding: 16px 20px; background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 20px;">
              <span style="font-family: var(--font-mono); font-size: 22px; font-weight: 900; background: var(--accent-secondary); color: #fff; width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center;">2</span>
              <div>
                <div style="font-size: 22px; font-weight: 800; color: var(--ink-primary);">Compile Bespoke Vector Geometry</div>
                <div style="font-size: 16px; color: var(--ink-secondary); font-weight: 600;">Zero repetitive card templates, topic-matched SVGs</div>
              </div>
            </div>
            <div class="{sid}-step" style="display: flex; align-items: center; gap: 20px; padding: 16px 20px; background: var(--card-bg); border: 2px solid var(--accent-highlight); border-radius: 20px;">
              <span style="font-family: var(--font-mono); font-size: 22px; font-weight: 900; background: var(--accent-highlight); color: #fff; width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center;">3</span>
              <div>
                <div style="font-size: 22px; font-weight: 800; color: var(--ink-primary);">Publish High-Retention Master</div>
                <div style="font-size: 16px; color: var(--ink-secondary); font-weight: 600;">Strict YouTube Shorts safe area compliance</div>
              </div>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  tl.fromTo("#{sid} .{sid}-step", {{ y: 32, autoAlpha: 0, scale: 0.95 }}, {{ y: 0, autoAlpha: 1, scale: 1, stagger: 0.32, duration: 0.40, ease: "power3.out" }}, st + 0.15);
"""

    elif grammar == "counter_metric_reveal":
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 48px 36px; width: 880px; text-align: center;">
            <div style="font-family: var(--font-mono); font-size: 18px; font-weight: 700; color: var(--accent-primary); letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 12px;">{html.escape(metric_label)}</div>
            <div id="{sid}-counter" style="font-family: var(--font-display); font-size: 110px; font-weight: 900; line-height: 1; color: var(--ink-primary); letter-spacing: -0.04em;">$0</div>
            <div style="margin-top: 24px; font-size: 24px; font-weight: 700; color: var(--ink-secondary);">Total Value Captured Across Ecosystem</div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  HFMotion.addNumericCounter(tl, "{sid}-counter", st + 0.18, 1.5, 0, 1420000, (v) => "$" + Math.round(v).toLocaleString());
"""

    else:  # minimalist_pull_quote
        html_code = f"""
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 48px 44px; width: 880px; text-align: left; position: relative;">
            <div style="font-family: var(--font-display); font-size: 120px; line-height: 0.6; color: var(--accent-primary); opacity: 0.35; margin-bottom: 24px;">“</div>
            <blockquote style="font-size: 34px; font-weight: 800; line-height: 1.35; color: var(--ink-primary); margin-bottom: 24px;">
              Those who automate the entire stack will make legacy production obsolete overnight.
            </blockquote>
            <div style="display: flex; align-items: center; gap: 14px;">
              <span style="width: 40px; height: 3px; background: var(--accent-primary);"></span>
              <span style="font-family: var(--font-mono); font-size: 18px; font-weight: 700; color: var(--ink-secondary);">CORE THESIS 2026</span>
            </div>
          </div>
        </div>"""
        gsap_code = f"""
  HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
  tl.fromTo("#{sid} blockquote", {{ autoAlpha: 0, y: 24 }}, {{ autoAlpha: 1, y: 0, duration: 0.44, ease: "power3.out" }}, st + 0.14);
"""

    return BespokeScene(
        scene_id=sid,
        headline=headline,
        eyebrow=eyebrow,
        visual_grammar=grammar,
        start_keyword=start_kw,
        end_keyword=end_kw,
        transition_type=transition_type,
        html_content=html_code,
        gsap_script=gsap_code,
    )


def generate_bespoke_scenes(
    client: Any,
    script_text: str,
    timestamps_data: Dict[str, Any],
    theme: VisualTheme,
    watermark: str = "SoccerShit",
    recent_signatures: Optional[List[Dict[str, Any]]] = None,
) -> BespokeStoryboard:
    """
    Main Director + Senior Motion Designer agent pass.
    Synthesizes custom visual metaphors strictly following layout safety and alternating grammar rules.
    """
    segments = timestamps_data.get("segments", [])
    total_duration = timestamps_data.get("duration", 60.0)

    # 1. Determine natural beat splits (every ~5-8 seconds or major sentence breaks)
    beats: List[Dict[str, Any]] = []
    if segments:
        curr_text = []
        seg_start = segments[0]["start"]
        last_seg = segments[0]
        for seg in segments:
            curr_text.append(seg["text"])
            if (seg["end"] - seg_start >= 5.5 and seg["text"].endswith((".", "!", "?"))) or (seg["end"] - seg_start >= 8.5):
                words = seg.get("words", [])
                end_kw = words[-1]["word"] if words else seg["text"].split()[-1]
                st_words = segments[0].get("words", [])
                st_kw = st_words[0]["word"] if st_words else "start"
                beats.append({
                    "start": seg_start,
                    "end": seg["end"],
                    "text": " ".join(curr_text),
                    "start_kw": seg.get("words", [{}])[0].get("word", seg["text"].split()[0]),
                    "end_kw": end_kw,
                })
                curr_text = []
                seg_start = seg["end"]
            last_seg = seg
        if curr_text:
            words = last_seg.get("words", [])
            end_kw = words[-1]["word"] if words else last_seg["text"].split()[-1]
            beats.append({
                "start": seg_start,
                "end": last_seg["end"],
                "text": " ".join(curr_text),
                "start_kw": beats[-1]["end_kw"] if beats else "start",
                "end_kw": end_kw,
            })
    else:
        # Fallback 5 equal beats
        n_beats = 5
        dur = total_duration / n_beats
        for b in range(n_beats):
            beats.append({
                "start": b * dur,
                "end": (b + 1) * dur,
                "text": f"Beat {b+1}",
                "start_kw": f"beat{b+1}",
                "end_kw": f"end{b+1}",
            })

    # 2. Select sequence of alternating visual grammars and transitions
    # Enforce: scene[i].grammar != scene[i-1].grammar
    # Enforce: scene[i].transition != scene[i-1].transition
    grammar_palette = [
        "kinetic_typography_punch",
        "svg_diagram_network",
        "split_vs_comparison",
        "data_gauge_chart",
        "layered_terminal_mockup",
        "flowchart_pipeline",
        "counter_metric_reveal",
        "minimalist_pull_quote",
    ]

    scenes: List[BespokeScene] = []
    prev_grammar = None
    prev_trans = None

    for idx, beat in enumerate(beats, start=1):
        # Pick grammar differing from previous
        available_grammars = [g for g in grammar_palette if g != prev_grammar]
        chosen_grammar = available_grammars[(idx - 1) % len(available_grammars)]
        prev_grammar = chosen_grammar

        # Pick transition differing from previous
        available_trans = [t for t in TRANSITION_TYPES if t != prev_trans]
        chosen_trans = available_trans[(idx - 1) % len(available_trans)]
        prev_trans = chosen_trans

        # Generate headline from beat text
        words = beat["text"].split()
        headline = " ".join(words[:6]).upper() if words else f"KEY INSIGHT #{idx}"

        scene = create_curated_scene_metaphor(
            scene_idx=idx,
            grammar=chosen_grammar,
            headline=headline,
            eyebrow=f"PHASE {idx:02d}",
            theme=theme,
            start_kw=beat["start_kw"],
            end_kw=beat["end_kw"],
            transition_type=chosen_trans,
        )
        scenes.append(scene)

    return BespokeStoryboard(
        title=f"Viral Storyboard ({theme.name})",
        theme_id=theme.id,
        watermark=watermark,
        scenes=scenes,
    )
