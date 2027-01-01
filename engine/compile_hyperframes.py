"""
Deterministic & Bespoke 3-Mode HyperFrames Compiler (`engine/compile_hyperframes.py`).
Compiles validated `storyboard.json` + ground-truth-aligned `timestamps.json` into a
self-contained 1080x1920 30fps `index.html` using `engine/themes.py` (3 act-break contrast modes),
`engine/stage_shell.html`, and `engine/motion_lib.js`.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from engine.themes import VisualTheme, detect_theme_for_topic, get_theme
from engine.swiss_components import generate_swiss_skin_css, resolve_skin_pack


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9$%]+", "", text.lower())


def is_shorts_motion_v2_enabled() -> bool:
    return os.getenv("SHORTS_MOTION_V2", "true").strip().lower() in {"1", "true", "yes", "on"}


def _upgrade_context_caption_pops(raw_gsap: str) -> str:
    """Add subtle descender-safe kinetic emphasis pops to active fetchup_motion caption words."""
    pattern = re.compile(
        r'tl\.set\("#(fu\d+w\d+)",\{color:"#6ce4ff"\},([0-9.]+)\);'
        r'tl\.set\("#\1",\{color:"#fff"\},([0-9.]+)\);'
    )

    def _repl(match: re.Match[str]) -> str:
        wid, t_on, t_off = match.group(1), match.group(2), match.group(3)
        return (
            f'tl.to("#{wid}",{{color:"#6ce4ff",scale:1.05,y:-2,duration:0.08,ease:"back.out(2)"}},{t_on});'
            f'tl.to("#{wid}",{{color:"#fff",scale:1.0,y:0,duration:0.08,ease:"power2.out"}},{t_off});'
        )

    return pattern.sub(_repl, raw_gsap)


def clean_whisper_words(ts_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract cleaned word-level timestamps from timestamps.json."""
    raw: List[Dict[str, Any]] = []
    if ts_data.get("words"):
        for w in ts_data["words"]:
            raw.append({
                "word": str(w["word"]).strip(),
                "start": round(float(w["start"]), 2),
                "end": round(float(w["end"]), 2),
            })
    elif ts_data.get("segments"):
        for seg in ts_data["segments"]:
            for w in seg.get("words", []):
                raw.append({
                    "word": str(w["word"]).strip(),
                    "start": round(float(w["start"]), 2),
                    "end": round(float(w["end"]), 2),
                })
    return [w for w in raw if w["word"]]


TAIL_PAD_SEC = 0.60


def probe_audio_duration(audio_path: Optional[Path], ts_data: Dict[str, Any], words: List[Dict[str, Any]]) -> float:
    min_floor = round(words[-1]["end"] + TAIL_PAD_SEC, 2) if words else 0.0
    if audio_path and audio_path.exists():
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
                capture_output=True, text=True, timeout=10,
            )
            if res.returncode == 0 and res.stdout.strip():
                return round(max(float(res.stdout.strip()), min_floor), 2)
        except Exception:
            pass
    if ts_data.get("duration"):
        return round(max(float(ts_data["duration"]) + TAIL_PAD_SEC, min_floor), 2)
    if words:
        return min_floor
    return 60.0


def find_phrase_match(
    words: List[Dict[str, Any]],
    phrase: str,
    min_t: float = 0.0,
    max_t: float = 9999.0,
) -> Optional[Tuple[float, float, int]]:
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

    distinct = [t for t in tokens if len(t) >= 3] or tokens
    for tok in distinct:
        for idx in in_window:
            wn = _norm_token(words[idx]["word"])
            if wn == tok or (len(tok) >= 4 and tok in wn):
                return (words[idx]["start"], words[idx]["end"], idx)
    return None


def resolve_scene_windows_raw(scenes_data: List[Dict[str, Any]], words: List[Dict[str, Any]], total_duration: float) -> List[Dict[str, Any]]:
    """Lock scene start/end boundaries to Whisper beat timestamps or phrase boundaries."""
    n = len(scenes_data)
    has_explicit_beats = all(
        sc.get("end_sec") is not None and sc.get("start_sec") is not None and float(sc["end_sec"]) > float(sc["start_sec"])
        for sc in scenes_data
    )

    if has_explicit_beats:
        starts = [round(float(sc["start_sec"]), 2) for sc in scenes_data]
        ends = [round(float(sc["end_sec"]), 2) for sc in scenes_data]
        starts[0] = 0.0
        ends[-1] = round(max(ends[-1], total_duration), 2)
        cut_times = [round(float(sc.get("cut_sec") or (starts[i + 1] if i + 1 < n else ends[i])), 2) for i, sc in enumerate(scenes_data)]
        cut_times[-1] = round(max(ends[-1], total_duration), 2)
    else:
        starts = [0.0]
        ends = []
        cursor_t = 0.0
        for idx in range(1, n):
            prev_scene = scenes_data[idx - 1]
            curr_scene = scenes_data[idx]

            curr_kw = curr_scene.get("start_keyword", "")
            prev_kw = prev_scene.get("end_keyword", "")

            curr_match = find_phrase_match(words, curr_kw, min_t=cursor_t + 1.8, max_t=total_duration)
            next_start = curr_match[0] if curr_match else round(total_duration * idx / n, 2)

            prev_match = find_phrase_match(words, prev_kw, min_t=starts[-1] + 0.5, max_t=next_start + 0.2)
            prev_end = prev_match[1] if prev_match else max(starts[-1] + 2.0, next_start - 0.15)

            cut_t = round(next_start, 2) if next_start > prev_end else round(max(starts[-1] + 2.0, next_start), 2)
            ends.append(round(prev_end, 2))
            starts.append(cut_t)
            cursor_t = next_start
        ends.append(total_duration)
        cut_times = starts[1:] + [total_duration]

    windows: List[Dict[str, Any]] = []
    for i, sc in enumerate(scenes_data):
        st, en = starts[i], ends[i]
        cut_en = cut_times[i] if i < len(cut_times) else en
        mid = round(st + 0.48 * max(0.8, en - st), 2)
        cues = sc.get("cues") or {}
        c1 = round(float(cues.get("c1", st)), 2)
        c2 = round(float(cues.get("c2", st + 0.30 * (en - st))), 2)
        c3 = round(float(cues.get("c3", st + 0.58 * (en - st))), 2)
        c4 = round(float(cues.get("c4", max(c3 + 0.35, en - 0.85))), 2)

        early_img_check = round(min(en - 0.25, st + 0.15), 2)
        early_head_check = round(min(en - 0.25, max(early_img_check + 0.05, st + 0.35)), 2)
        mid_check = round(max(early_head_check + 0.10, mid), 2)
        late_check = round(max(mid_check + 0.10, en - 0.25), 2)
        inspect = [early_img_check, early_head_check, mid_check, late_check]

        windows.append({
            "id": sc.get("scene_id") or f"scene{i + 1}",
            "index": i + 1,
            "archetype": sc.get("visual_grammar") or sc.get("archetype", "custom"),
            "surface_mode": sc.get("surface_mode", "primary"),
            "needs_flux_image": bool(sc.get("needs_flux_image", True)),
            "headline": sc.get("headline", ""),
            "spoken_text": sc.get("spoken_text", ""),
            "expected_keywords": sc.get("expected_keywords", []),
            "start": st,
            "mid": mid,
            "end": en,
            "cut_end": cut_en,
            "cues": {"c1": c1, "c2": c2, "c3": c3, "c4": c4},
            "inspect_times": inspect,
        })
    return windows


def _active_mode_for_time(t: float, windows: List[Dict[str, Any]], theme: VisualTheme):
    for w in windows:
        if w["start"] <= t <= w["end"]:
            return theme.get_mode(w.get("surface_mode", "primary"))
    return theme.get_mode("primary")


def build_captions(
    words: List[Dict[str, Any]],
    total_duration: float,
    windows: List[Dict[str, Any]],
    theme: VisualTheme,
    motion_v2: Optional[bool] = None,
) -> Tuple[str, str]:
    """
    Generate phrase-aware 3-5 word high-contrast captions (breaking naturally on clauses/punctuation
    without dangling articles/prepositions or collapsed inter-word spaces).
    """
    trailing_connectors = {
        "a", "an", "the", "to", "of", "in", "on", "at", "by", "for",
        "with", "from", "into", "and", "or", "but", "isn't", "is", "are", "was", "were",
    }

    chunks: List[List[Dict[str, Any]]] = []
    curr: List[Dict[str, Any]] = []
    for i, w in enumerate(words):
        curr.append(w)
        wt = w["word"]
        clean_low = re.sub(r"[^a-z']+", "", wt.lower())
        is_hard_punct = wt.rstrip("\"'”’)").endswith((".", "?", "!"))
        is_clause_punct = wt.rstrip("\"'”’)").endswith((",", ";", "—", ":"))
        has_pause_after = (i + 1 < len(words)) and (words[i + 1]["start"] - w["end"] >= 0.22)

        should_flush = False
        if is_hard_punct:
            should_flush = True
        elif (is_clause_punct or has_pause_after) and len(curr) >= 2:
            should_flush = True
        elif len(curr) >= 5:
            should_flush = True
        elif len(curr) >= 3 and clean_low not in trailing_connectors:
            # Peek ahead: if next word finishes a sentence cleanly within 4 words, keep together!
            if i + 1 < len(words) and words[i + 1]["word"].rstrip("\"'”’)").endswith((".", "?", "!")):
                should_flush = False
            else:
                should_flush = True

        if should_flush:
            chunks.append(curr)
            curr = []
    if curr:
        if len(curr) <= 2 and chunks and len(chunks[-1]) <= 3:
            chunks[-1].extend(curr)
        else:
            chunks.append(curr)

    use_v2 = is_shorts_motion_v2_enabled() if motion_v2 is None else bool(motion_v2)
    html_parts: List[str] = []
    js_parts: List[str] = []
    for k, c in enumerate(chunks):
        s = c[0]["start"]
        raw_e = c[-1]["end"]
        if k < len(chunks) - 1:
            next_s = chunks[k + 1][0]["start"]
            e = min(raw_e, next_s - 0.03)
            if e <= s:
                e = s + 0.16
        else:
            e = total_duration

        mc = _active_mode_for_time((s + e) / 2.0, windows, theme)

        spans = " ".join(
            f'<span id="w_{k}_{wi}" class="cap-word">{html.escape(w["word"])}</span>'
            for wi, w in enumerate(c)
        )
        pill_style = (
            f'style="background: {mc.caption_bg}; border-color: {mc.caption_border}; color: {mc.caption_text};"'
        )
        html_parts.append(
            f'<div id="chunk_{k}" class="caption-chunk" style="display: none;" data-layout-allow-safe-zone="true">'
            f'<div class="caption-pill" {pill_style}>{spans}</div></div>'
        )
        js_parts.append(f'  tl.set("#chunk_{k}", {{ display: "flex" }}, {max(0, s - 0.01):.2f});')
        if use_v2:
            js_parts.append(f'  tl.fromTo("#chunk_{k}", {{ autoAlpha: 0, y: 16, scale: 0.94 }}, {{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.11, ease: "back.out(1.4)" }}, {s:.2f});')
        else:
            js_parts.append(f'  tl.fromTo("#chunk_{k}", {{ autoAlpha: 0, y: 12, scale: 0.96 }}, {{ autoAlpha: 1, y: 0, scale: 1.0, duration: 0.09, ease: "power2.out" }}, {s:.2f});')

        for wi, w in enumerate(c):
            ws = max(s, round(w["start"], 2))
            # Spring scale pop + highlight color (margin + space preserves crisp inter-word gaps)
            if use_v2:
                js_parts.append(
                    f'  tl.to("#w_{k}_{wi}", {{ color: "{mc.caption_highlight}", opacity: 1, scale: 1.06, y: -3, fontWeight: "900", duration: 0.08, ease: "back.out(2.1)" }}, {ws:.2f});'
                )
            else:
                js_parts.append(
                    f'  tl.to("#w_{k}_{wi}", {{ color: "{mc.caption_highlight}", opacity: 1, scale: 1.06, fontWeight: "900", duration: 0.06, ease: "back.out(2)" }}, {ws:.2f});'
                )
            if wi < len(c) - 1:
                nws = max(ws + 0.06, round(c[wi + 1]["start"], 2))
                if use_v2:
                    js_parts.append(
                        f'  tl.to("#w_{k}_{wi}", {{ color: "{mc.caption_text}", opacity: 0.84, scale: 1.0, y: 0, fontWeight: "800", duration: 0.07, ease: "power2.out" }}, {nws:.2f});'
                    )
                else:
                    js_parts.append(
                        f'  tl.to("#w_{k}_{wi}", {{ color: "{mc.caption_text}", opacity: 0.84, scale: 1.0, fontWeight: "800", duration: 0.06 }}, {nws:.2f});'
                    )
        if k < len(chunks) - 1:
            js_parts.append(f'  tl.to("#chunk_{k}", {{ autoAlpha: 0, y: -6, duration: 0.05, ease: "power2.in" }}, {max(s + 0.05, e - 0.05):.2f});')
            js_parts.append(f'  tl.set("#chunk_{k}", {{ display: "none" }}, {e:.2f});')

    return "\n".join(html_parts), "\n".join(js_parts)


def compile_composition(
    storyboard_path: Path,
    timestamps_path: Path,
    audio_src: str = "assets/voiceover_en_clean.mp3",
    out_html_path: Path = Path("hyperframes_project/index.html"),
    watermark_override: Optional[str] = None,
    audio_probe_path: Optional[Path] = None,
    theme_override: Optional[str] = None,
    cover_image_src: Optional[str] = None,
) -> Dict[str, Any]:
    """Compile 3-mode bespoke storyboard + timestamps into stage_shell.html."""
    sb_raw = json.loads(storyboard_path.read_text(encoding="utf-8"))
    ts_data = json.loads(timestamps_path.read_text(encoding="utf-8"))
    words = clean_whisper_words(ts_data)
    total_duration = probe_audio_duration(audio_probe_path, ts_data, words)

    theme_id = theme_override or sb_raw.get("theme_id")
    if not theme_id:
        theme_id = detect_theme_for_topic(sb_raw.get("title", ""), json.dumps(sb_raw))
    theme = get_theme(theme_id)
    is_swiss = (theme.id == "swiss_studio" or sb_raw.get("render_style") == "swiss_studio")
    planned = sb_raw.get("visual_world") == "fetchup_motion"
    context_mode = planned or sb_raw.get("visual_world") == "context_mode"
    if planned:
        is_swiss=True
        theme=get_theme("swiss_studio")
    if is_swiss and theme.id != "swiss_studio":
        theme = get_theme("swiss_studio")

    raw_wm = watermark_override if watermark_override is not None else sb_raw.get("watermark")
    candidate_wm = (raw_wm if raw_wm is not None else os.getenv("CHANNEL_WATERMARK", "")).strip()
    if candidate_wm.lower().lstrip("@").replace(" ", "") == "openstackdaily":
        candidate_wm = "FetchUp"
    if candidate_wm.lower() == "soccershit" and os.getenv("ALLOW_SOCCERSHIT_BRAND", "").strip().lower() != "true":
        candidate_wm = ""
    watermark = candidate_wm
    watermark_style = "" if watermark and not context_mode else "display: none;"
    title = sb_raw.get("title", "Viral ReelShort Master")

    scenes_data = sb_raw.get("scenes", [])
    if not scenes_data:
        raise ValueError("Storyboard contains no scenes")

    windows = resolve_scene_windows_raw(scenes_data, words, total_duration)
    for w in windows:
        w["render_style"] = "swiss_studio" if is_swiss else "cinematic_flux"

    motion_v2 = is_shorts_motion_v2_enabled()
    if is_swiss:
        # In-frame word-synced kinetic typography replaces the separate bottom caption pill bar
        captions_html, captions_js = "", ""
    else:
        captions_html, captions_js = build_captions(words, total_duration, windows, theme, motion_v2=motion_v2)

    scenes_html: List[str] = []
    scenes_js: List[str] = []

    resolved_cover = (cover_image_src or sb_raw.get("cover_image_src") or "").strip()
    if not resolved_cover and (out_html_path.parent / "assets" / "editorial_cover.jpg").exists():
        resolved_cover = "assets/editorial_cover.jpg"
    if resolved_cover:
        scenes_html.append(
            f'<div id="cover-frame-0" data-layout-ignore="true" '
            f'style="position:fixed;inset:0;width:1080px;height:1920px;z-index:9998;pointer-events:none;background:#F5F1E8;">'
            f'<img src="{html.escape(resolved_cover)}" alt="" style="width:100%;height:100%;object-fit:cover;display:block;" />'
            f'</div>'
        )
        scenes_js.append('  tl.set("#cover-frame-0", { autoAlpha: 1, display: "block" }, 0);')
        scenes_js.append('  tl.set("#cover-frame-0", { autoAlpha: 0, display: "none" }, 0.12);')

    for i, sc in enumerate(scenes_data):
        sid = windows[i]["id"]
        st = windows[i]["start"]
        mid = windows[i]["mid"]
        en = windows[i]["end"]
        cut_en = windows[i]["cut_end"]
        cues = windows[i].get("cues", {})
        c1 = float(cues.get("c1", st))
        c2 = float(cues.get("c2", st + 0.30 * (en - st)))
        c3 = float(cues.get("c3", st + 0.58 * (en - st)))
        c4 = float(cues.get("c4", max(c3 + 0.35, en - 0.85)))
        surface_mode = windows[i].get("surface_mode", "primary")
        mc = theme.get_mode(surface_mode)
        if is_swiss:
            sp = resolve_skin_pack(sb_raw.get("skin_pack"))
            use_dark_chrome = (not sp["is_dark"] and surface_mode == "contrast_slate") or (sp["is_dark"] and surface_mode != "contrast_slate")
            wm_col = "rgba(248, 250, 252, 0.44)" if use_dark_chrome else "rgba(17, 17, 20, 0.42)"
            pb_bg = "rgba(248, 250, 252, 0.14)" if use_dark_chrome else "rgba(17, 17, 20, 0.10)"
            pb_fill = sp["accent"]
            eq_col = sp["accent"]
        else:
            wm_col = mc.watermark_color
            pb_bg = mc.progress_bar_bg
            pb_fill = mc.progress_bar_fill
            eq_col = mc.accent_primary
        is_first = (i == 0)
        is_last = (i == len(scenes_data) - 1)

        if planned:
            from worker.fetchup_motion import layer
            spec=sb_raw['motion_plan']['shots'][i]
            sc['html_content'],sc['gsap_script']=layer(spec,i,words,st,cut_en)
        if "html_content" not in sc or "gsap_script" not in sc:
            raise ValueError(f"Scene {sid} is missing required bespoke `html_content` or `gsap_script`.")

        is_bespoke = (sc.get("visual_grammar") == "generative_bespoke" or bool(sc.get("is_bespoke")))
        scene_cls = "scene scene-bespoke" if is_bespoke else "scene"
        sc_html = f"""
      <div id="{sid}" class="{scene_cls}" data-surface-mode="{html.escape(surface_mode)}" data-render-style="{"swiss_studio" if is_swiss else "cinematic_flux"}" data-layout-allow-safe-zone="true">
{sc['html_content']}
      </div>"""

        raw_gsap = str(sc['gsap_script'])
        if is_bespoke and raw_gsap.lstrip().startswith("(function("):
            wrapped_gsap = raw_gsap
        elif is_bespoke:
            wrapped_gsap = (
                "    (function(tl, gsap, HFMotion, IFPrimitives, startSec, endSec) {\n"
                "      var st = startSec, en = endSec;\n"
                f"{raw_gsap}\n"
                "    })(tl, gsap, HFMotion, window.IFPrimitives, __if_start, __if_end);"
            )
        else:
            wrapped_gsap = (
                "    (function(tl, gsap, HFMotion, IFPrimitives, st, mid, en, c1, c2, c3, c4) {\n"
                f"{raw_gsap}\n"
                "    })(tl, gsap, HFMotion, window.IFPrimitives, __if_start, __if_mid, __if_end, __if_c1, __if_c2, __if_c3, __if_c4);"
            )

        # Add timed typography outside the moving camera for layouts without native captions.
        if (is_swiss and not context_mode and sc.get("spoken_text") and "swiss-kphrase" not in sc_html
                and "if-caption-line" not in sc_html
                and (sc.get("visual_grammar") != "kinetic_type_breather"
                     or len(sc["spoken_text"].split()) > 16)):
            from engine.swiss_components import render_kinetic_phrase_block
            tokens = [{"w": w["word"], "t": w["start"]} for w in words if st <= w["start"] < cut_en]
            if tokens:
                phrase, animation = render_kinetic_phrase_block(
                    sid, tokens, sc["spoken_text"], sc.get("expected_keywords") or [], st, en, font_size=40)
                band = (f'<div style="position:absolute;top:1250px;left:70px;width:820px;'
                        f'height:150px;z-index:50;text-align:center">{phrase}</div>')
                sc_html = sc_html.rsplit("</div>", 1)[0] + band + "</div>"
                wrapped_gsap += f"\n(function(st) {{ {animation} }})(__if_start);"

        # Invert watermark, progress bar, ambient EQ, and root accents cleanly at scene cut
        sc_js = f"""
  // === {sid.upper()} ({sc.get('visual_grammar', 'bespoke')} | {surface_mode}) : {st:.2f}s -> {en:.2f}s (cut @ {cut_en:.2f}s) ===
  tl._hfSceneStart = {st:.2f};
  tl.to("#watermark", {{ color: "{wm_col}", duration: 0.16 }}, {max(0.0, st - 0.04):.2f});
  tl.to(".top-progress-bar", {{ backgroundColor: "{pb_bg}", duration: 0.16 }}, {max(0.0, st - 0.04):.2f});
  tl.to("#progress-fill", {{ backgroundColor: "{pb_fill}", duration: 0.16 }}, {max(0.0, st - 0.04):.2f});
  tl.to(".ambient-eq-bar", {{ backgroundColor: "{eq_col}", duration: 0.16 }}, {max(0.0, st - 0.04):.2f});
  {{
    const __if_start = {st:.2f};
    const __if_mid = {mid:.2f};
    const __if_end = {en:.2f};
    const __if_c1 = {c1:.2f};
    const __if_c2 = {c2:.2f};
    const __if_c3 = {c3:.2f};
    const __if_c4 = {c4:.2f};
    tl.set(["#{sid}", "#{sid} .scene-bg-image"], {{ autoAlpha: 1, opacity: 1 }}, __if_start);
{wrapped_gsap}
    {f'HFMotion.addDepthReveal(tl, ["#{sid} .headline-main", ".{sid}-pill", ".{sid}-head"], __if_start + 0.02, {{ duration: 0.24, y: 16, rotX: 6, rotY: {3.5 if i % 2 == 0 else -3.5}, fromAlpha: 1 }});' if motion_v2 else f'tl.fromTo(["#{sid} .headline-main", ".{sid}-pill", ".{sid}-head"], {{ y: 16 }}, {{ y: 0, autoAlpha: 1, opacity: 1, duration: 0.22, ease: "power3.out" }}, __if_start + 0.02);'}
  }}"""

        if context_mode:
            ctx_gsap = _upgrade_context_caption_pops(raw_gsap) if (planned and motion_v2) else raw_gsap
            ctx_cam = (
                f'HFMotion.addBeatCamera(tl, "#fu{i}", st, en, {i}, 0.65);'
                if (planned and motion_v2 and i > 0)
                else ""
            )
            # Open the incoming page above the outgoing art, then remove the latter.
            sc_js = f"""
  {{
    const st={st}, en={en}, mid={mid};
    const element=document.getElementById("{sid}");
    element.style.display="block";
    element.style.zIndex={20+i};
    tl.set(element, {{autoAlpha:1}}, st);
    {ctx_gsap}
    {ctx_cam}
    element.style.display="none";
    tl.set(element, {{display:"block"}},st);
  }}"""
            if i and planned:
                prev=windows[i-1]["id"]
                if motion_v2:
                    shots_plan = (sb_raw.get("motion_plan") or {}).get("shots") or []
                    shot_trans = str(shots_plan[i].get("transition") or "") if i < len(shots_plan) else ""
                    trans_map = {"iris": "iris_soft", "wipe": "whip_slide", "slide": "whip_slide", "zoom": "fade_zoom", "shutter": "slide_up", "morph": "iris_soft"}
                    ctx_trans = trans_map.get(shot_trans) or ("whip_slide", "slide_up", "fade_zoom", "iris_soft")[(i - 1) % 4]
                    ctx_dir = 1 if i % 2 else -1
                    sc_js+=f'HFMotion.addContextTransition(tl, "#{prev}", "#{sid}", {st}, "{ctx_trans}", {ctx_dir});'
                else:
                    sc_js+=f'tl.set("#{prev}",{{display:"none",autoAlpha:0}},{st});'
            elif i:
                prev = windows[i-1]["id"]
                sc_js += f"""
  tl.fromTo("#{sid}", {{clipPath:"circle(0% at 50% 46%)"}},
      {{clipPath:"circle(85% at 50% 46%)",duration:.14,ease:"power2.out"}},{st});
  tl.set("#{prev}",{{display:"none",autoAlpha:0}},{st}+.14);"""
        scenes_html.append(sc_html)
        scenes_js.append(sc_js)

        if is_first:
            scenes_js.append(f'  tl.set("#{{sid}}", {{ display: "flex", autoAlpha: 1, zIndex: 20 }}, 0.0);'.replace("{sid}", sid))

        if not is_last and not context_mode:
            next_sid = windows[i + 1]["id"]
            trans_type = sc.get("transition_type", "whip_slide")
            scenes_js.append(f'  HFMotion.addSceneTransition(tl, "#{sid}", "#{next_sid}", {cut_en:.2f}, "{trans_type}");')

    shell_template = (ROOT_DIR / "engine" / "stage_shell.html").read_text(encoding="utf-8")
    if windows:
        windows[0]["inspect_times"][0] = 0.0
    if context_mode:
        # A paused GSAP timeline can skip zero-time sets when first seeking to zero.
        shell_template = shell_template.replace("tl.seek(0);", "tl.render(0, false, true);")
        shell_template = shell_template.replace("</head>", """<style>
          #progress-fill {background:#ff603b!important}
          .top-progress-bar {left:5%!important;width:90%!important;top:60px!important;height:6px!important}
        </style></head>""")
    # Production embeds the pinned runtime, avoiding a CDN load per validation browser.
    gsap_path = os.getenv("GSAP_RUNTIME_PATH")
    if gsap_path:
        runtime = Path(gsap_path).read_text(encoding="utf-8")
        shell_template = shell_template.replace(
            '<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>',
            f"<script>{runtime}\n</script>",
        )
    motion_lib_js = (ROOT_DIR / "engine" / "motion_lib.js").read_text(encoding="utf-8")
    if planned:
        motion_lib_js += "\n"+(ROOT_DIR/'remotion/src/fetchup.js').read_text(encoding='utf-8').replace('export function paint','function paint')
    if_prim_path = ROOT_DIR / "engine" / "insiderforce_primitives.js"
    if if_prim_path.exists():
        motion_lib_js = motion_lib_js + "\n\n" + if_prim_path.read_text(encoding="utf-8")

    first_mode = windows[0].get("surface_mode", "primary") if windows else "primary"
    theme_vars = theme.generate_css_variables(first_mode)
    mode_scoped_css = theme.generate_mode_scoped_css()
    if is_swiss:
        mode_scoped_css = mode_scoped_css + "\n" + generate_swiss_skin_css(sb_raw.get("skin_pack"))
    first_c = theme.get_mode(first_mode)

    full_html = (
        shell_template
        .replace("{{ THEME_ID }}", html.escape(theme.id))
        .replace("{{ SHORTS_MOTION_MODE }}", "v2" if motion_v2 else "legacy")
        .replace("{{ DISPLAY_FONT }}", html.escape(theme.typography.display_font))
        .replace("{{ BODY_FONT }}", html.escape(theme.typography.body_font))
        .replace("{{ TITLE }}", html.escape(title))
        .replace("{{ GOOGLE_FONTS_LINK }}", "")
        .replace("{{ THEME_CSS_VARIABLES }}", theme_vars)
        .replace("{{ MODE_SCOPED_CSS }}", mode_scoped_css)
        .replace("{{ THEME_BACKGROUND_CSS }}", first_c.background_css or theme.background_css)
        .replace("{{ THEME_CARD_STYLE_CSS }}", first_c.card_style_css or theme.card_style_css)
        .replace("{{ WATERMARK }}", html.escape(watermark))
        .replace("{{ WATERMARK_STYLE }}", watermark_style)
        .replace("{{ TOTAL_DURATION }}", f"{total_duration:.2f}")
        .replace("{{ AUDIO_SRC }}", html.escape(audio_src))
        .replace("{{ SCENES_HTML }}", "\n".join(scenes_html))
        .replace("{{ CAPTIONS_HTML }}", captions_html)
        .replace("{{ WINDOWS_JSON }}", json.dumps(windows, indent=2).replace("<", "\\u003c"))
        .replace("{{ MOTION_LIB_JS }}", motion_lib_js)
        .replace("{{ SCENES_JS }}", "\n".join(scenes_js))
        .replace("{{ CAPTIONS_JS }}", captions_js)
    )

    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(full_html, encoding="utf-8")

    return {
        "ok": True,
        "render_style": "swiss_studio" if is_swiss else "cinematic_flux",
        "theme_id": theme.id,
        "shorts_motion_v2": motion_v2,
        "theme_name": theme.name,
        "output": str(out_html_path),
        "duration": total_duration,
        "scene_count": len(windows),
        "windows": windows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile 3-mode storyboard + timestamps into HyperFrames HTML.")
    parser.add_argument("--storyboard", required=True)
    parser.add_argument("--timestamps", required=True)
    parser.add_argument("--audio", default="assets/voiceover_en_clean.mp3")
    parser.add_argument("--audio-file", default=None)
    parser.add_argument("--watermark", default=None)
    parser.add_argument("--theme", default=None)
    parser.add_argument("--out", default="hyperframes_project/index.html")
    args = parser.parse_args()

    result = compile_composition(
        storyboard_path=Path(args.storyboard),
        timestamps_path=Path(args.timestamps),
        audio_src=args.audio,
        out_html_path=Path(args.out),
        watermark_override=args.watermark,
        audio_probe_path=Path(args.audio_file) if args.audio_file else None,
        theme_override=args.theme,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
