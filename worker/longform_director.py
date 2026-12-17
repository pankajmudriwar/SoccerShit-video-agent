"""
High-Retention Long-Form Director & Chapter TTS (`worker/longform_director.py`).
Completely isolated from 9:16 Shorts (`scene_artist.py`).
Uses reliable 2-stage LLM generation (Stage A: Blueprint + URL assignment;
Stage B: Chapter-by-chapter script & visual beats) with strict word-budget
enforcement, clean URL/heading sanitization, and sequential Gemini 3.8 TTS.
"""

from __future__ import annotations

import json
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

_RAW_URL_RE = re.compile(r"https?://[^\s<>\"'`\)\]]+", re.IGNORECASE)
_FETCHUP_URL_RE = re.compile(r"https?://(?:www\.)?fetchup\.xyz[^\s<>\"'`\)\]]*", re.IGNORECASE)
_DRAFT_HEADING_RE = re.compile(
    r"(?:^\s*\d+\.\s+|^\s*[A-Z][A-Z0-9\s/-]{4,}:\s*|\bVERIFIED\s+[A-Z0-9\s/-]+:\s*|\bUX Breakthroughs:\s*)",
    re.MULTILINE,
)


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


class LongformBlueprintChapter(BaseModel):
    chapter_title: str
    topic_focus: str
    assigned_source_url: str = ""
    takeaway_rule: str = ""


class LongformBlueprintSchema(BaseModel):
    title: str
    hero_tool_name: str
    hero_domain: str = "github.com"
    thumbnail_metric: str
    thumbnail_circled_word: str
    thumbnail_category: str = "ARCHITECTURE"
    yt_title: str
    yt_description: str
    yt_tags: List[str] = Field(default_factory=list)
    chapters: List[LongformBlueprintChapter] = Field(min_length=6, max_length=8)


class LongformChapterBeatsSchema(BaseModel):
    beats: List[LongformBeatSchema] = Field(min_length=2, max_length=4)


def extract_clean_urls(text: str) -> List[str]:
    """Extract http/https URLs with trailing punctuation, backticks, and quotes stripped."""
    urls: List[str] = []
    for raw in _RAW_URL_RE.findall(text or ""):
        clean = raw.rstrip(".,;:!?)\"'`]")
        if clean and clean not in urls:
            urls.append(clean)
    return urls


def sanitize_spoken_and_title(text: str) -> str:
    """Strip raw URLs, trailing backticks, and draft headings from spoken/title text."""
    if not text:
        return ""
    cleaned = _FETCHUP_URL_RE.sub("FetchUp", text)
    cleaned = _RAW_URL_RE.sub("", cleaned)
    cleaned = _DRAFT_HEADING_RE.sub("", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \t\n-")
    return cleaned


def _ensure_complete_sentence(text: str) -> str:
    txt = sanitize_spoken_and_title(text)
    if not txt:
        return ""
    if txt[-1] not in ".!?":
        txt += "."
    return txt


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


def _call_llm_with_retry(
    system_instruction: str,
    user_input: str,
    schema_cls: Any,
    attempts: int = 2,
) -> Any:
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            res = call_with_fallback(
                role="story_writer",
                system_instruction=system_instruction,
                user_input=user_input,
                schema_cls=schema_cls,
                timeout_sec=55.0,
            )
            if res is not None:
                return res
        except Exception as exc:
            last_exc = exc
            print(f"[LongformDirector] LLM attempt {attempt}/{attempts} failed ({schema_cls.__name__}): {type(exc).__name__}: {exc}")
    raise RuntimeError(f"Long-form LLM generation failed for {schema_cls.__name__}: {last_exc}") from last_exc


def _sanitize_and_validate_storyboard(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Sanitize URLs/headings across all chapters and enforce unique visual payloads."""
    sb_dict["title"] = sanitize_spoken_and_title(str(sb_dict.get("title") or ""))
    sb_dict["yt_title"] = sanitize_spoken_and_title(str(sb_dict.get("yt_title") or sb_dict["title"]))[:100]

    seen_spoken: set[str] = set()
    seen_diagrams: set[tuple[str, ...]] = set()
    seen_code: set[tuple[str, ...]] = set()

    for ch_idx, ch in enumerate(sb_dict.get("chapters") or []):
        ch_title = sanitize_spoken_and_title(str(ch.get("chapter_title") or f"Chapter {ch_idx + 1}"))
        ch["chapter_title"] = ch_title
        assigned_url = ""
        raw_assigned = str(ch.get("assigned_source_url") or "").strip().rstrip(".,;:!?)\"'`]")
        if raw_assigned.startswith("http"):
            assigned_url = raw_assigned

        for b_idx, beat in enumerate(ch.get("beats") or []):
            beat["headline"] = sanitize_spoken_and_title(str(beat.get("headline") or ch_title))
            beat["sublabel"] = sanitize_spoken_and_title(str(beat.get("sublabel") or ""))
            spoken = _ensure_complete_sentence(str(beat.get("spoken_text") or ""))
            norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm and norm in seen_spoken:
                spoken = _ensure_complete_sentence(f"{spoken.rstrip('.')} That distinction matters directly for {beat['headline']}.")
                norm = re.sub(r"[^a-z0-9]+", " ", spoken.lower()).strip()
            if norm:
                seen_spoken.add(norm)
            beat["spoken_text"] = spoken

            # Keep evidence_capture URLs matched strictly to the chapter's assigned URL
            raw_b_url = str(beat.get("source_url") or "").strip().rstrip(".,;:!?)\"'`]")
            if beat.get("beat_type") == "evidence_capture":
                beat["source_url"] = assigned_url or (raw_b_url if raw_b_url.startswith("http") else "")
            else:
                beat["source_url"] = ""

            nodes = [sanitize_spoken_and_title(str(n)) for n in (beat.get("diagram_nodes") or []) if sanitize_spoken_and_title(str(n))]
            if not nodes:
                nodes = [beat["headline"][:34], beat["sublabel"][:34] or ch_title[:34], f"{ch_title[:24]} Outcome"]
            t_nodes = tuple(n.lower() for n in nodes)
            if t_nodes in seen_diagrams:
                nodes = [f"{ch_title[:20]}: {nodes[0][:20]}", *nodes[1:]]
                t_nodes = tuple(n.lower() for n in nodes)
            seen_diagrams.add(t_nodes)
            beat["diagram_nodes"] = nodes[:3]

            code = [str(c) for c in (beat.get("code_lines") or []) if str(c).strip()]
            if code:
                t_code = tuple(code)
                if t_code in seen_code:
                    code = [f"# {ch_title} (Step {b_idx + 1})", *code[:2]]
                seen_code.add(tuple(code))
                beat["code_lines"] = code

    return sb_dict


def _finalize_timing_estimates(sb_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Assign proportional start_sec/end_sec per chapter and beat (12-20s visual pacing)."""
    cursor = 0.0
    chapters = sb_dict.get("chapters") or []
    total_words = 0
    for idx, ch in enumerate(chapters):
        ch["chapter_index"] = idx + 1
        ch_start = cursor
        for beat in ch.get("beats") or []:
            words = len(str(beat.get("spoken_text") or "").split())
            total_words += words
            if beat.get("beat_type") == "chapter_card":
                dur = max(2.5, min(5.0, round(max(words, 6) / 2.6, 2)))
            else:
                dur = max(12.0, min(28.0, round(max(words, 30) / 2.45, 2)))
            beat["start_sec"] = round(cursor, 2)
            cursor = round(cursor + dur, 2)
            beat["end_sec"] = cursor
        ch["start_sec"] = round(ch_start, 2)
        ch["end_sec"] = round(cursor, 2)
        ch["spoken_text"] = " ".join(str(b.get("spoken_text") or "").strip() for b in (ch.get("beats") or [])).strip()
        cursor = round(cursor + 0.35, 2)

    sb_dict["format_mode"] = "long_16x9"
    sb_dict["total_words"] = total_words
    sb_dict["total_duration_sec"] = round(cursor, 2)
    sb_dict["chapter_timestamps_text"] = build_youtube_chapters_text(chapters)
    return sb_dict


def direct_longform_storyboard(
    genai_client: Any,
    source_text: str,
    instructions: str = "",
    pitch: Optional[Dict[str, Any]] = None,
    target_duration_min: int = 8,
) -> Dict[str, Any]:
    """
    2-stage LLM long-form director:
      Stage A: Blueprint + 7-chapter outline + per-chapter matched source URLs.
      Stage B: Chapter-by-chapter beats (150-185 words/ch) + word-budget expansion pass.
    Raises RuntimeError if LLM calls fail instead of silently shipping generic fallback text.
    """
    target_mins = int((pitch or {}).get("target_duration_min") or target_duration_min or 8)
    target_mins = max(2, min(12, target_mins))
    min_words = int(target_mins * 135)
    clean_urls = extract_clean_urls(f"{source_text}\n{instructions}")

    # Stage A: Blueprint JSON
    bp_sys = (
        "You are a Top-1% YouTube Long-Form Tech Educator & Motion Director. "
        "Output strict JSON matching the blueprint schema."
    )
    bp_user = (
        f"Plan a {target_mins}-minute 16:9 deep-dive video grounded strictly in the user's source brief.\n"
        "RULES:\n"
        "- Preserve ALL concrete tool names, benchmarks, repo names, limits, and facts from the source.\n"
        "- Produce 7 chapters (between 6 and 8): Chapter 1 = Paradox Hook + Open Loop; Chapters 2-6 = Escalating "
        "deep dives on distinct tools/mechanisms; Final Chapter = Synthesis + FetchUp pillar guide CTA.\n"
        "- Match each chapter's `assigned_source_url` strictly to the URL for THAT chapter's tool/topic "
        "(never assign a competitor's URL to the wrong chapter).\n"
        "- NEVER include raw URLs or draft section numbers in `title` or `chapter_title`.\n\n"
        f"Verified source URLs available:\n{json.dumps(clean_urls)}\n\n"
        f"Source brief:\n{source_text[:5500]}\n\n"
        f"Director instructions:\n{instructions[:1000] or '(none)'}\n"
    )
    bp: LongformBlueprintSchema = _call_llm_with_retry(bp_sys, bp_user, LongformBlueprintSchema, attempts=2)

    # Stage B: Chapter-by-Chapter Script & Visual Beats
    ch_sys = (
        "You are writing one chapter of a spoken-cadence YouTube 16:9 engineering video. "
        "Use natural contractions, punchy 4-14 word rhythm contrast, zero robotic essay words ('Furthermore', 'In conclusion'), "
        "zero raw http/https URLs in spoken_text, and end every beat on a complete sentence."
    )
    chapters_out: List[Dict[str, Any]] = []
    total_ch = len(bp.chapters)
    words_per_ch = max(145, min(195, round((target_mins * 150) / max(1, total_ch))))

    for idx, ch_bp in enumerate(bp.chapters):
        ch_user = (
            f"Video Title: {bp.title}\n"
            f"Chapter {idx + 1} of {total_ch}: {ch_bp.chapter_title}\n"
            f"Topic Focus: {ch_bp.topic_focus}\n"
            f"Takeaway Rule: {ch_bp.takeaway_rule}\n"
            f"Assigned Source URL for evidence_capture (ONLY use if relevant to this chapter): {ch_bp.assigned_source_url or '(none)'}\n\n"
            f"Write 3 visual beats totaling {words_per_ch - 15} to {words_per_ch + 20} spoken words across this chapter.\n"
            "- Beat 1 can be a brief `chapter_card` (or `if_diagram` for Chapter 1 hook).\n"
            "- Mix `if_diagram` (include 3 unique `diagram_nodes`), `code_walkthrough` (include real `code_lines`), "
            "and `evidence_capture` (only when `assigned_source_url` is non-empty).\n"
            "- NEVER include raw http:// or https:// URLs in `spoken_text`, `headline`, or `sublabel` (say 'FetchUp' for fetchup.xyz).\n"
            "- Ground every fact strictly in this source brief:\n"
            f"{source_text[:3800]}"
        )
        ch_beats: LongformChapterBeatsSchema = _call_llm_with_retry(ch_sys, ch_user, LongformChapterBeatsSchema, attempts=2)
        chapters_out.append({
            "chapter_index": idx + 1,
            "chapter_title": ch_bp.chapter_title,
            "assigned_source_url": ch_bp.assigned_source_url,
            "takeaway_rule": ch_bp.takeaway_rule,
            "beats": [b.model_dump() for b in ch_beats.beats],
        })

    # Word-count budget check before TTS; expand shortest chapters once if under min_words
    cur_words = sum(len(str(b.get("spoken_text") or "").split()) for c in chapters_out for b in c["beats"])
    if cur_words < min_words:
        short_indices = sorted(
            range(len(chapters_out)),
            key=lambda i: sum(len(str(b.get("spoken_text") or "").split()) for b in chapters_out[i]["beats"]),
        )[:2]
        for s_idx in short_indices:
            ch_cur = chapters_out[s_idx]
            exp_user = (
                f"Expand Chapter {s_idx + 1} ('{ch_cur['chapter_title']}') to 180-210 spoken words with concrete "
                f"technical depth and benchmarks from the source brief (currently too short).\n"
                f"Current beats:\n{json.dumps(ch_cur['beats'], ensure_ascii=False)}\n\n"
                f"Source brief:\n{source_text[:3500]}"
            )
            try:
                expanded: LongformChapterBeatsSchema = _call_llm_with_retry(ch_sys, exp_user, LongformChapterBeatsSchema, attempts=1)
                ch_cur["beats"] = [b.model_dump() for b in expanded.beats]
            except Exception as exp_exc:
                print(f"[LongformDirector] Non-fatal chapter {s_idx + 1} expansion warning: {exp_exc}")

    sb_dict: Dict[str, Any] = {
        "title": bp.title,
        "format_mode": "long_16x9",
        "target_duration_min": target_mins,
        "hero_tool_name": bp.hero_tool_name,
        "hero_domain": bp.hero_domain,
        "thumbnail_metric": bp.thumbnail_metric,
        "thumbnail_circled_word": bp.thumbnail_circled_word,
        "thumbnail_category": bp.thumbnail_category,
        "yt_title": bp.yt_title,
        "yt_description": bp.yt_description,
        "yt_tags": bp.yt_tags,
        "chapters": chapters_out,
    }
    return _finalize_timing_estimates(_sanitize_and_validate_storyboard(sb_dict))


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
