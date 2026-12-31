"""
Real-Asset Harvester (`worker/asset_harvester.py`).

Resolves crisp local brand/tool/OS logos (`assets/logos/<slug>.(svg|png)`) and captures
tall scrolling product UI sheets (`assets/captures/<scene_id>.jpg`, up to 1280x2400) via
Playwright Chromium for smooth GSAP 30fps scrolling inside `live_media_plus_cascade`.
"""

from __future__ import annotations

import html
import io
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from PIL import Image, ImageStat

# Built-in crisp brand/OS SVG dictionary (saved locally as standalone .svg files)
BUILTIN_BRAND_SVGS: Dict[str, str] = {
    "github": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#111114"><path d="M12 .3a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6v-2c-3.3.7-4-1.6-4-1.6-.6-1.4-1.4-1.8-1.4-1.8-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.8 1.3 3.5 1 .1-.8.4-1.3.8-1.6-2.7-.3-5.5-1.3-5.5-5.9 0-1.3.5-2.4 1.2-3.2 0-.4-.5-1.6.2-3.2 0 0 1-.3 3.3 1.2a11.5 11.5 0 0 1 6 0C17.3 4.7 18.3 5 18.3 5c.7 1.6.2 2.9.1 3.2.8.8 1.2 1.9 1.2 3.2 0 4.6-2.8 5.6-5.5 5.9.4.4.8 1.1.8 2.2v3.3c0 .3.2.7.8.6A12 12 0 0 0 12 .3z"/></svg>',
    "openai": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#111114"><path d="M22.28 9.82a5.98 5.98 0 0 0-.52-4.91 6.05 6.05 0 0 0-6.51-2.9A6.07 6.07 0 0 0 4.98 4.18a5.98 5.98 0 0 0-4 2.9 6.05 6.05 0 0 0 .74 7.1 5.98 5.98 0 0 0 .51 4.91 6.05 6.05 0 0 0 6.51 2.9A5.98 5.98 0 0 0 13.26 24a6.06 6.06 0 0 0 5.77-4.21 5.99 5.99 0 0 0 4-2.9 6.06 6.06 0 0 0-.75-7.07zM13.26 22.43a4.48 4.48 0 0 1-2.88-1.04l.14-.08 4.78-2.76a.79.79 0 0 0 .39-.68v-6.74l2.02 1.17a.07.07 0 0 1 .04.05v5.58a4.5 4.5 0 0 1-4.49 4.5zm-9.66-4.13a4.47 4.47 0 0 1-.54-3.01l.14.08 4.78 2.76a.77.77 0 0 0 .78 0l5.84-3.37v2.33a.08.08 0 0 1-.03.06l-4.84 2.79a4.5 4.5 0 0 1-6.13-1.64zM2.34 7.9a4.49 4.49 0 0 1 2.37-1.97V11.6a.77.77 0 0 0 .39.68l5.81 3.35-2.02 1.17a.08.08 0 0 1-.07 0L4.04 14.01A4.5 4.5 0 0 1 2.34 7.9zm16.6 3.85L13.1 8.36l2.02-1.16a.08.08 0 0 1 .07 0l4.83 2.79a4.49 4.49 0 0 1-.68 8.1v-5.67a.79.79 0 0 0-.4-.67zm2.01-3.02-.14-.09-4.77-2.78a.78.78 0 0 0-.79 0L9.41 9.23V6.9a.07.07 0 0 1 .03-.06l4.83-2.79a4.5 4.5 0 0 1 6.68 4.66zM8.31 12.86l-2.02-1.16a.08.08 0 0 1-.04-.06V6.07a4.5 4.5 0 0 1 7.38-3.45l-.14.08L8.7 5.46a.79.79 0 0 0-.39.68zm1.1-2.37 2.6-1.5 2.6 1.5v3l-2.6 1.5-2.6-1.5z"/></svg>',
    "claude": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#D97757"><path d="M12 2.2l2.1 5.8 5.4-3.1-3.1 5.4 5.8 2.1-5.8 2.1 3.1 5.4-5.4-3.1L12 22.6l-2.1-5.8-5.4 3.1 3.1-5.4L1.8 12.4l5.8-2.1-3.1-5.4 5.4 3.1z"/></svg>',
    "notion": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#111114"><path d="M4.5 3.8l11.2-.8c1.4-.1 1.8.1 2.7.8l2.7 1.9c.4.3.6.5.6 1v12.8c0 .8-.3 1.3-1.3 1.4L7.7 21.7c-.8.1-1.3-.1-1.8-.6l-2.6-3.3c-.4-.5-.6-.9-.6-1.6V5.1c0-.7.3-1.2 1.8-1.3zm1.8 2.6v11.7c0 .5.2.8.8.8l11.6-.7c.6 0 .8-.4.8-.9V7.5L17 5.6l-10.7.8zm2.4 2.4h2.1l4.4 6.7V8.8h1.9v9.4h-2l-4.5-6.9v6.9H8.7V8.8z"/></svg>',
    "windows": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#0078D4"><path d="M2 5.2l9-1.3v7.5H2V5.2zm10-1.4L22 2.4v9H12V3.8zM2 12.6h9v7.5l-9-1.3v-6.2zm10 0h10v9l-10-1.4v-7.6z"/></svg>',
    "apple": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#111114"><path d="M16.4 12.6c0-2.4 2-3.6 2.1-3.7-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.7.9-.8 0-1.9-.9-3.1-.9-1.6 0-3.1 1-3.9 2.4-1.7 2.9-.4 7.3 1.2 9.6.8 1.1 1.7 2.4 3 2.3 1.2 0 1.7-.8 3.1-.8s1.8.8 3.1.8c1.3 0 2.1-1.2 2.9-2.3.9-1.3 1.3-2.6 1.3-2.7-.1 0-2.4-.9-2.4-3.6zM14 5.1c.7-.8 1.1-1.9 1-3.1-1 .1-2.2.7-2.9 1.5-.6.7-1.1 1.8-1 2.9 1.1.1 2.2-.5 2.9-1.3z"/></svg>',
    "mac": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#111114"><path d="M16.4 12.6c0-2.4 2-3.6 2.1-3.7-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.7.9-.8 0-1.9-.9-3.1-.9-1.6 0-3.1 1-3.9 2.4-1.7 2.9-.4 7.3 1.2 9.6.8 1.1 1.7 2.4 3 2.3 1.2 0 1.7-.8 3.1-.8s1.8.8 3.1.8c1.3 0 2.1-1.2 2.9-2.3.9-1.3 1.3-2.6 1.3-2.7-.1 0-2.4-.9-2.4-3.6zM14 5.1c.7-.8 1.1-1.9 1-3.1-1 .1-2.2.7-2.9 1.5-.6.7-1.1 1.8-1 2.9 1.1.1 2.2-.5 2.9-1.3z"/></svg>',
    "linux": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111114" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="4"/><path d="M7.5 10l3 2.5-3 2.5M12.5 15h4"/></svg>',
    "android": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#3DDC84"><path d="M17.6 9.48l1.84-3.18a.44.44 0 0 0-.16-.6.44.44 0 0 0-.6.16l-1.88 3.24A11.4 11.4 0 0 0 12 8c-1.72 0-3.34.39-4.8 1.1L5.32 5.86a.44.44 0 0 0-.6-.16.44.44 0 0 0-.16.6L6.4 9.48C3.3 11.25 1.28 14.44 1 18h22c-.28-3.56-2.3-6.75-5.4-8.52zM7 15.25a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5zm10 0a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5z"/></svg>',
    "ios": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111114" stroke-width="2"><rect x="6.5" y="2" width="11" height="20" rx="2.8"/><path d="M10.5 5.2h3M11.5 18.8h1" stroke-linecap="round"/></svg>',
    "docker": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#2496ED"><path d="M13.98 11.08h2.12v-2.1h-2.12v2.1zm-2.9 0h2.12v-2.1h-2.12v2.1zm-2.9 0h2.12v-2.1H8.18v2.1zm-2.9 0h2.12v-2.1H5.28v2.1zm5.8-2.9h2.12v-2.1h-2.12v2.1zm-2.9 0h2.12v-2.1H8.18v2.1zm5.8 0h2.12v-2.1h-2.12v2.1zm-2.9-2.9h2.12V3.18h-2.12v2.1zm11.2 5.67c-.48-.33-1.6-.45-2.46-.28-.1-.9-.6-1.68-1.5-2.32l-.52-.35-.35.52c-.45.68-.6 1.8-.32 2.66.12.36.32.7.58.97-.6.35-1.45.45-2.15.45H2.1l-.08.58c-.18 1.65.18 3.3 1.05 4.72 1.15 1.86 2.9 2.86 5.28 2.86 4.72 0 8.55-2.16 10.42-6.64.75.04 2.38.02 3.22-1.54.05-.1.36-.72.46-.98l-.45-.63z"/></svg>',
    "slack": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#E01E5A" d="M6 15a2 2 0 1 1-2-2h2v2zm1 0a2 2 0 1 1 4 0v5a2 2 0 1 1-4 0v-5z"/><path fill="#36C5F0" d="M9 6a2 2 0 1 1 2-2v2H9zm0 1a2 2 0 1 1 0 4H4a2 2 0 1 1 0-4h5z"/><path fill="#2EB67D" d="M18 9a2 2 0 1 1 2 2h-2V9zm-1 0a2 2 0 1 1-4 0V4a2 2 0 1 1 4 0v5z"/><path fill="#ECB22E" d="M15 18a2 2 0 1 1-2 2v-2h2zm0-1a2 2 0 1 1 0-4h5a2 2 0 1 1 0 4h-5z"/></svg>',
    "whatsapp": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#25D366"><path d="M12 2a10 10 0 0 0-8.65 15l-1.3 4.75 4.86-1.27A10 10 0 1 0 12 2zm5.2 14.1c-.22.62-1.28 1.18-1.78 1.25-.46.07-1.03.1-1.66-.1-.4-.13-.9-.3-1.55-.58-2.72-1.18-4.5-3.93-4.64-4.12-.14-.19-1.1-1.46-1.1-2.79s.7-1.98.95-2.25c.24-.27.54-.34.72-.34h.52c.17 0 .4-.06.62.47.22.54.76 1.86.83 2 .07.13.11.29.02.47-.1.18-.14.29-.27.45-.14.16-.29.36-.41.48-.14.14-.28.29-.12.56.16.27.72 1.18 1.54 1.91 1.06.95 1.95 1.24 2.22 1.38.27.14.43.11.59-.07.16-.18.68-.79.86-1.06.18-.27.36-.22.61-.13.25.09 1.58.74 1.85.88.27.14.45.2.52.31.06.12.06.68-.16 1.3z"/></svg>',
    "postgres": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#336791"><path d="M12 2C7 2 3.5 5.2 3.5 9.8c0 3.7 2.2 6.5 4.8 7.5v3.5c0 .7.6 1.2 1.3 1.2h4.8c.7 0 1.3-.5 1.3-1.2v-3.5c2.6-1 4.8-3.8 4.8-7.5C20.5 5.2 17 2 12 2zm-2.5 8.5a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4zm5 0a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4z"/></svg>',
    "python": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#3776AB" d="M11.9 2C7.4 2 7.7 4 7.7 4v2.1h4.4v.7H5.9S3 6.5 3 10.9c0 4.4 2.5 4.2 2.5 4.2h1.5v-2s-.1-2.5 2.5-2.5h4.3s2.4 0 2.4-2.3V4.4S16.5 2 11.9 2zm-2.4 1.5a.8.8 0 1 1 0 1.6.8.8 0 0 1 0-1.6z"/><path fill="#FFD43B" d="M12.1 22c4.5 0 4.2-2 4.2-2v-2.1h-4.4v-.7h6.2s2.9.3 2.9-4.1c0-4.4-2.5-4.2-2.5-4.2H17v2s.1 2.5-2.5 2.5h-4.3s-2.4 0-2.4 2.3v3.9S7.5 22 12.1 22zm2.4-1.5a.8.8 0 1 1 0-1.6.8.8 0 0 1 0 1.6z"/></svg>',
    "n8n": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#EA4B71" stroke-width="2.2" stroke-linecap="round"><circle cx="5" cy="12" r="2.5" fill="#EA4B71"/><circle cx="12" cy="7" r="2.5" fill="#EA4B71"/><circle cx="12" cy="17" r="2.5" fill="#EA4B71"/><circle cx="19" cy="12" r="2.5" fill="#EA4B71"/><path d="M7.5 12h2l2-4.5M9.5 12l2 4.5M14.5 7l2.5 5M14.5 17l2.5-5"/></svg>',
    "ollama": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111114" stroke-width="2" stroke-linejoin="round"><path d="M7 10V5l2.5 2.5h5L17 5v5c1.5 1.4 2 3.3 2 5.5 0 3.2-2.8 5.5-7 5.5s-7-2.3-7-5.5c0-2.2.5-4.1 2-5.5z"/><circle cx="9.5" cy="13.5" r="1" fill="#111114"/><circle cx="14.5" cy="13.5" r="1" fill="#111114"/></svg>',
    "figma": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#F24E1E" d="M8.5 2h3.5v6.5H8.5a3.25 3.25 0 1 1 0-6.5z"/><path fill="#FF7262" d="M12 2h3.5a3.25 3.25 0 1 1 0 6.5H12V2z"/><path fill="#A259FF" d="M8.5 8.5H12V15H8.5a3.25 3.25 0 1 1 0-6.5z"/><path fill="#1ABCFE" d="M15.5 8.5a3.25 3.25 0 1 1 0 6.5 3.25 3.25 0 0 1 0-6.5z"/><path fill="#0ACF83" d="M8.5 15H12v3.25a3.25 3.25 0 1 1-3.5-3.25z"/></svg>',
    "chrome": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="#4285F4"/><path fill="#EA4335" d="M12 2a10 10 0 0 1 8.66 5H12a5 5 0 0 0-4.33 2.5L3.34 7A10 10 0 0 1 12 2z"/><path fill="#FBBC05" d="M20.66 7A10 10 0 0 1 12 22l4.33-7.5A5 5 0 0 0 12 7h8.66z"/><path fill="#34A853" d="M12 22A10 10 0 0 1 3.34 7l4.33 7.5A5 5 0 0 0 12 17v5z"/><circle cx="12" cy="12" r="4.2" fill="#FFFFFF"/><circle cx="12" cy="12" r="3.2" fill="#4285F4"/></svg>',
}

_DOMAIN_DEFAULTS = {
    "zapier": "zapier.com",
    "make": "make.com",
    "airtable": "airtable.com",
    "linear": "linear.app",
    "vercel": "vercel.com",
    "supabase": "supabase.com",
    "stripe": "stripe.com",
    "raycast": "raycast.com",
    "cursor": "cursor.com",
    "screenstudio": "screen.studio",
    "appflowy": "appflowy.io",
    "penpot": "penpot.app",
    "obsidian": "obsidian.md",
    "duckdb": "duckdb.org",
    "polars": "pola.rs",
    "sqlite": "sqlite.org",
    "clickhouse": "clickhouse.com",
    "bun": "bun.sh",
    "deno": "deno.com",
    "uv": "docs.astral.sh",
}


def slugify_brand(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "", (name or "").strip().lower())
    return s or "brand"


def _make_monogram_svg(name: str) -> str:
    clean = (name or "AI").strip()
    letters = "".join(w[0].upper() for w in re.split(r"[\s\-_]+", clean) if w)[:2] or clean[:2].upper()
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="18" fill="#111114"/>'
        f'<text x="32" y="41" text-anchor="middle" fill="#FFFFFF" font-family="Inter,Arial,sans-serif" '
        f'font-size="26" font-weight="800">{html.escape(letters)}</text></svg>'
    )


def harvest_logo(
    name: str,
    out_dir: Path,
    domain: str = "",
    github_repo: str = "",
) -> Dict[str, Any]:
    """
    Resolve a crisp local brand/tool/OS logo saved inside `out_dir/<slug>.(svg|png)`.
    Priority: built-in SVG -> Simple Icons CDN -> GitHub org avatar -> Google Favicon -> monogram SVG.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify_brand(name)

    for ext in ("svg", "png"):
        cached = out_dir / f"{slug}.{ext}"
        if cached.exists() and cached.stat().st_size > 80:
            return {
                "ok": True,
                "slug": slug,
                "path": str(cached),
                "rel_path": f"./assets/logos/{cached.name}",
                "source": "cache",
            }

    # Cross-job local logo cache (~/.cache/reelshort-logos)
    global_cache = Path(os.getenv("LOGO_CACHE_DIR", str(Path.home() / ".cache" / "reelshort-logos"))).expanduser()
    for ext in ("svg", "png"):
        g_cached = global_cache / f"{slug}.{ext}"
        if g_cached.exists() and g_cached.stat().st_size > 80:
            dest = out_dir / g_cached.name
            dest.write_bytes(g_cached.read_bytes())
            return {
                "ok": True,
                "slug": slug,
                "path": str(dest),
                "rel_path": f"./assets/logos/{dest.name}",
                "source": "global_cache",
            }

    def _save_global(src_path: Path) -> None:
        try:
            global_cache.mkdir(parents=True, exist_ok=True)
            (global_cache / src_path.name).write_bytes(src_path.read_bytes())
        except Exception:
            pass

    # a. Built-in inline crisp SVG dictionary
    if slug in BUILTIN_BRAND_SVGS:
        svg_path = out_dir / f"{slug}.svg"
        svg_path.write_text(BUILTIN_BRAND_SVGS[slug], encoding="utf-8")
        return {
            "ok": True,
            "slug": slug,
            "path": str(svg_path),
            "rel_path": f"./assets/logos/{svg_path.name}",
            "source": "builtin",
        }

    # b. Simple Icons CDN
    try:
        r = requests.get(f"https://cdn.simpleicons.org/{slug}", timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        if r.ok and "<svg" in r.text.lower() and len(r.content) > 100:
            svg_path = out_dir / f"{slug}.svg"
            svg_path.write_bytes(r.content)
            _save_global(svg_path)
            return {
                "ok": True,
                "slug": slug,
                "path": str(svg_path),
                "rel_path": f"./assets/logos/{svg_path.name}",
                "source": "simpleicons",
            }
    except Exception:
        pass

    # c. GitHub Org/Owner Avatar (ONLY when github_repo is explicitly provided)
    clean_repo = (github_repo or "").strip().replace("https://github.com/", "").strip("/")
    owner = clean_repo.split("/")[0] if "/" in clean_repo else ""
    if owner and re.fullmatch(r"[A-Za-z0-9\-]+", owner):
        try:
            r = requests.get(f"https://github.com/{owner}.png?size=256", timeout=5, headers={"User-Agent": "Mozilla/5.0"})
            if r.ok and len(r.content) > 1000:
                png_path = out_dir / f"{slug}.png"
                png_path.write_bytes(r.content)
                _save_global(png_path)
                return {
                    "ok": True,
                    "slug": slug,
                    "path": str(png_path),
                    "rel_path": f"./assets/logos/{png_path.name}",
                    "source": "github_avatar",
                }
        except Exception:
            pass

    # d1. Official site <link rel="icon"> / apple-touch-icon / og:image
    dom = (domain or _DOMAIN_DEFAULTS.get(slug, "")).strip().lower()
    dom = re.sub(r"^https?://", "", dom).split("/")[0]
    if dom and "." in dom:
        try:
            from urllib.parse import urljoin

            site_r = requests.get(f"https://{dom}/", timeout=5, headers={"User-Agent": "Mozilla/5.0"})
            if site_r.ok and site_r.text:
                icon_candidates: list[str] = []
                for pat in (
                    r'<link[^>]+rel=["\'][^"\']*apple-touch-icon[^"\']*["\'][^>]+href=["\']([^"\']+)["\']',
                    r'<link[^>]+rel=["\'][^"\']*icon[^"\']*["\'][^>]+href=["\']([^"\']+)["\']',
                    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                ):
                    for m in re.finditer(pat, site_r.text, flags=re.IGNORECASE):
                        icon_candidates.append(urljoin(f"https://{dom}/", m.group(1).strip()))
                for icon_url in icon_candidates[:4]:
                    ir = requests.get(icon_url, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
                    ct = (ir.headers.get("Content-Type") or "").lower()
                    if ir.ok and len(ir.content) > 400 and ("svg" in ct or "image/" in ct or icon_url.lower().endswith((".svg", ".png", ".jpg", ".webp"))):
                        ext = "svg" if ("svg" in ct or icon_url.lower().endswith(".svg")) else "png"
                        out_p = out_dir / f"{slug}.{ext}"
                        out_p.write_bytes(ir.content)
                        _save_global(out_p)
                        return {
                            "ok": True,
                            "slug": slug,
                            "path": str(out_p),
                            "rel_path": f"./assets/logos/{out_p.name}",
                            "source": "site_icon",
                        }
        except Exception:
            pass

    # d2. High-Res Google Favicon V2 Fallback
    if dom and "." in dom:
        try:
            r = requests.get(
                f"https://www.google.com/s2/favicons?domain={dom}&sz=256",
                timeout=5,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            if r.ok and len(r.content) > 500:
                png_path = out_dir / f"{slug}.png"
                png_path.write_bytes(r.content)
                _save_global(png_path)
                return {
                    "ok": True,
                    "slug": slug,
                    "path": str(png_path),
                    "rel_path": f"./assets/logos/{png_path.name}",
                    "source": "google_favicon",
                }
        except Exception:
            pass

    # e. Clean minimalist monogram medallion fallback
    svg_path = out_dir / f"{slug}.svg"
    svg_path.write_text(_make_monogram_svg(name), encoding="utf-8")
    return {
        "ok": True,
        "slug": slug,
        "path": str(svg_path),
        "rel_path": f"./assets/logos/{svg_path.name}",
        "source": "monogram",
    }


def _format_stars_compact(count: int) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}k"
    return str(count)


def fetch_github_repo_stats(repo_or_url: str) -> Optional[Dict[str, Any]]:
    """
    Fetch factual GitHub repo metadata (`full_name`, `stars_count`, `stars_formatted`,
    `language`, `license`, `description`, `avatar_url`, `url`) with 6s timeout.
    """
    raw = (repo_or_url or "").strip()
    if not raw:
        return None
    cleaned = re.sub(r"^https?://(www\.)?github\.com/", "", raw, flags=re.IGNORECASE).strip("/")
    parts = [p for p in cleaned.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].replace(".git", "")
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.\-]+", repo):
        return None

    headers = {
        "User-Agent": "ViralReelShortStudio/1.0",
        "Accept": "application/vnd.github+json",
    }
    gh_tok = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    if gh_tok:
        headers["Authorization"] = f"Bearer {gh_tok}"

    try:
        r = requests.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers, timeout=6)
        if not r.ok:
            return None
        data = r.json()
        stars = int(data.get("stargazers_count") or 0)
        lic_obj = data.get("license") or {}
        lic_name = (lic_obj.get("spdx_id") or lic_obj.get("name") or "").strip()
        if lic_name.upper() == "NOASSERTION":
            lic_name = ""
        desc = re.sub(r"\s+", " ", str(data.get("description") or "")).strip()
        if len(desc) > 90:
            desc = desc[:87].rstrip() + "..."
        return {
            "full_name": str(data.get("full_name") or f"{owner}/{repo}"),
            "stars_count": stars,
            "stars_formatted": _format_stars_compact(stars),
            "language": str(data.get("language") or "").strip(),
            "license": lic_name,
            "description": desc,
            "avatar_url": str((data.get("owner") or {}).get("avatar_url") or ""),
            "url": str(data.get("html_url") or f"https://github.com/{owner}/{repo}"),
        }
    except Exception:
        return None


_GENERIC_GITHUB_PATHS = {
    "", "trending", "explore", "features", "topics", "collections", "events",
    "sponsors", "pricing", "marketplace", "enterprise", "team", "security",
    "login", "signup", "join", "settings", "notifications", "issues", "pulls",
    "discussions", "search", "orgs", "organizations", "about", "readme",
    "customer-stories", "solutions", "resources", "codespaces", "copilot",
    "new", "dashboard", "stars", "site", "contact", "blog",
}


def extract_github_owner_repo(url_or_slug: str) -> Optional[str]:
    """
    Extract normalized lowercase `owner/repo` from a GitHub URL or slug.
    Returns None for generic GitHub homepages/listings/auth paths (e.g. github.com, /trending, /explore).
    """
    from urllib.parse import urlparse

    raw = (url_or_slug or "").strip()
    if not raw:
        return None
    if raw.startswith(("http://", "https://")):
        parsed = urlparse(raw)
        host = (parsed.netloc or "").lower().removeprefix("www.")
        if host != "github.com":
            return None
        parts = [p for p in (parsed.path or "").strip("/").split("/") if p]
    else:
        cleaned = re.sub(r"^(?:www\.)?github\.com/", "", raw, flags=re.IGNORECASE).strip("/")
        cleaned = cleaned.split("?")[0].split("#")[0]
        parts = [p for p in cleaned.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if owner.lower() in _GENERIC_GITHUB_PATHS:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.\-]+", repo):
        return None
    return f"{owner.lower()}/{repo.lower()}"


def validate_github_screenshot_match(
    requested_url: str,
    final_url: str,
    expected_repo: str = "",
) -> Optional[str]:
    """
    Validate that a captured GitHub screenshot matches the exact cited `owner/repo`.
    Rejects generic GitHub homepages, redirects to auth/trending, or unrelated repos
    (e.g. pytorch/pytorch or anthropics/anthropic-quickstarts when another repo is cited).
    """
    from urllib.parse import urlparse

    def _is_github_url(u: str) -> bool:
        try:
            host = (urlparse((u or "").strip()).netloc or "").lower().removeprefix("www.")
            return host == "github.com" or host.endswith(".github.com")
        except Exception:
            return False

    exp = extract_github_owner_repo(expected_repo) if (expected_repo or "").strip() else None
    if (expected_repo or "").strip() and exp is None:
        return f"invalid_expected_github_repo:{expected_repo}"

    req_is_gh = _is_github_url(requested_url)
    fin_is_gh = _is_github_url(final_url)

    req_repo = extract_github_owner_repo(requested_url) if req_is_gh else None
    fin_repo = extract_github_owner_repo(final_url) if fin_is_gh else None

    if req_is_gh and req_repo is None:
        return "generic_or_invalid_github_url"
    if fin_is_gh and fin_repo is None:
        return "redirected_to_generic_github_page"
    if exp:
        if req_is_gh and req_repo != exp:
            return f"github_repo_mismatch:requested={req_repo}:expected={exp}"
        if fin_is_gh and fin_repo != exp:
            return f"github_repo_mismatch:final={fin_repo}:expected={exp}"
    elif req_is_gh and fin_is_gh and req_repo != fin_repo:
        return f"github_repo_redirect_mismatch:requested={req_repo}:final={fin_repo}"
    return None


def _is_blocked_capture_page(url: str, title: str, text_sample: str) -> bool:
    low_u = (url or "").lower()
    if any(tok in low_u for tok in ("/login", "/signin", "/auth", "/challenge", "/captcha")):
        return True
    blob = f"{title} {text_sample[:2200]}".lower()
    return any(
        tok in blob
        for tok in (
            "404", "page not found", "not the web page", "verify you are human",
            "just a moment", "attention required", "checking your browser",
            "ddos-guard", "enable cookies", "cloudflare", "turnstile",
            "sign in to github", "access denied", "enable javascript",
        )
    )


def fetch_og_image_card(url: str, out_path: Path) -> Optional[str]:
    """Step A fallback: fetch official og:image or twitter:image preview from page HTML."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return None
    try:
        r = requests.get(clean_url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if not r.ok or len(r.text) < 200:
            return None
        m = re.search(
            r'<meta[^>]+(?:property=["\']og:image["\']|name=["\']twitter:image["\'])[^>]+content=["\']([^"\']+)["\']',
            r.text,
            flags=re.IGNORECASE,
        )
        if not m:
            return None
        img_url = m.group(1).strip()
        if img_url.startswith("//"):
            img_url = "https:" + img_url
        if not img_url.startswith(("http://", "https://")):
            return None
        ir = requests.get(img_url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if ir.ok and len(ir.content) > 10_000:
            im = Image.open(io.BytesIO(ir.content)).convert("RGB")
            if ImageStat.Stat(im.convert("L")).stddev[0] >= 5.0:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                im.save(out_path, format="JPEG", quality=88, optimize=True)
                return str(out_path)
    except Exception:
        pass
    return None


def capture_scroll_card(
    url: str,
    out_path: Path,
    timeout_ms: int = 12000,
    reuse_existing: bool = True,
    fallback_prompt: str = "",
    github_repo: str = "",
    expected_github_repo: str = "",
) -> Optional[str]:
    """
    Capture a tall scrolling JPEG sheet via Playwright; if blocked (Cloudflare/403), cascade:
    Step A: og:image preview -> Step B: GitHub repo visual -> Step C: Nano Banana 3 illustration.
    Strictly validates that GitHub captures match the exact cited `owner/repo` URL.
    """
    clean_url = (url or "").strip()
    if not clean_url or not clean_url.startswith(("http://", "https://")):
        return None

    exp_repo = (expected_github_repo or github_repo or "").strip()
    gh_err = validate_github_screenshot_match(clean_url, clean_url, expected_repo=exp_repo)
    if gh_err:
        print(f"[AssetHarvester] Rejected capture_scroll_card('{clean_url}'): {gh_err}")
        return None

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sidecar = out_path.with_suffix(out_path.suffix + ".source_url")
    if reuse_existing and out_path.exists() and out_path.stat().st_size > 15_000:
        if sidecar.exists():
            cached_url = sidecar.read_text(encoding="utf-8").strip()
            if validate_github_screenshot_match(cached_url, cached_url, expected_repo=exp_repo) is None and (
                not exp_repo or cached_url.rstrip("/").lower() == clean_url.rstrip("/").lower()
            ):
                return str(out_path)
        else:
            return str(out_path)

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True, channel="chrome")

            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                device_scale_factor=1.5,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            page = context.new_page()
            try:
                resp = page.goto(clean_url, wait_until="domcontentloaded", timeout=timeout_ms)
                if resp and resp.status >= 400:
                    return None
                page.wait_for_timeout(1200)

                final_url = page.url or clean_url
                gh_final_err = validate_github_screenshot_match(clean_url, final_url, expected_repo=exp_repo)
                if gh_final_err:
                    print(f"[AssetHarvester] Rejected redirected capture '{final_url}': {gh_final_err}")
                    return None

                title = page.title() or ""
                body_txt = page.evaluate("() => (document.body && document.body.innerText) ? document.body.innerText.slice(0, 2200) : ''")
                if _is_blocked_capture_page(final_url, title, body_txt):
                    return None

                # Dismiss & hide cookie/consent banners, sticky chat widgets & login modals
                page.evaluate("""() => {
                    const btnRx = /^(accept( all)?|agree|got it|ok|reject all|close)$/i;
                    document.querySelectorAll('button, [role="button"]').forEach(btn => {
                        const txt = (btn.innerText || '').trim();
                        if (btnRx.test(txt) && btn.closest('[class*="cookie" i], [id*="cookie" i], [class*="consent" i], [id*="consent" i], [aria-label*="cookie" i]')) {
                            try { btn.click(); } catch (e) {}
                        }
                    });
                    const selectors = [
                        '[id*="cookie" i]', '[class*="cookie" i]', '[aria-label*="cookie" i]',
                        '[id*="consent" i]', '[class*="consent" i]',
                        '[class*="intercom" i]', '[id*="hubspot" i]', '[role="dialog"]', '[aria-modal="true"]'
                    ];
                    for (const sel of selectors) {
                        document.querySelectorAll(sel).forEach(el => {
                            const r = el.getBoundingClientRect();
                            if (r.height > 40 && r.height < 650) el.style.display = 'none';
                        });
                    }
                }""")

                scroll_h = int(page.evaluate("() => Math.max(document.body.scrollHeight || 1200, 1200)") or 1600)
                clip_h = max(1100, min(2400, scroll_h))
                png_bytes = page.screenshot(
                    full_page=True,
                    clip={"x": 0, "y": 0, "width": 1280, "height": clip_h},
                )
            finally:
                context.close()
                browser.close()

        img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        # Verify non-blank variance
        stat = ImageStat.Stat(img.convert("L"))
        if stat.stddev[0] < 4.5:
            return None

        img.save(out_path, format="JPEG", quality=88, optimize=True)
        if out_path.stat().st_size < 12_000:
            out_path.unlink(missing_ok=True)
            return None
        try:
            sidecar.write_text(final_url, encoding="utf-8")
        except Exception:
            pass
        return str(out_path)
    except Exception as exc:
        print(f"[AssetHarvester] capture_scroll_card('{clean_url}') blocked/skipped: {str(exc)[:120]}")

    # Cascade Fallbacks when Playwright capture is blocked/blank
    og_hit = fetch_og_image_card(clean_url, out_path)
    if og_hit:
        return og_hit

    verified_fallback_repo = extract_github_owner_repo(exp_repo) if exp_repo else None
    if verified_fallback_repo and "github.com" not in clean_url.lower():
        gh_hit = capture_scroll_card(
            f"https://github.com/{verified_fallback_repo}",
            out_path,
            timeout_ms=timeout_ms,
            reuse_existing=False,
            expected_github_repo=verified_fallback_repo,
        )
        if gh_hit:
            return gh_hit

    if fallback_prompt:
        try:
            from worker.llm_router import generate_image_with_fallback

            gen_res = generate_image_with_fallback(
                f"Clean editorial software UI visualization for {fallback_prompt}. Strictly no text, no watermarks.",
                out_path,
                aspect_ratio="16:9",
            )
            if gen_res and out_path.exists():
                return str(out_path)
        except Exception:
            pass
    return None


def render_press_clipping_card(
    headline: str,
    publisher: str,
    date_str: str,
    out_path: Path,
) -> Optional[str]:
    """Render an editorial newspaper clipping card (Johnny Harris / Vox style) locally via Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        w, h = 960, 520
        im = Image.new("RGB", (w, h), "#FAF7F2")
        draw = ImageDraw.Draw(im)

        # Subtle paper border & top masthead rule
        draw.rectangle([10, 10, w - 11, h - 11], outline="#D6D3D1", width=3)
        draw.line([(44, 98), (w - 44, 98)], fill="#111114", width=4)
        draw.line([(44, 106), (w - 44, 106)], fill="#78716C", width=1)

        try:
            font_pub = ImageFont.truetype("arialbd.ttf", 28)
            font_date = ImageFont.truetype("arial.ttf", 22)
            font_hl = ImageFont.truetype("georgia.ttf", 46)
        except Exception:
            font_pub = ImageFont.load_default()
            font_date = font_pub
            font_hl = font_pub

        draw.text((44, 48), (publisher or "INVESTIGATIVE REPORT").upper()[:36], fill="#111114", font=font_pub)
        draw.text((w - 240, 52), (date_str or "2026")[:20], fill="#57534E", font=font_date)

        # Wrap headline across up to 4 lines with yellow marker highlight behind line 2
        words = (headline or "").split()
        lines: List[str] = []
        cur = ""
        for word in words:
            cand = f"{cur} {word}".strip()
            if len(cand) > 30 and cur:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            lines.append(cur)

        y = 148
        for li, line in enumerate(lines[:4]):
            if li == 1:
                draw.rectangle([40, y + 6, min(w - 44, 48 + len(line) * 24), y + 54], fill="#FEF08A")
            draw.text((44, y), line, fill="#111114", font=font_hl)
            y += 74

        im.save(out_path, format="JPEG", quality=90)
        return str(out_path)
    except Exception as exc:
        print(f"[AssetHarvester] render_press_clipping_card failed: {str(exc)[:100]}")
        return None


def fetch_editorial_photo(query: str, out_path: Path, timeout_sec: float = 8.0) -> Optional[str]:
    """Fetch a free keyless Wikimedia Commons (or optional PEXELS_API_KEY) editorial photo into assets/editorial/."""
    import requests

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean_q = re.sub(r"[^A-Za-z0-9\s\-]+", " ", query or "").strip()
    if not clean_q:
        return None

    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    if pexels_key:
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": pexels_key},
                params={"query": clean_q, "per_page": 2, "orientation": "portrait"},
                timeout=timeout_sec,
            )
            if r.status_code == 200:
                photos = r.json().get("photos") or []
                if photos:
                    img_url = photos[0]["src"].get("large2x") or photos[0]["src"].get("large")
                    if img_url:
                        ir = requests.get(img_url, timeout=timeout_sec)
                        if ir.status_code == 200 and len(ir.content) > 8_000:
                            out_path.write_bytes(ir.content)
                            return str(out_path)
        except Exception:
            pass

    try:
        wm = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": clean_q,
                "gsrnamespace": "6",
                "gsrlimit": "3",
                "prop": "imageinfo",
                "iiprop": "url|mime",
                "iiurlwidth": "1080",
                "format": "json",
            },
            headers={"User-Agent": "ViralReelShortStudio/1.0"},
            timeout=timeout_sec,
        )
        if wm.status_code == 200:
            pages = ((wm.json().get("query") or {}).get("pages") or {}).values()
            for p in pages:
                ii = (p.get("imageinfo") or [{}])[0]
                mime = (ii.get("mime") or "").lower()
                url = ii.get("thumburl") or ii.get("url")
                if url and mime in ("image/jpeg", "image/png", "image/webp"):
                    ir = requests.get(url, headers={"User-Agent": "ViralReelShortStudio/1.0"}, timeout=timeout_sec)
                    if ir.status_code == 200 and len(ir.content) > 8_000:
                        out_path.write_bytes(ir.content)
                        return str(out_path)
    except Exception:
        pass
    return None
