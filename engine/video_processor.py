import json
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional

from .config import FFMPEG_PATH, FFPROBE_PATH, TEMP_DIR, FramingMode


class VideoProcessor:
    def __init__(self, ffmpeg_bin: str = FFMPEG_PATH, ffprobe_bin: str = FFPROBE_PATH):
        self.ffmpeg_bin = ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin

    def get_video_info(self, video_path: Path) -> Dict[str, Any]:
        """Inspects video metadata via ffprobe."""
        cmd = [
            self.ffprobe_bin,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        data = json.loads(res.stdout)

        video_stream = None
        audio_stream = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video" and not video_stream:
                video_stream = stream
            elif stream.get("codec_type") == "audio" and not audio_stream:
                audio_stream = stream

        duration = float(data.get("format", {}).get("duration", 0.0))
        if duration == 0.0 and video_stream:
            duration = float(video_stream.get("duration", 0.0))

        width = int(video_stream.get("width", 0)) if video_stream else 0
        height = int(video_stream.get("height", 0)) if video_stream else 0

        # Parse FPS
        fps = 30.0
        if video_stream and "r_frame_rate" in video_stream:
            num, den = video_stream["r_frame_rate"].split("/")
            if float(den) > 0:
                fps = round(float(num) / float(den), 2)

        return {
            "path": str(video_path),
            "filename": Path(video_path).name,
            "duration": duration,
            "width": width,
            "height": height,
            "fps": fps,
            "has_audio": audio_stream is not None,
            "video_codec": video_stream.get("codec_name") if video_stream else None,
            "aspect_ratio": f"{width}:{height}" if width and height else "unknown",
            "is_vertical": height > width,
        }

    def generate_aesthetic_background(
        self,
        output_path: Optional[Path] = None,
        duration: float = 10.0,
        color_scheme: str = "dark_purple",
    ) -> Path:
        """
        Synthesizes an animated aesthetic vertical 1080x1920 video clip using FFmpeg.
        Allows testing and generation even without existing raw footage files.
        """
        if output_path is None:
            output_path = TEMP_DIR / "synthetic_bg.mp4"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Generates a subtle shifting geometric and gradient background
        # color scheme options
        if color_scheme == "dark_purple":
            c1, c2 = "0x120826", "0x341258"
        elif color_scheme == "cyber_blue":
            c1, c2 = "0x051329", "0x0f3460"
        else:
            c1, c2 = "0x1a1a1a", "0x333333"

        # FFmpeg geq / color gradient generator with slow oscillation
        filter_expr = (
            f"color=c={c1}:s=1080x1920:d={duration}[bg];"
            f"color=c={c2}:s=800x1200:d={duration},boxblur=80:5[blob];"
            f"[bg][blob]overlay=x='(W-w)/2+sin(t*0.5)*120':y='(H-h)/2+cos(t*0.5)*150'[outv]"
        )

        cmd = [
            self.ffmpeg_bin, "-y",
            "-filter_complex", filter_expr,
            "-map", "[outv]",
            "-t", str(duration),
            "-r", "30",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            str(output_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return output_path

    def extract_thumbnail(
        self,
        video_path: Path,
        output_path: Optional[Path] = None,
        timestamp: float = 1.0,
    ) -> Path:
        """Extracts a crisp JPG thumbnail at the given timestamp."""
        if output_path is None:
            output_path = Path(video_path).with_suffix(".jpg")
        output_path = Path(output_path)

        cmd = [
            self.ffmpeg_bin, "-y",
            "-ss", str(timestamp),
            "-i", str(video_path),
            "-vframes", "1",
            "-q:v", "2",
            str(output_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return output_path
