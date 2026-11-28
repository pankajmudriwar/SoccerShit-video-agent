"""
Viral ReelShort Studio - Verification Test Suite
Validates all subsystems: FFmpeg binary discovery, audio synthesis, caption generation,
effects compositing, and full 9:16 video export.
"""

import sys
import time
from pathlib import Path
from engine import (
    Config,
    StylePreset,
    FramingMode,
    AudioEngine,
    CaptionGenerator,
    VideoProcessor,
    EffectsEngine,
    ViralReelPipeline,
)


def run_tests():
    print("=" * 60)
    print("🎬 STARTING VIRAL REELSHORT STUDIO VIDEO ENGINE TESTS")
    print("=" * 60)

    config = Config()
    print(f"✓ Config initialized:")
    print(f"  • Resolution: {config.width}x{config.height} (9:16 Vertical)")
    print(f"  • FFmpeg: {config.ffmpeg_bin}")
    print(f"  • FFprobe: {config.ffprobe_bin}")

    # 1. Test Video Processor & Background Synthesis
    print("\n[1/5] Testing Video Processor...")
    processor = VideoProcessor(config.ffmpeg_bin, config.ffprobe_bin)
    bg_path = processor.generate_aesthetic_background(duration=3.0)
    assert bg_path.exists() and bg_path.stat().st_size > 0, "Background generation failed"
    info = processor.get_video_info(bg_path)
    assert info["width"] == 1080 and info["height"] == 1920, f"Incorrect dimensions: {info}"
    print(f"✓ Generated 1080x1920 background: {info['width']}x{info['height']} @ {info['fps']} fps")

    # 2. Test Audio Engine
    print("\n[2/5] Testing Audio Engine (edge-tts + word timings)...")
    audio_engine = AudioEngine(config.ffmpeg_bin, config.ffprobe_bin)
    test_script = "This is a viral test reel created with the ReelShort video engine."
    voice_path, word_timings, dur = audio_engine.generate_voiceover(
        text=test_script,
        voice="en-US-GuyNeural",
    )
    assert voice_path.exists() and voice_path.stat().st_size > 0, "Voice generation failed"
    assert len(word_timings) > 0, "Word timings were empty"
    print(f"✓ Synthesized speech ({dur:.2f}s) with {len(word_timings)} timed words")

    # 3. Test Caption Generator
    print("\n[3/5] Testing Caption Generator (.ass & .srt)...")
    caption_gen = CaptionGenerator(preset=StylePreset.HORMOZI_VIRAL)
    ass_path = caption_gen.generate_ass(word_timings)
    srt_path = caption_gen.generate_srt(word_timings)
    assert ass_path.exists() and ass_path.stat().st_size > 0, "ASS generation failed"
    assert srt_path.exists() and srt_path.stat().st_size > 0, "SRT generation failed"
    print(f"✓ Generated ASS ({ass_path.name}) and SRT ({srt_path.name})")

    # 4. Test Effects Engine
    print("\n[4/5] Testing Effects Engine (Hook Banner)...")
    effects = EffectsEngine()
    banner = effects.create_hook_banner("WAIT TILL THE END 😱", bg_color="#FFCC00")
    assert banner.exists() and banner.stat().st_size > 0, "Banner creation failed"
    print(f"✓ Rendered viral banner image: {banner.name}")

    # 5. Test Full End-to-End Pipeline
    print("\n[5/5] Testing Full End-to-End Video Pipeline...")
    pipeline = ViralReelPipeline(config)
    result = pipeline.build_reel(
        script_text="Stop scrolling! You won't believe what happened next in this micro-drama.",
        hook_title="DON'T SKIP THIS 🛑",
        preset=StylePreset.REELSHORT_SUSPENSE,
        framing=FramingMode.BLUR_PILLARBOX,
        include_progress_bar=True,
        include_hook_banner=True,
        include_bgm=True,
        output_filename="test_viral_reel.mp4",
    )

    out_video = Path(result["video_path"])
    out_thumb = Path(result["thumbnail_path"])
    assert out_video.exists() and out_video.stat().st_size > 0, "Final reel video missing"
    assert out_thumb.exists() and out_thumb.stat().st_size > 0, "Thumbnail missing"

    final_info = processor.get_video_info(out_video)
    print("\n" + "=" * 60)
    print("🎉 ALL TESTS PASSED SUCCESSFULLY!")
    print(f"  • Video File: {out_video.name} ({out_video.stat().st_size / 1024 / 1024:.2f} MB)")
    print(f"  • Resolution: {final_info['width']}x{final_info['height']} (Aspect ratio: {final_info['aspect_ratio']})")
    print(f"  • Duration:   {final_info['duration']:.2f}s")
    print(f"  • Render time: {result['render_time_seconds']}s")
    print(f"  • Thumbnail:  {out_thumb.name}")
    print("=" * 60)


if __name__ == "__main__":
    run_tests()
