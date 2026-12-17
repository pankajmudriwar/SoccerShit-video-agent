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
import re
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
    diagram_nodes: List[str] = Field(default_factory=list)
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


_RAW_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_FETCHUP_URL_RE = re.compile(r"https?://(?:www\.)?fetchup\.xyz\S*", re.IGNORECASE)


def strip_raw_urls_from_speech(text: str) -> str:
    """Remove raw http/https URLs from spoken narration and on-screen captions."""
    if not text:
        return ""
    cleaned = _FETCHUP_URL_RE.sub("FetchUp", text)
    cleaned = _RAW_URL_RE.sub("the link in the description", cleaned)
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _extract_source_facts(source_text: str, instructions: str = "") -> Dict[str, Any]:
    """Extract real entities, URLs, commands, metrics, and sentences from user source text."""
    combined = f"{source_text or ''}\n{instructions or ''}".strip()
    urls = _RAW_URL_RE.findall(combined)
    metrics = re.findall(r"(?:\$\d[\d,.]*(?:[kKmMbB]|/mo)?|\d+(?:\.\d+)?%|\d+(?:\.\d+)?x|\d+\s?(?:ms|sec|s|min))", combined)
    code_tokens = re.findall(r"(?:`[^`]{3,60}`|\b[a-z0-9]+-[a-z0-9-]+\b)", combined)
    entities = re.findall(r"\b[A-Z][a-zA-Z0-9]+(?:\s+[A-Z0-9][a-zA-Z0-9.-]*){0,3}\b", combined)
    seen_ent: List[str] = []
    for e in entities + code_tokens:
        clean_e = e.strip("`.,:;() ")
        if len(clean_e) >= 3 and clean_e.lower() not in {"the", "and", "for", "with", "this", "that", "topic", "angle", "hook"}:
            if clean_e not in seen_ent:
                seen_ent.append(clean_e)

    raw_sentences = re.split(r"(?<=[.!?])\s+|\n+", strip_raw_urls_from_speech(source_text or ""))
    sentences = [s.strip(" -•*") for s in raw_sentences if len(s.strip(" -•*").split()) >= 5]
    return {
        "urls": list(dict.fromkeys(urls)),
        "metrics": list(dict.fromkeys(metrics)),
        "entities": seen_ent[:16],
        "sentences": sentences,
    }


def _fallback_longform_storyboard(
    source_text: str,
    instructions: str = "",
    pitch: Optional[Dict[str, Any]] = None,
    target_duration_min: int = 7,
) -> Dict[str, Any]:
    facts = _extract_source_facts(source_text, instructions)
    entities = facts["entities"] or ["Core Architecture", "Execution Engine", "Benchmark Suite"]
    sentences = facts["sentences"]
    urls = facts["urls"]
    metrics = facts["metrics"]

    first_line = strip_raw_urls_from_speech((source_text or "").strip().splitlines()[0] if (source_text or "").strip() else "")
    title = (pitch or {}).get("title") or (first_line[:80] if first_line else f"{entities[0]} Deep Dive")
    hero_tool = entities[0]

    outline = list((pitch or {}).get("chapter_outline") or [])
    if not outline:
        outline = [
            f"Why {hero_tool} Matters Right Now",
            f"{entities[1] if len(entities) > 1 else hero_tool}: Architecture",
            f"{entities[2] if len(entities) > 2 else 'Execution'} vs Legacy Approaches",
            "Workflow & Command Walkthrough",
            "Measured Trade-Offs & Limits",
            "Decision Framework & Full Guide",
        ]
    while len(outline) < 6:
        ent = entities[len(outline) % len(entities)]
        outline.append(f"{ent}: Practical Breakdown")
    outline = outline[:8]

    chapters: List[Dict[str, Any]] = []
    beat_cycle: List[BeatType] = ["if_diagram", "code_walkthrough", "evidence_capture"]
    diagram_cycle: List[DiagramKind] = ["odometer", "isoStack", "flowPath", "depthBars"]
    sent_idx = 0

    def _next_fact(default_text: str) -> str:
        nonlocal sent_idx
        if sent_idx < len(sentences):
            val = sentences[sent_idx]
            sent_idx += 1
            return val
        return default_text

    for idx, ch_title in enumerate(outline):
        ent = entities[idx % len(entities)]
        ent_next = entities[(idx + 1) % len(entities)]
        ch_metric = metrics[idx % len(metrics)] if metrics else f"Ch.{idx + 1}"
        ch_url = urls[idx % len(urls)] if urls else ""

        if idx == 0:
            hook_fact = _next_fact(
                f"{title} changes how engineers ship {ent} without hitting brittle manual bottlenecks."
            )
            loop_fact = _next_fact(
                f"By the final chapter, we will compare {ent} against {ent_next} so you know exactly which one fits production."
            )
            beats = [
                {
                    "beat_type": "if_diagram",
                    "headline": title[:54],
                    "sublabel": f"{ent} vs {ent_next}",
                    "spoken_text": strip_raw_urls_from_speech(hook_fact),
                    "delivery_style": "hooked, energetic, curious paradox delivery",
                    "diagram_kind": "odometer",
                    "diagram_nodes": [f"1. {ent}", f"2. {ent_next}", "3. Measured Trade-Offs"],
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": ch_metric,
                    "metric_label": ent[:24],
                },
                {
                    "beat_type": "evidence_capture" if ch_url else "if_diagram",
                    "headline": f"What Makes {ent} Different",
                    "sublabel": "Verified Architecture & Signals",
                    "spoken_text": strip_raw_urls_from_speech(loop_fact),
                    "delivery_style": "grounded, analytical narrator",
                    "diagram_kind": "flowPath",
                    "diagram_nodes": [f"{ent} Core", "Key Constraints", "Final Verdict"],
                    "code_lines": [],
                    "source_url": ch_url,
                    "metric_value": "",
                    "metric_label": "",
                },
            ]
        elif idx == len(outline) - 1:
            synth_fact = _next_fact(
                f"Choosing between {ent} and {ent_next} comes down to latency tolerance, setup complexity, and team control."
            )
            beats = [
                {
                    "beat_type": "chapter_card",
                    "headline": ch_title,
                    "sublabel": "Decision Framework",
                    "spoken_text": f"Here is how to decide on {ent} in practice.",
                    "delivery_style": "confident concluding studio tone",
                    "diagram_kind": "flowPath",
                    "diagram_nodes": [],
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "",
                    "metric_label": "",
                },
                {
                    "beat_type": "if_diagram",
                    "headline": "Full Written Guide on FetchUp",
                    "sublabel": "Architecture Notes & Links",
                    "spoken_text": strip_raw_urls_from_speech(
                        f"{synth_fact} Grab the full breakdown, commands, and source links on FetchUp."
                    ),
                    "delivery_style": "warm, clear call to action",
                    "diagram_kind": "flowPath",
                    "diagram_nodes": [f"Pick {ent} when speed matters", f"Pick {ent_next} for flexibility", "Read full guide on FetchUp"],
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "",
                    "metric_label": "",
                },
            ]
        else:
            b1 = beat_cycle[idx % len(beat_cycle)]
            b2 = beat_cycle[(idx + 1) % len(beat_cycle)]
            f1 = _next_fact(f"In {ch_title}, {ent} handles state transitions directly so downstream steps stay predictable.")
            f2 = _next_fact(f"When you pair {ent} with {ent_next}, you eliminate manual glue code while keeping edge cases visible.")
            beats = [
                {
                    "beat_type": "chapter_card",
                    "headline": ch_title,
                    "sublabel": f"Chapter {idx + 1:02d} • {ent}",
                    "spoken_text": f"Next up: {ch_title}.",
                    "delivery_style": "clear chapter transition",
                    "diagram_kind": "flowPath",
                    "diagram_nodes": [],
                    "code_lines": [],
                    "source_url": "",
                    "metric_value": "",
                    "metric_label": "",
                },
                {
                    "beat_type": b1,
                    "headline": f"{ch_title}: {ent}",
                    "sublabel": f"Stage {idx + 1} Mechanism",
                    "spoken_text": strip_raw_urls_from_speech(f1),
                    "delivery_style": "focused technical explainer",
                    "diagram_kind": diagram_cycle[idx % len(diagram_cycle)],
                    "diagram_nodes": [f"{ent} Input", f"{ch_title[:24]}", f"{ent_next} Output"],
                    "code_lines": [f"# {ch_title}", f"$ run {ent.lower().replace(' ', '-')} --verify", f"-> status: ok ({ch_metric})"],
                    "source_url": ch_url if b1 == "evidence_capture" else "",
                    "metric_value": ch_metric,
                    "metric_label": ch_title[:22],
                },
                {
                    "beat_type": b2,
                    "headline": f"{ent} vs {ent_next}",
                    "sublabel": f"Chapter {idx + 1} Trade-Offs",
                    "spoken_text": strip_raw_urls_from_speech(f2),
                    "delivery_style": "crisp punchy emphasis",
                    "diagram_kind": diagram_cycle[(idx + 1) % len(diagram_cycle)],
                    "diagram_nodes": [f"{ent} Path", "Latency & Control", f"{ent_next} Path"],
                    "code_lines": [f"# Compare {ent} vs {ent_next}", f"config.target = '{ent_next.lower().replace(' ', '_')}'", f"assert latency_ok('{ch_metric}')"],
                    "source_url": ch_url if b2 == "evidence_capture" else "",
                    "metric_value": f"#{idx + 1}",
                    "metric_label": ent_next[:22],
                },
            ]

        chapters.append({
            "chapter_index": idx + 1,
            "chapter_title": ch_title,
            "takeaway_rule": f"Rule #{idx + 1}: Match {ent} to your actual constraint.",
            "beats": beats,
        })

    return _finalize_timing_estimates(_enforce_anti_repetition_and_grounding({
        "title": title,
        "format_mode": "long_16x9",
        "target_duration_min": target_duration_min,
        "hero_tool_name": hero_tool,
        "hero_domain": "github.com",
        "thumbnail_metric": (pitch or {}).get("thumbnail_metric") or (metrics[0] if metrics else hero_tool[:14]),
        "thumbnail_circled_word": (pitch or {}).get("thumbnail_circled_word") or "BREAKDOWN",
        "thumbnail_category": "ARCHITECTURE",
        "yt_title": title[:95],
        "yt_description": f"{title}\n\nFull written guide: https://fetchup.xyz/category/technology/",
        "yt_tags": list(dict.fromkeys(entities[:5] + ["AI Engineering", "Developer Tools"])),
        "chapters": chapters,
    }, source_text))


def _enforce_anti_repetition_and_grounding(sb_dict: Dict[str, Any], source_text: str = "") -> Dict[str, Any]:
    """Strip raw URLs from spoken/caption text and prevent duplicate narration or card payloads."""
    seen_spoken: set[str] = set()
    seen_diagrams: set[tuple[str, ...]] = set()
    seen_code: set[tuple[str, ...]] = set()

    for ch_idx, ch in enumerate(sb_dict.get("chapters") or []):
        ch_title = str(ch.get("chapter_title") or f"Chapter {ch_idx + 1}").strip()
        ch["chapter_title"] = strip_raw_urls_from_speech(ch_title)
        for b_idx, beat in enumerate(ch.get("beats") or []):
            beat["headline"] = strip_raw_urls_from_speech(str(beat.get("headline") or ch_title))
            beat["sublabel"] = strip_raw_urls_from_speech(str(beat.get("sublabel") or ""))
            spoken = strip_raw_urls_from_speech(str(beat.get("spoken_text") or ""))
            norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm and norm in seen_spoken:
                spoken = f"{spoken} Specifically in {ch['chapter_title']}, that changes how {beat['headline']} behaves."
                norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm:
                seen_spoken.add(norm)
            beat["spoken_text"] = spoken

            nodes = [strip_raw_urls_from_speech(str(n)) for n in (beat.get("diagram_nodes") or []) if str(n).strip()]
            if not nodes:
                nodes = [beat["headline"][:34], beat["sublabel"][:34] or ch["chapter_title"][:34], f"Step {ch_idx + 1}.{b_idx + 1} Outcome"]
            t_nodes = tuple(n.lower() for n in nodes)
            if t_nodes in seen_diagrams:
                nodes = [f"{ch['chapter_title'][:22]}: {nodes[0][:20]}", *nodes[1:]]
                t_nodes = tuple(n.lower() for n in nodes)
            seen_diagrams.add(t_nodes)
            beat["diagram_nodes"] = nodes[:3]

            code = [str(c) for c in (beat.get("code_lines") or []) if str(c).strip()]
            if code:
                t_code = tuple(code)
                if t_code in seen_code:
                    code = [f"# {ch['chapter_title']} (Beat {b_idx + 1})", *code[:2]]
                seen_code.add(tuple(code))
                beat["code_lines"] = code
    return sb_dict


def _finalize_timing_estimates(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Assign initial proportional start_sec/end_sec per chapter and beat (12-20s micro-pacing)."""
    cursor = 0.0
    chapters = sb_dict.get("chapters") or []
    for idx, ch in enumerate(chapters):
        ch["chapter_index"] = idx + 1
        ch_start = cursor
        for beat in ch.get("beats") or []:
            words = len(str(beat.get("spoken_text") or "").split())
            if beat.get("beat_type") == "chapter_card":
                dur = max(2.5, min(5.0, round(words / 2.6, 2)))
            else:
                dur = max(12.0, min(20.0, round(max(words, 30) / 2.5, 2)))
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
    target_duration_min: int = 7,
) -> Dict[str, Any]:
    """
    Generate a 6-8 chapter (~950-1250 word) widescreen storyboard with 12-20s visual
    pattern interrupts (`if_diagram`, `code_walkthrough`, `evidence_capture`, `chapter_card`).
    """
    target_mins = int((pitch or {}).get("target_duration_min") or target_duration_min or 7)
    target_mins = max(2, min(10, target_mins))
    prompt = (
        f"You are a Top-1% YouTube Long-Form Tech Educator & Motion Director ({target_mins} min target, 16:9 widescreen).\n"
        "Write a high-retention storyboard totaling ~950-1,200 spoken words across 6-8 chapters.\n"
        "STRICT GROUNDING & ANTI-REPETITION RULES:\n"
        "- Preserve EVERY concrete tool name, benchmark, repo slug, limit, and fact from the Source Brief below. "
        "NEVER invent unrelated '$600/month SaaS' filler if it is not in the source.\n"
        "- ZERO repeated transition phrases or duplicate sentences across chapters.\n"
        "- Every `if_diagram` beat MUST supply 3 unique `diagram_nodes` specific to that chapter.\n"
        "- NEVER include raw http:// or https:// URLs inside `spoken_text`, `headline`, or `sublabel` (say 'FetchUp' or 'the link in the description').\n"
        "- Chapter 1 (0:00-0:35): Paradox Hook + Open Loop teasing the final chapter payoff.\n"
        "- Chapters 2-6: Each focuses on ONE concrete mechanism/tool/benchmark, ends with a sharp rule of thumb.\n"
        "- Final Chapter: Synthesis + CTA to FetchUp.\n"
        "- Divide EVERY chapter into 3-4 visual pattern-interrupt beats (35-55 spoken words each for 12-20s pacing, "
        "8-12 words for brief `chapter_card` dividers) mixing `if_diagram`, `code_walkthrough`, `evidence_capture`, and `chapter_card`.\n"
        "- Include `thumbnail_metric` (2-3 words), `thumbnail_circled_word` (1 uppercase word), `thumbnail_category`.\n\n"
        f"Source brief:\n{source_text[:5000]}\n\n"
        f"Extra instructions:\n{instructions[:1000] or '(none)'}\n\n"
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
            sb_dict["target_duration_min"] = target_mins
            return _finalize_timing_estimates(_enforce_anti_repetition_and_grounding(sb_dict, source_text))
    except Exception as exc:
        print(f"[LongformDirector] LLM storyboard fallback triggered: {exc}")

    return _fallback_longform_storyboard(
        source_text,
        instructions=instructions,
        pitch=pitch,
        target_duration_min=target_mins,
    )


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
