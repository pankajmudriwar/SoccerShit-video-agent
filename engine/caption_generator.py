import re
from pathlib import Path
from typing import List, Dict, Any, Optional

from .config import PRESET_SETTINGS, StylePreset, FONTS_DIR, TEMP_DIR


def format_ass_time(seconds: float) -> str:
    """Formats float seconds into ASS timestamp: H:MM:SS.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def format_srt_time(seconds: float) -> str:
    """Formats float seconds into SRT timestamp: HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    if ms >= 1000:
        ms = 999
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


class CaptionGenerator:
    def __init__(self, preset: StylePreset = StylePreset.HORMOZI_VIRAL):
        self.preset = preset
        self.preset_cfg = PRESET_SETTINGS[preset]

    def chunk_word_timings(
        self,
        word_timings: List[Dict[str, Any]],
        words_per_chunk: int = 3,
    ) -> List[List[Dict[str, Any]]]:
        """Groups individual word timings into small punchy phrases (2-4 words)."""
        chunks = []
        for i in range(0, len(word_timings), words_per_chunk):
            chunks.append(word_timings[i : i + words_per_chunk])
        return chunks

    def generate_ass(
        self,
        word_timings: List[Dict[str, Any]],
        output_path: Optional[Path] = None,
        words_per_chunk: int = 3,
        vertical_pos: int = 1200,
    ) -> Path:
        """
        Generates an Advanced SubStation Alpha (.ass) subtitle file with word-by-word
        karaoke highlighting in the specified viral style.
        """
        if output_path is None:
            output_path = TEMP_DIR / "captions.ass"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cfg = self.preset_cfg
        chunks = self.chunk_word_timings(word_timings, words_per_chunk=words_per_chunk)

        font_name = cfg.font_name
        font_size = cfg.font_size
        pri_col = cfg.primary_color
        high_col = cfg.highlight_color
        out_col = cfg.outline_color

        ass_lines = [
            "[Script Info]",
            "Title: Viral ReelShort Captions",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "PlayResX: 1080",
            "PlayResY: 1920",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            # Base Style
            f"Style: Default,{font_name},{font_size},{pri_col},&H000000FF,{out_col},&H90000000,-1,0,0,0,100,100,1,0,1,7,3,2,60,60,{1920 - vertical_pos},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]

        # For each chunk, highlight each word when its time comes
        for chunk in chunks:
            if not chunk:
                continue

            for active_idx, target_word in enumerate(chunk):
                start_t = format_ass_time(target_word["start"])
                end_t = format_ass_time(target_word["end"])
                
                # Build chunk text with highlighted active word
                formatted_words = []
                for idx, w in enumerate(chunk):
                    text = w["word"].upper() if cfg.uppercase else w["word"]
                    if idx == active_idx:
                        # Highlight active word with color tag and slight scale
                        formatted_words.append(r"{\c" + high_col + r"\fscx108\fscy108}" + text + r"{\r}")
                    else:
                        formatted_words.append(text)
                
                line_text = " ".join(formatted_words)
                ass_lines.append(f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{line_text}")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(ass_lines))

        return output_path

    def generate_srt(
        self,
        word_timings: List[Dict[str, Any]],
        output_path: Optional[Path] = None,
        words_per_chunk: int = 3,
    ) -> Path:
        """Generates standard SRT subtitles for external players."""
        if output_path is None:
            output_path = TEMP_DIR / "captions.srt"
        output_path = Path(output_path)

        chunks = self.chunk_word_timings(word_timings, words_per_chunk=words_per_chunk)
        srt_lines = []
        for i, chunk in enumerate(chunks, 1):
            if not chunk:
                continue
            start_t = format_srt_time(chunk[0]["start"])
            end_t = format_srt_time(chunk[-1]["end"])
            text = " ".join(w["word"] for w in chunk)
            if self.preset_cfg.uppercase:
                text = text.upper()
            srt_lines.append(f"{i}\n{start_t} --> {end_t}\n{text}\n")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(srt_lines))

        return output_path
