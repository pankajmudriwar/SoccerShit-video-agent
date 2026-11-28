import os
import shutil
from pathlib import Path
from enum import Enum
from dataclasses import dataclass
from typing import Dict, Optional

# Workspace root
WORKSPACE_DIR = Path(__file__).resolve().parent.parent

# Core Directories
RAW_FOOTAGE_DIR = WORKSPACE_DIR / "Raw Footage"
EXPORT_DIR = WORKSPACE_DIR / "Export"
STYLE_REF_DIR = WORKSPACE_DIR / "Style Reference"
ASSETS_DIR = WORKSPACE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
SFX_DIR = ASSETS_DIR / "sfx"
MUSIC_DIR = ASSETS_DIR / "music"
TEMP_DIR = WORKSPACE_DIR / ".temp"

# Ensure dirs exist
for d in [RAW_FOOTAGE_DIR, EXPORT_DIR, STYLE_REF_DIR, ASSETS_DIR, FONTS_DIR, SFX_DIR, MUSIC_DIR, TEMP_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def locate_ffmpeg_bins():
    """Locates ffmpeg and ffprobe and adds their directory to PATH."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    winget_packages = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    
    bin_dirs = []
    if winget_packages.exists():
        matches = list(winget_packages.glob("**/ffmpeg-*-full_build/bin"))
        for m in matches:
            if (m / "ffmpeg.exe").exists():
                bin_dirs.append(m)

    for bd in bin_dirs:
        bd_str = str(bd)
        if bd_str not in os.environ.get("PATH", ""):
            os.environ["PATH"] = bd_str + os.pathsep + os.environ.get("PATH", "")

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    
    if not ffmpeg:
        for bd in bin_dirs:
            p = bd / "ffmpeg.exe"
            if p.exists():
                ffmpeg = str(p)
                break
                
    if not ffprobe:
        for bd in bin_dirs:
            p = bd / "ffprobe.exe"
            if p.exists():
                ffprobe = str(p)
                break

    # Fallback to imageio_ffmpeg if needed
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            ffmpeg = "ffmpeg"

    if not ffprobe:
        ffprobe = "ffprobe"

    return ffmpeg, ffprobe


FFMPEG_PATH, FFPROBE_PATH = locate_ffmpeg_bins()


class FramingMode(str, Enum):
    BLUR_PILLARBOX = "blur_pillarbox"  # Blurred enlarged background + centered original (Best for horizontal footage)
    CENTER_CROP = "center_crop"        # Zoom to fill 9:16 and center crop
    FIT_LETTERBOX = "fit_letterbox"    # Fit with black bars top/bottom (ideal for top hook banners)
    SPLIT_SCREEN = "split_screen"      # Two clips stacked vertically (e.g., reaction/gameplay)


class StylePreset(str, Enum):
    HORMOZI_VIRAL = "hormozi_viral"            # Punchy yellow/green word captions, high contrast, top hook, punch zooms
    REELSHORT_SUSPENSE = "reelshort_suspense"  # Cinematic drama, gold/white captions, slow push-in, suspense drone
    NEON_CYBER = "neon_cyber"                  # Glowing cyan/magenta captions, modern pulse progress bar
    MINIMAL_LUXURY = "minimal_luxury"          # Clean white serif/sans typography, subtle vignette


@dataclass
class PresetConfig:
    name: str
    primary_color: str      # Subtitle text color (ASS hex &H00BBGGRR)
    highlight_color: str    # Active word color
    outline_color: str      # Text outline color
    font_name: str
    font_size: int
    uppercase: bool
    punch_zooms: bool
    default_voice: str
    bgm_file: Optional[str] = None
    bgm_volume: float = 0.15
    hook_bg_color: str = "#FFCC00"
    hook_text_color: str = "#000000"


PRESET_SETTINGS: Dict[StylePreset, PresetConfig] = {
    StylePreset.HORMOZI_VIRAL: PresetConfig(
        name="Hormozi Viral",
        primary_color="&H00FFFFFF",      # White in ASS (&HAABBGGRR)
        highlight_color="&H0000FFFF",    # Yellow highlight
        outline_color="&H00000000",      # Thick black outline
        font_name="Impact",
        font_size=76,
        uppercase=True,
        punch_zooms=True,
        default_voice="en-US-GuyNeural",
        bgm_file="suspense_drone.wav",
        bgm_volume=0.15,
        hook_bg_color="#FFFF00",
        hook_text_color="#000000",
    ),
    StylePreset.REELSHORT_SUSPENSE: PresetConfig(
        name="ReelShort Micro-Drama",
        primary_color="&H00FFFFFF",      # Crisp White
        highlight_color="&H0033CCFF",    # Amber Gold
        outline_color="&H00000000",      # Black border
        font_name="Arial Bold",
        font_size=70,
        uppercase=True,
        punch_zooms=False,
        default_voice="en-US-ChristopherNeural",
        bgm_file="suspense_drone.wav",
        bgm_volume=0.20,
        hook_bg_color="#E50914",         # Cinematic Red
        hook_text_color="#FFFFFF",
    ),
    StylePreset.NEON_CYBER: PresetConfig(
        name="Neon Cyberpunk",
        primary_color="&H00FFFFFF",
        highlight_color="&H00FFFF00",    # Cyan (&H00FFFF00 in BGR)
        outline_color="&H00800080",      # Deep Purple outline
        font_name="Impact",
        font_size=78,
        uppercase=True,
        punch_zooms=True,
        default_voice="en-US-EricNeural",
        bgm_file="suspense_drone.wav",
        bgm_volume=0.18,
        hook_bg_color="#00F0FF",
        hook_text_color="#000000",
    ),
    StylePreset.MINIMAL_LUXURY: PresetConfig(
        name="Minimal Luxury",
        primary_color="&H00E0E0E0",
        highlight_color="&H00FFFFFF",
        outline_color="&H00101010",
        font_name="Arial Bold",
        font_size=62,
        uppercase=False,
        punch_zooms=False,
        default_voice="en-US-JennyNeural",
        bgm_file="suspense_drone.wav",
        bgm_volume=0.12,
        hook_bg_color="#FFFFFF",
        hook_text_color="#000000",
    ),
}


@dataclass
class Config:
    # Video Specs (9:16 vertical 1080x1920)
    width: int = 1080
    height: int = 1920
    fps: int = 30
    video_bitrate: str = "8M"
    audio_bitrate: str = "192k"
    audio_sample_rate: int = 44100
    
    # Presets & Modes
    default_preset: StylePreset = StylePreset.HORMOZI_VIRAL
    default_framing: FramingMode = FramingMode.BLUR_PILLARBOX
    
    # Binary paths
    ffmpeg_bin: str = FFMPEG_PATH
    ffprobe_bin: str = FFPROBE_PATH
    
    # Fonts
    font_impact: Path = FONTS_DIR / "Impact.ttf"
    font_arial_bold: Path = FONTS_DIR / "ArialBold.ttf"
