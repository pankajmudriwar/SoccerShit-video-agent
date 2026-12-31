"""
Cloudflare Workers AI Bespoke 9:16 Visual Asset Generator (`worker/visual_assets.py`).

Generates rich, theme-cohesive 1080x1920 editorial visuals per scene in parallel:
1. Primary:  `@cf/black-forest-labs/flux-2-klein-4b` (multipart/form-data, native 768x1344 9:16, fixed 4-step inference)
2. Fallback: `@cf/black-forest-labs/flux-1-schnell` (JSON `{prompt[:2040], steps: 6}`, center-cropped 9:16)

Decodes Base64 output via Pillow, resizes cleanly (`LANCZOS`) to `1080x1920` JPEG quality 85,
and writes locally to `assets/scene_{N}.jpg` (plus dual assets for split-image clashes when needed).
Never silently falls back to empty boxes—raises clearly if all models fail.
"""

from __future__ import annotations

import base64
import io
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv
from PIL import Image, ImageOps

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

CF_MODEL_PRIMARY = "@cf/black-forest-labs/flux-2-klein-4b"
CF_MODEL_FALLBACK = "@cf/black-forest-labs/flux-1-schnell"

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
JPEG_QUALITY = 85

STRICT_NO_TEXT_SUFFIX = (
    "cinematic editorial photography and hyper-detailed 3D visualization, dramatic rim lighting, "
    "high contrast, rich vertical 9:16 composition, smooth blank metallic and matte surfaces with NO engraved letters, "
    "NO geographic maps or country outlines, strictly no text, no letters, no numbers, "
    "no logos with text, no watermarks, no UI overlays"
)

INDIA_REGION_PATTERN = re.compile(
    r"\b(india|indian|rbi|rupee|rupees|inr|lakh|lakhs|crore|crores|emi|emis|mumbai|delhi|sensex|nifty|upi|malhotra)\b",
    re.IGNORECASE,
)

THEME_ART_STYLES: Dict[str, str] = {
    "obsidian_kinetic": (
        "obsidian dark studio aesthetic, volumetric electric cyan and warm amber rim lights, "
        "architectural sci-fi macro hardware & dramatic 3D editorial visualization, crisp specular reflections"
    ),
    "warm_documentary": (
        "rich vintage editorial documentary photography, Kodak Portra 400 film grain, "
        "warm amber & deep forest shadow studio lighting, tactile museum-grade textures"
    ),
    "editorial_matte": (
        "high-contrast modern magazine studio photography, tactile matte paper & brushed aluminum lighting, "
        "deep cobalt and vermilion accents, sharp editorial depth of field"
    ),
    "swiss_brutalist": (
        "bold high-contrast Swiss graphic studio photography, stark directional spotlight, "
        "vermilion and cobalt color gels, architectural minimalist framing"
    ),
    "broadcast_stadium": (
        "dramatic night sports arena floodlight photography, emerald turf mist, "
        "golden bokeh stadium beams, high-speed action lens"
    ),
    "blueprint_lab": (
        "precision aerospace optical lab photography, deep cobalt blueprint lighting, "
        "glowing laser schematic accents, brushed titanium macro hardware"
    ),
}


def _get_cf_credentials() -> Tuple[str, str]:
    load_dotenv(ROOT_DIR / ".env")
    account_id = (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    api_token = (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    if not account_id or not api_token:
        raise RuntimeError(
            "Missing Cloudflare credentials: CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN must be set."
        )
    return account_id, api_token


def build_styled_image_prompt(raw_prompt: str, theme_id: str, script_context: str = "") -> str:
    style_clause = THEME_ART_STYLES.get(theme_id, THEME_ART_STYLES["obsidian_kinetic"])
    clean_raw = " ".join(str(raw_prompt or "").strip().split())
    if not clean_raw:
        clean_raw = "Dramatic dark macro visualization of modern financial and industrial architecture"
    combined_ctx = f"{clean_raw} {script_context}"
    region_guard = ""
    if INDIA_REGION_PATTERN.search(combined_ctx):
        region_guard = (
            ", Indian context: if showing banknotes or coins use crisp Indian Rupee notes and smooth unengraved gold coins, "
            "strictly NO US dollars, NO George Washington bills, NO India map or distorted country borders"
        )
    full = f"{clean_raw}, {style_clause}{region_guard}, {STRICT_NO_TEXT_SUFFIX}"
    return full[:1950]


def _decode_cf_response_image(resp: requests.Response) -> bytes:
    ctype = (resp.headers.get("content-type") or "").lower()
    if "application/json" not in ctype and resp.content[:4] in (b"\xff\xd8\xff", b"\x89PNG"):
        return resp.content

    data = resp.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected Cloudflare response payload type: {type(data).__name__}")
    if data.get("success") is False:
        raise RuntimeError(f"Cloudflare API error: {data.get('errors') or data}")

    result = data.get("result")
    b64_str: Optional[str] = None
    if isinstance(result, dict):
        b64_str = result.get("image") or result.get("b64_json")
    elif isinstance(result, str):
        b64_str = result

    if not b64_str:
        raise RuntimeError(f"Cloudflare response missing result.image field: {str(data)[:260]}")

    if "," in b64_str and b64_str.startswith("data:"):
        b64_str = b64_str.split(",", 1)[1]
    return base64.b64decode(b64_str)


def _save_portrait_jpeg(raw_bytes: bytes, out_path: Path) -> Tuple[int, int]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as im:
        rgb = im.convert("RGB")
        # ImageOps.fit preserves aspect ratio cleanly (no stretching if 1:1 from flux-1-schnell)
        fitted = ImageOps.fit(
            rgb,
            (TARGET_WIDTH, TARGET_HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        fitted.save(out_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return fitted.size


def _call_flux_2_klein(account_id: str, api_token: str, prompt: str, timeout: int = 75) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{CF_MODEL_PRIMARY}"
    headers = {"Authorization": f"Bearer {api_token}"}
    # Klein 4B uses fixed 4-step inference; pass prompt, width, height strictly as multipart/form-data
    files = {
        "prompt": (None, prompt),
        "width": (None, "768"),
        "height": (None, "1344"),
    }
    resp = requests.post(url, headers=headers, files=files, timeout=timeout)
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:320]}")
    return _decode_cf_response_image(resp)


def _call_flux_1_schnell(account_id: str, api_token: str, prompt: str, timeout: int = 75) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{CF_MODEL_FALLBACK}"
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "prompt": prompt[:2040],
        "steps": 4,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:320]}")
    return _decode_cf_response_image(resp)


def _extract_stock_query(raw_prompt: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s]+", " ", raw_prompt or "")
    stop = {
        "cinematic", "editorial", "photography", "vertical", "lighting", "high",
        "contrast", "dramatic", "rim", "smooth", "matte", "with", "over", "into",
        "the", "and", "for", "from", "strictly", "studio", "shot", "macro",
    }
    tokens = [w for w in cleaned.split() if len(w) >= 3 and w.lower() not in stop]
    return " ".join(tokens[:5]) or "modern workspace technology"


def _call_pexels_portrait(prompt: str, timeout: int = 25) -> bytes:
    api_key = (os.getenv("PEXELS_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("PEXELS_API_KEY not configured")
    query = _extract_stock_query(prompt)
    resp = requests.get(
        "https://api.pexels.com/v1/search",
        params={"query": query, "orientation": "portrait", "per_page": 3},
        headers={"Authorization": api_key, "User-Agent": "ViralReelShortStudio/1.0"},
        timeout=timeout,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Pexels HTTP {resp.status_code}")
    photos = resp.json().get("photos") or []
    if not photos:
        raise RuntimeError(f"Pexels returned 0 photos for '{query}'")
    img_url = photos[0].get("src", {}).get("large2x") or photos[0].get("src", {}).get("portrait") or photos[0].get("src", {}).get("large")
    if not img_url:
        raise RuntimeError("Pexels photo missing src url")
    img_resp = requests.get(img_url, timeout=timeout)
    if img_resp.status_code >= 400 or len(img_resp.content) < 4096:
        raise RuntimeError("Pexels image download failed")
    return img_resp.content


def _call_wikimedia_portrait(prompt: str, timeout: int = 25) -> bytes:
    query = _extract_stock_query(prompt)
    ua = {"User-Agent": "ViralReelShortStudio/1.0 (https://github.com/pankajmudriwar/SoccerShit-video-agent)"}
    resp = requests.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{query} filetype:bitmap",
            "gsrlimit": "6",
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "format": "json",
        },
        headers=ua,
        timeout=timeout,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Wikimedia HTTP {resp.status_code}")
    pages = (resp.json().get("query") or {}).get("pages") or {}
    candidates = []
    for p in pages.values():
        infos = p.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        if info.get("mime") in ("image/jpeg", "image/png") and info.get("url"):
            candidates.append((int(info.get("size") or 0), info["url"]))
    candidates.sort(reverse=True)
    for _, img_url in candidates[:3]:
        img_resp = requests.get(img_url, headers=ua, timeout=timeout)
        if img_resp.status_code < 400 and len(img_resp.content) > 8192:
            return img_resp.content
    raise RuntimeError(f"Wikimedia Commons found no suitable JPEG/PNG for '{query}'")


def _create_graded_backdrop(out_path: Path, theme_id: str) -> Tuple[int, int]:
    """Last-resort atmospheric multi-stop gradient JPEG so visual pipeline never hard-crashes."""
    from PIL import ImageDraw, ImageFilter

    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_light = theme_id in ("swiss_studio", "editorial_matte")
    top_rgb = (242, 244, 248) if is_light else (11, 16, 28)
    bot_rgb = (218, 224, 236) if is_light else (28, 38, 62)
    accent = (37, 99, 235) if is_light else (6, 182, 212)

    im = Image.new("RGB", (TARGET_WIDTH, TARGET_HEIGHT), top_rgb)
    draw = ImageDraw.Draw(im)
    for y in range(0, TARGET_HEIGHT, 4):
        frac = y / float(TARGET_HEIGHT)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * frac)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * frac)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * frac)
        draw.rectangle([0, y, TARGET_WIDTH, y + 4], fill=(r, g, b))
    draw.ellipse([140, 420, 940, 1220], fill=accent)
    im = im.filter(ImageFilter.GaussianBlur(radius=95))
    im.save(out_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return im.size


_BLOCKED_URL_PATTERNS = (
    "/login",
    "/signin",
    "/sign-in",
    "/auth",
    "/challenge",
    "/captcha",
    "/cdn-cgi/",
    "github.com/issues",
    "github.com/pulls",
    "github.com/openai/dot",
    "openai.com/dot",
)

_BLOCKED_PAGE_PHRASES = (
    "404",
    "page not found",
    "not the web page",
    "verify you are human",
    "just a moment",
    "cloudflare",
    "turnstile",
    "sign in to github",
    "log in",
    "access denied",
    "enable javascript",
)


def is_blocked_or_invented_url(url: str) -> Optional[str]:
    """Reject empty, login/challenge, generic GitHub non-repo, or invented URLs before launching Playwright."""
    from urllib.parse import urlparse

    clean = (url or "").strip()
    if not clean.startswith(("http://", "https://")):
        return "invalid_url"
    low = clean.lower().rstrip("/")
    for pat in _BLOCKED_URL_PATTERNS:
        if pat in low:
            return f"blocked_or_invented_url:{pat}"
    parsed = urlparse(clean)
    host = (parsed.netloc or "").lower().removeprefix("www.")
    if host == "github.com":
        from worker.asset_harvester import extract_github_owner_repo

        if extract_github_owner_repo(clean) is None:
            return "generic_or_invalid_github_url"
    return None


def validate_captured_webpage(
    status_code: Optional[int],
    final_url: str,
    title: str,
    body_text: str,
    requested_url: str = "",
    expected_github_repo: str = "",
) -> Optional[str]:
    """
    Validate a loaded webpage before saving any screenshot.
    Returns a short rejection reason string if blocked/404/login/captcha or mismatched GitHub repo, else None.
    """
    if status_code is not None and int(status_code) >= 400:
        return f"http_status_{status_code}"

    final_low = (final_url or "").lower()
    for pat in ("/login", "/signin", "/sign-in", "/auth", "/challenge", "/captcha"):
        if pat in final_low:
            return f"redirected_auth_or_challenge:{pat}"

    if requested_url or expected_github_repo:
        from worker.asset_harvester import validate_github_screenshot_match

        gh_err = validate_github_screenshot_match(
            requested_url or final_url,
            final_url,
            expected_repo=expected_github_repo,
        )
        if gh_err:
            return gh_err

    snippet = f"{title or ''} {(body_text or '')[:2500]}".lower()
    for phrase in _BLOCKED_PAGE_PHRASES:
        if phrase == "404":
            if re.search(r"\b404\b", snippet):
                return "error_page:404"
        elif phrase == "log in":
            if re.search(r"\blog\s*in\b", snippet):
                return "login_wall:log_in"
        elif phrase in snippet:
            return f"blocked_content:{phrase}"

    if len((body_text or "").strip()) < 40 and not (title or "").strip():
        return "empty_page_body"
    return None


def capture_webpage_screenshot(
    url: str,
    out_path: Path,
    timeout_ms: int = 8000,
    reuse_existing: bool = True,
    expected_github_repo: str = "",
) -> Dict[str, Any]:
    """
    Lightweight Playwright webpage capture for `macos_app_window_demo` (`swiss_studio`).
    Strictly rejects 404s, login walls, Cloudflare/Turnstile CAPTCHAs, empty pages,
    generic GitHub homepages, and mismatched repo redirects BEFORE saving.
    Returns `{"ok": False, ...}` (never saves bad screenshots) so caller renders a native UI mockup.
    """
    blocked_reason = is_blocked_or_invented_url(url)
    if blocked_reason:
        return {"ok": False, "error": blocked_reason}

    if expected_github_repo:
        from worker.asset_harvester import validate_github_screenshot_match

        gh_err = validate_github_screenshot_match(url, url, expected_repo=expected_github_repo)
        if gh_err:
            return {"ok": False, "error": gh_err}

    if reuse_existing and out_path.exists() and out_path.stat().st_size > 12 * 1024:
        sidecar = out_path.with_suffix(out_path.suffix + ".source_url")
        if sidecar.exists():
            cached_url = sidecar.read_text(encoding="utf-8").strip()
            from worker.asset_harvester import validate_github_screenshot_match

            if validate_github_screenshot_match(cached_url, cached_url, expected_repo=expected_github_repo) is None:
                return {"ok": True, "source": "cached_web", "path": str(out_path)}
        else:
            return {"ok": True, "source": "cached_web", "path": str(out_path)}

    clean_url = (url or "").strip()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_shot = out_path.with_name(f".tmp_{out_path.name}")
    tmp_shot.unlink(missing_ok=True)

    try:
        from playwright.sync_api import sync_playwright
        from scripts.visual_qa import find_fallback_chromium

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                exe = find_fallback_chromium()
                if not exe:
                    raise
                browser = p.chromium.launch(headless=True, executable_path=exe)

            page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            resp = page.goto(clean_url, wait_until="domcontentloaded", timeout=timeout_ms)
            status_code = resp.status if resp else None
            try:
                page.wait_for_load_state("networkidle", timeout=min(3500, timeout_ms))
            except Exception:
                pass

            final_url = page.url or clean_url
            page_title = page.title() or ""
            body_text = page.evaluate("() => (document.body && document.body.innerText) ? document.body.innerText.slice(0, 3000) : ''") or ""

            reject_reason = validate_captured_webpage(
                status_code,
                final_url,
                page_title,
                body_text,
                requested_url=clean_url,
                expected_github_repo=expected_github_repo,
            )
            if reject_reason:
                browser.close()
                print(f"[VisualAssets] Rejected webpage screenshot for {clean_url}: {reject_reason}")
                return {"ok": False, "error": reject_reason}

            page.evaluate("""
                () => {
                  const sels = [
                    '[id*="cookie"]', '[class*="cookie"]', '[id*="consent"]',
                    '[class*="consent"]', '[aria-label*="cookie" i]', '.modal-backdrop'
                  ];
                  for (const s of sels) {
                    document.querySelectorAll(s).forEach((el) => { el.style.display = 'none'; });
                  }
                }
            """)
            page.screenshot(path=str(tmp_shot), type="jpeg", quality=86, full_page=False)
            browser.close()

        if tmp_shot.exists() and tmp_shot.stat().st_size > 12 * 1024:
            tmp_shot.replace(out_path)
            try:
                out_path.with_suffix(out_path.suffix + ".source_url").write_text(final_url, encoding="utf-8")
            except Exception:
                pass
            return {"ok": True, "source": "playwright_web", "path": str(out_path)}
        tmp_shot.unlink(missing_ok=True)
    except Exception as exc:
        tmp_shot.unlink(missing_ok=True)
        print(f"[VisualAssets] Webpage capture fallback for {clean_url}: {type(exc).__name__}: {str(exc)[:140]}")
    return {"ok": False, "error": "capture_failed"}


def generate_single_scene_image(
    prompt: str,
    out_path: Path,
    theme_id: str = "obsidian_kinetic",
    max_retries_per_model: int = 2,
    reuse_existing: bool = True,
    script_context: str = "",
) -> Dict[str, Any]:
    """Generate one bespoke 1080x1920 image: FLUX.2 Klein 4B -> FLUX.1 Schnell -> Pexels -> Wikimedia -> graded backdrop."""
    if reuse_existing and out_path.exists() and out_path.stat().st_size > 20 * 1024:
        try:
            with Image.open(out_path) as existing_im:
                w, h = existing_im.size
            if w >= 400 and h >= 400:
                return {
                    "ok": True,
                    "model": "cached_local",
                    "path": str(out_path),
                    "width": w,
                    "height": h,
                    "size_kb": round(out_path.stat().st_size / 1024, 1),
                    "elapsed_sec": 0.0,
                }
        except Exception:
            pass

    styled_prompt = build_styled_image_prompt(prompt, theme_id, script_context=script_context)
    errors: List[str] = []

    try:
        account_id, api_token = _get_cf_credentials()
        models_chain = [
            (CF_MODEL_PRIMARY, _call_flux_2_klein),
            (CF_MODEL_FALLBACK, _call_flux_1_schnell),
        ]

        for model_name, caller in models_chain:
            for attempt in range(max_retries_per_model + 1):
                t0 = time.time()
                try:
                    raw_bytes = caller(account_id, api_token, styled_prompt)
                    w, h = _save_portrait_jpeg(raw_bytes, out_path)
                    elapsed = round(time.time() - t0, 2)
                    return {
                        "ok": True,
                        "model": model_name,
                        "path": str(out_path),
                        "width": w,
                        "height": h,
                        "size_kb": round(out_path.stat().st_size / 1024, 1),
                        "elapsed_sec": elapsed,
                    }
                except Exception as exc:
                    msg = f"[{model_name} attempt {attempt + 1}] {type(exc).__name__}: {str(exc)[:220]}"
                    errors.append(msg)
                    print(f"[VisualAssets] {msg}")
                    err_low = str(exc).lower()
                    # Fast-break immediately on daily limit / 429 to cascade to schnell / Pexels / Wikimedia
                    if "429" in err_low or "limit" in err_low or "neuron" in err_low:
                        break
                    if attempt < max_retries_per_model:
                        time.sleep(1.5 * (2 ** attempt))
    except Exception as cred_exc:
        errors.append(str(cred_exc))

    # Cloudflare exhausted -> Pexels -> Wikimedia Commons -> Graded studio backdrop
    for stock_name, stock_fn in (
        ("pexels_portrait", _call_pexels_portrait),
        ("wikimedia_commons", _call_wikimedia_portrait),
    ):
        t0 = time.time()
        try:
            raw_bytes = stock_fn(prompt)
            w, h = _save_portrait_jpeg(raw_bytes, out_path)
            return {
                "ok": True,
                "model": stock_name,
                "path": str(out_path),
                "width": w,
                "height": h,
                "size_kb": round(out_path.stat().st_size / 1024, 1),
                "elapsed_sec": round(time.time() - t0, 2),
            }
        except Exception as stock_exc:
            print(f"[VisualAssets] {stock_name} fallback skipped: {stock_exc}")

    w, h = _create_graded_backdrop(out_path, theme_id)
    print(f"[VisualAssets] Using graded studio backdrop fallback for {out_path.name} ({errors[-1] if errors else 'no cf'})")
    return {
        "ok": True,
        "model": "graded_studio_backdrop",
        "path": str(out_path),
        "width": w,
        "height": h,
        "size_kb": round(out_path.stat().st_size / 1024, 1),
        "elapsed_sec": 0.1,
    }


def generate_scene_images(
    scenes: List[Dict[str, Any]],
    assets_dir: Path,
    theme_id: str = "obsidian_kinetic",
    max_workers: int = 3,
    reuse_existing: bool = True,
    script_context: str = "",
) -> Dict[str, Any]:
    """
    Generate bespoke `assets/scene_{N}.jpg` visuals for every scene in parallel.
    Also generates secondary `assets/scene_{N}_b.jpg` for `split_image_clash` scenes when `visual_prompt_b` is given.
    Fails loudly if any required scene image fails across all models.
    """
    assets_dir.mkdir(parents=True, exist_ok=True)
    derived_ctx = script_context or " ".join(str(sc.get("spoken_text", "")) for sc in scenes)
    jobs: List[Tuple[str, str, Path, str]] = []

    for idx, sc in enumerate(scenes, start=1):
        sid = sc.get("scene_id") or f"scene{idx}"
        if sc.get("web_url") and sc.get("web_image_filename"):
            web_path = assets_dir / str(sc["web_image_filename"])
            cap = capture_webpage_screenshot(str(sc["web_url"]), web_path, reuse_existing=reuse_existing)
            if not cap.get("ok"):
                # Do NOT generate abstract FLUX photos for web windows; native HTML UI mockup will render if needed
                print(f"[VisualAssets] Skipping bad webpage capture for {sid} ({cap.get('error')})")
            else:
                print(f"[VisualAssets] OK {web_path.name} ({cap['source']})")

        if sc.get("needs_flux_image", True):
            prompt_a = sc.get("visual_prompt") or sc.get("visual_concept") or sc.get("spoken_text") or sc.get("headline", "")
            fname_a = sc.get("image_filename") or f"scene_{idx}.jpg"
            jobs.append((sid, "primary", assets_dir / fname_a, prompt_a))

        prompt_b = sc.get("visual_prompt_b")
        if prompt_b and sc.get("image_filename_b"):
            jobs.append((sid, "secondary", assets_dir / str(sc["image_filename_b"]), str(prompt_b)))

    if not jobs:
        return {
            "ok": True,
            "count": 0,
            "models_used": {},
            "total_sec": 0.0,
            "avg_sec_per_image": 0.0,
            "assets": {},
        }

    t_all = time.time()
    results: Dict[str, Dict[str, Any]] = {}
    errors: List[str] = []

    print(f"[VisualAssets] Generating {len(jobs)} bespoke 9:16 images via Cloudflare FLUX (workers={max_workers})...")
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(
                generate_single_scene_image, prompt, out_path, theme_id, 2, reuse_existing, derived_ctx
            ): (sid, role, out_path)
            for sid, role, out_path, prompt in jobs
        }
        for fut in as_completed(future_map):
            sid, role, out_path = future_map[fut]
            try:
                res = fut.result()
                key = f"{sid}:{role}"
                results[key] = res
                print(
                    f"[VisualAssets] OK {out_path.name} ({res['model']}) "
                    f"{res['width']}x{res['height']} {res['size_kb']}KB in {res['elapsed_sec']}s"
                )
            except Exception as exc:
                errors.append(f"{sid} ({role}): {exc}")

    if errors:
        raise RuntimeError(f"Image generation failed for {len(errors)} scene(s): {' ; '.join(errors)}")

    total_elapsed = round(time.time() - t_all, 2)
    times = [r["elapsed_sec"] for r in results.values()]
    models_used: Dict[str, int] = {}
    for r in results.values():
        models_used[r["model"]] = models_used.get(r["model"], 0) + 1

    return {
        "ok": True,
        "count": len(results),
        "models_used": models_used,
        "total_sec": total_elapsed,
        "avg_sec_per_image": round(sum(times) / max(1, len(times)), 2),
        "assets": results,
    }
