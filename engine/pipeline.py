import os
import json
import time
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Callable

from .config import (
    Config,
    StylePreset,
    FramingMode,
    PRESET_SETTINGS,
    FFMPEG_PATH,
    FFPROBE_PATH,
    EXPORT_DIR,
    MUSIC_DIR,
    FONTS_DIR,
    TEMP_DIR,
    RAW_FOOTAGE_DIR,
)
from .audio_engine import AudioEngine
from .caption_generator import CaptionGenerator
from .effects import EffectsEngine
from .video_processor import VideoProcessor


def sanitize_ffmpeg_path(p: Path) -> str:
    """Escapes Windows path for FFmpeg filter arguments (subtitles filter, etc.)."""
    path_str = str(p.resolve()).replace("\\", "/")
    # Escape colons for ffmpeg filter arguments: C:/ -> C\:/
    if ":" in path_str:
        drive, rest = path_str.split(":", 1)
        path_str = f"{drive}\\:{rest}"
    return path_str


class ViralReelPipeline:
    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.audio_engine = AudioEngine(self.config.ffmpeg_bin, self.config.ffprobe_bin)
        self.effects = EffectsEngine(FONTS_DIR)
        self.processor = VideoProcessor(self.config.ffmpeg_bin, self.config.ffprobe_bin)

    def build_reel(
        self,
        script_text: str,
        video_input: Optional[Path] = None,
        voice: Optional[str] = None,
        preset: StylePreset = StylePreset.HORMOZI_VIRAL,
        framing: FramingMode = FramingMode.BLUR_PILLARBOX,
        hook_title: str = "WAIT TILL THE END 😱",
        include_hook_banner: bool = True,
        include_progress_bar: bool = True,
        include_bgm: bool = True,
        bgm_volume: Optional[float] = None,
        output_filename: Optional[str] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None,
    ) -> Dict[str, Any]:
        """
        End-to-End Automated Viral Reel Generation:
        1. Audio synthesis with word timestamps
        2. Audio ducking and BGM mixing
        3. ASS caption creation with active word highlighting
        4. Hook banner synthesis
        5. Video formatting (Pillarbox blur, center crop, or aesthetic background)
        6. Compositing and final render to Export/
        7. Thumbnail and metadata export
        """
        def update_progress(msg: str, frac: float):
            if progress_cb:
                progress_cb(msg, frac)
            print(f"[Pipeline] {msg} ({int(frac*100)}%)")

        start_time = time.time()
        preset_cfg = PRESET_SETTINGS[preset]
        selected_voice = voice or preset_cfg.default_voice

        # Output file destination
        if not output_filename:
            timestamp_str = time.strftime("%Y%m%d_%H%M%S")
            output_filename = f"viral_reel_{preset.value}_{timestamp_str}.mp4"
        
        output_video_path = EXPORT_DIR / output_filename
        output_thumb_path = output_video_path.with_suffix(".jpg")
        output_meta_path = output_video_path.with_suffix(".json")

        # -------------------------------------------------------------
        # 1. Voiceover Synthesis
        # -------------------------------------------------------------
        update_progress("Synthesizing voiceover with word timestamps...", 0.15)
        voice_path = TEMP_DIR / "speech.mp3"
        voice_path, word_timings, audio_dur = self.audio_engine.generate_voiceover(
            text=script_text,
            voice=selected_voice,
            output_path=voice_path,
        )
        total_duration = audio_dur + 0.6  # Room for closing beat

        # -------------------------------------------------------------
        # 2. Audio Mixing & Background Music
        # -------------------------------------------------------------
        update_progress("Mixing speech with background music...", 0.30)
        bgm_file = None
        if include_bgm and preset_cfg.bgm_file:
            bgm_candidate = MUSIC_DIR / preset_cfg.bgm_file
            if bgm_candidate.exists():
                bgm_file = bgm_candidate

        mixed_audio_path = TEMP_DIR / "mixed_audio.m4a"
        vol = bgm_volume if bgm_volume is not None else preset_cfg.bgm_volume
        self.audio_engine.mix_audio(
            voice_path=voice_path,
            bgm_path=bgm_file,
            output_path=mixed_audio_path,
            bgm_volume=vol,
        )

        # -------------------------------------------------------------
        # 3. Caption Generation
        # -------------------------------------------------------------
        update_progress("Generating animated viral captions...", 0.45)
        caption_gen = CaptionGenerator(preset=preset)
        ass_path = TEMP_DIR / "captions.ass"
        caption_gen.generate_ass(
            word_timings=word_timings,
            output_path=ass_path,
            words_per_chunk=3 if preset == StylePreset.HORMOZI_VIRAL else 4,
            vertical_pos=1220,
        )

        # -------------------------------------------------------------
        # 4. Hook Banner Generation
        # -------------------------------------------------------------
        banner_path = None
        if include_hook_banner and hook_title:
            update_progress("Creating viral hook headline banner...", 0.55)
            banner_path = self.effects.create_hook_banner(
                text=hook_title,
                output_path=TEMP_DIR / "hook_banner.png",
                bg_color=preset_cfg.hook_bg_color,
                text_color=preset_cfg.hook_text_color,
            )

        # -------------------------------------------------------------
        # 5. Video Source Preparation
        # -------------------------------------------------------------
        update_progress("Preparing video background and canvas...", 0.65)
        raw_source_path = None
        if video_input and Path(video_input).exists():
            raw_source_path = Path(video_input)
        else:
            # Check if any video exists in Raw Footage
            existing = list(RAW_FOOTAGE_DIR.glob("*.mp4")) + list(RAW_FOOTAGE_DIR.glob("*.mov"))
            if existing:
                raw_source_path = existing[0]
            else:
                # Synthesize aesthetic dynamic background
                raw_source_path = self.processor.generate_aesthetic_background(
                    output_path=TEMP_DIR / "synthetic_bg.mp4",
                    duration=total_duration + 1.0,
                    color_scheme="dark_purple" if preset == StylePreset.REELSHORT_SUSPENSE else "cyber_blue",
                )

        # -------------------------------------------------------------
        # 6. Master FFmpeg Compositing
        # -------------------------------------------------------------
        update_progress("Rendering vertical 9:16 video with hardware compositor...", 0.80)

        # Base framing filter
        if framing == FramingMode.BLUR_PILLARBOX:
            base_filter = self.effects.get_pillarbox_blur_filter(self.config.width, self.config.height)
        else:
            base_filter = f"[0:v]{self.effects.get_center_crop_filter(self.config.width, self.config.height)}[v]"

        # Subtitles filter
        safe_ass = sanitize_ffmpeg_path(ass_path)
        safe_fonts = sanitize_ffmpeg_path(FONTS_DIR)
        sub_filter = f"[v]subtitles='{safe_ass}':fontsdir='{safe_fonts}'[vsub]"

        # Hook banner overlay filter
        inputs = [
            self.config.ffmpeg_bin, "-y",
            "-stream_loop", "-1",  # loop footage if shorter than audio
            "-i", str(raw_source_path),
            "-i", str(mixed_audio_path),
        ]
        
        filter_parts = [base_filter, sub_filter]
        last_v = "vsub"

        if banner_path and banner_path.exists():
            inputs.extend(["-i", str(banner_path)])
            banner_input_idx = 2
            # Overlay banner centered at top (y=160)
            banner_filter = f"[{last_v}][{banner_input_idx}:v]overlay=(W-w)/2:160[vbanner]"
            filter_parts.append(banner_filter)
            last_v = "vbanner"

        if include_progress_bar:
            prog_filter = f"[{last_v}]{self.effects.get_progress_bar_filter(total_duration, color='0x00FFCC')}[vfinal]"
            filter_parts.append(prog_filter)
            last_v = "vfinal"
        else:
            # Rename last stage to vfinal
            filter_parts.append(f"[{last_v}]null[vfinal]")

        full_filter = ";".join(filter_parts)

        cmd = inputs + [
            "-filter_complex", full_filter,
            "-map", "[vfinal]",
            "-map", "1:a",
            "-t", str(total_duration),
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-ar", "44100",
            "-ac", "2",
            "-b:a", self.config.audio_bitrate,
            "-movflags", "+faststart",
            str(output_video_path),
        ]

        # Execute FFmpeg rendering
        render_res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if render_res.returncode != 0:
            print("[FFmpeg Error]:", render_res.stderr)
            raise RuntimeError(f"FFmpeg rendering failed: {render_res.stderr[-500:]}")

        # -------------------------------------------------------------
        # 7. Thumbnail & Metadata Export
        # -------------------------------------------------------------
        update_progress("Generating vertical thumbnail & metadata...", 0.95)
        self.processor.extract_thumbnail(output_video_path, output_thumb_path, timestamp=min(1.5, total_duration / 2))

        meta = {
            "title": hook_title,
            "script": script_text,
            "voice": selected_voice,
            "preset": preset.value,
            "framing": framing.value,
            "duration": total_duration,
            "resolution": f"{self.config.width}x{self.config.height}",
            "fps": self.config.fps,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "video_path": str(output_video_path),
            "thumbnail_path": str(output_thumb_path),
            "suggested_tags": ["#ViralReel", "#ReelShort", "#Shorts", "#Trending", f"#{preset.value}"],
        }
        with open(output_meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

        elapsed = round(time.time() - start_time, 2)
        update_progress(f"Reel successfully generated in {elapsed}s!", 1.0)

        meta["render_time_seconds"] = elapsed
        return meta
