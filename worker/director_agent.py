"""
Autonomous Director Agent (`worker/director_agent.py`):
- Loads `.agents/skills/viral-reelshort-director/SKILL.md` + `themes.json` + `scene_archetypes.json`
- Anti-Repetition Memory: Queries Supabase for the last 5 completed jobs to ensure fresh themes & opening grammars
- Pass 1: Generates high-retention auto-dub-friendly English script via Gemini
- Synthesizes voiceover (`edge-tts` en-US-AndrewMultilingualNeural + FFmpeg loudnorm)
- Extracts exact word-level timings (`faster-whisper` base model -> `timestamps.json`)
- Pass 2: Acts as Senior Motion Designer via `worker/scene_artist.py` to produce a bespoke storyboard with zero repeated adjacent visual grammars
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TypeVar

from pydantic import BaseModel, Field, ValidationError

from audio_sync import align_timestamps_to_script
from config import ROOT_DIR, SKILL_DIR, get_fast_model, get_primary_model, get_supabase_admin
from engine.themes import THEMES, detect_theme_for_topic, get_theme
from scene_artist import BespokeStoryboard, generate_bespoke_scenes, generate_swiss_storyboard

T = TypeVar("T", bound=BaseModel)


class ViralScriptOutput(BaseModel):
    title: str = Field(..., max_length=100, description="Working video title")
    hook_candidates: List[str] = Field(
        default_factory=list,
        description="3 distinct 0-3s conflict/curiosity-gap hooks (each answering What happened + Who is threatened).",
    )
    selected_hook_reason: str = Field(
        default="",
        description="1-line explanation of why the strongest hook wins on retention.",
    )
    spoken_narration: str = Field(
        ...,
        description="Clean spoken English narration ONLY (no stage directions, no markdown bullets, strictly 115-145 words).",
    )
    theme_recommendation: str = Field(
        default="editorial_matte",
        description="One of: editorial_matte, obsidian_kinetic, swiss_brutalist, broadcast_stadium, blueprint_lab, warm_documentary",
    )
    visual_notes: str = Field(
        default="",
        description="Brief 3-5 line director notes summarizing visual metaphors to illustrate.",
    )


def load_skill_context() -> tuple[str, str, str]:
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    archetypes_json = (SKILL_DIR / "resources" / "scene_archetypes.json").read_text(encoding="utf-8")
    themes_path = SKILL_DIR / "resources" / "themes.json"
    themes_json = themes_path.read_text(encoding="utf-8") if themes_path.exists() else "{}"
    return skill_md, archetypes_json, themes_json


def fetch_recent_video_styles(limit: int = 5) -> List[Dict[str, Any]]:
    """Query the last N completed video jobs from Supabase to prevent repetitive visuals.

    Safely degrades to [] if `002_anti_repetition_memory.sql` has not been applied yet,
    PostgREST schema cache is lagging, or Supabase is unreachable locally.
    """
    try:
        sb = get_supabase_admin()
        res = (
            sb.table("video_jobs")
            .select("id, yt_title, theme_id, transition_pack, scene_signature, status")
            .in_("status", ["awaiting_review", "uploading", "published"])
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data or []
    except Exception as exc:
        err_msg = str(exc)
        if "PGRST204" in err_msg or "does not exist" in err_msg or "schema cache" in err_msg.lower():
            print(
                "[Director] WARNING: Anti-repetition columns missing or PostgREST schema cache lag "
                f"({err_msg[:200]}). Falling back to empty history []."
            )
        else:
            print(
                f"[Director] WARNING: Could not query recent video styles ({type(exc).__name__}: {err_msg[:200]}). "
                "Falling back to empty history []."
            )
        return []


def fetch_latest_channel_strategy() -> Optional[Dict[str, Any]]:
    """
    Fetch the latest learned YouTube Studio strategy run (`winning_patterns` + `avoid_patterns`).
    Fails open cleanly (returns None) if `004_youtube_strategy.sql` hasn't been applied or table is empty.
    """
    try:
        sb = get_supabase_admin()
        res = (
            sb.table("yt_strategy_runs")
            .select("id, summary_diagnosis, winning_patterns, avoid_patterns, best_render_style")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = res.data or []
        return rows[0] if rows else None
    except Exception as exc:
        err_msg = str(exc)
        if "PGRST204" in err_msg or "does not exist" in err_msg or "42P01" in err_msg:
            return None
        print(f"[Director] Note: Could not read yt_strategy_runs ({type(exc).__name__}): {err_msg[:140]}")
        return None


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


def _simplify_schema_for_gemini(node: Any, is_properties_map: bool = False) -> Any:
    """Strip regex/length/item-count bounds that overload Gemini constraint compiler."""
    constraint_keys = {
        "maxLength", "minLength", "minimum", "maximum",
        "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems", "discriminator",
    }
    if isinstance(node, dict):
        if is_properties_map:
            return {k: _simplify_schema_for_gemini(v, False) for k, v in node.items()}
        out: Dict[str, Any] = {}
        for k, v in node.items():
            if k in constraint_keys:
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
        timeout=28.0,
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
    """Invoke Gemini Interactions API (v1) with 2 retries + exponential backoff and model fallback."""
    schema_dict = schema_cls.model_json_schema()
    gemini_schema = _simplify_schema_for_gemini(schema_dict)

    candidates: list[str] = []
    for m in (model, "gemini-3.8-flash", "gemini-3.6-flash", get_fast_model()):
        if m and m not in candidates:
            candidates.append(m)

    errors_summary: list[str] = []
    max_retries = 2
    for candidate in candidates:
        for attempt in range(max_retries + 1):
            try:
                return _invoke_structured_once(
                    client, candidate, system_instruction, user_input, gemini_schema, schema_cls
                )
            except ValidationError as val_err:
                errors_summary.append(f"{candidate} validation: {val_err}")
                repair_prompt = (
                    f"{user_input}\n\n"
                    f"IMPORTANT: Return ONLY valid JSON strictly matching this schema:\n"
                    f"{json.dumps(schema_dict)}\n\n"
                    f"Validation error: {val_err}"
                )
                try:
                    return _invoke_structured_once(
                        client, candidate, system_instruction, repair_prompt, gemini_schema, schema_cls
                    )
                except Exception as repair_err:
                    errors_summary.append(f"{candidate} repair: {repair_err}")
                    print(f"[Gemini] Model '{candidate}' repair failed: {repair_err}")
            except Exception as exc:
                status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                msg = f"{candidate} (status={status_code}) {type(exc).__name__}: {str(exc)[:180]}"
                errors_summary.append(msg)
                print(f"[Gemini] {msg}")
                err_low = str(exc).lower()
                if any(tok in err_low for tok in ("404", "not_found", "429", "resource_exhausted", "quota")):
                    break
            if attempt < max_retries:
                time.sleep(1.5 * (2 ** attempt))

    raise RuntimeError(
        f"All Gemini models failed for {schema_cls.__name__}: {' | '.join(errors_summary[-4:])}"
    )


def pass1_generate_script(
    client: Any,
    source_text: str,
    instructions: str,
    watermark: str,
) -> ViralScriptOutput:
    skill_md, _, themes_json = load_skill_context()
    model = get_primary_model()

    # Query recent video jobs to avoid repeating visual themes
    recent_jobs = fetch_recent_video_styles(limit=5)
    recent_themes = [j.get("theme_id") for j in recent_jobs if j.get("theme_id")]

    system_prompt = (
        "You are an elite viral YouTube Shorts & Reels strategist and scriptwriter.\n"
        "Strictly follow the viral scriptwriting rules in the workspace skill below:\n\n"
        f"{skill_md}\n\n"
        f"AVAILABLE ART DIRECTION THEMES:\n{themes_json}\n"
    )

    anti_repetition_clause = ""
    if recent_themes:
        anti_repetition_clause = (
            f"\nANTI-REPETITION CONSTRAINT: The following themes were used in recent videos: {list(set(recent_themes))[:3]}.\n"
            "Do NOT pick any of these recent themes unless the source text specifically demands it! Select a fresh distinct theme."
        )

    strategy_memory_clause = ""
    latest_strategy = fetch_latest_channel_strategy()
    if latest_strategy:
        win_pts = (latest_strategy.get("winning_patterns") or [])[:5]
        avoid_pts = (latest_strategy.get("avoid_patterns") or [])[:4]
        if win_pts or avoid_pts:
            strategy_memory_clause = (
                "\nCHANNEL PERFORMANCE MEMORY (apply proven viewer-retention rules from our Studio analytics):\n"
                + (f"- WINNING PATTERNS: {json.dumps(win_pts)}\n" if win_pts else "")
                + (f"- AVOID PATTERNS: {json.dumps(avoid_pts)}\n" if avoid_pts else "")
            )

    user_prompt = (
        f"Create a punchy, high-stakes English short-form script strictly 95-125 spoken words (~38-46 seconds, 8-10 scenes).\n"
        f"Channel Watermark: {watermark or 'None'}\n"
        f"User Director Instructions: {instructions or 'Extract the sharpest, highest-retention angle with concrete numbers & vivid visual metaphors.'}\n"
        f"{anti_repetition_clause}"
        f"{strategy_memory_clause}\n\n"
        f"SOURCE MATERIAL:\n{source_text}\n\n"
        "3-Hook Selector & Narrative Arc:\n"
        "1. First draft 3 sharp 0-3s curiosity-gap hooks in `hook_candidates` (each explicitly answering: What happened + Who is threatened).\n"
        "2. Open `spoken_narration` directly with the strongest hook, then follow a tight 8-10 beat arc: Conflict -> Concrete Proof #1 -> Workflow Step / Tool #2 -> Contrast / Cost -> Binary Debate Question.\n\n"
        "Requirements for `theme_recommendation`:\n"
        "- Choose the exact matching theme_id:\n"
        "  * `warm_documentary` for biography, history, legendary investors, psychology, storytelling.\n"
        "  * `obsidian_kinetic` for AI, cyber, algorithms, futuristic tech, cloud economics.\n"
        "  * `broadcast_stadium` for sports, soccer, football, athletic records.\n"
        "  * `swiss_brutalist` for contrarian takes, debates, rankings, bold critiques.\n"
        "  * `blueprint_lab` for engineering, hardware architecture, silicon, how-it-works breakdowns.\n"
        "  * `editorial_matte` for modern SaaS/startup business metrics.\n\n"
        "STRICT Requirements for `spoken_narration`:\n"
        "- Strictly 95-125 words total (~42-46s snappy retention pacing—never pad past 48s!).\n"
        "- Every middle sentence MUST introduce a NEW concrete proof, workflow step, real tool name, or sharp number—NEVER restate the same pain point twice.\n"
        "- NEVER invent unverified statistics, percentages, or fake metrics not explicitly present in SOURCE MATERIAL.\n"
        "- BANNED FILLER PHRASES (zero tolerance): 'Here is the twist', 'breaking their entire business model today', 'In today's fast-paced world', 'Drop your thoughts below and subscribe', 'Hey guys', 'Welcome back'.\n"
        "- Use crisp 8-12 word sentences with clean `. ? !` endings so visual cuts fire every 2.8s-4.5s.\n"
        "- Zero markdown, zero sound-effect brackets.\n"
        "- FINAL SENTENCE RULE: End with a sharp binary debate question tied directly to this specific topic (e.g., 'Would you pay $100 a month or self-host your own AI stack?'), NEVER a generic subscribe line."
    )

    return call_gemini_structured(client, model, system_prompt, user_prompt, ViralScriptOutput)


TTS_PRONUNCIATION_MAP: tuple[tuple[str, str], ...] = (
    (r"\bn8n\b", "en eight en"),
    (r"\bSaaS\b", "sass"),
    (r"\bOllama\b", "oh-lah-mah"),
    (r"\bPostgreSQL\b", "Post gress Q L"),
    (r"\bPostgres\b", "Post gress"),
    (r"\bSQL\b", "sequel"),
    (r"\bCLI\b", "C L I"),
    (r"\bAPIs\b", "A P I s"),
    (r"\bAPI\b", "A P I"),
    (r"\bGitHub\b", "Git Hub"),
    (r"\bNetworkChuck\b", "Network Chuck"),
    (r"\bDocker\b", "Docker"),
)


def normalize_text_for_tts(narration: str) -> str:
    """Normalize tech acronyms & brand names strictly for Edge-TTS audio (keeps original spelling on screen)."""
    out = narration or ""
    for pattern, spoken_form in TTS_PRONUNCIATION_MAP:
        out = re.sub(pattern, spoken_form, out, flags=re.IGNORECASE)
    return out


async def _run_edge_tts(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_mp3))


def select_tts_voice_and_rate(narration: str) -> tuple[str, str]:
    """Auto-select authoritative Indian English Edge-TTS voice and snappy Shorts +12% cadence."""
    explicit_voice = os.getenv("TTS_VOICE", "").strip()
    explicit_rate = os.getenv("TTS_RATE", "").strip()
    india_pattern = re.compile(
        r"\b(india|indian|rbi|rupee|rupees|inr|lakh|lakhs|crore|crores|emi|emis|mumbai|delhi|sensex|nifty|sebi|upi|malhotra)\b",
        re.IGNORECASE,
    )
    if explicit_voice:
        return explicit_voice, explicit_rate or "+12%"
    if india_pattern.search(narration or ""):
        return "en-IN-PrabhatNeural", explicit_rate or "+12%"
    return "en-US-AndrewMultilingualNeural", explicit_rate or "+12%"


def synthesize_and_clean_audio(narration: str, work_dir: Path) -> Path:
    """Generate clean normalized voiceover preserving original spelling on screen."""
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_mp3 = work_dir / "voiceover_raw.mp3"
    clean_mp3 = work_dir / "voiceover_en_clean.mp3"

    tts_narration = normalize_text_for_tts(narration)
    voice, rate = select_tts_voice_and_rate(narration)
    print(f"[AudioTTS] Selected voice={voice} rate={rate} (tts_normalized={tts_narration != narration})")

    try:
        asyncio.run(_run_edge_tts(tts_narration, raw_mp3, voice, rate))
    except Exception:
        fallback_voice = "en-IN-NeerjaNeural" if "en-IN" in voice else "en-US-AndrewNeural"
        asyncio.run(_run_edge_tts(tts_narration, raw_mp3, fallback_voice, rate))

    filter_chain = (
        "silenceremove=start_periods=1:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.14:stop_threshold=-45dB,"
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


def extract_word_timestamps(
    audio_path: Path,
    out_json: Path,
    canonical_script: Optional[str] = None,
) -> Dict[str, Any]:
    """Run faster-whisper base CPU model and align timings onto canonical_script if provided."""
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

    payload: Dict[str, Any] = {
        "audio_file": str(audio_path),
        "language": "en",
        "duration": round(float(info.duration), 2) if getattr(info, "duration", None) else (all_words[-1]["end"] if all_words else 60.0),
        "total_words": len(all_words),
        "segments": segments_out,
        "words": all_words,
    }
    if canonical_script:
        payload = align_timestamps_to_script(payload, canonical_script)
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def resolve_render_style(
    explicit_style: Optional[str],
    title: str,
    narration: str,
    instructions: str = "",
) -> str:
    """
    Resolve `render_style` ('swiss_studio' vs 'cinematic_flux').
    - Respects explicit user override (`swiss_studio` or `cinematic_flux`).
    - When `auto`: routes listicles, top-N tools, GitHub/software/AI apps, productivity,
      SaaS/pricing comparisons, and how-to explainers to `swiss_studio`; routes dramatic news,
      biographies, history, and macro stories to `cinematic_flux`.
    """
    clean_exp = (explicit_style or "auto").strip().lower()
    if clean_exp in ("swiss_studio", "cinematic_flux"):
        return clean_exp

    corpus = f"{title} {narration} {instructions}".lower()
    swiss_hits = sum(
        1
        for kw in (
            "github", "open source", "open-source", "tool", "tools", "free", "software",
            "app", "apps", "saas", "pricing", "subscription", "monthly", "workflow",
            "productivity", "replace", "alternative", "notion", "mac", "windows", "linux",
            "top 3", "top 5", "top 10", "how to", "tutorial", "extension", "ui", "dot",
            "upscayl", "appflowy", "recordly", "vs ", "comparison", "framework", "developer",
        )
        if kw in corpus
    )
    cinematic_hits = sum(
        1
        for kw in (
            "buffett", "obituary", "century", "biography", "empire", "history", "war",
            "crisis", "crash", "mystery", "tragedy", "geopolitics", "president", "king",
            "breaking news", "assassination", "earthquake", "ancient", "legend", "rbi",
        )
        if kw in corpus
    )
    return "swiss_studio" if swiss_hits > cinematic_hits else "cinematic_flux"


def pass2_direct_storyboard(
    client: Any,
    script: ViralScriptOutput,
    timestamps_data: Dict[str, Any],
    instructions: str,
    watermark: str,
    render_style: str = "auto",
    work_dir: Optional[Path] = None,
) -> BespokeStoryboard:
    """
    Direct bespoke storyboard routed cleanly to either `swiss_studio` Minimalist Kinetic UI
    or `cinematic_flux` Full-Bleed Storytelling.
    """
    chosen_style = resolve_render_style(render_style, script.title, script.spoken_narration, instructions)
    print(f"[Director] Resolved render_style='{chosen_style}' (requested='{render_style}')")

    if chosen_style == "swiss_studio":
        assets_dir = (work_dir / "hf_project" / "assets") if work_dir else None
        return generate_swiss_storyboard(
            client=client,
            script_text=script.spoken_narration,
            timestamps_data=timestamps_data,
            watermark=watermark,
            title=script.title,
            instructions=instructions,
            assets_dir=assets_dir,
        )

    recent_jobs = fetch_recent_video_styles(limit=5)
    recent_themes = [j.get("theme_id") for j in recent_jobs if j.get("theme_id")]

    # 1. Resolve Theme — prefer specialized topic match over generic editorial_matte
    detected_theme = detect_theme_for_topic(script.title, script.spoken_narration, instructions)
    recommended = getattr(script, "theme_recommendation", None)

    if recommended and recommended in THEMES and recommended != "editorial_matte" and recommended != "swiss_studio":
        chosen_theme_id = recommended
    elif detected_theme != "editorial_matte":
        chosen_theme_id = detected_theme
    elif recommended and recommended in THEMES and recommended != "swiss_studio":
        chosen_theme_id = recommended
    else:
        chosen_theme_id = detected_theme

    # Enforce anti-repetition against last 2 completed reels (unless explicitly forced by user instructions)
    cinematic_ids = [tid for tid in THEMES.keys() if tid != "swiss_studio"]
    explicitly_requested = any(tid in (instructions or "").lower() for tid in cinematic_ids)
    if not explicitly_requested and chosen_theme_id in recent_themes[:2]:
        for t_candidate in cinematic_ids:
            if t_candidate not in recent_themes[:3]:
                chosen_theme_id = t_candidate
                break

    theme = get_theme(chosen_theme_id)
    print(f"[Director] Selected visual theme: '{theme.name}' ({theme.id}) [recommended={recommended}, detected={detected_theme}]")

    # 2. Generate Bespoke Scenes with Senior Motion Designer agent (Gemini per-scene)
    storyboard = generate_bespoke_scenes(
        client=client,
        script_text=script.spoken_narration,
        timestamps_data=timestamps_data,
        theme=theme,
        watermark=watermark,
        recent_signatures=recent_jobs,
        title=script.title,
    )
    return storyboard
