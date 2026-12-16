"""
High-Retention Long-Form Director & Chapter TTS (`worker/longform_director.py`).
Completely isolated from 9:16 Shorts (`scene_artist.py`).
Generates 6-8 chapter (~950-1250 word) widescreen storyboards with 20-30s visual
pattern interrupts, sequential chapter Gemini 3.8 TTS, 0.35s breathing pauses, and
exact `00:00` YouTube chapter timestamps.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

try:
    from worker.llm_router import call_with_fallback
    from worker.director_agent import extract_word_timestamps, synthesize_and_clean_audio
except ImportError:
    from llm_router import call_with_fallback
    from director_agent import extract_word_timestamps, synthesize_and_clean_audio


BeatType = Literal["if_diagram", "code_walkthrough", "evidence_capture", "chapter_card"]
DiagramKind = Literal["isoStack", "flowPath", "odometer", "depthBars"]


class LongformBeatSchema(BaseModel):
    beat_type: BeatType
    headline: str
    sublabel: str = ""
    spoken_text: str
    delivery_style: str = "crisp, conversational developer educator, steady studio energy"
    diagram_kind: DiagramKind = "flowPath"
    code_lines: List[str] = Field(default_factory=list)
    source_url: str = ""
    metric_value: str = ""
    metric_label: str = ""


class LongformChapterSchema(BaseModel):
    chapter_title: str
    takeaway_rule: str = ""
    beats: List[LongformBeatSchema] = Field(min_length=2, max_length=4)


class LongformStoryboardSchema(BaseModel):
    title: str
    hero_tool_name: str = "Local AI Stack"
    hero_domain: str = "github.com"
    thumbnail_metric: str = "$600 → $0"
    thumbnail_circled_word: str = "REPLACED"
    thumbnail_category: str = "ARCHITECTURE"
    yt_title: str
    yt_description: str
    yt_tags: List[str] = Field(default_factory=list)
    chapters: List[LongformChapterSchema] = Field(min_length=6, max_length=8)


def format_chapter_timestamp(seconds: float) -> str:
    """Format seconds into YouTube chapter `MM:SS` (always `00:00` for chapter 1)."""
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def build_youtube_chapters_text(chapters: List[Dict[str, Any]]) -> str:
    """Build YouTube description `00:00 Chapter Title` block from timed chapters."""
    lines: List[str] = []
    for idx, ch in enumerate(chapters):
        ts = "00:00" if idx == 0 else format_chapter_timestamp(float(ch.get("start_sec") or 0.0))
        title = str(ch.get("chapter_title") or f"Chapter {idx + 1}").strip()
        lines.append(f"{ts} {title}")
    return "\n".join(lines)


def _fallback_longform_storyboard(source_text: str, pitch: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    title = (pitch or {}).get("title") or (source_text.strip().splitlines()[0][:80] if source_text.strip() else "Local-First AI Engineering Breakdown")
    outline = (pitch or {}).get("chapter_outline") or [
        "The Hidden Cost Paradox",
        "Why Legacy Pipelines Stall",
        "Core Architecture Breakdown",
        "Live CLI & Config Walkthrough",
        "Real Latency & Cost Numbers",
        "Production Rules & Full Guide",
    ]
    while len(outline) < 6:
        outline.append(f"Deep Dive Part {len(outline) + 1}")
    outline = outline[:8]

    chapters: List[Dict[str, Any]] = []
    beat_cycle: List[BeatType] = ["if_diagram", "code_walkthrough", "evidence_capture"]
    diagram_cycle: List[DiagramKind] = ["odometer", "isoStack", "flowPath", "depthBars"]
    for idx, ch_title in enumerate(outline):
        if idx == 0:
            beats = [
                {
                    "beat_type": "if_diagram",
                    "headline": "The $600/Month Stack Paradox",
                    "sublabel": "Cloud Wrapper Overhead vs Local Execution",
                    "spoken_text": f"Most teams assume {title} requires massive cloud spend, yet local-first tooling cuts recurring overhead dramatically. Stick around until the final chapter for the exact deployment blueprint.",
                    "delivery_style": "hooked, energetic, curious paradox delivery",
                    "diagram_kind": "odometer",
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "$600 → $0",
                    "metric_label": "Monthly SaaS Bill",
                },
                {
                    "beat_type": "evidence_capture",
                    "headline": "Open-Source Momentum",
                    "sublabel": "Verified GitHub & Developer Benchmarks",
                    "spoken_text": "We're seeing thousands of engineers migrate core workflows off brittle cloud wrappers into deterministic local pipelines.",
                    "delivery_style": "grounded, analytical narrator",
                    "diagram_kind": "flowPath",
                    "code_lines": [],
                    "source_url": "https://github.com/trending",
                    "metric_value": "",
                    "metric_label": "",
                },
            ]
        elif idx == len(outline) - 1:
            beats = [
                {
                    "beat_type": "chapter_card",
                    "headline": ch_title,
                    "sublabel": "Synthesis & Decision Framework",
                    "spoken_text": "Let's pull every piece together into one clean decision rule you can ship today.",
                    "delivery_style": "confident concluding studio tone",
                    "diagram_kind": "flowPath",
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "",
                    "metric_label": "",
                },
                {
                    "beat_type": "if_diagram",
                    "headline": "Full Pillar Guide on FetchUp",
                    "sublabel": "fetchup.xyz/category/technology/",
                    "spoken_text": "Grab the complete architecture notes, commands, and benchmark links in our written pillar guide at fetchup.xyz/category/technology/.",
                    "delivery_style": "warm, clear call to action",
                    "diagram_kind": "flowPath",
                    "code_lines": [],
                    "source_url": "https://fetchup.xyz/category/technology/",
                    "metric_value": "",
                    "metric_label": "",
                },
            ]
        else:
            b1 = beat_cycle[idx % len(beat_cycle)]
            b2 = beat_cycle[(idx + 1) % len(beat_cycle)]
            beats = [
                {
                    "beat_type": "chapter_card",
                    "headline": ch_title,
                    "sublabel": f"Chapter {idx + 1:02d}",
                    "spoken_text": f"Now let's break down {ch_title} and see where real bottlenecks hide.",
                    "delivery_style": "clear chapter transition",
                    "diagram_kind": "flowPath",
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "",
                    "metric_label": "",
                },
                {
                    "beat_type": b1,
                    "headline": f"{ch_title}: Mechanism",
                    "sublabel": "Deterministic Execution Layer",
                    "spoken_text": "Instead of chaining opaque API calls, each stage emits typed artifacts with predictable latency and zero silent retries.",
                    "delivery_style": "focused technical explainer",
                    "diagram_kind": diagram_cycle[idx % len(diagram_cycle)],
                    "code_lines": ["$ stack init --local", "✓ Loaded quantized index (142ms)", "✓ Verified deterministic schema"],
                    "source_url": "https://github.com",
                    "metric_value": "142ms",
                    "metric_label": "Cold Start",
                },
                {
                    "beat_type": b2,
                    "headline": f"{ch_title}: Benchmark",
                    "sublabel": "Measured Throughput",
                    "spoken_text": "That single change cuts round-trip latency by more than half while keeping your data completely on your own machine.",
                    "delivery_style": "crisp punchy emphasis",
                    "diagram_kind": diagram_cycle[(idx + 1) % len(diagram_cycle)],
                    "code_lines": ["pipeline.run(batch_size=32, local=True)", "# Latency: 38ms p95 | Cost: $0.00"],
                    "source_url": "https://github.com",
                    "metric_value": "38ms",
                    "metric_label": "p95 Latency",
                },
            ]

        chapters.append({
            "chapter_index": idx + 1,
            "chapter_title": ch_title,
            "takeaway_rule": f"Rule #{idx + 1}: Keep execution deterministic and measurable.",
            "beats": beats,
        })

    return _finalize_timing_estimates({
        "title": title,
        "format_mode": "long_16x9",
        "hero_tool_name": "Local AI Stack",
        "hero_domain": "github.com",
        "thumbnail_metric": (pitch or {}).get("thumbnail_metric") or "$600 → $0",
        "thumbnail_circled_word": (pitch or {}).get("thumbnail_circled_word") or "REPLACED",
        "thumbnail_category": "ARCHITECTURE",
        "yt_title": title[:95],
        "yt_description": f"{title}\n\nFull written guide: https://fetchup.xyz/category/technology/",
        "yt_tags": ["AI Engineering", "Open Source", "Developer Tools", "Architecture"],
        "chapters": chapters,
    })


def _finalize_timing_estimates(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Assign initial proportional start_sec/end_sec per chapter and beat (refined after TTS)."""
    cursor = 0.0
    chapters = sb_dict.get("chapters") or []
    for idx, ch in enumerate(chapters):
        ch["chapter_index"] = idx + 1
        ch_start = cursor
        for beat in ch.get("beats") or []:
            words = len(str(beat.get("spoken_text") or "").split())
            # 2.5 words/sec ~ natural narrator pace, clamped to 2.5s for chapter_card or 18-32s for content
            if beat.get("beat_type") == "chapter_card":
                dur = max(2.5, min(6.0, round(words / 2.6, 2)))
            else:
                dur = max(12.0, min(32.0, round(max(words, 28) / 2.5, 2)))
            beat["start_sec"] = round(cursor, 2)
            cursor = round(cursor + dur, 2)
            beat["end_sec"] = cursor
        ch["start_sec"] = round(ch_start, 2)
        ch["end_sec"] = round(cursor, 2)
        ch["spoken_text"] = " ".join(str(b.get("spoken_text") or "").strip() for b in (ch.get("beats") or [])).strip()
        cursor = round(cursor + 0.35, 2)  # 0.35s breathing pause between chapters

    sb_dict["format_mode"] = "long_16x9"
    sb_dict["total_duration_sec"] = round(cursor, 2)
    sb_dict["chapter_timestamps_text"] = build_youtube_chapters_text(chapters)
    return sb_dict


def direct_longform_storyboard(
    genai_client: Any,
    source_text: str,
    instructions: str = "",
    pitch: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Generate a 6-8 chapter (~950-1250 word) widescreen storyboard with 20-30s visual
    pattern interrupts (`if_diagram`, `code_walkthrough`, `evidence_capture`, `chapter_card`).
    """
    prompt = (
        "You are a Top-1% YouTube Long-Form Tech Educator & Motion Director (6-9 min, 16:9 widescreen).\n"
        "Write a high-retention storyboard totaling ~950-1,250 spoken words across 6-8 chapters.\n"
        "RETENTION RULES:\n"
        "- Chapter 1 (0:00-0:35): Paradox Hook + Open Loop teasing the final chapter payoff.\n"
        "- Chapters 2-6: Each focuses on ONE concrete mechanism/tool/benchmark, ends with a sharp rule of thumb, "
        "and transitions with curiosity.\n"
        "- Final Chapter: Synthesis + CTA to full written pillar guide at fetchup.xyz/category/technology/.\n"
        "- Use spoken human cadence: contractions, punchy 4-12 word contrast, ZERO robotic phrases like "
        "'Furthermore', 'In conclusion', or 'In today's fast-paced world'.\n"
        "- Divide EVERY chapter into 2-3 visual pattern-interrupt beats (50-75 spoken words each for content beats, "
        "8-15 words for brief `chapter_card` dividers) mixing `if_diagram`, `code_walkthrough`, `evidence_capture`, "
        "and `chapter_card`.\n"
        "- Include `thumbnail_metric` (2-3 words), `thumbnail_circled_word` (1 uppercase word), `thumbnail_category`.\n\n"
        f"Source brief:\n{source_text[:4500]}\n\n"
        f"Extra instructions:\n{instructions[:800] or '(none)'}\n\n"
        "Return strict JSON matching the schema."
    )
    try:
        resp = call_with_fallback(
            role="story_writer",
            contents=prompt,
            response_schema=LongformStoryboardSchema,
            temperature=0.45,
            max_output_tokens=8192,
        )
        raw_text = getattr(resp, "text", "") or ""
        if raw_text:
            parsed = LongformStoryboardSchema.model_validate_json(raw_text)
            sb_dict = parsed.model_dump()
            return _finalize_timing_estimates(sb_dict)
    except Exception as exc:
        print(f"[LongformDirector] LLM storyboard fallback triggered: {exc}")

    return _fallback_longform_storyboard(source_text, pitch=pitch)


def synthesize_longform_chapters_audio(
    storyboard: Dict[str, Any],
    work_dir: Path,
    voice_preset: str = "fenrir_investigative",
) -> Dict[str, Any]:
    """
    Synthesize each chapter sequentially with Gemini 3.8 TTS (falling back to Kokoro/Edge),
    align words via faster-whisper, and concatenate chapters with 0.35s breathing pauses.
    """
    chapters_dir = work_dir / "chapters_audio"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    chapters = storyboard.get("chapters") or []
    pause_wav = chapters_dir / "pause_350ms.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "0.35", str(pause_wav),
        ],
        capture_output=True, text=True,
    )

    concat_inputs: List[Path] = []
    cursor = 0.0
    all_words: List[Dict[str, Any]] = []

    for idx, ch in enumerate(chapters):
        ch_dir = chapters_dir / f"ch_{idx + 1:02d}"
        ch_dir.mkdir(parents=True, exist_ok=True)
        beats = ch.get("beats") or []
        ch_text = " ".join(str(b.get("spoken_text") or "").strip() for b in beats).strip()
        narration_beats = [
            {
                "text": str(b.get("spoken_text") or "").strip(),
                "style": str(b.get("delivery_style") or "crisp conversational educator"),
            }
            for b in beats
            if str(b.get("spoken_text") or "").strip()
        ]

        ch_mp3 = synthesize_and_clean_audio(
            ch_text or ch.get("chapter_title") or f"Chapter {idx + 1}",
            ch_dir,
            narration_beats=narration_beats,
            voice_preset=voice_preset,
        )
        ts_data = extract_word_timestamps(ch_mp3, ch_dir / "timestamps.json", canonical_script=ch_text)
        ch_dur = float(ts_data.get("duration") or 0.0)
        if ch_dur <= 0.5:
            ch_dur = max(4.0, len(ch_text.split()) / 2.5)

        ch_wav = ch_dir / "chapter.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(ch_mp3), "-ar", "44100", "-ac", "2", str(ch_wav)],
            capture_output=True, text=True,
        )
        concat_inputs.append(ch_wav if ch_wav.exists() else ch_mp3)
        if idx < len(chapters) - 1 and pause_wav.exists():
            concat_inputs.append(pause_wav)

        # Update exact chapter & beat timestamps based on word counts inside chapter
        ch["start_sec"] = round(cursor, 2)
        ch["audio_path"] = str(concat_inputs[-2] if idx < len(chapters) - 1 and pause_wav.exists() else concat_inputs[-1])
        total_words = max(1, sum(len(str(b.get("spoken_text") or "").split()) for b in beats))
        beat_cursor = cursor
        for b_idx, beat in enumerate(beats):
            bw = max(1, len(str(beat.get("spoken_text") or "").split()))
            b_dur = (ch_dur * (bw / total_words)) if b_idx < len(beats) - 1 else max(0.5, (cursor + ch_dur) - beat_cursor)
            beat["start_sec"] = round(beat_cursor, 2)
            beat_cursor = round(beat_cursor + b_dur, 2)
            beat["end_sec"] = round(beat_cursor, 2)

        for w in ts_data.get("words") or []:
            all_words.append({
                "word": w.get("word", ""),
                "start": round(cursor + float(w.get("start") or 0.0), 3),
                "end": round(cursor + float(w.get("end") or 0.0), 3),
            })

        ch["end_sec"] = round(cursor + ch_dur, 2)
        cursor = round(cursor + ch_dur + (0.35 if idx < len(chapters) - 1 else 0.0), 2)

    # Concatenate all chapter audio + 0.35s pauses into master narration MP3
    concat_list = chapters_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in concat_inputs),
        encoding="utf-8",
    )
    full_mp3 = work_dir / "longform_voiceover.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:a", "libmp3lame", "-b:a", "192k", str(full_mp3),
        ],
        capture_output=True, text=True,
    )

    ts_master = work_dir / "longform_timestamps.json"
    ts_master.write_text(
        json.dumps({"duration": round(cursor, 3), "words": all_words}, indent=2),
        encoding="utf-8",
    )

    storyboard["total_duration_sec"] = round(cursor, 2)
    storyboard["chapter_timestamps_text"] = build_youtube_chapters_text(chapters)
    return {
        "audio_path": full_mp3,
        "timestamps_path": ts_master,
        "duration_sec": round(cursor, 2),
        "storyboard": storyboard,
    }
