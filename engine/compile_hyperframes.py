"""
Deterministic & Bespoke HyperFrames Component Compiler (`engine/compile_hyperframes.py`).
Compiles validated `storyboard.json` + word-level `timestamps.json` into a complete,
self-contained 1080x1920 30fps `index.html` using the Art Direction Engine (`engine/themes.py`),
Locked Outer Stage (`engine/stage_shell.html`), and GPU Motion Library (`engine/motion_lib.js`).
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

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from engine.themes import VisualTheme, detect_theme_for_topic, get_theme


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

    distinct = [t for t in tokens if len(t) >= 3] or tokens
    for tok in distinct:
        for idx in in_window:
            wn = _norm_token(words[idx]["word"])
            if wn == tok or (len(tok) >= 4 and tok in wn):
                return (words[idx]["start"], words[idx]["end"], idx)
    return None


def resolve_scene_windows_raw(scenes_data: List[Dict[str, Any]], words: List[Dict[str, Any]], total_duration: float) -> List[Dict[str, Any]]:
    """Lock scene start/end boundaries to natural vocal pauses around start/end keywords."""
    n = len(scenes_data)
    starts = [0.0]
    ends: List[float] = []

    cursor_t = 0.0
    for idx in range(1, n):
        prev_scene = scenes_data[idx - 1]
        curr_scene = scenes_data[idx]

        curr_kw = curr_scene.get("start_keyword", "")
        prev_kw = prev_scene.get("end_keyword", "")

        curr_match = find_phrase_match(words, curr_kw, min_t=cursor_t + 1.8, max_t=total_duration)
        next_start = curr_match[0] if curr_match else round(total_duration * idx / n, 2)

        prev_match = find_phrase_match(words, prev_kw, min_t=starts[-1] + 0.5, max_t=next_start + 0.2)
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
    for i, sc in enumerate(scenes_data):
        st, en = starts[i], ends[i]
        mid = round((st + en) / 2.0, 2)
        inspect = [mid]
        arch = sc.get("visual_grammar") or sc.get("archetype", "custom")
        late = round(max(mid + 0.4, en - 0.65), 2)
        if abs(late - mid) >= 0.45 and late < en - 0.25:
            inspect.append(late)
        windows.append({
            "id": sc.get("scene_id") or f"scene{i + 1}",
            "index": i + 1,
            "archetype": arch,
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
        js_parts.append(f'  tl.fromTo("#chunk_{k}", {{ autoAlpha: 0, y: 12 }}, {{ autoAlpha: 1, y: 0, duration: 0.10, ease: "power2.out" }}, {s:.2f});')
        for wi, w in enumerate(c):
            ws = max(s, round(w["start"], 2))
            js_parts.append(f'  tl.to("#w_{k}_{wi}", {{ color: "var(--caption-highlight, var(--accent-primary))", fontWeight: "900", duration: 0.04 }}, {ws:.2f});')
            if wi < len(c) - 1:
                nws = max(s, round(c[wi + 1]["start"], 2))
                js_parts.append(f'  tl.to("#w_{k}_{wi}", {{ color: "var(--ink-secondary)", fontWeight: "600", duration: 0.04 }}, {nws:.2f});')
        if k < len(chunks) - 1:
            js_parts.append(f'  tl.to("#chunk_{k}", {{ autoAlpha: 0, y: -8, duration: 0.06, ease: "power2.in" }}, {e - 0.06:.2f});')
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
) -> Dict[str, Any]:
    """Compile storyboard + timestamps into stage_shell.html with active theme."""
    sb_raw = json.loads(storyboard_path.read_text(encoding="utf-8"))
    ts_data = json.loads(timestamps_path.read_text(encoding="utf-8"))
    words = clean_whisper_words(ts_data)
    total_duration = probe_audio_duration(audio_probe_path, ts_data, words)

    # 1. Resolve Theme
    theme_id = theme_override or sb_raw.get("theme_id")
    if not theme_id:
        title = sb_raw.get("title", "")
        theme_id = detect_theme_for_topic(title, json.dumps(sb_raw))
    theme = get_theme(theme_id)

    # 2. Resolve Watermark & Title
    watermark = watermark_override or sb_raw.get("watermark", "SoccerShit")
    title = sb_raw.get("title", "Viral ReelShort Master")

    # 3. Resolve Scenes and Windows
    scenes_data = sb_raw.get("scenes", [])
    if not scenes_data:
        raise ValueError("Storyboard contains no scenes")

    windows = resolve_scene_windows_raw(scenes_data, words, total_duration)

    # 4. Build Captions
    captions_html, captions_js = build_captions(words, total_duration)

    # 5. Compile Scene HTML and JS
    scenes_html: List[str] = []
    scenes_js: List[str] = []

    for i, sc in enumerate(scenes_data):
        sid = windows[i]["id"]
        st = windows[i]["start"]
        en = windows[i]["end"]
        is_first = (i == 0)
        is_last = (i == len(scenes_data) - 1)

        # Handle bespoke scenes with direct html_content / gsap_script
        if "html_content" in sc and "gsap_script" in sc:
            sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
{sc['html_content']}
      </div>"""
            # Inject st and en variables for the snippet
            sc_js = f"""
  // === {sid.upper()} ({sc.get('visual_grammar', 'bespoke')}) : {st:.2f}s -> {en:.2f}s ===
  {{
    const st = {st:.2f};
    const en = {en:.2f};
{sc['gsap_script']}
  }}"""
        else:
            # Fallback for legacy archetype scenes: convert to bespoke structure
            headline = sc.get("headline", sc.get("title", f"SCENE {i+1}"))
            eyebrow = sc.get("eyebrow", f"PHASE {i+1:02d}")
            sc_html = f"""
      <div id="{sid}" class="scene" data-layout-allow-safe-zone="true">
        <div class="category-pill"><span class="pulse-dot"></span> {html.escape(eyebrow)}</div>
        <div class="headline-main">{html.escape(headline)}</div>
        <div id="{sid}-float" class="hero-float-wrap">
          <div class="studio-card" style="padding: 42px 36px; width: 880px; text-align: center;">
            <div style="font-size: 32px; font-weight: 800; color: var(--ink-primary);">{html.escape(sc.get('prompt_text', sc.get('callout_label', headline)))}</div>
          </div>
        </div>
      </div>"""
            sc_js = f"""
  // === {sid.upper()} (legacy fallback) : {st:.2f}s -> {en:.2f}s ===
  {{
    const st = {st:.2f};
    const en = {en:.2f};
    HFMotion.addHeroFloat(tl, "#{sid}-float", st + 0.3, en - 0.3, 6, 2.4);
    tl.fromTo("#{sid} .headline-main", {{ autoAlpha: 0, y: 24 }}, {{ autoAlpha: 1, y: 0, duration: 0.38, ease: "power3.out" }}, st + 0.08);
  }}"""

        scenes_html.append(sc_html)
        scenes_js.append(sc_js)

        # Initial show for first scene
        if is_first:
            scenes_js.append(f'  tl.set("#{sid}", {{ display: "flex", autoAlpha: 1 }}, 0.0);')

        # Add Scene Transition to next scene
        if not is_last:
            next_sid = windows[i + 1]["id"]
            trans_type = sc.get("transition_type", "whip_slide")
            scenes_js.append(f'  HFMotion.addSceneTransition(tl, "#{sid}", "#{next_sid}", {en:.2f}, "{trans_type}");')

    # 6. Load Master Stage Shell & Motion Lib
    shell_template_path = ROOT_DIR / "engine" / "stage_shell.html"
    motion_lib_path = ROOT_DIR / "engine" / "motion_lib.js"

    shell_template = shell_template_path.read_text(encoding="utf-8")
    motion_lib_js = motion_lib_path.read_text(encoding="utf-8")

    google_fonts_link = ""
    theme_vars = theme.generate_css_variables()
    theme_bg_css = theme.background_css
    theme_card_css = theme.card_style_css

    # 7. Render complete HTML
    full_html = (
        shell_template
        .replace("{{ THEME_ID }}", html.escape(theme.id))
        .replace("{{ DISPLAY_FONT }}", html.escape(theme.typography.display_font))
        .replace("{{ BODY_FONT }}", html.escape(theme.typography.body_font))
        .replace("{{ TITLE }}", html.escape(title))
        .replace("{{ GOOGLE_FONTS_LINK }}", google_fonts_link)
        .replace("{{ THEME_CSS_VARIABLES }}", theme_vars)
        .replace("{{ THEME_BACKGROUND_CSS }}", theme_bg_css)
        .replace("{{ THEME_CARD_STYLE_CSS }}", theme_card_css)
        .replace("{{ WATERMARK }}", html.escape(watermark))
        .replace("{{ TOTAL_DURATION }}", f"{total_duration:.2f}")
        .replace("{{ AUDIO_SRC }}", html.escape(audio_src))
        .replace("{{ SCENES_HTML }}", "\n".join(scenes_html))
        .replace("{{ CAPTIONS_HTML }}", captions_html)
        .replace("{{ WINDOWS_JSON }}", json.dumps(windows, indent=2))
        .replace("{{ MOTION_LIB_JS }}", motion_lib_js)
        .replace("{{ SCENES_JS }}", "\n".join(scenes_js))
        .replace("{{ CAPTIONS_JS }}", captions_js)
    )

    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(full_html, encoding="utf-8")

    return {
        "ok": True,
        "theme_id": theme.id,
        "theme_name": theme.name,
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
    parser.add_argument("--watermark", default=None, help="Corner watermark override")
    parser.add_argument("--theme", default=None, help="Theme override (editorial_matte, obsidian_kinetic, etc.)")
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
        theme_override=args.theme,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
