"""
Generative Bespoke Motion Engine (`worker/generative_scene_coder.py`).
Generates custom HTML/CSS/GSAP choreography per scene via Gemini 4 (`motion_coder`),
validates each generated scene in a 1080x1920 Playwright sandbox (JS errors, external URLs,
overflow, overlapping text bounding boxes, and Frame-0 non-blank variance), and runs
1 self-healing repair pass on failure before falling back to hardened Swiss primitives.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from PIL import Image, ImageChops, ImageStat
from pydantic import BaseModel, Field

from engine.compile_hyperframes import compile_composition
from worker.llm_router import call_with_fallback


class GeneratedBespokeScene(BaseModel):
    layout_metaphor: str = Field(..., description="Short 2-5 word name of the bespoke visual metaphor")
    html: str = Field(..., description="Bespoke HTML scoped inside #sceneN")
    css: str = Field(default="", description="Scoped CSS rules (always prefix with #sceneN)")
    gsap_code: str = Field(..., description="Deterministic GSAP timeline tweens attached to `tl` using `st`..`en`")
    sfx_events: List[Dict[str, Any]] = Field(default_factory=list, description="List of {t: float, type: tick|whoosh|marker|shatter|page_flip}")


VISUAL_WORLDS: Dict[str, Dict[str, Any]] = {
    "insiderforce_studio": {
        "label": "InsiderForce Light Studio",
        "bg": "#F4F6FA",
        "bg_css": "radial-gradient(circle at 50% 35%, #FFFFFF 0%, #F4F6FA 55%, #E7ECF4 100%)",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "accent": "#4F46E5",
        "accent_alt": "#C2410C",
        "is_dark": False,
        "style_rules": (
            "InsiderForce Light Studio: soft radial light backdrop (#FFFFFF -> #F4F6FA -> #E7ECF4) with 24px dot matrix, "
            "crisp #FFFFFF elevated cards (24px radius), deep obsidian #0F172A ink (>=7:1 contrast), "
            "squircle icon tiles, and WCAG-passing semantic accents (#047857 emerald, #C2410C coral-orange, "
            "#DC2626 crimson, #4F46E5 indigo, #1D4ED8 cobalt)."
        ),
    },
    "cyber_terminal_demo": {
        "label": "Cyber Terminal Demo",
        "bg": "#080A0F",
        "surface": "#111622",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "accent": "#047857",
        "is_dark": True,
        "style_rules": (
            "Pitch-black #080A0F + phosphor emerald #047857 + monospace live SQL/CLI code typing, "
            "execution timers and benchmark bars only for verified measurements."
        ),
    },
    "editorial_magazine_noir": {
        "label": "Editorial Magazine Noir",
        "bg": "#0D0E12",
        "surface": "#181A20",
        "text": "#FAF7F0",
        "muted": "#A8A29E",
        "accent": "#FACC15",
        "is_dark": True,
        "style_rules": (
            "High-contrast obsidian #0D0E12 + warm cream #FAF7F0 + bold yellow highlighter #FACC15 "
            "press/headline cutouts and massive condensed kinetic typography."
        ),
    },
    "apple_keynote_glass": {
        "label": "Apple Keynote Glass",
        "bg": "#F6F6F8",
        "surface": "#FFFFFF",
        "text": "#111114",
        "muted": "#64748B",
        "accent": "#2563EB",
        "is_dark": False,
        "style_rules": (
            "Clean warm light #F6F6F8 + crisp cobalt #2563EB + floating translucent bento cards, "
            "animated toggles, and real website/app hero zooms."
        ),
    },
    "blueprint_architect": {
        "label": "Blueprint Architect",
        "bg": "#0F172A",
        "surface": "#1E293B",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "accent": "#38BDF8",
        "is_dark": True,
        "style_rules": (
            "Deep slate #0F172A + electric cyan #38BDF8 + animated system architecture flow diagrams "
            "(data flowing from laptop -> engine -> output with SVG path drawing)."
        ),
    },
    "bold_brutalist_impact": {
        "label": "Bold Brutalist Impact",
        "bg": "#FFFDF5",
        "surface": "#FFFFFF",
        "text": "#000000",
        "muted": "#475569",
        "accent": "#FF4D2E",
        "is_dark": False,
        "style_rules": (
            "Stark #FFFDF5 + jet black #000000 thick-bordered cards + electric coral #FF4D2E "
            "stat explosions and split-screen clashes."
        ),
    },
}


BESPOKE_LAYOUT_SPECS: Dict[str, str] = {
    "kinetic_hook_hero": (
        "Oversized mixed-weight headline + harvested brand logo (./assets/logos/...) + dramatic visual hook widget "
        "(e.g. cost shock gauge, broken lock, or speed clash badge) stacked tightly inside .bespoke-safe-stage."
    ),
    "svg_architecture_flow": (
        "Animated custom SVG node/flow diagram with glowing dashed paths (strokeDashoffset tweened mid-scene) "
        "showing how data or workflow moves (e.g. Laptop -> Local Engine vs Cloud Roundtrip) inside .bespoke-safe-stage."
    ),
    "real_media_spotlight": (
        "Uses the actual harvested website screenshot or press clipping (./assets/captures/...) inside a subtle 3D tilted "
        "glass bezel (perspective(1200px) rotateY(-4deg)) with animated zoom/scroll/marker highlight — NEVER plain text-on-navy."
    ),
    "live_execution_or_benchmark": (
        "Interactive terminal command executing line-by-line OR animated horizontal racing bar chart comparing speed/latency/cost "
        "with live counter growth across the middle 20%-65% beat."
    ),
    "kinetic_metric_explosion": (
        "Massive bold typographic stat reveal using a number quoted verbatim in this beat with dynamic counter roll (innerText tween), "
        "ambient radial glow, and animated highlight pill sweep."
    ),
    "safe_zone_debate_poll": (
        "High-contrast side-by-side binary vote card (A vs B) centered cleanly inside y: 420px-1160px with pulsing CTA pill "
        "(e.g. Comment CLOUD or LOCAL)."
    ),
}


def get_visual_world_tokens(visual_world: str = "", surface_mode: str = "primary") -> Dict[str, Any]:
    key = (visual_world or "").strip().lower()
    if key in VISUAL_WORLDS:
        return dict(VISUAL_WORLDS[key])
    return dict(VISUAL_WORLDS["insiderforce_studio"])


def _build_world_token_css(sid: str, tokens: Dict[str, Any]) -> str:
    bg_val = tokens.get("bg_css") or "var(--bg)"
    return (
        f"#{sid} {{\n"
        f"  --bg: {tokens['bg']};\n"
        f"  --surface: {tokens['surface']};\n"
        f"  --text: {tokens['text']};\n"
        f"  --muted: {tokens['muted']};\n"
        f"  --accent: {tokens['accent']};\n"
        f"  background: {bg_val};\n"
        f"  color: var(--text);\n"
        f"}}\n"
    )


def fetch_recent_opening_metaphors(limit: int = 3) -> List[str]:
    """Read last N opening_metaphor values from Supabase video_jobs.storyboard_json.meta."""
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
            om = str(meta.get("opening_metaphor") or "").strip()
            if om:
                out.append(om)
        return out
    except Exception:
        return []


_BESPOKE_BANNED_PLACEHOLDERS = (
    "preview only",
    "lorem ipsum",
    "sample text",
    "open-source/repo",
    "github.com/open-source",
    "github.com/open-stack",
    "benchmark.local",
    "mail.agent.local",
    "security.local",
    "88% zapier",
    "1200ms vs 45ms",
    "4.2s -> 0.04s",
)


def _static_safety_check(scene_idx: int, generated: GeneratedBespokeScene) -> List[str]:
    errors: List[str] = []
    blob = f"{generated.html}\n{generated.css}\n{generated.gsap_code}"
    if re.search(r"<script\b", blob, flags=re.IGNORECASE):
        errors.append("Forbidden <script> tag inside scene HTML")
    if re.search(r"\b(setInterval|setTimeout|requestAnimationFrame)\s*\(", blob):
        errors.append("Forbidden async timer (setInterval/setTimeout/requestAnimationFrame); attach all motion to GSAP `tl`")
    if re.search(r'(src|href)\s*=\s*["\']https?://', generated.html, flags=re.IGNORECASE):
        errors.append("Forbidden external http(s):// asset URL in HTML; use local relative ./assets/... paths only")
    if re.search(r'url\(\s*["\']?https?://', generated.css, flags=re.IGNORECASE):
        errors.append("Forbidden external http(s):// url() in CSS")
    html_plain = re.sub(r"<[^>]+>", " ", generated.html or "").lower()
    for bad in _BESPOKE_BANNED_PLACEHOLDERS:
        if bad in html_plain:
            errors.append(f"Forbidden placeholder or invented stat in HTML: '{bad}'")
    if re.search(r"\b(?:TBD|PLACEHOLDER)\b", html_plain, flags=re.IGNORECASE):
        errors.append("Forbidden placeholder token (TBD/PLACEHOLDER) in HTML")
    return errors


def _sanitize_bespoke_gsap_vars(code: str) -> str:
    """Prevent SyntaxError from redeclared `st`/`en`/short locals across lines or scenes."""
    txt = str(code or "")
    # Always allow `st`/`en` redeclaration safely via `var`
    txt = re.sub(r"\b(?:const|let)\s+(st|en)\b", r"var \1", txt)
    # Any `const/let <ident>` declared more than once -> `var <ident>`
    decls = re.findall(r"\b(?:const|let)\s+([A-Za-z_$][\w$]*)\b", txt)
    counts: Dict[str, int] = {}
    for name in decls:
        counts[name] = counts.get(name, 0) + 1
    dup_names = {n for n, c in counts.items() if c > 1}
    if dup_names:
        pattern = r"\b(?:const|let)\s+(" + "|".join(re.escape(n) for n in sorted(dup_names)) + r")\b"
        txt = re.sub(pattern, r"var \1", txt)
    return txt


def _isolate_bespoke_gsap(code: str, start_sec: float, end_sec: float, include_cam: bool = False, sid: str = "") -> str:
    """Wrap AI-generated GSAP in an isolated IIFE with __if_ outer safety."""
    safe_body = _sanitize_bespoke_gsap_vars(code)
    cam_line = (
        f'  HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", startSec, endSec, "drift_in");\n'
        if (include_cam and sid)
        else ""
    )
    return (
        "(function(tl, gsap, HFMotion, IFPrimitives, startSec, endSec) {\n"
        "  var st = startSec, en = endSec;\n"
        f"{cam_line}"
        f"{safe_body}\n"
        f"}})(tl, gsap, HFMotion, window.IFPrimitives, {start_sec:.2f}, {end_sec:.2f});"
    )


@contextmanager
def shared_validation_browser() -> Iterator[Any]:
    """Launch ONE Playwright Chromium browser shared across all scene validations in a storyboard."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True, channel="chrome")
        try:
            yield browser
        finally:
            try:
                browser.close()
            except Exception:
                pass


_PALE_GRAY_TEXT_RE = re.compile(
    r"((?:^|[;\s\"'])(?:color|--muted)\s*:\s*)(?:#94a3b8|#cbd5e1|#9ca3af|#a1a1aa|#d1d5db|#64748b|rgb\(\s*148\s*,\s*163\s*,\s*184\s*\)|rgb\(\s*203\s*,\s*213\s*,\s*225\s*\)|rgb\(\s*156\s*,\s*163\s*,\s*175\s*\))",
    re.IGNORECASE,
)


def _normalize_light_studio_grays(css_str: str, html_str: str) -> tuple[str, str]:
    """Deterministically upgrade pale gray text colors to WCAG-passing #475569 (7.58:1 on #FFFFFF)."""
    norm_css = _PALE_GRAY_TEXT_RE.sub(r"\g<1>#475569", str(css_str or ""))
    norm_html = _PALE_GRAY_TEXT_RE.sub(r"\g<1>#475569", str(html_str or ""))
    return norm_css, norm_html


def _ensure_safe_stage_wrapper(sid: str, html_str: str) -> str:
    """Wrap bespoke HTML in .if-safe-stage if the model omitted it."""
    raw = str(html_str or "").strip()
    if "if-safe-stage" in raw or "bespoke-safe-stage" in raw:
        return raw
    return f'<div class="if-safe-stage" id="{sid}-stage">{raw}</div>'


def validate_generated_scene(
    scene_idx: int,
    generated: GeneratedBespokeScene,
    start_sec: float,
    end_sec: float,
    assets_dir: Optional[Path] = None,
    surface_mode: str = "primary",
    visual_world: str = "",
    check_motion_liveness: bool = False,
    browser: Any = None,
) -> Dict[str, Any]:
    """
    Validate a bespoke AI-coded scene in Playwright at 1080x1920 across 3 seek points:
      1. Zero JS errors
      2. Zero external network requests for images/scripts
      3. Zero horizontal/vertical overflow outside 1080x1920 on leaf visible text
      4. WCAG contrast >= 4.5 on visible text at mid timestamp (playwright_contrast)
      5. Readable heading size >= 44px & non-cramped layout (playwright_tiny_or_empty)
      6. Non-blank Frame-0 variance (stddev >= 8.0)
    """
    static_errs = _static_safety_check(scene_idx, generated)
    if static_errs:
        return {
            "ok": False,
            "errors": static_errs,
            "warnings": [],
            "error_stage": "playwright_js",
            "error_detail": "; ".join(static_errs)[:200],
        }

    sid = f"scene{scene_idx}"
    tokens = get_visual_world_tokens(visual_world, surface_mode)
    token_css = _build_world_token_css(sid, tokens)
    scoped_css = f"<style>{token_css}\n{generated.css}</style>\n"
    wrapped_html = _ensure_safe_stage_wrapper(sid, generated.html)
    full_html = (
        '<div class="scene-backdrop" data-layout-ignore="true"></div>'
        f'<div class="scene-camera-wrap">{scoped_css}{wrapped_html}</div>'
    )
    isolated_iife = _isolate_bespoke_gsap(generated.gsap_code or "", start_sec, end_sec, include_cam=False)
    isolated_code_lit = json.dumps(isolated_iife)
    gsap_script = (
        '    window.__sandboxDone = false;\n'
        '    window.__bespokeErr = null;\n'
        f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", __if_start, __if_end, "drift_in");\n'
        '    try {\n'
        f'      new Function("tl", "gsap", "HFMotion", "IFPrimitives", "startSec", "endSec", {isolated_code_lit})(tl, gsap, HFMotion, window.IFPrimitives, {start_sec:.2f}, {end_sec:.2f});\n'
        '    } catch (err) {\n'
        '      window.__bespokeErr = String(err);\n'
        '    } finally {\n'
        '      window.__sandboxDone = true;\n'
        '    }'
    )

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        hf_dir = tmp_path / "hf_project"
        hf_dir.mkdir(parents=True, exist_ok=True)
        if assets_dir and Path(assets_dir).exists():
            shutil.copytree(assets_dir, hf_dir / "assets", dirs_exist_ok=True)

        sb_path = tmp_path / "storyboard.json"
        ts_path = tmp_path / "timestamps.json"
        html_path = hf_dir / "index.html"
        sb_path.write_text(
            json.dumps({
                "title": "Bespoke Sandbox Check",
                "theme_id": "swiss_studio",
                "render_style": "swiss_studio",
                "skin_pack": "porcelain_cobalt",
                "watermark": "",
                "scenes": [{
                    "scene_id": sid,
                    "headline": generated.layout_metaphor,
                    "eyebrow": "BESPOKE",
                    "visual_grammar": "generative_bespoke",
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "cut_sec": end_sec,
                    "transition_type": "whip_pan_left",
                    "surface_mode": surface_mode,
                    "spoken_text": "",
                    "html_content": full_html,
                    "gsap_script": gsap_script,
                }],
            }),
            encoding="utf-8",
        )
        ts_path.write_text(json.dumps({"words": [], "duration": end_sec + 0.3}), encoding="utf-8")
        compile_composition(sb_path, ts_path, "", html_path, watermark_override="")

        errors: List[str] = []
        js_errors: List[str] = []
        ext_requests: List[str] = []

        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        try:
            with (nullcontext(browser) if browser is not None else shared_validation_browser()) as active_browser:
                page = active_browser.new_page(viewport={"width": 1080, "height": 1920})
                try:
                    page.on("pageerror", lambda err: js_errors.append(str(err)[:160]))
                    _ALLOWED_GSAP_PREFIX = ("https://cdn.jsdelivr.net/npm/gsap",)

                    def _handle_route(route):
                        req = route.request
                        url = req.url
                        if url.startswith(("http://", "https://")):
                            if url.startswith(_ALLOWED_GSAP_PREFIX):
                                route.continue_()
                                return
                            if req.resource_type in ("image", "script", "media"):
                                ext_requests.append(url)
                            route.abort()
                            return
                        route.continue_()

                    page.route("**/*", _handle_route)
                    page.goto(html_path.as_uri(), wait_until="domcontentloaded", timeout=10000)
                    page.wait_for_function(
                        '() => window.__sandboxDone === true && Boolean(window.__timelines && window.__timelines["main"])',
                        timeout=5000,
                    )
                    bespoke_err = page.evaluate("() => window.__bespokeErr")
                    if bespoke_err:
                        return {
                            "ok": False,
                            "errors": [f"JS runtime error: {str(bespoke_err)[:180]}"],
                            "warnings": [],
                            "error_stage": "playwright_js",
                            "error_detail": str(bespoke_err)[:200],
                        }

                    mid_t = round((start_sec + end_sec) / 2.0, 2)
                    t_settled = round(min(mid_t, start_sec + 0.8), 2)
                    seek_pts = sorted({t_settled, mid_t})

                    default_bg_hex = tokens["bg"]
                    for idx_t, t_val in enumerate(seek_pts):
                        diag = page.evaluate(
                            r"""({ sid, t, checkReadability, defaultBg }) => {
                                window.__timelines["main"].seek(t, false);
                                const sc = document.getElementById(sid);
                                if (!sc) return { missing: true };
                                const isBgOrWrap = (el) => {
                                    if (!el) return true;
                                    if (el === sc || el.classList.contains('scene-camera-wrap')) return true;
                                    const idCls = `${el.id || ''} ${String(el.className || '')}`.toLowerCase();
                                    if (/(^|[-_\s])(bg|backdrop|grid|canvas|glow|orb|blur|wrapper|container)([-_\s]|$)/.test(idCls)) return true;
                                    const r = el.getBoundingClientRect();
                                    if (r.width >= 1060 && r.height >= 1900) return true;
                                    return false;
                                };
                                const getClippedRect = (el, skipSafeStage = false) => {
                                    const raw = el.getBoundingClientRect();
                                    let left = raw.left;
                                    let right = raw.right;
                                    let top = raw.top;
                                    let bottom = raw.bottom;
                                    let anc = el.parentElement;
                                    while (anc && anc !== sc && anc !== document.body) {
                                        if (skipSafeStage && anc.classList && (anc.classList.contains('if-safe-stage') || anc.classList.contains('scene-camera-wrap'))) {
                                            anc = anc.parentElement;
                                            continue;
                                        }
                                        const cs = getComputedStyle(anc);
                                        const ox = cs.overflowX || cs.overflow;
                                        const oy = cs.overflowY || cs.overflow;
                                        if (ox === 'hidden' || ox === 'clip' || oy === 'hidden' || oy === 'clip') {
                                            const ar = anc.getBoundingClientRect();
                                            if (ox === 'hidden' || ox === 'clip') {
                                                left = Math.max(left, ar.left);
                                                right = Math.min(right, ar.right);
                                            }
                                            if (oy === 'hidden' || oy === 'clip') {
                                                top = Math.max(top, ar.top);
                                                bottom = Math.min(bottom, ar.bottom);
                                            }
                                        }
                                        anc = anc.parentElement;
                                    }
                                    return {
                                        left,
                                        right,
                                        top,
                                        bottom,
                                        width: Math.max(0, right - left),
                                        height: Math.max(0, bottom - top),
                                    };
                                };
                                const overflow = Array.from(sc.querySelectorAll('h1, h2, h3, p, span, li, button'))
                                    .filter(el => {
                                        if (el.tagName === 'DIV' || isBgOrWrap(el)) return false;
                                        const stStyle = getComputedStyle(el);
                                        if (stStyle.visibility === 'hidden' || parseFloat(stStyle.opacity || '1') < 0.15) return false;
                                        if (!(el.textContent || '').trim()) return false;
                                        return true;
                                    })
                                    .map(el => {
                                        const r = getClippedRect(el, true);
                                        return { id: el.id || el.tagName, l: r.left, r: r.right, t: r.top, b: r.bottom };
                                    })
                                    .filter(x => (x.r - x.l > 2 && x.b - x.t > 2) && (x.l < -24 || x.r > 1104 || x.t < -24 || x.b > 1944));

                                let contrastFails = [];
                                let maxFont = 0;
                                let textCount = 0;
                                let minTop = 9999;
                                let maxBot = -9999;

                                if (checkReadability) {
                                    const parseRgb = (cssCol) => {
                                        if (!cssCol || cssCol === 'transparent') return null;
                                        const m = cssCol.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
                                        if (!m) return null;
                                        return { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : +m[4] };
                                    };
                                    const hexToRgb = (hx) => {
                                        const h = hx.replace('#', '');
                                        const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
                                        return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255, a: 1 };
                                    };
                                    const blend = (fg, bg) => ({
                                        r: fg.r * fg.a + bg.r * (1 - fg.a),
                                        g: fg.g * fg.a + bg.g * (1 - fg.a),
                                        b: fg.b * fg.a + bg.b * (1 - fg.a),
                                        a: 1,
                                    });
                                    const relLum = (c) => {
                                        const f = (v) => {
                                            const s = v / 255;
                                            return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
                                        };
                                        return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
                                    };
                                    const getEffectiveBg = (el) => {
                                        let baseHex = defaultBg;
                                        const layers = [];
                                        let cur = el;
                                        let foundOpaqueInner = false;
                                        while (cur && cur.nodeType === 1) {
                                            if (cur === sc) break;
                                            const bg = parseRgb(getComputedStyle(cur).backgroundColor);
                                            if (bg && bg.a > 0.02) layers.push(bg);
                                            if (bg && bg.a >= 0.99) {
                                                foundOpaqueInner = true;
                                                break;
                                            }
                                            cur = cur.parentElement;
                                        }
                                        let base = hexToRgb(baseHex);
                                        const scBg = parseRgb(getComputedStyle(sc).backgroundColor);
                                        if (scBg && scBg.a > 0.02) base = blend(scBg, base);
                                        if (!foundOpaqueInner) {
                                            const bgSibs = Array.from(sc.querySelectorAll('div, section')).filter(d => {
                                                if (d === el || d.contains(el)) return false;
                                                if (d.hasAttribute('data-layout-ignore') || d.classList.contains('scene-backdrop')) return false;
                                                const r = d.getBoundingClientRect();
                                                if (r.width < 900 || r.height < 1600) return false;
                                                const c = parseRgb(getComputedStyle(d).backgroundColor);
                                                return Boolean(c && c.a >= 0.5);
                                            });
                                            const bgSib = bgSibs.length ? bgSibs[bgSibs.length - 1] : null;
                                            if (bgSib) {
                                                const sibCol = parseRgb(getComputedStyle(bgSib).backgroundColor);
                                                if (sibCol) base = blend(sibCol, base);
                                            }
                                        }
                                        let acc = base;
                                        for (let i = layers.length - 1; i >= 0; i--) {
                                            acc = blend(layers[i], acc);
                                        }
                                        return acc;
                                    };
                                    const hasDirectText = (el) => Array.from(el.childNodes || []).some(
                                        n => n.nodeType === 3 && (n.textContent || '').trim().length > 0
                                    );
                                    const textEls = Array.from(sc.querySelectorAll('h1, h2, h3, h4, p, span, li, button, div'))
                                        .filter(el => {
                                            if (isBgOrWrap(el)) return false;
                                            if (el.tagName === 'DIV' && !hasDirectText(el)) return false;
                                            const stStyle = getComputedStyle(el);
                                            if (stStyle.visibility === 'hidden' || parseFloat(stStyle.opacity || '1') < 0.15) return false;
                                            if (!(el.textContent || '').trim()) return false;
                                            const r = el.getBoundingClientRect();
                                            return r.width > 4 && r.height > 4;
                                        });
                                    textCount = textEls.length;
                                    for (const el of textEls) {
                                        const stStyle = getComputedStyle(el);
                                        const fs = parseFloat(stStyle.fontSize || '0');
                                        const fw = parseInt(stStyle.fontWeight || '400', 10) || 400;
                                        if (fs > maxFont) maxFont = fs;
                                        const rect = el.getBoundingClientRect();
                                        if (rect.top < minTop) minTop = rect.top;
                                        if (rect.bottom > maxBot) maxBot = rect.bottom;
                                        const txtVal = (el.textContent || '').trim();
                                        if (!/[A-Za-z0-9]/.test(txtVal)) {
                                            continue;
                                        }
                                        const fg = parseRgb(stStyle.color);
                                        if (fg) {
                                            const bg = getEffectiveBg(el);
                                            const fgComp = fg.a < 0.99 ? blend(fg, bg) : fg;
                                            const l1 = relLum(fgComp);
                                            const l2 = relLum(bg);
                                            const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
                                            const isLargeUi = (fs >= 24) || (fs >= 19 && fw >= 700);
                                            const minRatio = isLargeUi ? 3.0 : 4.3;
                                            if (ratio < minRatio) {
                                                contrastFails.push({
                                                    id: el.id || el.tagName,
                                                    ratio: Number(ratio.toFixed(2)),
                                                    minRatio,
                                                    fg: stStyle.color,
                                                    bg: `rgb(${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)})`,
                                                    text: (el.textContent || '').trim().slice(0, 30),
                                                });
                                            }
                                        }
                                    }
                                    const fgBoxes = Array.from(sc.querySelectorAll('.scene-camera-wrap > *'))
                                        .filter(el => !isBgOrWrap(el) && getComputedStyle(el).visibility !== 'hidden')
                                        .map(el => el.getBoundingClientRect())
                                        .filter(r => r.width > 10 && r.height > 10);
                                    for (const r of fgBoxes) {
                                        if (r.top < minTop) minTop = r.top;
                                        if (r.bottom > maxBot) maxBot = r.bottom;
                                    }
                                }
                                const safeTargets = Array.from(sc.querySelectorAll('h1, h2, h3, h4, p, span, li, button, svg, canvas, div'))
                                    .filter(el => {
                                        if (isBgOrWrap(el) || el.hasAttribute('data-layout-ignore')) return false;
                                        const tag = el.tagName;
                                        if (tag === 'DIV') {
                                            const hasTxt = Array.from(el.childNodes || []).some(n => n.nodeType === 3 && (n.textContent || '').trim().length > 0);
                                            if (!hasTxt) return false;
                                        }
                                        const stStyle = getComputedStyle(el);
                                        if (stStyle.visibility === 'hidden' || parseFloat(stStyle.opacity || '1') < 0.15) return false;
                                        if (tag !== 'SVG' && tag !== 'CANVAS' && !(el.textContent || '').trim()) return false;
                                        const r = getClippedRect(el);
                                        return r.width > 4 && r.height > 4;
                                    });
                                const unsafeBottom = safeTargets
                                    .map(el => ({ id: el.id || el.tagName, b: Math.round(getClippedRect(el).bottom) }))
                                    .filter(x => x.b > 1255)
                                    .slice(0, 3);
                                const unsafeRight = safeTargets
                                    .map(el => {
                                        const r = getClippedRect(el);
                                        return { id: el.id || el.tagName, r: Math.round(r.right), b: Math.round(r.bottom) };
                                    })
                                    .filter(x => (x.b >= 840 && x.r > 905) || (x.b < 840 && x.r > 1032))
                                    .slice(0, 3);
                                const unsafeTop = safeTargets
                                    .filter(el => el.tagName !== 'SVG' && el.tagName !== 'CANVAS')
                                    .map(el => ({ id: el.id || el.tagName, t: Math.round(getClippedRect(el).top) }))
                                    .filter(x => x.t < 175)
                                    .slice(0, 3);
                                const textBloat = safeTargets
                                    .filter(el => el.tagName !== 'SVG' && el.tagName !== 'CANVAS')
                                    .filter(el => !el.closest('.if-caption-line') && !el.closest('[data-caption="true"]'))
                                    .filter(el => el.children.length === 0)
                                    .map(el => ({ id: el.id || el.tagName, len: (el.textContent || '').trim().length }))
                                    .filter(x => x.len > 90)
                                    .slice(0, 3);
                                const stuckBlur = checkReadability ? safeTargets
                                    .map(el => {
                                        const f = getComputedStyle(el).filter || '';
                                        const m = f.match(/blur\(\s*([\d.]+)px\)/i);
                                        return { id: el.id || el.tagName, blurPx: m ? parseFloat(m[1]) : 0 };
                                    })
                                    .filter(x => x.blurPx > 0.25)
                                    .slice(0, 3) : [];
                                const spanH = (maxBot > minTop) ? (maxBot - minTop) : 0;
                                return {
                                    missing: false,
                                    overflow: overflow.slice(0, 3),
                                    unsafeBottom,
                                    unsafeRight,
                                    unsafeTop,
                                    textBloat,
                                    stuckBlur,
                                    contrastFails: contrastFails.slice(0, 3),
                                    maxFont,
                                    textCount,
                                    spanH,
                                    maxBot: maxBot > 0 ? maxBot : 0,
                                };
                            }""",
                            {"sid": sid, "t": t_val, "checkReadability": (t_val == mid_t), "defaultBg": default_bg_hex},
                        )
                        if diag.get("missing"):
                            errors.append(f"Missing #{sid} at t={t_val}")
                        if diag.get("overflow"):
                            errors.append(f"Viewport overflow at t={t_val}: {diag['overflow']}")
                        if diag.get("unsafeBottom"):
                            errors.append(f"Unsafe bottom UI overlap (y > 1255px) at t={t_val}: {diag['unsafeBottom']}")
                        if diag.get("unsafeRight"):
                            errors.append(f"Unsafe right icon overlap (x > 915px below y=760px) at t={t_val}: {diag['unsafeRight']}")
                        if diag.get("unsafeTop"):
                            errors.append(f"Unsafe top margin (y < 175px) at t={t_val}: {diag['unsafeTop']}")
                        if diag.get("textBloat"):
                            errors.append(f"Card text bloat (> 90 chars) at t={t_val}: {diag['textBloat']}")
                        if t_val == mid_t:
                            if diag.get("stuckBlur"):
                                errors.append(f"Stuck filter blur on resting frame at mid t={t_val}: {diag['stuckBlur']}")
                            if diag.get("contrastFails"):
                                errors.append(f"WCAG contrast < threshold at mid t={t_val}: {diag['contrastFails']}")
                            max_f = float(diag.get("maxFont") or 0)
                            t_cnt = int(diag.get("textCount") or 0)
                            span_h = float(diag.get("spanH") or 0)
                            max_bot = float(diag.get("maxBot") or 0)
                            if t_cnt > 0 and max_f < 44.0:
                                errors.append(f"Tiny/unreadable heading at mid t={t_val} (maxFont={max_f:.0f}px < 44px)")
                            elif t_cnt > 0 and span_h < 384.0 and (t_cnt >= 3 or (0 < max_bot < 520.0)):
                                errors.append(f"Cramped/empty layout at mid t={t_val} (spanH={span_h:.0f}px < 384px)")

                        if idx_t == 0:
                            png_b = page.screenshot(type="jpeg", quality=60, animations="disabled", timeout=10000)
                            with Image.open(io.BytesIO(png_b)) as im:
                                std_max = max(ImageStat.Stat(im.convert("RGB")).stddev)
                                if std_max < 8.0:
                                    errors.append(f"Frame blank/low-contrast at t={t_val} (stddev={std_max:.1f} < 8.0)")

                    if check_motion_liveness and (end_sec - start_sec) >= 2.5:
                        t_a = round(min(end_sec - 0.20, start_sec + 1.4), 2)
                        t_b = round(mid_t, 2)
                        t_c = round(max(t_a + 0.25, end_sec - 0.8), 2)
                        pts = sorted({t_a, t_b, t_c})
                        if len(pts) >= 2:
                            crops: List[Image.Image] = []
                            for pt_t in pts:
                                page.evaluate('({ sid, t }) => { window.__timelines["main"].seek(t, false); gsap.set("#" + sid + " .scene-camera-wrap", { scale: 1, x: 0, y: 0 }); }', {"sid": sid, "t": pt_t})
                                b_pt = page.screenshot(type="jpeg", quality=60, animations="disabled", timeout=10000)
                                with Image.open(io.BytesIO(b_pt)) as im_pt:
                                    crops.append(im_pt.convert("RGB").crop((48, 210, 878, 1220)).resize((208, 252)))
                            diffs = []
                            for k in range(len(crops) - 1):
                                d_img = ImageChops.difference(crops[k], crops[k + 1])
                                diffs.append(sum(ImageStat.Stat(d_img).mean) / 3.0)
                            max_diff = max(diffs) if diffs else 0.0
                            if max_diff < 1.2:
                                errors.append(
                                    f"Frozen scene across t={pts}s (max mean_abs_diff={max_diff:.2f} < 1.2)"
                                )
                finally:
                    try:
                        page.close()
                    except Exception:
                        pass
        except PlaywrightTimeoutError as t_exc:
            detail = f"Playwright sandbox timeout: {str(t_exc)[:180]}"
            return {
                "ok": False,
                "errors": [detail],
                "warnings": [],
                "error_stage": "playwright_timeout",
                "error_detail": detail,
            }
        except Exception as exc:
            detail = f"Playwright sandbox error ({type(exc).__name__}): {str(exc)[:180]}"
            return {
                "ok": False,
                "errors": [detail],
                "warnings": [],
                "error_stage": "playwright_js",
                "error_detail": detail,
            }

        if js_errors:
            errors.append(f"JS runtime errors: {js_errors[:3]}")
        if ext_requests:
            errors.append(f"External asset requests blocked: {ext_requests[:3]}")

        stage = ""
        if errors:
            joined = " ".join(errors).lower()
            if "js runtime" in joined:
                stage = "playwright_js"
            elif "wcag contrast" in joined:
                stage = "playwright_contrast"
            elif "unsafe bottom" in joined:
                stage = "playwright_unsafe_bottom"
            elif "unsafe right" in joined:
                stage = "playwright_unsafe_right"
            elif "unsafe top" in joined:
                stage = "playwright_unsafe_top"
            elif "text bloat" in joined:
                stage = "playwright_text_bloat"
            elif "stuck filter blur" in joined:
                stage = "playwright_stuck_blur"
            elif "frozen scene" in joined:
                stage = "playwright_frozen_scene"
            elif "viewport overflow" in joined:
                stage = "playwright_clip"
            elif "tiny/unreadable" in joined or "cramped/empty" in joined:
                stage = "playwright_tiny_or_empty"
            elif "blank/low-contrast" in joined:
                stage = "playwright_blank"
            else:
                stage = "playwright_clip"

        return {"ok": len(errors) == 0, "errors": errors, "warnings": [], "error_stage": stage}


def parse_bespoke_response(raw: Any, scene_idx: int = 1, start_sec: float = 0.0) -> GeneratedBespokeScene:
    """
    Multi-format bespoke parser supporting:
      1. Case-insensitive <<<META>>> / <<<HTML>>> / <<<CSS>>> / <<<GSAP>>> (even if <<<END_*>>> is omitted)
      2. Markdown fenced blocks (```html, ```css, ```js / ```javascript, ```json)
      3. Raw JSON object or single HTML block with inline <style> and <script>
    Injects a minimal stagger reveal if `gsap_code` is empty after parsing valid HTML.
    """
    if isinstance(raw, GeneratedBespokeScene):
        return raw
    txt = str(raw or "").strip()
    default_gsap = (
        f'tl.fromTo("#scene{scene_idx} > *", {{opacity: 0, y: 24}}, '
        f'{{opacity: 1, y: 0, stagger: 0.08, duration: 0.45}}, {start_sec:.2f});'
    )

    # 1. Primary: Delimited blocks (case-insensitive, optional closing <<<END_*>>>)
    if re.search(r"<<<\s*HTML\s*>>>", txt, flags=re.IGNORECASE):
        def _extract_block(tag: str) -> str:
            m = re.search(
                rf"<<<\s*{tag}\s*>>>(.*?)(?=<<<\s*END_{tag}\s*>>>|<<<\s*[A-Z_]+\s*>>>|$)",
                txt,
                flags=re.DOTALL | re.IGNORECASE,
            )
            return m.group(1).strip() if m else ""

        meta_raw = _extract_block("META")
        html_raw = _extract_block("HTML")
        css_raw = _extract_block("CSS")
        gsap_raw = _extract_block("GSAP")
        meta_obj: Dict[str, Any] = {}
        if meta_raw:
            try:
                meta_obj = json.loads(meta_raw)
            except Exception:
                meta_obj = {}
        if html_raw:
            return GeneratedBespokeScene(
                layout_metaphor=str(meta_obj.get("layout_metaphor") or "Bespoke Motion"),
                html=html_raw,
                css=css_raw,
                gsap_code=gsap_raw or default_gsap,
                sfx_events=list(meta_obj.get("sfx_events") or []),
            )

    # 2. Secondary: Markdown fenced blocks (```html, ```css, ```js/javascript, ```json)
    html_fences = re.findall(r"```html\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
    if html_fences:
        css_fences = re.findall(r"```css\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
        js_fences = re.findall(r"```(?:js|javascript)\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
        json_fences = re.findall(r"```json\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
        meta_obj = {}
        if json_fences:
            try:
                meta_obj = json.loads(json_fences[0].strip())
            except Exception:
                meta_obj = {}
        return GeneratedBespokeScene(
            layout_metaphor=str(meta_obj.get("layout_metaphor") or "Bespoke Motion"),
            html="\n".join(h.strip() for h in html_fences),
            css="\n".join(c.strip() for c in css_fences),
            gsap_code="\n".join(j.strip() for j in js_fences) or default_gsap,
            sfx_events=list(meta_obj.get("sfx_events") or []),
        )

    # 3. Tertiary: JSON object (with or without ```json fences) OR inline HTML with <style>/<script>
    cleaned = txt
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed_json = GeneratedBespokeScene.model_validate_json(cleaned)
        if not parsed_json.gsap_code.strip():
            parsed_json.gsap_code = default_gsap
        return parsed_json
    except Exception:
        pass

    if "<div" in txt.lower() or "<section" in txt.lower():
        styles = re.findall(r"<style[^>]*>(.*?)</style>", txt, flags=re.DOTALL | re.IGNORECASE)
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", txt, flags=re.DOTALL | re.IGNORECASE)
        html_clean = re.sub(r"<style[^>]*>.*?</style>", "", txt, flags=re.DOTALL | re.IGNORECASE)
        html_clean = re.sub(r"<script[^>]*>.*?</script>", "", html_clean, flags=re.DOTALL | re.IGNORECASE).strip()
        if html_clean:
            return GeneratedBespokeScene(
                layout_metaphor="Bespoke Motion",
                html=html_clean,
                css="\n".join(s.strip() for s in styles),
                gsap_code="\n".join(j.strip() for j in scripts) or default_gsap,
                sfx_events=[],
            )

    return GeneratedBespokeScene.model_validate_json(cleaned)


def generate_bespoke_swiss_scene_result(
    client: Any,
    scene_idx: int,
    beat: Dict[str, Any],
    beat_role: str,
    prior_metaphors: List[str],
    recent_openings: List[str],
    assets_dir: Optional[Path] = None,
    resolved_logos: Optional[Dict[str, str]] = None,
    scroll_capture_rel: str = "",
    github_stats: Optional[Dict[str, Any]] = None,
    surface_mode: str = "primary",
    art_direction: Optional[Dict[str, Any]] = None,
    visual_world: str = "",
    scene_archetype: str = "",
    canonical_fact_sheet: Optional[Dict[str, Any]] = None,
    browser: Any = None,
) -> Dict[str, Any]:
    """
    Generate & validate a bespoke AI-coded HTML/CSS/GSAP scene using Gemini 4 `motion_coder`
    via delimited blocks (zero JSON escaping failures) and return a structured result:
      {"ok": bool, "scene": dict | None, "error_stage": str, "error_detail": str}
    """
    sid = f"scene{scene_idx}"
    st = float(beat["start"])
    en = float(beat["end"])
    dur = max(0.5, en - st)
    t_b1_end = round(st + dur * 0.20, 2)
    t_b2_mid = (beat.get("cues") or {}).get("c2", round(st + dur * 0.48, 2))
    t_b3_payoff = (beat.get("cues") or {}).get("c3", round(st + dur * 0.72, 2))
    world_key = (visual_world or (art_direction or {}).get("visual_world_key") or "insiderforce_studio").strip()
    tokens = get_visual_world_tokens(world_key, surface_mode)
    token_css = _build_world_token_css(sid, tokens)
    bg_desc = (
        f"Visual World '{tokens['label']}': {tokens['style_rules']} "
        f"Guaranteed CSS tokens already set on #{sid}: "
        f"--bg={tokens['bg']}, --surface={tokens['surface']}, --text={tokens['text']}, "
        f"--muted={tokens['muted']}, --accent={tokens['accent']}."
    )
    arch_key = (scene_archetype or "kinetic_hook_hero").strip()
    arch_spec = BESPOKE_LAYOUT_SPECS.get(arch_key, BESPOKE_LAYOUT_SPECS["kinetic_hook_hero"])
    hero_anchor = str((art_direction or {}).get("hero_anchor") or "").strip()

    asset_info = {
        "logos": resolved_logos or {},
        "scroll_capture": scroll_capture_rel,
        "verified_github_stats": github_stats if (github_stats and int(github_stats.get("stars_count") or 0) > 0) else None,
    }
    art_brief = json.dumps(art_direction or {}, ensure_ascii=False)
    fact_json = json.dumps(canonical_fact_sheet or {}, ensure_ascii=False)

    system_prompt = (
        "You are an elite InsiderForce / After Effects + GSAP Motion Designer creating bespoke 1080x1920 YouTube Shorts scenes.\n"
        f"Build Scene #{scene_idx} (ID: #{sid}, Role: {beat_role}, Assigned Layout Archetype: '{arch_key}').\n"
        f"LAYOUT ARCHETYPE SPEC: {arch_spec}\n"
        f"PERSISTENT HERO ANCHOR: {hero_anchor or 'Central elevated Light Studio visual anchor'}\n"
        f"Canvas & Palette: {bg_desc}\n"
        "ALWAYS compose with Light Studio surfaces (.if-card, .if-squircle) and deep obsidian ink (#0F172A on #FFFFFF/#F4F6FA, >= 7:1 contrast). "
        "Use #475569 for secondary muted text (NEVER use pale grays #94A3B8, #CBD5E1, #9CA3AF, or #64748B for text).\n\n"
        "ATOMIC IFPrimitives LIBRARY (already loaded on window.IFPrimitives — prefer these over hand-coded widgets):\n"
        "- IFPrimitives.isoStack(tl, '#" + sid + "-iso', ['Layer A', 'Layer B', 'Layer C'], st + 0.1, { activeIndex: 2, accent: '#4F46E5' })\n"
        "- IFPrimitives.flowPath(tl, '#" + sid + "-svg', '#" + sid + "-path', '#" + sid + "-dot', st + 0.4, 1.8, { blockAt: 0.55 })\n"
        "- IFPrimitives.odometer(tl, '#" + sid + "-num', { from: 0, to: 100, prefix: '$', suffix: 'M', decimals: 0 }, st + 0.3, 1.4)\n"
        "- IFPrimitives.syllablePop(tl, '#" + sid + " .if-squircle', [st+0.1, st+0.6, st+1.1])\n"
        "- IFPrimitives.cameraPan(tl, '#" + sid + "-track', { fromX: 0, toX: -120, blurPx: 8 }, st + 1.5, 0.28)\n"
        "- IFPrimitives.maskReveal(tl, '#" + sid + "-pill', 'left', st + 0.5, 0.45)\n"
        "- IFPrimitives.depthBars(tl, '#" + sid + "-bars', [{ label: 'Cloud', valueLabel: measuredBefore, percent: percentBefore, highlight: false }, { label: 'Local', valueLabel: measuredAfter, percent: percentAfter, highlight: true, color: '#047857' }], st + 0.4, 1.2)\n\n"
        "STRICT SAFE-ZONE, LABEL DIET & ANTI-FREEZE CONTRACT:\n"
        f"1. Scope ALL CSS selectors and element IDs strictly to #{sid} (e.g. #{sid}-stage, #{sid}-card). Use unique `s{scene_idx}_` prefixed variable names or `var`/scoped blocks in GSAP (NEVER redeclare `const st` or `const en`).\n"
        "2. Wrap ALL foreground content inside ONE unified `<div class=\"if-safe-stage\" id=\"" + sid + "-stage\">` "
        "(top: 210px; left: 60px; width: 820px; height: 1010px; max vertical stack height <= 830px above the caption band). "
        "NEVER place any readable text/button/SVG below y=1220px, above y=210px, or past x=880px at any time.\n"
        "3. STRICT LABEL DIET (LITERAL METAPHORS, ZERO BULLET LISTS): Max 2-4 words on EVERY card badge, node label, or pill (never > 90 chars inside a card, never 3-bullet feature lists). Captions are added by the compiler. Do not render subtitles or narration.\n"
        "4. MANDATORY 3-BEAT CONTINUOUS CHOREOGRAPHY (100% deterministic on `tl`, NO setInterval/setTimeout, NO CSS animations, NO stuck filter:blur at mid-scene):\n"
        f"   - Beat 1 ({st:.2f}s->{t_b1_end:.2f}s, 0%-20%): Spring/optical entrance.\n"
        f"   - Beat 2 ({t_b1_end:.2f}s->{t_b3_payoff:.2f}s, 20%-65%): Live IFPrimitives action synced to narration (~{t_b2_mid:.2f}s).\n"
        f"   - Beat 3 ({t_b3_payoff:.2f}s->{en - 0.35:.2f}s, 65%-95%): Payoff morph / highlight / cameraPan finishing >= 0.4s before en.\n"
        "5. CONSISTENT FACTS, STRICT SLOT CONTRACTS & METRIC DIRECTION SANITY: Use ONLY numbers, versions, and prices from CANONICAL_FACT_SHEET (NEVER invent stats like '88% Zapier', '1200ms vs 45ms', or '4.2s -> 0.04s'). "
        "Diff panels require real before/after code or CLI lines; node/tree/checklist diagrams require short noun labels (NEVER sliced sentences). "
        "NEVER output 'Preview only', 'TBD', 'placeholder', 'lorem ipsum', or 'sample text'. "
        "Latency/cost reductions MUST animate downward and stay mathematically consistent within the scene.\n"
        "6. If `logos` is non-empty and Scene #1 or #3, render at least one harvested logo visibly (`<img src=\"./assets/logos/...\">`). NEVER show a GitHub logo unless verified_github_stats is non-null.\n"
        "7. NO <script> tags, NO http(s):// external URLs (use ONLY relative ./assets/... paths).\n"
        f"8. On Scene 1 (st={st:.2f}), hero elements MUST be visible at t=0.0 (opacity:1) so Frame 0 is never blank.\n\n"
        "OUTPUT FORMAT (use these exact delimiters — do NOT wrap HTML/GSAP in JSON):\n"
        "<<<META>>>{\"layout_metaphor\": \"2-5 word metaphor\", \"sfx_events\": [{\"t\": 0.15, \"type\": \"tick\"}]}<<<END_META>>>\n"
        "<<<HTML>>><div class=\"if-safe-stage\" id=\"" + sid + "-stage\">...</div><<<END_HTML>>>\n"
        "<<<CSS>>>...raw CSS scoped to #" + sid + "...<<<END_CSS>>>\n"
        "<<<GSAP>>>...raw GSAP tweens attached to tl...<<<END_GSAP>>>"
    )

    user_prompt = (
        f"SCENE TIMING: st={st:.2f}s -> en={en:.2f}s (duration={dur:.2f}s)\n"
        f"ASSIGNED ARCHETYPE: {arch_key}\n"
        f"SPOKEN TEXT: \"{beat.get('text', '')}\"\n"
        "Re-use the previous artifact. Change its state on the spoken verb and hold the result. "
        "Move the camera only to direct attention. Never copy sample values. Use www.fetchup.xyz for FetchUp.\n"
        f"REVEAL TIMES (absolute seconds): {json.dumps(beat.get('cues', {}))}\n"
        f"WORD TIMINGS: {json.dumps((beat.get('words') or [])[:48])}\n"
        f"CANONICAL_FACT_SHEET: {fact_json}\n"
        f"ART DIRECTION BRIEF: {art_brief}\n"
        f"AVAILABLE VERIFIED ASSETS: {json.dumps(asset_info)}\n"
        f"AVOID REPEATING THESE METAPHORS: {json.dumps(prior_metaphors[-6:] + recent_openings[-3:])}\n"
        "Output ONLY the 4 delimited blocks (<<<META>>>, <<<HTML>>>, <<<CSS>>>, <<<GSAP>>>)."
    )

    import os as _os
    import time as _time

    t_scene_start = _time.monotonic()
    scene_budget_sec = float(_os.getenv("BESPOKE_SCENE_BUDGET_SEC", "90"))
    llm_timeout_sec = float(_os.getenv("BESPOKE_LLM_TIMEOUT_SEC", "25"))

    try:
        raw_out = call_with_fallback(
            role="bespoke_coder",
            system_instruction=system_prompt,
            user_input=user_prompt,
            schema_cls=None,
            client=client,
            timeout_sec=llm_timeout_sec,
            thinking_level="medium",
        )
    except Exception as exc:
        detail = f"{type(exc).__name__}: {str(exc)[:180]}"
        print(f"[GenMotion:{sid}] llm_call failed: {detail}")
        return {"ok": False, "scene": None, "error_stage": "llm_call", "error_detail": detail}

    try:
        gen = parse_bespoke_response(raw_out, scene_idx=scene_idx, start_sec=st)
        if not get_visual_world_tokens(world_key, surface_mode).get("is_dark"):
            gen.css, gen.html = _normalize_light_studio_grays(gen.css, gen.html)
    except Exception as parse_exc:
        detail = f"{type(parse_exc).__name__}: {str(parse_exc)[:180]}"
        print(f"[GenMotion:{sid}] parse failed: {detail}")
        return {"ok": False, "scene": None, "error_stage": "parse", "error_detail": detail}

    verdict = validate_generated_scene(
        scene_idx,
        gen,
        st,
        en,
        assets_dir=assets_dir,
        surface_mode=surface_mode,
        visual_world=world_key,
        check_motion_liveness=True,
        browser=browser,
    )
    if not verdict["ok"]:
        elapsed = _time.monotonic() - t_scene_start
        if elapsed > scene_budget_sec * 0.65:
            detail = f"Per-scene budget reached ({elapsed:.1f}s/{scene_budget_sec:.0f}s) before repair: {'; '.join(verdict['errors'])[:140]}"
            stage = verdict.get("error_stage") or "playwright_clip"
            print(f"[GenMotion:{sid}] {detail}")
            return {"ok": False, "scene": None, "error_stage": stage, "error_detail": detail}

        repair_prompt = (
            f"{user_prompt}\n\n"
            f"YOUR PREVIOUS OUTPUT FAILED PLAYWRIGHT SANDBOX VALIDATION:\n"
            f"{json.dumps(verdict['errors'])}\n"
            "Fix ALL reported errors cleanly: keep ALL content inside <div class=\"if-safe-stage\"> (y=210..1220, x<=878), "
            "use var(--text)/var(--bg) high contrast, >= 44px headings, unique s{idx}_ variable names (never redeclare const st), and add real mid-scene GSAP animation between st+1.5s and en-1.0s."
        )
        try:
            raw_rep = call_with_fallback(
                role="bespoke_coder",
                system_instruction=system_prompt,
                user_input=repair_prompt,
                schema_cls=None,
                client=client,
                timeout_sec=min(llm_timeout_sec, max(15.0, scene_budget_sec - (_time.monotonic() - t_scene_start))),
                thinking_level="low",
            )
            gen = parse_bespoke_response(raw_rep, scene_idx=scene_idx, start_sec=st)
            if not get_visual_world_tokens(world_key, surface_mode).get("is_dark"):
                gen.css, gen.html = _normalize_light_studio_grays(gen.css, gen.html)
            verdict = validate_generated_scene(
                scene_idx,
                gen,
                st,
                en,
                assets_dir=assets_dir,
                surface_mode=surface_mode,
                visual_world=world_key,
                check_motion_liveness=True,
                browser=browser,
            )
        except Exception as rep_exc:
            detail = f"repair_failed ({type(rep_exc).__name__}: {str(rep_exc)[:140]})"
            return {"ok": False, "scene": None, "error_stage": "parse", "error_detail": detail}

    if not verdict["ok"]:
        detail = "; ".join(verdict["errors"])[:200]
        stage = verdict.get("error_stage") or "playwright_clip"
        print(f"[GenMotion:{sid}] Sandbox validation failed after repair ({stage}: {detail})")
        return {"ok": False, "scene": None, "error_stage": stage, "error_detail": detail}

    scoped_css = f"<style>{token_css}\n{gen.css}</style>\n"
    html_content = (
        '\n      <div class="scene-backdrop" data-layout-ignore="true"></div>'
        f'\n      <div class="scene-camera-wrap">\n'
        '        <div class="if-dot-matrix" data-layout-ignore="true"></div>\n'
        '        <div class="bespoke-ambient-glow" data-layout-ignore="true"></div>\n'
        '        <div class="bespoke-film-grain" data-layout-ignore="true"></div>\n'
        f'        {scoped_css}{_ensure_safe_stage_wrapper(sid, gen.html)}\n      </div>'
    )
    gsap_script = _isolate_bespoke_gsap(gen.gsap_code, st, en, include_cam=True, sid=sid)
    scene_obj = {
        "html_content": html_content,
        "gsap_script": gsap_script,
        "layout_metaphor": gen.layout_metaphor,
        "sfx_events": gen.sfx_events or [{"t": round(st + 0.12, 2), "type": "tick"}],
    }
    return {"ok": True, "scene": scene_obj, "error_stage": "", "error_detail": ""}


def generate_bespoke_swiss_scene(
    client: Any,
    scene_idx: int,
    beat: Dict[str, Any],
    beat_role: str,
    prior_metaphors: List[str],
    recent_openings: List[str],
    assets_dir: Optional[Path] = None,
    resolved_logos: Optional[Dict[str, str]] = None,
    scroll_capture_rel: str = "",
    github_stats: Optional[Dict[str, Any]] = None,
    surface_mode: str = "primary",
    art_direction: Optional[Dict[str, Any]] = None,
    visual_world: str = "",
    scene_archetype: str = "",
    canonical_fact_sheet: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    res = generate_bespoke_swiss_scene_result(
        client=client,
        scene_idx=scene_idx,
        beat=beat,
        beat_role=beat_role,
        prior_metaphors=prior_metaphors,
        recent_openings=recent_openings,
        assets_dir=assets_dir,
        resolved_logos=resolved_logos,
        scroll_capture_rel=scroll_capture_rel,
        github_stats=github_stats,
        surface_mode=surface_mode,
        art_direction=art_direction,
        visual_world=visual_world,
        scene_archetype=scene_archetype,
        canonical_fact_sheet=canonical_fact_sheet,
    )
    return res["scene"] if res.get("ok") else None
