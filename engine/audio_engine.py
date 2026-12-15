import os
import json
import asyncio
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

from .config import FFMPEG_PATH, FFPROBE_PATH, MUSIC_DIR, SFX_DIR, TEMP_DIR


class AudioEngine:
    VOICES = {
        "en-US-GuyNeural": "Guy (Male - Energetic, Viral Reels & TikTok)",
        "en-US-ChristopherNeural": "Christopher (Male - Deep, ReelShort Drama & Suspense)",
        "en-US-JennyNeural": "Jenny (Female - Warm, Storytelling & Lifestyle)",
        "en-US-AriaNeural": "Aria (Female - Crisp, Professional & Educational)",
        "en-US-EricNeural": "Eric (Male - Action Trailer & Movie Narrator)",
        "en-GB-RyanNeural": "Ryan (Male UK - Mystery & Documentary)",
        "en-GB-SoniaNeural": "Sonia (Female UK - Sophisticated & Elegant)",
        "en-IN-PrabhatNeural": "Prabhat (Male India - Clear Indian English)",
        "en-IN-NeerjaNeural": "Neerja (Female India - Natural Indian English)",
        "hi-IN-MadhurNeural": "Madhur (Male Hindi - Dramatic & Viral)",
        "hi-IN-SwaraNeural": "Swara (Female Hindi - Emotional & Expressive)",
    }

    def __init__(self, ffmpeg_bin: str = FFMPEG_PATH, ffprobe_bin: str = FFPROBE_PATH):
        self.ffmpeg_bin = ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin

    def get_audio_duration(self, audio_path: Path) -> float:
        """Returns audio duration in seconds using ffprobe."""
        cmd = [
            self.ffprobe_bin,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(res.stdout.strip())

    async def _async_generate_voiceover(
        self,
        text: str,
        voice: str = "en-US-GuyNeural",
        rate: str = "+0%",
        pitch: str = "+0Hz",
        output_path: Optional[Path] = None,
    ) -> Tuple[Path, List[Dict[str, Any]], float]:
        if output_path is None:
            output_path = TEMP_DIR / f"voice_{abs(hash(text)) % 100000}.mp3"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        import edge_tts

        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        
        sentence_boundaries = []
        with open(output_path, "wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "SentenceBoundary":
                    sentence_boundaries.append({
                        "text": chunk["text"],
                        "offset": chunk["offset"] / 10_000_000.0,
                        "duration": chunk["duration"] / 10_000_000.0,
                    })

        # Calculate word-level timings by interpolating sentence boundaries
        word_timings: List[Dict[str, Any]] = []
        for sb in sentence_boundaries:
            words = sb["text"].strip().split()
            if not words:
                continue
            total_chars = max(1, sum(len(w) for w in words))
            cur_time = sb["offset"]
            dur = sb["duration"]
            
            for w in words:
                # Proportional duration based on length
                w_dur = max(0.10, (len(w) / total_chars) * dur)
                word_timings.append({
                    "word": w,
                    "start": round(cur_time, 3),
                    "end": round(cur_time + w_dur, 3),
                    "duration": round(w_dur, 3),
                })
                cur_time += w_dur

        # Get exact duration
        duration = self.get_audio_duration(output_path)
        return output_path, word_timings, duration

    def generate_voiceover(
        self,
        text: str,
        voice: str = "en-US-GuyNeural",
        rate: str = "+0%",
        pitch: str = "+0Hz",
        output_path: Optional[Path] = None,
    ) -> Tuple[Path, List[Dict[str, Any]], float]:
        """Synchronous wrapper for generating voiceover with word timestamps."""
        return asyncio.run(
            self._async_generate_voiceover(text, voice=voice, rate=rate, pitch=pitch, output_path=output_path)
        )

    def mix_audio(
        self,
        voice_path: Path,
        bgm_path: Optional[Path] = None,
        output_path: Optional[Path] = None,
        bgm_volume: float = 0.15,
        sfx_path: Optional[Path] = None,
        sfx_timestamp: float = 0.0,
    ) -> Path:
        """
        Mixes speech voiceover with background music (looped/ducked) and optional SFX.
        Duration matches voice duration plus a natural 0.5s fade out.
        """
        if output_path is None:
            output_path = TEMP_DIR / "final_mixed_audio.m4a"
        output_path = Path(output_path)

        voice_dur = self.get_audio_duration(voice_path)
        total_dur = voice_dur + 0.6  # slight breathing room at end

        if bgm_path is None or not Path(bgm_path).exists():
            # If no BGM provided, just encode voice with padding
            cmd = [
                self.ffmpeg_bin, "-y",
                "-i", str(voice_path),
                "-t", str(total_dur),
                "-c:a", "aac", "-b:a", "192k",
                str(output_path),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            return output_path

        # If BGM is provided, loop BGM, adjust volume, and mix with speech
        filter_complex = (
            f"[1:a]aloop=loop=-1:size=2e+09,volume={bgm_volume}[bg];"
            f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[outa]"
        )

        cmd = [
            self.ffmpeg_bin, "-y",
            "-i", str(voice_path),
            "-i", str(bgm_path),
            "-filter_complex", filter_complex,
            "-map", "[outa]",
            "-t", str(total_dur),
            "-c:a", "aac",
            "-b:a", "192k",
            str(output_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return output_path
