import os
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image, ImageDraw, ImageFont

from .config import FONTS_DIR, TEMP_DIR, StylePreset, PRESET_SETTINGS


class EffectsEngine:
    def __init__(self, fonts_dir: Path = FONTS_DIR):
        self.fonts_dir = fonts_dir

    def create_hook_banner(
        self,
        text: str,
        output_path: Optional[Path] = None,
        bg_color: str = "#FFFF00",
        text_color: str = "#000000",
        width: int = 1000,
        height: int = 140,
        font_size: int = 48,
    ) -> Path:
        """
        Creates a high-contrast viral hook headline banner as a transparent PNG.
        Uses Pillow for rendering, with rounded edges and drop shadow.
        """
        if output_path is None:
            output_path = TEMP_DIR / "hook_banner.png"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Create transparent canvas with padding for shadow
        canvas_w = width + 40
        canvas_h = height + 40
        img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Try to load Impact or Arial Bold font
        font = None
        font_candidates = [
            self.fonts_dir / "Impact.ttf",
            self.fonts_dir / "ArialBold.ttf",
            Path("C:/Windows/Fonts/impact.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
        ]
        for fc in font_candidates:
            if fc.exists():
                try:
                    font = ImageFont.truetype(str(fc), font_size)
                    break
                except Exception:
                    continue

        if font is None:
            font = ImageFont.load_default()

        # Shadow box
        box_x0 = 20
        box_y0 = 20
        box_x1 = box_x0 + width
        box_y1 = box_y0 + height
        radius = 24

        # Draw subtle drop shadow
        draw.rounded_rectangle(
            [box_x0 + 4, box_y0 + 6, box_x1 + 4, box_y1 + 6],
            radius=radius,
            fill=(0, 0, 0, 140),
        )

        # Draw main pill banner
        draw.rounded_rectangle(
            [box_x0, box_y0, box_x1, box_y1],
            radius=radius,
            fill=bg_color,
            outline=(255, 255, 255, 180),
            width=3,
        )

        # Text bounding box calculation for centering
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        text_x = box_x0 + (width - text_w) // 2
        text_y = box_y0 + (height - text_h) // 2 - 4

        draw.text((text_x, text_y), text, font=font, fill=text_color)
        img.save(output_path, "PNG")
        return output_path

    @staticmethod
    def get_progress_bar_filter(duration: float, color: str = "0x00FFCC", height: int = 10, y: int = 1908) -> str:
        """FFmpeg drawbox filter expression for smooth animated timeline progress bar."""
        dur = max(0.1, duration)
        # Ensure w is at least 1 and capped at 1080 to prevent drawbox out-of-range errors at t=0 or t>dur
        return f"drawbox=x=0:y={y}:w='min(1080,max(1,t/{dur:.2f}*1080))':h={height}:color={color}:t=fill"

    @staticmethod
    def get_pillarbox_blur_filter(target_w: int = 1080, target_h: int = 1920) -> str:
        """
        FFmpeg filter complex string for converting horizontal 16:9 to vertical 9:16
        with a blurred enlarged background and crisp centered foreground.
        """
        filter_str = (
            f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=25:5[bg];"
            f"[0:v]scale={target_w}:-2:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
        )
        return filter_str

    @staticmethod
    def get_center_crop_filter(target_w: int = 1080, target_h: int = 1920) -> str:
        """FFmpeg filter for zooming and center-cropping to fill 9:16."""
        return f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"
