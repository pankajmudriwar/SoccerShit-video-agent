"""
Viral ReelShort Studio - Command Line Interface (CLI)
Create viral vertical 9:16 short-form reels directly from the terminal.
"""

import sys
import argparse
from pathlib import Path
from engine import (
    Config,
    StylePreset,
    FramingMode,
    PRESET_SETTINGS,
    AudioEngine,
    VideoProcessor,
    ViralReelPipeline,
    AIScriptWriter,
)
from engine.config import RAW_FOOTAGE_DIR, EXPORT_DIR


def print_header():
    print("=" * 65)
    print("🎬  VIRAL REELSHORT STUDIO - VIDEO ENGINE CLI")
    print("=" * 65)


def cmd_list(args):
    print_header()
    processor = VideoProcessor()
    
    print("\n📁 RAW FOOTAGE (Drop clips here: 'Raw Footage/'):")
    clips = list(RAW_FOOTAGE_DIR.glob("*.*"))
    clips = [c for c in clips if c.suffix.lower() in [".mp4", ".mov", ".mkv", ".avi", ".webm"]]
    if not clips:
        print("  (No clips found. Synthetic aesthetic backgrounds will be used automatically)")
    else:
        for c in clips:
            try:
                info = processor.get_video_info(c)
                print(f"  • {c.name:<25} {info['width']}x{info['height']} | {info['duration']:.1f}s | {info['fps']} fps")
            except Exception:
                print(f"  • {c.name:<25} ({c.stat().st_size / 1024 / 1024:.1f} MB)")

    print("\n🚀 EXPORTED REELS ('Export/'):")
    exports = list(EXPORT_DIR.glob("*.mp4"))
    if not exports:
        print("  (No exported reels yet. Run 'create' to generate one!)")
    else:
        for e in exports:
            try:
                info = processor.get_video_info(e)
                print(f"  • {e.name:<32} {info['width']}x{info['height']} | {info['duration']:.1f}s | {e.stat().st_size / 1024 / 1024:.2f} MB")
            except Exception:
                print(f"  • {e.name:<32} ({e.stat().st_size / 1024 / 1024:.2f} MB)")
    print()


def cmd_presets(args):
    print_header()
    print("\n🎨 AVAILABLE STYLE PRESETS:")
    for preset, cfg in PRESET_SETTINGS.items():
        print(f"  [{preset.value}] - {cfg.name}")
        print(f"    Font: {cfg.font_name} ({cfg.font_size}pt) | Default Voice: {cfg.default_voice}")
        print(f"    Hook Color: {cfg.hook_bg_color} | Subtitle Highlight: {cfg.highlight_color}")

    print("\n🎙️ POPULAR VOICES (edge-tts):")
    for v_id, desc in AudioEngine.VOICES.items():
        print(f"  • {v_id:<26} : {desc}")
    print()


def cmd_templates(args):
    print_header()
    writer = AIScriptWriter()
    print("\n📝 PRE-ENGINEERED VIRAL TEMPLATES:")
    for key in writer.list_templates():
        tmpl = writer.get_template(key)
        print(f"\n[{key.upper()}]")
        print(f"  Hook Title: {tmpl['title']}")
        print(f"  Preset:     {tmpl['preset']}")
        print(f"  Script:     \"{tmpl['script'][:90]}...\"")
        print(f"  Tags:       {' '.join(tmpl['tags'])}")
    print()


def cmd_create(args):
    print_header()
    writer = AIScriptWriter()

    # Determine script and hook
    script_text = args.script
    hook_title = args.hook

    if args.template:
        tmpl = writer.get_template(args.template)
        if not script_text:
            script_text = tmpl["script"]
        if not hook_title:
            hook_title = tmpl["title"]
        if not args.preset:
            args.preset = tmpl["preset"]

    if not script_text:
        print("Error: Please provide --script \"...\" or select --template <name>")
        print("Run 'python cli.py templates' to see available templates.")
        sys.exit(1)

    if not hook_title:
        hook_title = "WAIT TILL THE END 😱"

    preset_enum = StylePreset(args.preset) if args.preset else StylePreset.HORMOZI_VIRAL
    framing_enum = FramingMode(args.framing) if args.framing else FramingMode.BLUR_PILLARBOX

    print(f"\n🚀 Launching Viral Reel Pipeline:")
    print(f"  • Hook Title: {hook_title}")
    print(f"  • Preset:     {preset_enum.value}")
    print(f"  • Framing:    {framing_enum.value}")
    print(f"  • Voice:      {args.voice or 'Preset Default'}")
    print(f"  • Video In:   {args.video or 'Auto / Synthetic Aesthetic Background'}")

    pipeline = ViralReelPipeline()
    res = pipeline.build_reel(
        script_text=script_text,
        video_input=Path(args.video) if args.video else None,
        voice=args.voice,
        preset=preset_enum,
        framing=framing_enum,
        hook_title=hook_title,
        include_hook_banner=not args.no_banner,
        include_progress_bar=not args.no_progress,
        include_bgm=not args.no_bgm,
        output_filename=args.output,
    )

    print("\n" + "=" * 65)
    print("✅ REEL EXPORT COMPLETE!")
    print(f"  • File:       {res['video_path']}")
    print(f"  • Thumbnail:  {res['thumbnail_path']}")
    print(f"  • Duration:   {res['duration']:.1f}s")
    print(f"  • Render:     {res['render_time_seconds']}s")
    print("=" * 65 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Viral ReelShort Studio - Video Engine CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # list
    p_list = subparsers.add_parser("list", help="List raw footage and exported reels")
    p_list.set_defaults(func=cmd_list)

    # presets
    p_presets = subparsers.add_parser("presets", help="List style presets and voices")
    p_presets.set_defaults(func=cmd_presets)

    # templates
    p_templates = subparsers.add_parser("templates", help="List built-in viral templates")
    p_templates.set_defaults(func=cmd_templates)

    # create
    p_create = subparsers.add_parser("create", help="Create a viral reel")
    p_create.add_argument("--script", "-s", type=str, help="Narration script text")
    p_create.add_argument("--hook", "-k", type=str, help="Top hook headline banner text")
    p_create.add_argument("--template", "-t", type=str, help="Template key (e.g. billionaire_heir)")
    p_create.add_argument("--video", "-v", type=str, help="Path to raw footage file")
    p_create.add_argument("--preset", "-p", type=str, choices=[e.value for e in StylePreset], help="Style preset")
    p_create.add_argument("--framing", "-f", type=str, choices=[e.value for e in FramingMode], help="Framing mode")
    p_create.add_argument("--voice", type=str, help="Neural voice name (e.g. en-US-GuyNeural)")
    p_create.add_argument("--output", "-o", type=str, help="Output MP4 filename in Export/")
    p_create.add_argument("--no-banner", action="store_true", help="Omit top hook banner")
    p_create.add_argument("--no-progress", action="store_true", help="Omit bottom progress bar")
    p_create.add_argument("--no-bgm", action="store_true", help="Omit background music")
    p_create.set_defaults(func=cmd_create)

    # test
    p_test = subparsers.add_parser("test", help="Run verification test suite")
    p_test.set_defaults(func=lambda args: __import__("test_engine").run_tests())

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
