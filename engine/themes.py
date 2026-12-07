"""
Art Direction Engine (`engine/themes.py`).
Defines 6 studio-grade visual worlds, each with 3 high-contrast act-break surface modes:
  - `primary`: Base theme canvas
  - `dramatic_dark`: High-contrast dark canvas for dramatic shifts & spotlights
  - `bold_accent`: Rich saturated accent canvas for peak turning-point & climax beats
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
    is_dark: bool = False
    background_css: str = ""
    card_style_css: str = ""
    glow_shadow: str = "0 20px 50px rgba(0, 0, 0, 0.18)"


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
    modes: Dict[str, ThemeColors]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def get_mode(self, mode_name: str) -> ThemeColors:
        if mode_name in self.modes:
            return self.modes[mode_name]
        if mode_name == "dramatic_dark" and "high_contrast_light" in self.modes:
            return self.modes["high_contrast_light"]
        if mode_name == "high_contrast_light" and "dramatic_dark" in self.modes:
            return self.modes["dramatic_dark"]
        return self.colors

    def generate_css_variables(self, mode_name: str = "primary") -> str:
        c = self.get_mode(mode_name)
        return f"""
  /* Theme: {self.name} ({self.id}) | Mode: {mode_name} */
  --theme-id: "{self.id}";
  --canvas-bg: {c.canvas_bg};
  --grid-line: {c.grid_line};
  --card-bg: {c.card_bg};
  --card-border: {c.card_border};
  --ink-primary: {c.ink_primary};
  --ink-secondary: {c.ink_secondary};
  --accent-primary: {c.accent_primary};
  --accent-secondary: {c.accent_secondary};
  --accent-highlight: {c.accent_highlight};
  --caption-bg: {c.caption_bg};
  --caption-border: {c.caption_border};
  --caption-text: {c.caption_text};
  --caption-highlight: {c.caption_highlight};
  --watermark-color: {c.watermark_color};
  --progress-bar-bg: {c.progress_bar_bg};
  --progress-bar-fill: {c.progress_bar_fill};
  --font-display: {self.typography.display_font};
  --font-body: {self.typography.body_font};
  --font-mono: {self.typography.mono_font};
  --theme-glow: {c.glow_shadow or self.glow_shadow};
"""

    def generate_mode_scoped_css(self) -> str:
        """Emit CSS custom property overrides per surface_mode for full-frame contrast shifts."""
        blocks: List[str] = []
        for mode_name, c in self.modes.items():
            blocks.append(f"""
.scene[data-surface-mode="{mode_name}"] {{
  --canvas-bg: {c.canvas_bg};
  --grid-line: {c.grid_line};
  --card-bg: {c.card_bg};
  --card-border: {c.card_border};
  --ink-primary: {c.ink_primary};
  --ink-secondary: {c.ink_secondary};
  --accent-primary: {c.accent_primary};
  --accent-secondary: {c.accent_secondary};
  --accent-highlight: {c.accent_highlight};
  --theme-glow: {c.glow_shadow or self.glow_shadow};
}}
.scene[data-surface-mode="{mode_name}"] .scene-backdrop {{
{c.background_css or self.background_css}
}}
.scene[data-surface-mode="{mode_name}"] .studio-card {{
{c.card_style_css or self.card_style_css}
}}""")
        return "\n".join(blocks)


def _grid_bg(bg_hex: str, line_css: str, step: int = 80, radial: str = "") -> str:
    rad_layer = f"{radial},\n    " if radial else ""
    return f"""
  position: absolute;
  inset: -192px;
  background-color: {bg_hex};
  background-image:
    {rad_layer}repeating-linear-gradient(to right, {line_css} 0, {line_css} 1px, transparent 1px, transparent {step}px),
    repeating-linear-gradient(to bottom, {line_css} 0, {line_css} 1px, transparent 1px, transparent {step}px);
  pointer-events: none;
  z-index: 0;
"""


def _dots_bg(bg_hex: str, dot_color: str, glow: str = "") -> str:
    glow_layer = f",\n    {glow}" if glow else ""
    return f"""
  position: absolute;
  inset: -192px;
  background-color: {bg_hex};
  background-image:
    radial-gradient({dot_color} 1px, transparent 1px){glow_layer};
  background-size: 28px 28px{", 100% 100%" if glow else ""};
  pointer-events: none;
  z-index: 0;
"""


THEMES: Dict[str, VisualTheme] = {
    "editorial_matte": VisualTheme(
        id="editorial_matte",
        name="Editorial Matte",
        description="Off-white architectural canvas with charcoal dramatic dark and cobalt bold accent acts.",
        best_for=["tech", "business", "startups", "saas", "explainers"],
        colors=ThemeColors(
            canvas_bg="#EFEFEF",
            grid_line="#D8D8D8",
            card_bg="#FFFFFF",
            card_border="rgba(0, 0, 0, 0.10)",
            ink_primary="#111111",
            ink_secondary="#52525B",
            accent_primary="#C2410C",
            accent_secondary="#047857",
            accent_highlight="#4338CA",
            caption_bg="#111317",
            caption_border="rgba(255, 255, 255, 0.16)",
            caption_text="#F9FAFB",
            caption_highlight="#FB923C",
            watermark_color="rgba(17, 17, 17, 0.48)",
            progress_bar_bg="rgba(0, 0, 0, 0.10)",
            progress_bar_fill="#111111",
            is_dark=False,
        ),
        typography=ThemeTypography(
            display_font="'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css=_grid_bg("#EFEFEF", "rgba(0, 0, 0, 0.06)", 96),
        card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.10), 0 4px 14px rgba(0, 0, 0, 0.05);
""",
        glow_shadow="0 22px 52px rgba(0, 0, 0, 0.18)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#EFEFEF",
                grid_line="#D8D8D8",
                card_bg="#FFFFFF",
                card_border="rgba(0, 0, 0, 0.10)",
                ink_primary="#111111",
                ink_secondary="#52525B",
                accent_primary="#C2410C",
                accent_secondary="#047857",
                accent_highlight="#4338CA",
                caption_bg="#111317",
                caption_border="rgba(255, 255, 255, 0.16)",
                caption_text="#F9FAFB",
                caption_highlight="#FB923C",
                watermark_color="rgba(17, 17, 17, 0.48)",
                progress_bar_bg="rgba(0, 0, 0, 0.10)",
                progress_bar_fill="#111111",
                is_dark=False,
                background_css=_grid_bg("#EFEFEF", "rgba(0, 0, 0, 0.06)", 96),
            ),
            "dramatic_dark": ThemeColors(
                canvas_bg="#101318",
                grid_line="rgba(255, 255, 255, 0.06)",
                card_bg="#1B2028",
                card_border="rgba(255, 255, 255, 0.14)",
                ink_primary="#F9FAFB",
                ink_secondary="#9CA3AF",
                accent_primary="#FB923C",
                accent_secondary="#34D399",
                accent_highlight="#818CF8",
                caption_bg="#FFFFFF",
                caption_border="rgba(0, 0, 0, 0.12)",
                caption_text="#111317",
                caption_highlight="#C2410C",
                watermark_color="rgba(255, 255, 255, 0.55)",
                progress_bar_bg="rgba(255, 255, 255, 0.14)",
                progress_bar_fill="#FB923C",
                is_dark=True,
                background_css=_grid_bg("#101318", "rgba(255, 255, 255, 0.06)", 96, "radial-gradient(circle at 50% 30%, rgba(251, 146, 60, 0.14), transparent 60%)"),
                card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.48);
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#1E2952",
                grid_line="rgba(255, 255, 255, 0.08)",
                card_bg="#162044",
                card_border="rgba(255, 255, 255, 0.22)",
                ink_primary="#FFFFFF",
                ink_secondary="#CBD5E1",
                accent_primary="#FBBF24",
                accent_secondary="#34D399",
                accent_highlight="#F87171",
                caption_bg="#FFFFFF",
                caption_border="rgba(17, 17, 17, 0.15)",
                caption_text="#111317",
                caption_highlight="#1D4ED8",
                watermark_color="rgba(255, 255, 255, 0.60)",
                progress_bar_bg="rgba(255, 255, 255, 0.16)",
                progress_bar_fill="#FBBF24",
                is_dark=True,
                background_css=_grid_bg("#1E2952", "rgba(255, 255, 255, 0.08)", 80, "radial-gradient(circle at 50% 25%, rgba(251, 191, 36, 0.16), transparent 62%)"),
                card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.42);
""",
            ),
        },
    ),

    "obsidian_kinetic": VisualTheme(
        id="obsidian_kinetic",
        name="Obsidian Kinetic",
        description="Deep midnight charcoal with electric cyan glow, arctic light shock act, and electric cobalt climax.",
        best_for=["ai", "futuristic", "deep_tech", "cybersecurity", "algorithms", "crypto"],
        colors=ThemeColors(
            canvas_bg="#0B0D12",
            grid_line="rgba(56, 189, 248, 0.08)",
            card_bg="#161D2C",
            card_border="rgba(34, 211, 238, 0.34)",
            ink_primary="#F9FAFB",
            ink_secondary="#CBD5E1",
            accent_primary="#22D3EE",
            accent_secondary="#F59E0B",
            accent_highlight="#10B981",
            caption_bg="#FFFFFF",
            caption_border="rgba(6, 182, 212, 0.45)",
            caption_text="#0B0D12",
            caption_highlight="#0284C7",
            watermark_color="rgba(255, 255, 255, 0.55)",
            progress_bar_bg="rgba(255, 255, 255, 0.14)",
            progress_bar_fill="#22D3EE",
            is_dark=True,
        ),
        typography=ThemeTypography(
            display_font="'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css=_grid_bg("#0B0D12", "rgba(56, 189, 248, 0.08)", 80, "radial-gradient(circle at 50% 25%, rgba(6, 182, 212, 0.20), transparent 62%)"),
        card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55), 0 0 32px rgba(6, 182, 212, 0.16);
""",
        glow_shadow="0 20px 48px rgba(6, 182, 212, 0.32)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#0B0D12",
                grid_line="rgba(56, 189, 248, 0.08)",
                card_bg="#161D2C",
                card_border="rgba(34, 211, 238, 0.34)",
                ink_primary="#F9FAFB",
                ink_secondary="#CBD5E1",
                accent_primary="#22D3EE",
                accent_secondary="#F59E0B",
                accent_highlight="#10B981",
                caption_bg="#FFFFFF",
                caption_border="rgba(6, 182, 212, 0.45)",
                caption_text="#0B0D12",
                caption_highlight="#0284C7",
                watermark_color="rgba(255, 255, 255, 0.55)",
                progress_bar_bg="rgba(255, 255, 255, 0.14)",
                progress_bar_fill="#22D3EE",
                is_dark=True,
                background_css=_grid_bg("#0B0D12", "rgba(56, 189, 248, 0.08)", 80, "radial-gradient(circle at 50% 25%, rgba(6, 182, 212, 0.20), transparent 62%)"),
            ),
            "high_contrast_light": ThemeColors(
                canvas_bg="#F3F6FA",
                grid_line="rgba(10, 15, 26, 0.07)",
                card_bg="#FFFFFF",
                card_border="rgba(10, 15, 26, 0.14)",
                ink_primary="#0A0F1A",
                ink_secondary="#475569",
                accent_primary="#0284C7",
                accent_secondary="#EA580C",
                accent_highlight="#059669",
                caption_bg="#0A0F1A",
                caption_border="rgba(34, 211, 238, 0.45)",
                caption_text="#FFFFFF",
                caption_highlight="#22D3EE",
                watermark_color="rgba(10, 15, 26, 0.52)",
                progress_bar_bg="rgba(10, 15, 26, 0.12)",
                progress_bar_fill="#0284C7",
                is_dark=False,
                background_css=_grid_bg("#F3F6FA", "rgba(10, 15, 26, 0.07)", 80, "radial-gradient(circle at 50% 22%, rgba(2, 132, 199, 0.10), transparent 60%)"),
                card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 22px 54px rgba(10, 15, 26, 0.10), 0 4px 12px rgba(10, 15, 26, 0.05);
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#0D2B52",
                grid_line="rgba(255, 255, 255, 0.10)",
                card_bg="#12396B",
                card_border="rgba(56, 189, 248, 0.48)",
                ink_primary="#FFFFFF",
                ink_secondary="#BAE6FD",
                accent_primary="#FBBF24",
                accent_secondary="#34D399",
                accent_highlight="#38BDF8",
                caption_bg="#FFFFFF",
                caption_border="#FBBF24",
                caption_text="#0B0D12",
                caption_highlight="#0369A1",
                watermark_color="rgba(255, 255, 255, 0.65)",
                progress_bar_bg="rgba(255, 255, 255, 0.18)",
                progress_bar_fill="#FBBF24",
                is_dark=True,
                background_css=_grid_bg("#0D2B52", "rgba(255, 255, 255, 0.10)", 72, "radial-gradient(circle at 50% 25%, rgba(251, 191, 36, 0.18), transparent 62%)"),
                card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 32px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35), 0 0 28px rgba(56, 189, 248, 0.16);
""",
            ),
        },
    ),

    "swiss_brutalist": VisualTheme(
        id="swiss_brutalist",
        name="Swiss Brutalist",
        description="Warm cream with 3px black borders, inverted ink-black brutalist act, and vermilion climax.",
        best_for=["contrarian", "opinion", "hot_takes", "rankings", "debates", "provocative"],
        colors=ThemeColors(
            canvas_bg="#F7F4EB",
            grid_line="#E5DECB",
            card_bg="#FFFFFF",
            card_border="#111111",
            ink_primary="#111111",
            ink_secondary="#374151",
            accent_primary="#1D4ED8",
            accent_secondary="#EA580C",
            accent_highlight="#FACC15",
            caption_bg="#111111",
            caption_border="#111111",
            caption_text="#FFFFFF",
            caption_highlight="#FACC15",
            watermark_color="rgba(17, 17, 17, 0.55)",
            progress_bar_bg="rgba(17, 17, 17, 0.14)",
            progress_bar_fill="#111111",
            is_dark=False,
        ),
        typography=ThemeTypography(
            display_font="'Space Grotesk', 'Inter', sans-serif",
            body_font="'Space Grotesk', 'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css=_dots_bg("#F7F4EB", "rgba(17, 17, 17, 0.25)"),
        card_style_css="""
  background: var(--card-bg);
  border: 3px solid var(--card-border);
  border-radius: 18px;
  box-shadow: 10px 10px 0px #111111;
""",
        glow_shadow="8px 8px 0px #111111",
        modes={
            "primary": ThemeColors(
                canvas_bg="#F7F4EB",
                grid_line="#E5DECB",
                card_bg="#FFFFFF",
                card_border="#111111",
                ink_primary="#111111",
                ink_secondary="#374151",
                accent_primary="#1D4ED8",
                accent_secondary="#EA580C",
                accent_highlight="#FACC15",
                caption_bg="#111111",
                caption_border="#111111",
                caption_text="#FFFFFF",
                caption_highlight="#FACC15",
                watermark_color="rgba(17, 17, 17, 0.55)",
                progress_bar_bg="rgba(17, 17, 17, 0.14)",
                progress_bar_fill="#111111",
                is_dark=False,
                background_css=_dots_bg("#F7F4EB", "rgba(17, 17, 17, 0.25)"),
            ),
            "dramatic_dark": ThemeColors(
                canvas_bg="#111111",
                grid_line="rgba(255, 255, 255, 0.10)",
                card_bg="#1D1D1F",
                card_border="#FACC15",
                ink_primary="#F7F4EB",
                ink_secondary="#D1D5DB",
                accent_primary="#FACC15",
                accent_secondary="#FB7185",
                accent_highlight="#38BDF8",
                caption_bg="#F7F4EB",
                caption_border="#111111",
                caption_text="#111111",
                caption_highlight="#1D4ED8",
                watermark_color="rgba(250, 204, 21, 0.65)",
                progress_bar_bg="rgba(255, 255, 255, 0.15)",
                progress_bar_fill="#FACC15",
                is_dark=True,
                background_css=_dots_bg("#111111", "rgba(255, 255, 255, 0.14)"),
                card_style_css="""
  background: var(--card-bg);
  border: 3px solid #FACC15;
  border-radius: 18px;
  box-shadow: 10px 10px 0px #FACC15;
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#C83E1B",
                grid_line="rgba(0, 0, 0, 0.15)",
                card_bg="#111111",
                card_border="#FFFFFF",
                ink_primary="#FFFFFF",
                ink_secondary="#FDE68A",
                accent_primary="#FACC15",
                accent_secondary="#FFFFFF",
                accent_highlight="#60A5FA",
                caption_bg="#FFFFFF",
                caption_border="#111111",
                caption_text="#111111",
                caption_highlight="#C83E1B",
                watermark_color="rgba(255, 255, 255, 0.72)",
                progress_bar_bg="rgba(0, 0, 0, 0.25)",
                progress_bar_fill="#FFFFFF",
                is_dark=True,
                background_css=_dots_bg("#C83E1B", "rgba(0, 0, 0, 0.25)"),
                card_style_css="""
  background: var(--card-bg);
  border: 3px solid #FFFFFF;
  border-radius: 18px;
  box-shadow: 10px 10px 0px rgba(0, 0, 0, 0.45);
""",
            ),
        },
    ),

    "broadcast_stadium": VisualTheme(
        id="broadcast_stadium",
        name="Broadcast Stadium",
        description="Slate sports arena with turf green, night-floodlight dark, and championship gold climax.",
        best_for=["sports", "football", "soccer", "championship", "rivalry", "countdown"],
        colors=ThemeColors(
            canvas_bg="#111827",
            grid_line="rgba(255, 255, 255, 0.06)",
            card_bg="#1F2937",
            card_border="rgba(16, 185, 129, 0.40)",
            ink_primary="#FFFFFF",
            ink_secondary="#9CA3AF",
            accent_primary="#10B981",
            accent_secondary="#F59E0B",
            accent_highlight="#EF4444",
            caption_bg="#FFFFFF",
            caption_border="#10B981",
            caption_text="#111827",
            caption_highlight="#047857",
            watermark_color="rgba(255, 255, 255, 0.50)",
            progress_bar_bg="rgba(255, 255, 255, 0.14)",
            progress_bar_fill="#10B981",
            is_dark=True,
        ),
        typography=ThemeTypography(
            display_font="'Oswald', 'Inter', sans-serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=Inter:wght@600;700;800;900&family=JetBrains+Mono:wght@600;700&display=swap",
        ),
        background_css=_grid_bg("#111827", "rgba(255, 255, 255, 0.05)", 64, "radial-gradient(circle at 50% 15%, rgba(16, 185, 129, 0.18), transparent 60%)"),
        card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 26px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.50), 0 0 28px rgba(16, 185, 129, 0.18);
""",
        glow_shadow="0 18px 44px rgba(16, 185, 129, 0.35)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#111827",
                grid_line="rgba(255, 255, 255, 0.06)",
                card_bg="#1F2937",
                card_border="rgba(16, 185, 129, 0.40)",
                ink_primary="#FFFFFF",
                ink_secondary="#9CA3AF",
                accent_primary="#10B981",
                accent_secondary="#F59E0B",
                accent_highlight="#EF4444",
                caption_bg="#FFFFFF",
                caption_border="#10B981",
                caption_text="#111827",
                caption_highlight="#047857",
                watermark_color="rgba(255, 255, 255, 0.50)",
                progress_bar_bg="rgba(255, 255, 255, 0.14)",
                progress_bar_fill="#10B981",
                is_dark=True,
                background_css=_grid_bg("#111827", "rgba(255, 255, 255, 0.05)", 64, "radial-gradient(circle at 50% 15%, rgba(16, 185, 129, 0.18), transparent 60%)"),
            ),
            "high_contrast_light": ThemeColors(
                canvas_bg="#F2F6F4",
                grid_line="rgba(15, 23, 42, 0.08)",
                card_bg="#FFFFFF",
                card_border="rgba(5, 150, 105, 0.28)",
                ink_primary="#0F172A",
                ink_secondary="#334155",
                accent_primary="#059669",
                accent_secondary="#D97706",
                accent_highlight="#DC2626",
                caption_bg="#0F172A",
                caption_border="#10B981",
                caption_text="#FFFFFF",
                caption_highlight="#34D399",
                watermark_color="rgba(15, 23, 42, 0.55)",
                progress_bar_bg="rgba(15, 23, 42, 0.12)",
                progress_bar_fill="#059669",
                is_dark=False,
                background_css=_grid_bg("#F2F6F4", "rgba(15, 23, 42, 0.06)", 64, "radial-gradient(circle at 50% 20%, rgba(5, 150, 105, 0.10), transparent 60%)"),
                card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 26px;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.10);
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#064E3B",
                grid_line="rgba(255, 255, 255, 0.09)",
                card_bg="#09664E",
                card_border="rgba(250, 204, 21, 0.52)",
                ink_primary="#FFFFFF",
                ink_secondary="#D1FAE5",
                accent_primary="#FACC15",
                accent_secondary="#34D399",
                accent_highlight="#FFFFFF",
                caption_bg="#FFFFFF",
                caption_border="#064E3B",
                caption_text="#022C22",
                caption_highlight="#047857",
                watermark_color="rgba(255, 255, 255, 0.65)",
                progress_bar_bg="rgba(255, 255, 255, 0.18)",
                progress_bar_fill="#FACC15",
                is_dark=True,
                background_css=_grid_bg("#064E3B", "rgba(255, 255, 255, 0.09)", 64, "radial-gradient(circle at 50% 20%, rgba(250, 204, 21, 0.20), transparent 60%)"),
            ),
        },
    ),

    "blueprint_lab": VisualTheme(
        id="blueprint_lab",
        name="Blueprint Lab",
        description="Drafting navy, crisp dark lab mode, and cobalt-paper contrast.",
        best_for=["engineering", "how_it_works", "architecture", "hardware", "infrastructure", "systems"],
        colors=ThemeColors(
            canvas_bg="#0F1E36",
            grid_line="rgba(255, 255, 255, 0.08)",
            card_bg="rgba(15, 30, 54, 0.92)",
            card_border="rgba(147, 197, 253, 0.34)",
            ink_primary="#F0F6FF",
            ink_secondary="#93C5FD",
            accent_primary="#38BDF8",
            accent_secondary="#FBBF24",
            accent_highlight="#FFFFFF",
            caption_bg="#FFFFFF",
            caption_border="#38BDF8",
            caption_text="#0F1E36",
            caption_highlight="#0284C7",
            watermark_color="rgba(147, 197, 253, 0.50)",
            progress_bar_bg="rgba(255, 255, 255, 0.12)",
            progress_bar_fill="#38BDF8",
            is_dark=True,
        ),
        typography=ThemeTypography(
            display_font="'JetBrains Mono', monospace",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600;700;800&family=Inter:wght@600;700;800&display=swap",
        ),
        background_css=_grid_bg("#0F1E36", "rgba(255, 255, 255, 0.08)", 48),
        card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 24px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.15);
""",
        glow_shadow="0 18px 42px rgba(56, 189, 248, 0.28)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#0F1E36",
                grid_line="rgba(147, 197, 253, 0.10)",
                card_bg="#162A4A",
                card_border="rgba(56, 189, 248, 0.38)",
                ink_primary="#F0F6FF",
                ink_secondary="#BAE6FD",
                accent_primary="#38BDF8",
                accent_secondary="#FBBF24",
                accent_highlight="#FFFFFF",
                caption_bg="#FFFFFF",
                caption_border="#38BDF8",
                caption_text="#0F1E36",
                caption_highlight="#0284C7",
                watermark_color="rgba(147, 197, 253, 0.58)",
                progress_bar_bg="rgba(255, 255, 255, 0.14)",
                progress_bar_fill="#38BDF8",
                is_dark=True,
                background_css=_grid_bg("#0F1E36", "rgba(147, 197, 253, 0.10)", 48),
            ),
            "high_contrast_light": ThemeColors(
                canvas_bg="#F0F6FF",
                grid_line="rgba(29, 78, 216, 0.08)",
                card_bg="#FFFFFF",
                card_border="#1D4ED8",
                ink_primary="#0F1E36",
                ink_secondary="#1E40AF",
                accent_primary="#1D4ED8",
                accent_secondary="#C2410C",
                accent_highlight="#047857",
                caption_bg="#0F1E36",
                caption_border="#1D4ED8",
                caption_text="#FFFFFF",
                caption_highlight="#38BDF8",
                watermark_color="rgba(15, 30, 54, 0.55)",
                progress_bar_bg="rgba(15, 30, 54, 0.12)",
                progress_bar_fill="#1D4ED8",
                is_dark=False,
                background_css=_grid_bg("#F0F6FF", "rgba(29, 78, 216, 0.08)", 48),
                card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 24px;
  box-shadow: 0 20px 48px rgba(15, 30, 54, 0.10);
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#143A75",
                grid_line="rgba(255, 255, 255, 0.11)",
                card_bg="#1C4B94",
                card_border="rgba(251, 191, 36, 0.50)",
                ink_primary="#FFFFFF",
                ink_secondary="#DBEAFE",
                accent_primary="#FBBF24",
                accent_secondary="#38BDF8",
                accent_highlight="#34D399",
                caption_bg="#FFFFFF",
                caption_border="#FBBF24",
                caption_text="#0F1E36",
                caption_highlight="#1D4ED8",
                watermark_color="rgba(255, 255, 255, 0.65)",
                progress_bar_bg="rgba(255, 255, 255, 0.16)",
                progress_bar_fill="#FBBF24",
                is_dark=True,
                background_css=_grid_bg("#143A75", "rgba(255, 255, 255, 0.10)", 48, "radial-gradient(circle at 50% 25%, rgba(56, 189, 248, 0.20), transparent 60%)"),
            ),
        },
    ),

    "warm_documentary": VisualTheme(
        id="warm_documentary",
        name="Warm Documentary",
        description="Parchment cream primary, deep forest espresso dramatic dark, and rich terracotta bold accent acts.",
        best_for=["history", "documentary", "psychology", "biography", "philosophy", "storytelling", "buffett", "investing"],
        colors=ThemeColors(
            canvas_bg="#F4EFE6",
            grid_line="rgba(74, 59, 50, 0.08)",
            card_bg="#FCFAF7",
            card_border="rgba(74, 59, 50, 0.16)",
            ink_primary="#231914",
            ink_secondary="#6B5E55",
            accent_primary="#C2593F",
            accent_secondary="#2C5E43",
            accent_highlight="#B48235",
            caption_bg="#111317",
            caption_border="rgba(255, 255, 255, 0.16)",
            caption_text="#FFFFFF",
            caption_highlight="#E5A93C",
            watermark_color="rgba(35, 25, 20, 0.48)",
            progress_bar_bg="rgba(74, 59, 50, 0.12)",
            progress_bar_fill="#C2593F",
            is_dark=False,
        ),
        typography=ThemeTypography(
            display_font="'Playfair Display', serif",
            body_font="'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,600;0,700;0,800;0,900;1,600&family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap",
        ),
        background_css=_dots_bg(
            "#F4EFE6",
            "rgba(74, 59, 50, 0.25)",
            "radial-gradient(circle at 30% 20%, rgba(194, 89, 63, 0.07), transparent 50%)",
        ),
        card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 28px;
  box-shadow: 0 20px 54px rgba(45, 35, 30, 0.10), 0 4px 12px rgba(45, 35, 30, 0.04);
""",
        glow_shadow="0 18px 40px rgba(194, 89, 63, 0.24)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#F4EFE6",
                grid_line="rgba(74, 59, 50, 0.08)",
                card_bg="#FCFAF7",
                card_border="rgba(74, 59, 50, 0.16)",
                ink_primary="#231914",
                ink_secondary="#6B5E55",
                accent_primary="#C2593F",
                accent_secondary="#2C5E43",
                accent_highlight="#B48235",
                caption_bg="#111317",
                caption_border="rgba(255, 255, 255, 0.16)",
                caption_text="#FFFFFF",
                caption_highlight="#E5A93C",
                watermark_color="rgba(35, 25, 20, 0.48)",
                progress_bar_bg="rgba(74, 59, 50, 0.12)",
                progress_bar_fill="#C2593F",
                is_dark=False,
                background_css=_dots_bg(
                    "#F4EFE6",
                    "rgba(74, 59, 50, 0.25)",
                    "radial-gradient(circle at 30% 20%, rgba(194, 89, 63, 0.07), transparent 50%)",
                ),
            ),
            "dramatic_dark": ThemeColors(
                canvas_bg="#11221A",
                grid_line="rgba(229, 169, 60, 0.10)",
                card_bg="#193025",
                card_border="rgba(229, 169, 60, 0.35)",
                ink_primary="#F7F3EA",
                ink_secondary="#CBD5C0",
                accent_primary="#E5A93C",
                accent_secondary="#6EE7B7",
                accent_highlight="#F87171",
                caption_bg="#F7F3EA",
                caption_border="rgba(229, 169, 60, 0.55)",
                caption_text="#11221A",
                caption_highlight="#9B3322",
                watermark_color="rgba(247, 243, 234, 0.55)",
                progress_bar_bg="rgba(247, 243, 234, 0.15)",
                progress_bar_fill="#E5A93C",
                is_dark=True,
                background_css=_dots_bg(
                    "#11221A",
                    "rgba(229, 169, 60, 0.18)",
                    "radial-gradient(circle at 50% 25%, rgba(229, 169, 60, 0.14), transparent 58%)",
                ),
                card_style_css="""
  background: var(--card-bg);
  border: 1.5px solid var(--card-border);
  border-radius: 28px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
""",
            ),
            "bold_accent": ThemeColors(
                canvas_bg="#8E2D1E",
                grid_line="rgba(247, 243, 234, 0.10)",
                card_bg="#6C2014",
                card_border="rgba(247, 243, 234, 0.30)",
                ink_primary="#FFFFFF",
                ink_secondary="#FDE8DC",
                accent_primary="#FACC15",
                accent_secondary="#A7F3D0",
                accent_highlight="#FFFFFF",
                caption_bg="#FFFFFF",
                caption_border="#6C2014",
                caption_text="#231914",
                caption_highlight="#8E2D1E",
                watermark_color="rgba(255, 255, 255, 0.60)",
                progress_bar_bg="rgba(255, 255, 255, 0.18)",
                progress_bar_fill="#FACC15",
                is_dark=True,
                background_css=_dots_bg(
                    "#8E2D1E",
                    "rgba(255, 255, 255, 0.20)",
                    "radial-gradient(circle at 50% 30%, rgba(250, 204, 21, 0.14), transparent 60%)",
                ),
                card_style_css="""
  background: var(--card-bg);
  border: 2px solid var(--card-border);
  border-radius: 28px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.40);
""",
            ),
        },
    ),
    "swiss_studio": VisualTheme(
        id="swiss_studio",
        name="Minimalist Kinetic UI (Swiss Studio)",
        description="Apple/Linear-grade off-white #F5F5F7 studio surface with radial dot-grid, deep charcoal ink, and extruded 3D black pills.",
        best_for=["tech", "github", "saas", "ai tools", "productivity", "listicles", "comparisons", "finance explainers"],
        colors=ThemeColors(
            canvas_bg="#F5F5F7",
            grid_line="#D1D5DB",
            card_bg="#FFFFFF",
            card_border="rgba(17, 17, 20, 0.08)",
            ink_primary="#111114",
            ink_secondary="#8E929B",
            accent_primary="#111114",
            accent_secondary="#2563EB",
            accent_highlight="#EF4444",
            caption_bg="#111114",
            caption_border="rgba(17, 17, 20, 0.14)",
            caption_text="#FFFFFF",
            caption_highlight="#60A5FA",
            watermark_color="rgba(17, 17, 20, 0.42)",
            progress_bar_bg="rgba(17, 17, 20, 0.10)",
            progress_bar_fill="#111114",
            is_dark=False,
        ),
        typography=ThemeTypography(
            display_font="'Plus Jakarta Sans', 'Inter', sans-serif",
            body_font="'Plus Jakarta Sans', 'Inter', sans-serif",
            mono_font="'JetBrains Mono', monospace",
            google_fonts_url="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800&family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap",
        ),
        background_css="""
  position: absolute;
  inset: -192px;
  background-color: #F5F5F7;
  background-image: radial-gradient(#D1D5DB 1.5px, transparent 1.5px);
  background-size: 28px 28px;
  -webkit-mask-image: radial-gradient(circle at 50% 45%, rgba(0, 0, 0, 1) 42%, rgba(0, 0, 0, 0.25) 86%);
  mask-image: radial-gradient(circle at 50% 45%, rgba(0, 0, 0, 1) 42%, rgba(0, 0, 0, 0.25) 86%);
  pointer-events: none;
  z-index: 0;
""",
        card_style_css="""
  background: #FFFFFF;
  border: 1px solid rgba(17, 17, 20, 0.08);
  border-radius: 26px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.08), 0 4px 12px rgba(0, 0, 0, 0.04);
""",
        glow_shadow="0 24px 60px rgba(0, 0, 0, 0.08), 0 4px 12px rgba(0, 0, 0, 0.04)",
        modes={
            "primary": ThemeColors(
                canvas_bg="#F5F5F7",
                grid_line="#D1D5DB",
                card_bg="#FFFFFF",
                card_border="rgba(17, 17, 20, 0.08)",
                ink_primary="#111114",
                ink_secondary="#8E929B",
                accent_primary="#111114",
                accent_secondary="#2563EB",
                accent_highlight="#EF4444",
                caption_bg="#111114",
                caption_border="rgba(17, 17, 20, 0.14)",
                caption_text="#FFFFFF",
                caption_highlight="#60A5FA",
                watermark_color="rgba(17, 17, 20, 0.42)",
                progress_bar_bg="rgba(17, 17, 20, 0.10)",
                progress_bar_fill="#111114",
                is_dark=False,
                background_css="""
  position: absolute;
  inset: -192px;
  background-color: #F5F5F7;
  background-image: radial-gradient(#D1D5DB 1.5px, transparent 1.5px);
  background-size: 28px 28px;
  pointer-events: none;
  z-index: 0;
""",
            ),
            "elevated_white": ThemeColors(
                canvas_bg="#FFFFFF",
                grid_line="#E5E7EB",
                card_bg="#F9FAFB",
                card_border="rgba(17, 17, 20, 0.08)",
                ink_primary="#111114",
                ink_secondary="#6B7280",
                accent_primary="#111114",
                accent_secondary="#2563EB",
                accent_highlight="#EF4444",
                caption_bg="#111114",
                caption_border="rgba(17, 17, 20, 0.14)",
                caption_text="#FFFFFF",
                caption_highlight="#60A5FA",
                watermark_color="rgba(17, 17, 20, 0.42)",
                progress_bar_bg="rgba(17, 17, 20, 0.10)",
                progress_bar_fill="#111114",
                is_dark=False,
                background_css=_dots_bg("#FFFFFF", "#E2E8F0", "radial-gradient(circle at 50% 35%, rgba(37, 99, 235, 0.06), transparent 60%)"),
            ),
            "contrast_slate": ThemeColors(
                canvas_bg="#ECEEF2",
                grid_line="#CBD5E1",
                card_bg="#FFFFFF",
                card_border="rgba(17, 17, 20, 0.10)",
                ink_primary="#111114",
                ink_secondary="#64748B",
                accent_primary="#111114",
                accent_secondary="#2563EB",
                accent_highlight="#EF4444",
                caption_bg="#111114",
                caption_border="rgba(17, 17, 20, 0.14)",
                caption_text="#FFFFFF",
                caption_highlight="#60A5FA",
                watermark_color="rgba(17, 17, 20, 0.45)",
                progress_bar_bg="rgba(17, 17, 20, 0.12)",
                progress_bar_fill="#111114",
                is_dark=False,
                background_css=_dots_bg("#ECEEF2", "#CBD5E1", "radial-gradient(circle at 50% 45%, rgba(17, 17, 20, 0.04), transparent 58%)"),
            ),
        },
    ),
}


def get_theme(theme_id: str) -> VisualTheme:
    return THEMES.get(theme_id, THEMES["editorial_matte"])


def detect_theme_for_topic(title: str, text: str, instructions: str = "") -> str:
    corpus = f"{title} {text} {instructions}".lower()

    scores = {
        "warm_documentary": sum(1 for k in (
            "buffett", "berkshire", "billionaire", "obituary", "farmland", "investor",
            "compounding", "biography", "century", "legacy", "1958", "1965", "omaha",
            "coca-cola", "cherry coke", "textile", "psychology", "empire"
        ) if k in corpus),
        "broadcast_stadium": sum(1 for k in (
            "football", "soccer", "stadium", "match", "league", "fifa", "score",
            "goal", "player", "championship", "madrid", "premier league", "world cup"
        ) if k in corpus),
        "obsidian_kinetic": sum(1 for k in (
            "ai", "model", "neural", "gpu", "cyber", "algorithm", "llm", "matrix",
            "agent", "robot", "automation", "ergo", "amazon", "aws", "trainium",
            "nitro", "weights", "open-weight", "tokens", "inference", "self-host",
            "parameters", "trillion", "anthropic", "openai", "benchmark"
        ) if k in corpus),
        "swiss_brutalist": sum(1 for k in (
            "contrarian", "myth", "worst", "lie", "stop", "never", "scam",
            "ranking", "rigged", "mistake", "unpopular"
        ) if k in corpus),
        "blueprint_lab": sum(1 for k in (
            "engine", "architecture", "hardware", "cpu", "compiler", "network",
            "protocol", "how it works", "infrastructure", "chip", "silicon"
        ) if k in corpus),
    }
    best_theme = max(scores, key=lambda k: scores[k])
    if scores[best_theme] > 0:
        return best_theme
    return "editorial_matte"


def export_themes_json(out_path: Optional[Path] = None) -> Path:
    target = out_path or (ROOT_DIR / ".agents" / "skills" / "viral-reelshort-director" / "resources" / "themes.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        theme_id: {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "best_for": t.best_for,
            "colors": asdict(t.colors),
            "modes": {m: asdict(mc) for m, mc in t.modes.items()},
            "fonts": asdict(t.typography),
        }
        for theme_id, t in THEMES.items()
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


if __name__ == "__main__":
    p = export_themes_json()
    print(f"Exported {len(THEMES)} 3-mode themes to {p}")
