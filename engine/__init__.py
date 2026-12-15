"""
Viral ReelShort Studio - Video Engine
High-performance automation engine for vertical viral short-form videos (Reels, TikToks, Shorts, ReelShort drama clips).
"""

import importlib

__version__ = "1.0.0"

_LAZY_EXPORTS = {
    "Config": (".config", "Config"),
    "StylePreset": (".config", "StylePreset"),
    "FramingMode": (".config", "FramingMode"),
    "PRESET_SETTINGS": (".config", "PRESET_SETTINGS"),
    "AudioEngine": (".audio_engine", "AudioEngine"),
    "CaptionGenerator": (".caption_generator", "CaptionGenerator"),
    "VideoProcessor": (".video_processor", "VideoProcessor"),
    "EffectsEngine": (".effects", "EffectsEngine"),
    "AIScriptWriter": (".ai_script_writer", "AIScriptWriter"),
    "ViralReelPipeline": (".pipeline", "ViralReelPipeline"),
}

__all__ = list(_LAZY_EXPORTS.keys())


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        mod_name, attr_name = _LAZY_EXPORTS[name]
        mod = importlib.import_module(mod_name, __name__)
        return getattr(mod, attr_name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
