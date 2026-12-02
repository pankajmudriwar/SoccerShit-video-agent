"""
Art Direction Engine (`engine/themes.py`).
Defines 6 studio-grade visual worlds for 9:16 vertical short-form reels.
Provides CSS tokens, typography pairings, grid/mesh patterns, and theme selection logic.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent


@dataclass
class ThemeColors:
    canvas_bg: str
    grid_line: str
    card_bg: str
    card_border: str
    ink_primary: str
    ink_secondary: str
    accent_primary: str
    accent_secondary: str
    accent_highlight: str
    caption_bg: str
    caption_border: str
    caption_text: str
    caption_highlight: str
    watermark_color: str
    progress_bar_bg: str
    progress_bar_fill: str


@dataclass
class ThemeTypography:
    display_font: str
    body_font: str
    mono_font: str
    google_fonts_url: str


@dataclass
class VisualTheme:
    id: str
    name: str
    description: str
    best_for: List[str]
    colors: ThemeColors
    typography: ThemeTypography
    background_css: str
    card_style_css: str
    glow_shadow: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def generate_css_variables(self) -> str:
        return f"""
  /* Theme: {self.name} ({self.id}) */
  --theme-id: "{self.id}";
  --canvas-bg: {self.colors.canvas_bg};
  --grid-line: {self.colors.grid_line};
  --card-bg: {self.colors.card_bg};
  --card-border: {self.colors.card_border};
  --ink-primary: {self.colors.ink_primary};
  --ink-secondary: {self.colors.ink_secondary};
  --accent-primary: {self.colors.accent_primary};
  --accent-secondary: {self.colors.accent_secondary};
  --accent-highlight: {self.colors.accent_highlight};
  --caption-bg: {self.colors.caption_bg};
  --caption-border: {self.colors.caption_border};
  --caption-text: {self.colors.caption_text};
  --caption-highlight: {self.colors.caption_highlight};
  --watermark-color: {self.colors.watermark_color};
  --progress-bar-bg: {self.colors.progress_bar_bg};
  --progress-bar-fill: {self.colors.progress_bar_fill};
  --font-display: {self.typography.display_font};
  --font-body: {self.typography.body_font};
  --font-mono: {self.typography.mono_font};
  --theme-glow: {self.glow_shadow};
"""


THEMES: Dict[str, VisualTheme] = {
    "editorial_matte": VisualTheme(
        id="editorial_matte",
        name="Editorial Matte",
        description="Off-white architectural canvas with drifting hairline grid, ink-black cards, and signal red/emerald accents.",
        best_for=["tech", "business", "startups", "finance", "explainers", "ai"],
        colors=ThemeColors(
            canvas_bg="#EFEFEF",
            grid_line="#D8D8D8",
            card_bg="#FFFFFF",
            card_border="rgba(0, 0, 0, 0.08)",
            ink_primary="#111111",
            ink_secondary="#6B7280",
            accent_primary="#C2410C",    # Signal orange/red
            accent_secondary="#047857",  # Emerald green
            accent_highlight="#4338CA",  # Indigo
            caption_bg="#FFFFFF",
            caption_border="rgba(0, 0, 0, 0.12)",
            caption_text="#111111",
            caption_highlight="#000000",
            watermark_color="rgba(20, 20, 20, 0.42)",
            progress_bar_bg="rgba(0, 0, 0, 0.08)",
            progress_bar_fill="#111111",
        ),
        typography=ThemeTypography(
            display_font="'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-image:
    repeating-linear-gradient(to right, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 96px),
    repeating-linear-gradient(to bottom, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 96px);
  background-size: 96px 96px;
  background-position: 0px 0px;
  pointer-events: none;
  z-index: 1;
  opacity: 0.65;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: 36px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.10), 0 4px 14px rgba(0, 0, 0, 0.05);
""",
        glow_shadow="0 22px 52px rgba(0, 0, 0, 0.18)",
    ),

    "obsidian_kinetic": VisualTheme(
        id="obsidian_kinetic",
        name="Obsidian Kinetic",
        description="Deep charcoal void with subtle radial glow mesh, glassmorphic cards, and electric cyan/amber accents.",
        best_for=["ai", "futuristic", "deep_tech", "cybersecurity", "algorithms", "crypto"],
        colors=ThemeColors(
            canvas_bg="#0B0D12",
            grid_line="rgba(255, 255, 255, 0.07)",
            card_bg="rgba(18, 22, 31, 0.78)",
            card_border="rgba(255, 255, 255, 0.14)",
            ink_primary="#F9FAFB",
            ink_secondary="#9CA3AF",
            accent_primary="#06B6D4",    # Electric Cyan
            accent_secondary="#F59E0B",  # Amber gold
            accent_highlight="#10B981",  # Neon Emerald
            caption_bg="rgba(15, 23, 42, 0.92)",
            caption_border="rgba(6, 182, 212, 0.35)",
            caption_text="#F9FAFB",
            caption_highlight="#38BDF8",
            watermark_color="rgba(255, 255, 255, 0.38)",
            progress_bar_bg="rgba(255, 255, 255, 0.10)",
            progress_bar_fill="#06B6D4",
        ),
        typography=ThemeTypography(
            display_font="'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #0B0D12;
  background-image:
    radial-gradient(circle at 50% 25%, rgba(6, 182, 212, 0.14), transparent 60%),
    radial-gradient(circle at 80% 75%, rgba(245, 158, 11, 0.09), transparent 50%),
    repeating-linear-gradient(to right, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 80px),
    repeating-linear-gradient(to bottom, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 80px);
  background-size: 100% 100%, 100% 100%, 80px 80px, 80px 80px;
  pointer-events: none;
  z-index: 1;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  backdrop-filter: blur(24px);
  border-radius: 36px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55), 0 0 32px rgba(6, 182, 212, 0.12);
""",
        glow_shadow="0 20px 48px rgba(6, 182, 212, 0.32)",
    ),

    "swiss_brutalist": VisualTheme(
        id="swiss_brutalist",
        name="Swiss Brutalist",
        description="Warm cream canvas, ultra-heavy 3px black borders, hard offset shadows, and vivid cobalt/vermilion blocks.",
        best_for=["contrarian", "opinion", "hot_takes", "rankings", "debates", "provocative"],
        colors=ThemeColors(
            canvas_bg="#F7F4EB",
            grid_line="#E5DECB",
            card_bg="#FFFFFF",
            card_border="#111111",
            ink_primary="#111111",
            ink_secondary="#374151",
            accent_primary="#1D4ED8",    # Bold Cobalt
            accent_secondary="#EA580C",  # Vermilion
            accent_highlight="#FACC15",  # Canary Yellow
            caption_bg="#FFFFFF",
            caption_border="#111111",
            caption_text="#111111",
            caption_highlight="#1D4ED8",
            watermark_color="rgba(17, 17, 17, 0.55)",
            progress_bar_bg="rgba(17, 17, 17, 0.14)",
            progress_bar_fill="#111111",
        ),
        typography=ThemeTypography(
            display_font="'Space Grotesk', 'Inter', sans-serif",
            body_font="'Space Grotesk', 'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #F7F4EB;
  background-image:
    radial-gradient(#111111 1.5px, transparent 1.5px),
    repeating-linear-gradient(to right, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 64px);
  background-size: 32px 32px, 64px 64px;
  opacity: 0.60;
  pointer-events: none;
  z-index: 1;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 3px solid #111111;
  border-radius: 20px;
  box-shadow: 10px 10px 0px #111111;
""",
        glow_shadow="8px 8px 0px #111111",
    ),

    "broadcast_stadium": VisualTheme(
        id="broadcast_stadium",
        name="Broadcast Stadium",
        description="High-contrast slate sports arena, diagonal kinetic speed-lines, turf-green energy, and championship gold.",
        best_for=["sports", "football", "soccer", "championship", "rivalry", "countdown", "viral_story"],
        colors=ThemeColors(
            canvas_bg="#111827",
            grid_line="rgba(255, 255, 255, 0.06)",
            card_bg="#1F2937",
            card_border="rgba(16, 185, 129, 0.35)",
            ink_primary="#FFFFFF",
            ink_secondary="#9CA3AF",
            accent_primary="#10B981",    # Turf Green
            accent_secondary="#F59E0B",  # Championship Gold
            accent_highlight="#EF4444",  # Referee / Impact Red
            caption_bg="#0B0F19",
            caption_border="#10B981",
            caption_text="#FFFFFF",
            caption_highlight="#10B981",
            watermark_color="rgba(255, 255, 255, 0.45)",
            progress_bar_bg="rgba(255, 255, 255, 0.12)",
            progress_bar_fill="#10B981",
        ),
        typography=ThemeTypography(
            display_font="'Oswald', 'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=Inter:wght@600;700;800;900&family=JetBrains+Mono:wght@600;700&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #111827;
  background-image:
    repeating-linear-gradient(45deg, rgba(255, 255, 255, 0.025) 0, rgba(255, 255, 255, 0.025) 2px, transparent 2px, transparent 40px),
    radial-gradient(circle at 50% 15%, rgba(16, 185, 129, 0.15), transparent 60%);
  pointer-events: none;
  z-index: 1;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 28px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.50), 0 0 28px rgba(16, 185, 129, 0.18);
""",
        glow_shadow="0 18px 44px rgba(16, 185, 129, 0.35)",
    ),

    "blueprint_lab": VisualTheme(
        id="blueprint_lab",
        name="Blueprint Lab",
        description="Deep drafting navy, crisp white wireframe grid, technical leader callouts, and technical cyan ticks.",
        best_for=["engineering", "how_it_works", "architecture", "hardware", "infrastructure", "systems"],
        colors=ThemeColors(
            canvas_bg="#0F1E36",
            grid_line="rgba(255, 255, 255, 0.08)",
            card_bg="rgba(15, 30, 54, 0.90)",
            card_border="rgba(147, 197, 253, 0.32)",
            ink_primary="#F0F6FF",
            ink_secondary="#93C5FD",
            accent_primary="#38BDF8",    # Technical Cyan
            accent_secondary="#FBBF24",  # Warning Amber
            accent_highlight="#FFFFFF",  # Pure Drafting White
            caption_bg="#081324",
            caption_border="rgba(56, 189, 248, 0.40)",
            caption_text="#F0F6FF",
            caption_highlight="#38BDF8",
            watermark_color="rgba(147, 197, 253, 0.40)",
            progress_bar_bg="rgba(255, 255, 255, 0.10)",
            progress_bar_fill="#38BDF8",
        ),
        typography=ThemeTypography(
            display_font="'JetBrains Mono', monospace",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600;700;800&family=Inter:wght@600;700;800&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #0F1E36;
  background-image:
    repeating-linear-gradient(to right, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 48px),
    repeating-linear-gradient(to bottom, var(--grid-line) 0, var(--grid-line) 1px, transparent 1px, transparent 48px),
    repeating-linear-gradient(to right, rgba(56, 189, 248, 0.15) 0, rgba(56, 189, 248, 0.15) 1px, transparent 1px, transparent 240px),
    repeating-linear-gradient(to bottom, rgba(56, 189, 248, 0.15) 0, rgba(56, 189, 248, 0.15) 1px, transparent 1px, transparent 240px);
  pointer-events: none;
  z-index: 1;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 24px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.15);
""",
        glow_shadow="0 18px 42px rgba(56, 189, 248, 0.28)",
    ),

    "warm_documentary": VisualTheme(
        id="warm_documentary",
        name="Warm Documentary",
        description="Soft warm parchment, organic serif typography, terracotta and deep forest tones.",
        best_for=["history", "documentary", "psychology", "biography", "philosophy", "storytelling"],
        colors=ThemeColors(
            canvas_bg="#F4EFE6",
            grid_line="rgba(74, 59, 50, 0.08)",
            card_bg="#FCFAF7",
            card_border="rgba(74, 59, 50, 0.12)",
            ink_primary="#2D231E",
            ink_secondary="#6B5E55",
            accent_primary="#C2593F",    # Terracotta
            accent_secondary="#2C5E43",  # Deep Forest
            accent_highlight="#B48235",  # Antique Gold
            caption_bg="#FCFAF7",
            caption_border="rgba(74, 59, 50, 0.18)",
            caption_text="#2D231E",
            caption_highlight="#C2593F",
            watermark_color="rgba(45, 35, 30, 0.38)",
            progress_bar_bg="rgba(74, 59, 50, 0.10)",
            progress_bar_fill="#C2593F",
        ),
        typography=ThemeTypography(
            display_font="'Playfair Display', serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,600;0,700;0,800;0,900;1,600&family=Inter:wght@500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #F4EFE6;
  background-image:
    radial-gradient(#4A3B32 0.75px, transparent 0.75px),
    radial-gradient(circle at 30% 20%, rgba(194, 89, 63, 0.06), transparent 50%),
    radial-gradient(circle at 70% 80%, rgba(44, 94, 67, 0.05), transparent 50%);
  background-size: 28px 28px, 100% 100%, 100% 100%;
  pointer-events: none;
  z-index: 1;
""",
        card_style_css="""
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 20px 54px rgba(45, 35, 30, 0.10), 0 4px 12px rgba(45, 35, 30, 0.04);
""",
        glow_shadow="0 18px 40px rgba(194, 89, 63, 0.20)",
    ),
}


def get_theme(theme_id: str) -> VisualTheme:
    """Retrieve theme by id with fallback to editorial_matte."""
    return THEMES.get(theme_id, THEMES["editorial_matte"])


def detect_theme_for_topic(title: str, text: str, instructions: str = "") -> str:
    """Topic classifier to pick the strongest studio-grade visual world."""
    corpus = f"{title} {text} {instructions}".lower()

    if any(k in corpus for k in (
        "buffett", "berkshire", "billion", "billionaire", "obituary", "fortune",
        "farmland", "investor", "compounding", "history", "origin", "war",
        "psychology", "biography", "century", "secret", "story", "legend", "legacy",
        "1958", "1965", "born", "died", "lost", "omaha"
    )):
        return "warm_documentary"
    if any(k in corpus for k in ("football", "soccer", "stadium", "match", "league", "fifa", "score", "goal", "player", "championship", "madrid")):
        return "broadcast_stadium"
    if any(k in corpus for k in ("ai", "model", "neural", "gpu", "cyber", "algorithm", "llm", "matrix", "agent", "robot", "automation")):
        return "obsidian_kinetic"
    if any(k in corpus for k in ("contrarian", "myth", "worst", "lie", "stop", "never", "scam", "truth", "ranking", "rigged", "mistake")):
        return "swiss_brutalist"
    if any(k in corpus for k in ("engine", "architecture", "hardware", "cpu", "compiler", "network", "protocol", "how it works", "infrastructure")):
        return "blueprint_lab"
    return "editorial_matte"


def export_themes_json(out_path: Optional[Path] = None) -> Path:
    """Export themes definition to JSON for skills and agents."""
    target = out_path or (ROOT_DIR / ".agents" / "skills" / "viral-reelshort-director" / "resources" / "themes.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        theme_id: {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "best_for": t.best_for,
            "colors": asdict(t.colors),
            "fonts": asdict(t.typography),
        }
        for theme_id, t in THEMES.items()
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


if __name__ == "__main__":
    p = export_themes_json()
    print(f"Exported {len(THEMES)} themes to {p}")
