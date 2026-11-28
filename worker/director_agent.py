"""
Autonomous Director Agent (`worker/director_agent.py`):
- Loads `.agents/skills/viral-reelshort-director/SKILL.md` + `scene_archetypes.json`
- Pass 1: Generates high-retention auto-dub-friendly English script via Gemini Interactions API
- Synthesizes voiceover (`edge-tts` en-US-AndrewMultilingualNeural + FFmpeg loudnorm)
- Extracts exact word-level timings (`faster-whisper` base model -> `timestamps.json`)
- Pass 2: Maps script + exact word timings into Pydantic-validated `storyboard.json`
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Type, TypeVar

from pydantic import BaseModel, Field, ValidationError

from config import SKILL_DIR, get_fast_model, get_primary_model
from storyboard_schema import ViralStoryboard

T = TypeVar("T", bound=BaseModel)


class ViralScriptOutput(BaseModel):
    title: str = Field(..., max_length=100, description="Working video title")
    spoken_narration: str = Field(
        ...,
        description="Clean spoken English narration ONLY (no stage directions, no markdown bullets, 125-175 words).",
    )
    visual_notes: str = Field(
        default="",
        description="Brief 3-5 line director notes summarizing visual tone and numeric proof points.",
    )


def load_skill_context() -> tuple[str, str]:
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    archetypes_json = (SKILL_DIR / "resources" / "scene_archetypes.json").read_text(encoding="utf-8")
    return skill_md, archetypes_json


def _strip_json_fences(raw: str) -> str:
    txt = raw.strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    return txt


_SCHEMA_FSM_CONSTRAINT_KEYS = {
    "maxLength",
    "minLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minItems",
    "maxItems",
    "discriminator",
}


def _simplify_schema_for_gemini(node: Any, is_properties_map: bool = False) -> Any:
    """Strip regex/length/item-count FSM bounds that overload Gemini's serving constraint compiler."""
    if isinstance(node, dict):
        if is_properties_map:
            return {k: _simplify_schema_for_gemini(v, False) for k, v in node.items()}
        out: Dict[str, Any] = {}
        for k, v in node.items():
            if k in _SCHEMA_FSM_CONSTRAINT_KEYS:
                continue
            out[k] = _simplify_schema_for_gemini(v, k in ("properties", "$defs"))
        return out
    if isinstance(node, list):
        return [_simplify_schema_for_gemini(x, False) for x in node]
    return node


def _invoke_structured_once(
    client: Any,
    model: str,
    system_instruction: str,
    prompt_text: str,
    gemini_schema: Dict[str, Any],
    schema_cls: Type[T],
) -> T:
    interaction = client.interactions.create(
        model=model,
        system_instruction=system_instruction,
        input=prompt_text,
        response_format=gemini_schema,
        timeout=60.0,
    )
    raw_text = _strip_json_fences(interaction.output_text or "")
    return schema_cls.model_validate_json(raw_text)


def call_gemini_structured(
    client: Any,
    model: str,
    system_instruction: str,
    user_input: str,
    schema_cls: Type[T],
) -> T:
    """Invoke Gemini Interactions API (v1) with structured JSON output and automatic model fallback."""
    schema_dict = schema_cls.model_json_schema()
    gemini_schema = _simplify_schema_for_gemini(schema_dict)

    candidates: list[str] = []
    for m in (model, "gemini-3.6-flash", "gemini-3.5-flash", get_fast_model()):
        if m and m not in candidates:
            candidates.append(m)

    last_err: Exception | None = None
    for candidate in candidates:
        try:
            return _invoke_structured_once(
                client, candidate, system_instruction, user_input, gemini_schema, schema_cls
            )
        except ValidationError as val_err:
            # Repair schema validation mismatch once on the same model
            last_err = val_err
            repair_prompt = (
                f"{user_input}\n\n"
                f"IMPORTANT: Return ONLY valid JSON strictly matching this exact JSON Schema (including length/count constraints):\n"
                f"{json.dumps(schema_dict)}\n\n"
                f"Previous attempt failed validation with: {val_err}"
            )
            try:
                return _invoke_structured_once(
                    client, candidate, system_instruction, repair_prompt, gemini_schema, schema_cls
                )
            except Exception as repair_err:
                last_err = repair_err
                print(f"[Gemini] Model '{candidate}' repair failed ({type(repair_err).__name__}), trying fallback...")
        except Exception as exc:
            last_err = exc
            print(f"[Gemini] Model '{candidate}' unavailable ({type(exc).__name__}: {str(exc)[:180]}), trying fallback...")

    assert last_err is not None
    raise last_err


def pass1_generate_script(
    client: Any,
    source_text: str,
    instructions: str,
    watermark: str,
) -> ViralScriptOutput:
    skill_md, _ = load_skill_context()
    model = get_primary_model()

    system_prompt = (
        "You are an elite viral YouTube Shorts & Reels strategist and scriptwriter.\n"
        "Strictly follow the viral scriptwriting rules in the workspace skill below:\n\n"
        f"{skill_md}"
    )

    user_prompt = (
        f"Create a punchy, authoritative, auto-dub-friendly English short-form script (45-70 seconds, ~125-175 spoken words).\n"
        f"Brand Watermark: {watermark}\n"
        f"User Director Instructions: {instructions or 'Extract the sharpest, highest-retention angle with concrete numbers.'}\n\n"
        f"SOURCE MATERIAL:\n{source_text}\n\n"
        "Requirements for `spoken_narration`:\n"
        "- Open 0-3s with an immediate contrarian statement, concrete statistic, or pattern interrupt.\n"
        "- Zero greetings ('Hey guys', 'Welcome back'), zero markdown, zero sound-effect brackets.\n"
        "- Use crisp punctuation so voiceover flows naturally at +2% rate.\n"
        "- End with a memorable 3-pillar insight + tight closing imperative."
    )

    return call_gemini_structured(client, model, system_prompt, user_prompt, ViralScriptOutput)


async def _run_edge_tts(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_mp3))


def synthesize_and_clean_audio(narration: str, work_dir: Path) -> Path:
    """Generate clean normalized voiceover preserving natural ~150ms pauses for auto-dubbing."""
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_mp3 = work_dir / "voiceover_raw.mp3"
    clean_mp3 = work_dir / "voiceover_en_clean.mp3"

    voice = os.getenv("TTS_VOICE", "en-US-AndrewMultilingualNeural")
    rate = os.getenv("TTS_RATE", "+2%")

    try:
        asyncio.run(_run_edge_tts(narration, raw_mp3, voice, rate))
    except Exception:
        asyncio.run(_run_edge_tts(narration, raw_mp3, "en-US-AndrewNeural", rate))

    # Preserve brief ~150-200ms natural pauses and apply broadcast loudness normalization
    filter_chain = (
        "silenceremove=start_periods=1:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.22:stop_threshold=-45dB,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(raw_mp3),
        "-af", filter_chain,
        "-ar", "48000", "-ac", "2", "-b:a", "192k",
        str(clean_mp3),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg audio cleanup failed: {res.stderr[-500:]}")
    return clean_mp3


def extract_word_timestamps(audio_path: Path, out_json: Path) -> Dict[str, Any]:
    """Run faster-whisper base CPU model with word_timestamps=True."""
    from faster_whisper import WhisperModel

    model_size = os.getenv("WHISPER_MODEL", "base")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments_gen, info = model.transcribe(str(audio_path), language="en", word_timestamps=True)

    segments_out = []
    all_words = []
    for idx, seg in enumerate(segments_gen, start=1):
        words_list = []
        for w in (seg.words or []):
            item = {
                "word": w.word.strip(),
                "start": round(float(w.start), 2),
                "end": round(float(w.end), 2),
                "probability": round(float(w.probability), 3),
            }
            words_list.append(item)
            all_words.append(item)
        segments_out.append({
            "id": idx,
            "start": round(float(seg.start), 2),
            "end": round(float(seg.end), 2),
            "text": seg.text.strip(),
            "words": words_list,
        })

    payload = {
        "audio_file": str(audio_path),
        "language": "en",
        "duration": round(float(info.duration), 2) if getattr(info, "duration", None) else (all_words[-1]["end"] if all_words else 60.0),
        "total_words": len(all_words),
        "segments": segments_out,
        "words": all_words,
    }
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def pass2_direct_storyboard(
    client: Any,
    script: ViralScriptOutput,
    timestamps_data: Dict[str, Any],
    instructions: str,
    watermark: str,
) -> ViralStoryboard:
    skill_md, archetypes_json = load_skill_context()
    model = get_primary_model()

    # Build compact timestamp transcript table so Gemini picks verbatim anchors
    compact_lines = []
    for seg in timestamps_data.get("segments", []):
        compact_lines.append(f"[{seg['start']:.2f}s - {seg['end']:.2f}s] {seg['text']}")
    transcript_map = "\n".join(compact_lines)

    system_prompt = (
        "You are an elite HyperFrames Motion Graphics Director.\n"
        "You NEVER write raw HTML or CSS. Instead you produce a structured storyboard JSON "
        "mapping every 4-9 second beat onto one of our 8 deterministic visual archetypes.\n\n"
        "SKILL RULES:\n"
        f"{skill_md}\n\n"
        "ARCHETYPE DEFINITIONS & SCHEMA:\n"
        f"{archetypes_json}"
    )

    user_prompt = (
        f"Map the narration below into 6 to 9 tightly paced sequential scenes covering 0.00s to {timestamps_data.get('duration', 60):.2f}s.\n"
        f"Watermark: {watermark}\n"
        f"Title: {script.title}\n"
        f"Instructions: {instructions or 'Default high-retention tech breakdown pacing'}\n\n"
        "TIMED SEGMENTS FROM FASTER-WHISPER (use VERBATIM words for start_keyword, end_keyword, and cue_keyword):\n"
        f"{transcript_map}\n\n"
        "STRICT CONSTRAINTS:\n"
        "1. NEVER repeat the exact same `archetype` on two consecutive scenes.\n"
        "2. Keep every title/badge concise within schema maxLength so badges never wrap onto 2 lines.\n"
        "3. Never include '1.', '2.', '3.' prefixes inside `numbered_workflow_steps` step titles.\n"
        "4. Use concrete metrics from the script inside `live_ticker_chart`, `icon_ratio_grid`, `macos_live_terminal`, etc.\n"
        "5. Close on `pillar_highlight_grid` whenever summarizing 3-4 final takeaways."
    )

    return call_gemini_structured(client, model, system_prompt, user_prompt, ViralStoryboard)
