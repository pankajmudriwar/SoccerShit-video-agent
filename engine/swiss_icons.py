"""
Bundled 24 Monochrome Inline SVG Icons (`engine/swiss_icons.py`) for `swiss_studio`.
Zero external icon network calls — crisp vector paths scaled cleanly to any size.
"""

from __future__ import annotations

from typing import Dict

# Key -> inner SVG markup on a 24x24 viewBox (stroke-based unless fill explicitly set)
_ICON_PATHS: Dict[str, str] = {
    "sparkle": (
        '<path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" '
        'fill="currentColor" stroke="none"/>'
    ),
    "x_circle": (
        '<circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M15 9L9 15M9 9L15 15" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>'
    ),
    "check_circle": (
        '<circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M8.5 12.5L10.8 14.8L15.8 9.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "windows": (
        '<path d="M3 5.5L10.5 4.4V11.3H3V5.5ZM11.7 4.2L21 2.8V11.3H11.7V4.2ZM3 12.5H10.5V19.6L3 18.5V12.5ZM11.7 12.5H21V21.2L11.7 19.8V12.5Z" '
        'fill="currentColor" stroke="none"/>'
    ),
    "apple": (
        '<path d="M16.4 12.6C16.4 10.2 18.4 9 18.5 8.9C17.3 7.2 15.5 7 14.9 6.9C13.4 6.7 11.9 7.8 11.2 7.8C10.4 7.8 9.3 6.9 8.1 6.9C6.5 6.9 5 7.9 4.2 9.3C2.5 12.2 3.8 16.6 5.4 18.9C6.2 20 7.1 21.3 8.4 21.2C9.6 21.2 10.1 20.4 11.5 20.4C12.9 20.4 13.3 21.2 14.6 21.2C15.9 21.2 16.7 20 17.5 18.9C18.4 17.6 18.8 16.3 18.8 16.2C18.7 16.2 16.4 15.3 16.4 12.6ZM14 5.1C14.7 4.3 15.1 3.2 15 2C14 2.1 12.8 2.7 12.1 3.5C11.5 4.2 11 5.3 11.1 6.4C12.2 6.5 13.3 5.9 14 5.1Z" '
        'fill="currentColor" stroke="none"/>'
    ),
    "linux": (
        '<rect x="4" y="4" width="16" height="16" rx="4" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M8 10L11 12.5L8 15M12.5 15H16" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "android": (
        '<path d="M5 10V17C5 18.1 5.9 19 7 19H17C18.1 19 19 18.1 19 17V10H5ZM7.5 6.2L6.2 4M16.5 6.2L17.8 4M6 10C6 6.7 8.7 5 12 5C15.3 5 18 6.7 18 10" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "ios": (
        '<rect x="7" y="2.5" width="10" height="19" rx="2.5" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M10.5 5.5H13.5M11.5 18.5H12.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "lock": (
        '<rect x="5" y="11" width="14" height="10" rx="2.5" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M8 11V7.5C8 5.3 9.8 3.5 12 3.5C14.2 3.5 16 5.3 16 7.5V11" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "zap": (
        '<path d="M13 2L4 14H12L11 22L20 10H12L13 2Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
    ),
    "folder": (
        '<path d="M3 7C3 5.9 3.9 5 5 5H9.5L11.5 7.5H19C20.1 7.5 21 8.4 21 9.5V17.5C21 18.6 20.1 19.5 19 19.5H5C3.9 19.5 3 18.6 3 17.5V7Z" '
        'stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
    ),
    "github": (
        '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "layers": (
        '<path d="M12 2L2 7L12 12L22 7L12 2Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
        '<path d="M2 12L12 17L22 12M2 17L12 22L22 17" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "sliders": (
        '<path d="M4 21V14M4 10V3M12 21V12M12 8V3M20 21V16M20 12V3M1 14H7M9 8H15M17 16H23" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "scissors": (
        '<circle cx="6" cy="6" r="3" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<circle cx="6" cy="18" r="3" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "video": (
        '<rect x="2" y="6" width="14" height="12" rx="2.5" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M16 10.5L22 7.5V16.5L16 13.5V10.5Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
    ),
    "document": (
        '<path d="M14 2H6C4.9 2 4 2.9 4 4V20C4 21.1 4.9 22 6 22H18C19.1 22 20 21.1 20 20V8L14 2Z" '
        'stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
        '<path d="M14 2V8H20M8 13H16M8 17H13" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "cpu": (
        '<rect x="6" y="6" width="12" height="12" rx="2" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<rect x="9.5" y="9.5" width="5" height="5" fill="currentColor"/>'
        '<path d="M9 2V6M15 2V6M9 18V22M15 18V22M2 9H6M2 15H6M18 9H22M18 15H22" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2" fill="none"/>'
        '<path d="M2 12H22M12 2C14.8 5 16 8.3 16 12C16 15.7 14.8 19 12 22C9.2 19 8 15.7 8 12C8 8.3 9.2 5 12 2Z" '
        'stroke="currentColor" stroke-width="2" fill="none"/>'
    ),
    "dollar": (
        '<path d="M12 2V22M17 6.5C17 4.6 14.8 3.5 12 3.5C9.2 3.5 7 4.8 7 6.8C7 10.5 17 9.5 17 14.2C17 16.5 14.8 18 12 18C9.2 18 7 16.6 7 14.5" '
        'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" fill="none"/>'
    ),
    "shield": (
        '<path d="M12 2L4 5.5V11.5C4 16.8 7.4 21.1 12 22.5C16.6 21.1 20 16.8 20 11.5V5.5L12 2Z" '
        'stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none"/>'
    ),
    "book": (
        '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20M6.5 2H20V22H6.5A2.5 2.5 0 0 1 4 19.5V4.5A2.5 2.5 0 0 1 6.5 2Z" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "arrow_right": (
        '<path d="M5 12H19M13 6L19 12L13 18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    ),
    "cursor": (
        '<path d="M4 3L11.5 21L14.2 14.2L21 11.5L4 3Z" fill="#111114" stroke="#FFFFFF" stroke-width="1.8" stroke-linejoin="round"/>'
    ),
}

_ALIASES: Dict[str, str] = {
    "mac": "apple",
    "macos": "apple",
    "iphone": "ios",
    "mobile": "ios",
    "phone": "ios",
    "close": "x_circle",
    "no": "x_circle",
    "ban": "x_circle",
    "cross": "x_circle",
    "check": "check_circle",
    "yes": "check_circle",
    "ai": "sparkle",
    "magic": "sparkle",
    "star": "sparkle",
    "fast": "zap",
    "speed": "zap",
    "bolt": "zap",
    "privacy": "lock",
    "offline": "lock",
    "security": "shield",
    "file": "folder",
    "files": "folder",
    "local": "folder",
    "code": "github",
    "repo": "github",
    "git": "github",
    "edit": "scissors",
    "cut": "scissors",
    "screen": "video",
    "record": "video",
    "recordly": "video",
    "notes": "document",
    "notion": "document",
    "appflowy": "layers",
    "upscayl": "sliders",
    "upscale": "sliders",
    "price": "dollar",
    "money": "dollar",
    "cost": "dollar",
    "guide": "book",
    "ebook": "book",
    "web": "globe",
    "browser": "globe",
    "pointer": "cursor",
    "win": "windows",
}


def resolve_icon_key(name: str) -> str:
    clean = (name or "sparkle").strip().lower().replace("-", "_")
    if clean in _ICON_PATHS:
        return clean
    if clean in _ALIASES:
        return _ALIASES[clean]
    for alias, target in _ALIASES.items():
        if alias in clean:
            return target
    return "sparkle"


def get_swiss_icon(
    name: str,
    size: int = 34,
    color: str = "currentColor",
    extra_style: str = "",
) -> str:
    """Return a clean inline SVG icon element from the 24-icon Apple/Linear set."""
    key = resolve_icon_key(name)
    inner = _ICON_PATHS[key]
    style_attr = f' style="color: {color}; display: block; flex-shrink: 0;{extra_style}"'
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" xmlns="http://www.w3.org/2000/svg"{style_attr} aria-hidden="true">'
        f"{inner}</svg>"
    )


ALL_ICON_KEYS = sorted(_ICON_PATHS.keys())
