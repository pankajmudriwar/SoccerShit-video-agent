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
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageStat
from pydantic import BaseModel, Field

from engine.compile_hyperframes import compile_composition
from worker.llm_router import call_with_fallback


class GeneratedBespokeScene(BaseModel):
    layout_metaphor: str = Field(..., description="Short 2-5 word name of the bespoke visual metaphor")
    html: str = Field(..., description="Bespoke HTML scoped inside #sceneN")
    css: str = Field(default="", description="Scoped CSS rules (always prefix with #sceneN)")
    gsap_code: str = Field(..., description="Deterministic GSAP timeline tweens attached to `tl` using `st`..`en`")
    sfx_events: List[Dict[str, Any]] = Field(default_factory=list, description="List of {t: float, type: tick|whoosh|marker|shatter|page_flip}")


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
    return errors


def validate_generated_scene(
    scene_idx: int,
    generated: GeneratedBespokeScene,
    start_sec: float,
    end_sec: float,
    assets_dir: Optional[Path] = None,
    surface_mode: str = "primary",
) -> Dict[str, Any]:
    """
    Validate a bespoke AI-coded scene in Playwright at 1080x1920 across 3 seek points:
      1. Zero JS errors
      2. Zero external network requests for images/scripts
      3. Zero horizontal/vertical overflow outside 1080x1920
      4. Zero overlapping text bounding boxes
      5. Non-blank Frame-0 variance (stddev >= 10.0) on Scene 1
    """
    static_errs = _static_safety_check(scene_idx, generated)
    if static_errs:
        return {"ok": False, "errors": static_errs, "warnings": []}

    sid = f"scene{scene_idx}"
    scoped_css = f"<style>{generated.css}</style>\n" if generated.css.strip() else ""
    full_html = (
        '<div class="scene-backdrop" data-layout-ignore="true"></div>'
        f'<div class="scene-camera-wrap">{scoped_css}{generated.html}</div>'
    )
    gsap_script = (
        f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", st, en, "drift_in");\n'
        + generated.gsap_code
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

        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.on("pageerror", lambda err: js_errors.append(str(err)[:160]))
            _ALLOWED_SHELL_PREFIXES = (
                "https://cdn.jsdelivr.net/npm/gsap",
                "https://fonts.googleapis.com",
                "https://fonts.gstatic.com",
            )
            page.on(
                "request",
                lambda req: ext_requests.append(req.url)
                if req.url.startswith(("http://", "https://"))
                and not req.url.startswith(_ALLOWED_SHELL_PREFIXES)
                and req.resource_type in ("image", "script", "media")
                else None,
            )
            page.goto(html_path.as_uri(), wait_until="domcontentloaded")
            page.wait_for_function('() => Boolean(window.__timelines && window.__timelines["main"])', timeout=15000)

            mid_t = round((start_sec + end_sec) / 2.0, 2)
            seek_pts = [round(start_sec + 0.15, 2), mid_t, round(max(start_sec + 0.2, end_sec - 0.25), 2)]

            for idx_t, t_val in enumerate(seek_pts):
                diag = page.evaluate(
                    """({ sid, t }) => {
                        window.__timelines["main"].seek(t, false);
                        const sc = document.getElementById(sid);
                        if (!sc) return { missing: true };
                        const overflow = Array.from(sc.querySelectorAll('*'))
                            .filter(el => !String(el.className || '').includes('scene-backdrop'))
                            .map(el => {
                                const r = el.getBoundingClientRect();
                                return { id: el.id || el.tagName, l: r.left, r: r.right, t: r.top, b: r.bottom };
                            })
                            .filter(x => (x.r - x.l > 2 && x.b - x.t > 2) && (x.l < -4 || x.r > 1084 || x.b > 1924));

                        // Check overlapping sibling leaf text nodes (>15% intersection area; ignore hidden/parent-child/decorative)
                        const textRects = [];
                        const walker = document.createTreeWalker(sc, NodeFilter.SHOW_TEXT);
                        let node;
                        while ((node = walker.nextNode())) {
                            if (!node.nodeValue || !node.nodeValue.trim()) continue;
                            const parent = node.parentElement;
                            if (!parent) continue;
                            if (parent.closest('[data-layout-ignore="true"], .scene-backdrop, [aria-hidden="true"]')) continue;
                            const stStyle = getComputedStyle(parent);
                            if (stStyle.visibility === 'hidden' || parseFloat(stStyle.opacity || '1') < 0.05) continue;
                            const range = document.createRange();
                            range.selectNodeContents(node);
                            const r = range.getBoundingClientRect();
                            if (r.width > 4 && r.height > 4) {
                                textRects.push({ txt: node.nodeValue.trim().slice(0, 24), parent, l: r.left, r: r.right, t: r.top, b: r.bottom, area: r.width * r.height });
                            }
                        }
                        const overlaps = [];
                        for (let i = 0; i < textRects.length; i++) {
                            for (let j = i + 1; j < textRects.length; j++) {
                                const a = textRects[i], b = textRects[j];
                                if (a.parent === b.parent || a.parent.contains(b.parent) || b.parent.contains(a.parent)) continue;
                                const xOv = Math.min(a.r, b.r) - Math.max(a.l, b.l);
                                const yOv = Math.min(a.b, b.b) - Math.max(a.t, b.t);
                                if (xOv > 6 && yOv > 6) {
                                    const ovArea = xOv * yOv;
                                    const minArea = Math.min(a.area, b.area);
                                    if (minArea > 0 && (ovArea / minArea) > 0.15) {
                                        overlaps.push(`${a.txt} <-> ${b.txt}`);
                                    }
                                }
                            }
                        }
                        return { missing: false, overflow: overflow.slice(0, 3), overlaps: overlaps.slice(0, 3) };
                    }""",
                    {"sid": sid, "t": t_val},
                )
                if diag.get("missing"):
                    errors.append(f"Missing #{sid} at t={t_val}")
                if diag.get("overflow"):
                    errors.append(f"Viewport overflow at t={t_val}: {diag['overflow']}")
                if diag.get("overlaps"):
                    errors.append(f"Overlapping text nodes at t={t_val}: {diag['overlaps']}")

                if scene_idx == 1 and idx_t == 0:
                    png_b = page.screenshot(type="png")
                    with Image.open(io.BytesIO(png_b)) as im:
                        std_max = max(ImageStat.Stat(im.convert("RGB")).stddev)
                        if std_max < 10.0:
                            errors.append(f"Frame-0 blank/low-contrast (stddev={std_max:.1f} < 10.0)")

            browser.close()

        if js_errors:
            errors.append(f"JS runtime errors: {js_errors[:3]}")
        if ext_requests:
            errors.append(f"External asset requests blocked: {ext_requests[:3]}")

        return {"ok": len(errors) == 0, "errors": errors, "warnings": []}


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
) -> Optional[Dict[str, Any]]:
    """
    Generate & validate a bespoke AI-coded HTML/CSS/GSAP scene using Gemini 4 `motion_coder`.
    Runs 1 self-healing repair pass if Playwright sandbox validation catches any defect.
    """
    sid = f"scene{scene_idx}"
    st = float(beat["start"])
    en = float(beat["end"])
    is_dark = (surface_mode == "contrast_slate")
    bg_desc = "#0B0D12 dark obsidian canvas with #FFFFFF / #CBD5E1 typography" if is_dark else "#F5F5F7 matte off-white canvas with #111114 / #6B7280 typography"

    asset_info = {
        "logos": resolved_logos or {},
        "scroll_capture": scroll_capture_rel,
        "verified_github_stats": github_stats if (github_stats and int(github_stats.get("stars_count") or 0) > 0) else None,
    }

    system_prompt = (
        "You are an elite After Effects + GSAP Motion Designer creating bespoke 1080x1920 YouTube Shorts scenes.\n"
        f"Build a completely unique visual metaphor for Scene #{scene_idx} (ID: #{sid}, Role: {beat_role}).\n"
        f"Canvas: {bg_desc}. Use layered ambient shadows, optical HFMotion.blurReveal(tl, sel, t, {{blur: 6, y: 18, sceneStart: st}}), "
        "and typography integrated directly into the visual (mixed-weight gray + ultra-bold black/white, inverted highlight pills, animated marker sweeps).\n"
        "STRICT CONTRACT:\n"
        f"1. Scope ALL CSS selectors and element IDs strictly to #{sid} (e.g. #{sid}-card, #{sid}-word-0).\n"
        "2. NO <script> tags, NO http(s):// external URLs (use ONLY provided relative ./assets/... paths), NO setInterval/setTimeout/requestAnimationFrame.\n"
        "3. Attach ALL animations to GSAP timeline `tl` using exact numeric timestamps between `st` and `en`.\n"
        "4. NO repetitive top eyebrow pills and NO separate bottom subtitle bar.\n"
        "5. NEVER invent fake metrics or GitHub stars; NEVER show a GitHub logo unless verified_github_stats is non-null.\n"
        f"6. On Scene 1 (st={st:.2f}), hero elements MUST be visible at t=0.0 (opacity:1) so Frame 0 is never blank."
    )

    user_prompt = (
        f"SCENE TIMING: st={st:.2f}s -> en={en:.2f}s (duration={en - st:.2f}s)\n"
        f"SPOKEN TEXT: \"{beat.get('text', '')}\"\n"
        f"WORD TIMINGS: {json.dumps((beat.get('words') or [])[:20])}\n"
        f"AVAILABLE VERIFIED ASSETS: {json.dumps(asset_info)}\n"
        f"AVOID REPEATING THESE METAPHORS: {json.dumps(prior_metaphors[-6:] + recent_openings[-3:])}\n"
        "Return strict JSON matching GeneratedBespokeScene."
    )

    try:
        gen: GeneratedBespokeScene = call_with_fallback(
            role="motion_coder",
            system_instruction=system_prompt,
            user_input=user_prompt,
            schema_cls=GeneratedBespokeScene,
            client=client,
        )
        verdict = validate_generated_scene(scene_idx, gen, st, en, assets_dir=assets_dir, surface_mode=surface_mode)
        if not verdict["ok"]:
            repair_prompt = (
                f"{user_prompt}\n\n"
                f"YOUR PREVIOUS OUTPUT FAILED PLAYWRIGHT SANDBOX VALIDATION:\n"
                f"{json.dumps(verdict['errors'])}\n"
                "Fix ALL reported layout/overlap/JS errors cleanly while keeping the scene bespoke."
            )
            gen = call_with_fallback(
                role="motion_coder",
                system_instruction=system_prompt,
                user_input=repair_prompt,
                schema_cls=GeneratedBespokeScene,
                client=client,
            )
            verdict = validate_generated_scene(scene_idx, gen, st, en, assets_dir=assets_dir, surface_mode=surface_mode)

        if not verdict["ok"]:
            print(f"[GenMotion:{sid}] Sandbox validation failed after repair ({verdict['errors']}); using hardened Swiss fallback.")
            return None

        scoped_css = f"<style>{gen.css}</style>\n" if gen.css.strip() else ""
        html_content = (
            '\n      <div class="scene-backdrop" data-layout-ignore="true"></div>'
            f'\n      <div class="scene-camera-wrap">\n        {scoped_css}{gen.html}\n      </div>'
        )
        gsap_script = (
            f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", st, en, "drift_in");\n'
            + gen.gsap_code
        )
        return {
            "html_content": html_content,
            "gsap_script": gsap_script,
            "layout_metaphor": gen.layout_metaphor,
            "sfx_events": gen.sfx_events or [{"t": round(st + 0.12, 2), "type": "tick"}],
        }
    except Exception as exc:
        print(f"[GenMotion:{sid}] Bespoke coder skipped ({type(exc).__name__}: {str(exc)[:120]}); using hardened Swiss fallback.")
        return None
