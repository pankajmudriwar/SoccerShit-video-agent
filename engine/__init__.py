"""
Viral ReelShort Studio - Video Engine
High-performance automation engine for vertical viral short-form videos (Reels, TikToks, Shorts, ReelShort drama clips).
"""

from .config import Config, StylePreset, FramingMode, PRESET_SETTINGS
from .audio_engine import AudioEngine
from .caption_generator import CaptionGenerator
from .video_processor import VideoProcessor
from .effects import EffectsEngine
from .ai_script_writer import AIScriptWriter
from .pipeline import ViralReelPipeline

__version__ = "1.0.0"
__all__ = [
    "Config",
    "StylePreset",
    "FramingMode",
    "PRESET_SETTINGS",
    "AudioEngine",
    "CaptionGenerator",
    "VideoProcessor",
    "EffectsEngine",
    "AIScriptWriter",
    "ViralReelPipeline",
]
