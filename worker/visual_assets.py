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
        "steps": 6,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:320]}")
    return _decode_cf_response_image(resp)


def generate_single_scene_image(
    prompt: str,
    out_path: Path,
    theme_id: str = "obsidian_kinetic",
    max_retries_per_model: int = 2,
    reuse_existing: bool = True,
    script_context: str = "",
) -> Dict[str, Any]:
    """Generate one bespoke 1080x1920 image via Cloudflare FLUX.2 Klein 4B -> FLUX.1 Schnell cascade."""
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

    account_id, api_token = _get_cf_credentials()
    styled_prompt = build_styled_image_prompt(prompt, theme_id, script_context=script_context)
    errors: List[str] = []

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
                if attempt < max_retries_per_model:
                    time.sleep(1.5 * (2 ** attempt))

    raise RuntimeError(
        f"All Cloudflare image models failed for prompt '{prompt[:80]}...': {' | '.join(errors[-4:])}"
    )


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
        prompt_a = sc.get("visual_prompt") or sc.get("visual_concept") or sc.get("spoken_text") or sc.get("headline", "")
        fname_a = sc.get("image_filename") or f"scene_{idx}.jpg"
        jobs.append((sid, "primary", assets_dir / fname_a, prompt_a))

        prompt_b = sc.get("visual_prompt_b")
        if prompt_b and sc.get("image_filename_b"):
            jobs.append((sid, "secondary", assets_dir / str(sc["image_filename_b"]), str(prompt_b)))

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
