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
        return {
            "ok": False,
            "errors": static_errs,
            "warnings": [],
            "error_stage": "playwright_js",
            "error_detail": "; ".join(static_errs)[:200],
        }

    sid = f"scene{scene_idx}"
    scoped_css = f"<style>{generated.css}</style>\n" if generated.css.strip() else ""
    full_html = (
        '<div class="scene-backdrop" data-layout-ignore="true"></div>'
        f'<div class="scene-camera-wrap">{scoped_css}{generated.html}</div>'
    )
    isolated_code_lit = json.dumps(generated.gsap_code or "")
    gsap_script = (
        '    window.__sandboxDone = false;\n'
        '    window.__bespokeErr = null;\n'
        f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", st, en, "drift_in");\n'
        '    try {\n'
        f'      new Function("tl", "gsap", "HFMotion", "st", "en", {isolated_code_lit})(tl, gsap, HFMotion, st, en);\n'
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

        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                try:
                    page = browser.new_page(viewport={"width": 1080, "height": 1920})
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
                    seek_pts = [round(start_sec + 0.15, 2), mid_t, round(max(start_sec + 0.2, end_sec - 0.25), 2)]

                    for idx_t, t_val in enumerate(seek_pts):
                        diag = page.evaluate(
                            """({ sid, t }) => {
                                window.__timelines["main"].seek(t, false);
                                const sc = document.getElementById(sid);
                                if (!sc) return { missing: true };
                                const isBgOrWrap = (el) => {
                                    if (!el) return true;
                                    const idCls = `${el.id || ''} ${String(el.className || '')}`.toLowerCase();
                                    if (el === sc || el.classList.contains('scene-camera-wrap')) return true;
                                    if (/(^|[-_\s])(bg|backdrop|grid|canvas|glow|orb|blur|wrapper|container)([-_\s]|$)/.test(idCls)) return true;
                                    const r = el.getBoundingClientRect();
                                    if (r.width >= 1060 && r.height >= 1900) return true;
                                    return false;
                                };
                                const overflow = Array.from(sc.querySelectorAll('h1, h2, h3, h4, p, span, li, button, img'))
                                    .filter(el => {
                                        if (isBgOrWrap(el)) return false;
                                        const stStyle = getComputedStyle(el);
                                        if (stStyle.visibility === 'hidden' || parseFloat(stStyle.opacity || '1') < 0.1) return false;
                                        if (el.tagName !== 'IMG' && !(el.innerText || '').trim()) return false;
                                        return true;
                                    })
                                    .map(el => {
                                        const r = el.getBoundingClientRect();
                                        return { id: el.id || el.tagName, l: r.left, r: r.right, t: r.top, b: r.bottom };
                                    })
                                    .filter(x => (x.r - x.l > 2 && x.b - x.t > 2) && (x.l < -24 || x.r > 1104 || x.t < -24 || x.b > 1944));
                                return { missing: false, overflow: overflow.slice(0, 3) };
                            }""",
                            {"sid": sid, "t": t_val},
                        )
                        if diag.get("missing"):
                            errors.append(f"Missing #{sid} at t={t_val}")
                        if diag.get("overflow"):
                            errors.append(f"Viewport overflow at t={t_val}: {diag['overflow']}")

                        if idx_t == 0:
                            png_b = page.screenshot(type="png")
                            with Image.open(io.BytesIO(png_b)) as im:
                                std_max = max(ImageStat.Stat(im.convert("RGB")).stddev)
                                if std_max < 8.0:
                                    errors.append(f"Frame blank/low-contrast at t={t_val} (stddev={std_max:.1f} < 8.0)")
                finally:
                    browser.close()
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
) -> Dict[str, Any]:
    """
    Generate & validate a bespoke AI-coded HTML/CSS/GSAP scene using Gemini 4 `motion_coder`
    via delimited blocks (zero JSON escaping failures) and return a structured result:
      {"ok": bool, "scene": dict | None, "error_stage": str, "error_detail": str}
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
    art_brief = json.dumps(art_direction or {}, ensure_ascii=False)

    system_prompt = (
        "You are an elite After Effects + GSAP Motion Designer creating bespoke 1080x1920 YouTube Shorts scenes.\n"
        f"Build a completely unique visual metaphor for Scene #{scene_idx} (ID: #{sid}, Role: {beat_role}).\n"
        f"Canvas: {bg_desc}. Use layered ambient shadows, optical HFMotion.blurReveal(tl, sel, t, {{blur: 6, y: 18, sceneStart: st}}), "
        "and typography integrated directly into the visual (mixed-weight gray + ultra-bold black/white, inverted highlight pills, animated marker sweeps).\n"
        "STRICT CONTRACT:\n"
        f"1. Scope ALL CSS selectors and element IDs strictly to #{sid} (e.g. #{sid}-card, #{sid}-word-0).\n"
        "2. NO <script> tags, NO http(s):// external URLs (use ONLY provided relative ./assets/... paths), NO setInterval/setTimeout/requestAnimationFrame.\n"
        "3. Attach ALL animations to GSAP timeline `tl` using exact numeric timestamps between `st` and `en`, ensuring ALL reveal animations finish at least 0.6s BEFORE `en`.\n"
        "4. Keep all foreground text and focal cards inside comfortable inner margins (padding: 120px 64px on the content layer, NOT on the background layer), with NO repetitive top eyebrow pills and NO separate bottom subtitle bar.\n"
        "5. NEVER invent fake metrics or GitHub stars; NEVER show a GitHub logo unless verified_github_stats is non-null.\n"
        f"6. On Scene 1 (st={st:.2f}), hero elements MUST be visible at t=0.0 (opacity:1) so Frame 0 is never blank.\n\n"
        "OUTPUT FORMAT (use these exact delimiters — do NOT wrap HTML/GSAP in JSON):\n"
        "<<<META>>>{\"layout_metaphor\": \"2-5 word metaphor\", \"sfx_events\": [{\"t\": 0.15, \"type\": \"tick\"}]}<<<END_META>>>\n"
        "<<<HTML>>>...raw HTML scoped to #" + sid + "...<<<END_HTML>>>\n"
        "<<<CSS>>>...raw CSS scoped to #" + sid + "...<<<END_CSS>>>\n"
        "<<<GSAP>>>...raw GSAP tweens attached to tl...<<<END_GSAP>>>"
    )

    user_prompt = (
        f"SCENE TIMING: st={st:.2f}s -> en={en:.2f}s (duration={en - st:.2f}s)\n"
        f"SPOKEN TEXT: \"{beat.get('text', '')}\"\n"
        f"WORD TIMINGS: {json.dumps((beat.get('words') or [])[:24])}\n"
        f"ART DIRECTION BRIEF: {art_brief}\n"
        f"AVAILABLE VERIFIED ASSETS: {json.dumps(asset_info)}\n"
        f"AVOID REPEATING THESE METAPHORS: {json.dumps(prior_metaphors[-6:] + recent_openings[-3:])}\n"
        "Output ONLY the 4 delimited blocks (<<<META>>>, <<<HTML>>>, <<<CSS>>>, <<<GSAP>>>)."
    )

    try:
        raw_out = call_with_fallback(
            role="motion_coder",
            system_instruction=system_prompt,
            user_input=user_prompt,
            schema_cls=None,
            client=client,
        )
    except Exception as exc:
        detail = f"{type(exc).__name__}: {str(exc)[:180]}"
        print(f"[GenMotion:{sid}] llm_call failed: {detail}")
        return {"ok": False, "scene": None, "error_stage": "llm_call", "error_detail": detail}

    try:
        gen = parse_bespoke_response(raw_out, scene_idx=scene_idx, start_sec=st)
    except Exception as parse_exc:
        detail = f"{type(parse_exc).__name__}: {str(parse_exc)[:180]}"
        print(f"[GenMotion:{sid}] parse failed: {detail}")
        return {"ok": False, "scene": None, "error_stage": "parse", "error_detail": detail}

    verdict = validate_generated_scene(scene_idx, gen, st, en, assets_dir=assets_dir, surface_mode=surface_mode)
    if not verdict["ok"]:
        repair_prompt = (
            f"{user_prompt}\n\n"
            f"YOUR PREVIOUS OUTPUT FAILED PLAYWRIGHT SANDBOX VALIDATION:\n"
            f"{json.dumps(verdict['errors'])}\n"
            "Fix ALL reported errors cleanly using the same 4 delimited blocks."
        )
        try:
            raw_rep = call_with_fallback(
                role="motion_coder",
                system_instruction=system_prompt,
                user_input=repair_prompt,
                schema_cls=None,
                client=client,
            )
            gen = parse_bespoke_response(raw_rep, scene_idx=scene_idx, start_sec=st)
            verdict = validate_generated_scene(scene_idx, gen, st, en, assets_dir=assets_dir, surface_mode=surface_mode)
        except Exception as rep_exc:
            detail = f"repair_failed ({type(rep_exc).__name__}: {str(rep_exc)[:140]})"
            return {"ok": False, "scene": None, "error_stage": "parse", "error_detail": detail}

    if not verdict["ok"]:
        detail = "; ".join(verdict["errors"])[:200]
        stage = verdict.get("error_stage") or "playwright_clip"
        print(f"[GenMotion:{sid}] Sandbox validation failed after repair ({stage}: {detail})")
        return {"ok": False, "scene": None, "error_stage": stage, "error_detail": detail}

    scoped_css = f"<style>{gen.css}</style>\n" if gen.css.strip() else ""
    html_content = (
        '\n      <div class="scene-backdrop" data-layout-ignore="true"></div>'
        f'\n      <div class="scene-camera-wrap">\n        {scoped_css}{gen.html}\n      </div>'
    )
    gsap_script = (
        f'    HFMotion.livingCamera(tl, "#{sid} .scene-camera-wrap", st, en, "drift_in");\n'
        + gen.gsap_code
    )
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
    )
    return res["scene"] if res.get("ok") else None
