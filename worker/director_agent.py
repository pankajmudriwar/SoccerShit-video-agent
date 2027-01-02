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
from typing import Any, Dict, List, Literal, Optional, Type, TypeVar

from pydantic import BaseModel, Field, PrivateAttr, ValidationError

from audio_sync import align_timestamps_to_script
from config import ROOT_DIR, SKILL_DIR, get_fast_model, get_primary_model, get_supabase_admin
from engine.themes import THEMES, detect_theme_for_topic, get_theme
from scene_artist import BespokeStoryboard, generate_bespoke_scenes, generate_swiss_storyboard

T = TypeVar("T", bound=BaseModel)


class HookCandidate(BaseModel):
    text: str = Field(..., description="Opening spoken line (1-3s crisp hook, <=10 words for Shorts)")
    hook_type: str = Field(
        default="problem_solution",
        description=(
            "One of: contradiction, problem_solution, visual_experiment, unexpected_verified_result, "
            "before_after, hidden_mechanism, story_led, live_demo, open_question"
        ),
    )
    visual_idea: str = Field(default="", description="Concrete first-frame visual matching this hook")
    reason: str = Field(default="", description="Brief grounded reason this hook holds viewer retention")


class NarrationBeat(BaseModel):
    beat: Literal["hook", "problem", "reveal", "proof", "catch", "cta"] = Field(default="proof")
    style: str = Field(default="confident, clear, engaging storytelling cadence")
    text: str = Field(..., description="Spoken lines for this beat (may contain up to 1 <short pause> tag)")


class ViralScriptOutput(BaseModel):
    _hook_selection: Optional[Dict[str, Any]] = PrivateAttr(default=None)

    title: str = Field(..., max_length=100, description="Working video title")
    hook_candidates: List[str] = Field(
        default_factory=list,
        description="3 distinct 0-3s conflict/curiosity-gap hooks (each answering What happened + Who is threatened).",
    )
    typed_hook_candidates: List[HookCandidate] = Field(
        default_factory=list,
        description="3 distinct typed hook candidates drawn from different HOOK_TYPES (zero generic openings).",
    )
    selected_hook_reason: str = Field(
        default="",
        description="1-line explanation of why the strongest hook wins on retention.",
    )
    spoken_narration: str = Field(
        ...,
        description="Clean spoken English narration ONLY (no <...> tags, no stage directions, no markdown bullets, 150-170 words).",
    )
    narration_beats: List[NarrationBeat] = Field(
        default_factory=list,
        description="Structured 6-beat spoken narration with beat-level acting direction in `style`.",
    )
    theme_recommendation: str = Field(
        default="editorial_matte",
        description="One of: editorial_matte, obsidian_kinetic, swiss_brutalist, broadcast_stadium, blueprint_lab, warm_documentary",
    )
    visual_notes: str = Field(
        default="",
        description="Brief 3-5 line director notes summarizing visual metaphors to illustrate.",
    )

    @property
    def hook_selection(self) -> Optional[Dict[str, Any]]:
        return self._hook_selection

    @hook_selection.setter
    def hook_selection(self, value: Optional[Dict[str, Any]]) -> None:
        self._hook_selection = value


_ESSAY_CONNECTOR_RE = re.compile(
    r"(?:\b(?:furthermore|moreover|in conclusion|in this guide|additionally)\b|\bhowever\s*,|\benter\s+[A-Z][A-Za-z0-9_-]*)",
    re.IGNORECASE,
)


def strip_speech_tags(text: str) -> str:
    """Strip <short pause> and any inline <...> speech tags for clean Whisper sync and on-screen captions."""
    cleaned = re.sub(r"<[^>]{1,40}>", " ", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()


def validate_spoken_cadence(text: str) -> List[str]:
    """Return any robotic essay connector phrases found in spoken narration."""
    return [m.group(0).strip() for m in _ESSAY_CONNECTOR_RE.finditer(str(text or ""))]


def load_skill_context() -> tuple[str, str, str]:
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    archetypes_json = (SKILL_DIR / "resources" / "scene_archetypes.json").read_text(encoding="utf-8")
    themes_path = SKILL_DIR / "resources" / "themes.json"
    themes_json = themes_path.read_text(encoding="utf-8") if themes_path.exists() else "{}"
    return skill_md, archetypes_json, themes_json


_ANTI_REP_COLS_AVAILABLE: Optional[bool] = None


def fetch_recent_video_styles(limit: int = 5) -> List[Dict[str, Any]]:
    """Query the last N completed video jobs from Supabase to prevent repetitive visuals.

    Safely degrades if `002_anti_repetition_memory.sql` has not been applied yet,
    PostgREST schema cache is lagging, or Supabase is unreachable locally.
    """
    global _ANTI_REP_COLS_AVAILABLE
    try:
        sb = get_supabase_admin()
        if _ANTI_REP_COLS_AVAILABLE is False:
            res = (
                sb.table("video_jobs")
                .select("id, yt_title, status")
                .in_("status", ["awaiting_review", "uploading", "published"])
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            return res.data or []
        res = (
            sb.table("video_jobs")
            .select("id, yt_title, theme_id, transition_pack, scene_signature, status")
            .in_("status", ["awaiting_review", "uploading", "published"])
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        _ANTI_REP_COLS_AVAILABLE = True
        return res.data or []
    except Exception as exc:
        err_msg = str(exc)
        if "PGRST204" in err_msg or "does not exist" in err_msg or "schema cache" in err_msg.lower():
            _ANTI_REP_COLS_AVAILABLE = False
            try:
                sb = get_supabase_admin()
                res = (
                    sb.table("video_jobs")
                    .select("id, yt_title, status")
                    .in_("status", ["awaiting_review", "uploading", "published"])
                    .order("created_at", desc=True)
                    .limit(limit)
                    .execute()
                )
                return res.data or []
            except Exception:
                return []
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
            .select("id, summary_diagnosis, winning_patterns, avoid_patterns, best_render_style, channel_metrics")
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
    role: str = "story_writer",
) -> T:
    """Delegate structured generation to the centralized Gemini 4 auto-fallback router."""
    from worker.llm_router import call_with_fallback

    return call_with_fallback(
        role=role,
        system_instruction=system_instruction,
        user_input=user_input,
        schema_cls=schema_cls,
        client=client,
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
        "Use 150-170 words across six beats. Copy command syntax exactly, including hyphens. Never verbalize flags in display text. Follow these style guidelines:\n\n"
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
        ch_metrics = latest_strategy.get("channel_metrics") if isinstance(latest_strategy.get("channel_metrics"), dict) else {}
        dna_notes = (ch_metrics.get("dna_performance_notes") or [])[:4]
        if win_pts or avoid_pts or dna_notes:
            strategy_memory_clause = (
                "\nCHANNEL PERFORMANCE MEMORY (apply proven viewer-retention rules from our Studio analytics):\n"
                + (f"- WINNING PATTERNS: {json.dumps(win_pts)}\n" if win_pts else "")
                + (f"- AVOID PATTERNS: {json.dumps(avoid_pts)}\n" if avoid_pts else "")
                + (f"- DNA RETENTION ATTRIBUTION: {json.dumps(dna_notes)}\n" if dna_notes else "")
            )

    user_prompt = (
        f"Create a conversational, high-retention English short-form script strictly 150-170 spoken words (target 58-62 seconds with natural pauses).\n"
        f"Channel Watermark: {watermark or 'None'}\n"
        f"User Director Instructions: {instructions or 'Tell a vivid, credible Founder-Wise tech story at an 8th-grade reading level with concrete numbers.'}\n"
        f"{anti_repetition_clause}"
        f"{strategy_memory_clause}\n\n"
        f"SOURCE MATERIAL:\n{source_text}\n\n"
        "Write 3 distinct hook candidates in `typed_hook_candidates` (and mirror their lines in `hook_candidates`) drawn from 3 DIFFERENT HOOK_TYPES: "
        "contradiction, problem_solution, visual_experiment, unexpected_verified_result, before_after, hidden_mechanism, story_led, live_demo, open_question.\n"
        "Follow one task or artifact through six beats.\n"
        "hook (0-3s): crisp 1-3s spoken opening (<= 10 words preferred, eight words ideal), opens immediately with a concrete problem, cost contrast, or real repo payoff from the source. "
        "STRICTLY BAN generic openings: 'In today's fast-paced world', 'Imagine a world where', 'This changes everything', 'Here's what nobody tells you', "
        "'did you know', 'ever wondered', 'let's talk about', 'mind-blowing', 'most people don't know', 'you need to see this', 'welcome back', 'in today's video', 'stop scrolling', 'wait till the end'. "
        "Zero greetings, logo intros, generic warnings, or fabricated drama/numbers.\n"
        "If Director Instructions or SOURCE MATERIAL give an exact opening line, speak that line as written.\n"
        "problem (3-12s): ask the viewer to predict what happens. Make the stakes specific.\n"
        "reveal (12-24s): name the tool and explain one mechanism in plain English.\n"
        "proof (24-43s): demonstrate an input, action and observable output. Reuse the same example.\n"
        "catch (43-54s): expose a limitation or second clue. Separate observation from inference.\n"
        "cta (54-62s): answer the opening question and leave one concrete next step.\n"
        "Use only supplied facts. Label simulations. Never invent results, commands, savings, quotes, "
        "security advisories or first-person tests. No promised guides or replies.\n"
        "STRICT VISUAL-PROMISE SYNC: NEVER say 'look at this command output', 'look at this split screen', 'look at this simulation', or 'watch this terminal output' unless that exact stdout, screenshot, or rendered comparison is supplied in SOURCE MATERIAL.\n"
        "Requirements for `theme_recommendation`:\n"
        "- Choose the exact matching theme_id:\n"
        "  * `warm_documentary` for biography, history, legendary investors, psychology, storytelling.\n"
        "  * `obsidian_kinetic` for AI, cyber, algorithms, futuristic tech, cloud economics.\n"
        "  * `broadcast_stadium` for sports, soccer, football, athletic records.\n"
        "  * `swiss_brutalist` for contrarian takes, debates, rankings, bold critiques.\n"
        "  * `blueprint_lab` for engineering, hardware architecture, silicon, how-it-works breakdowns.\n"
        "  * `editorial_matte` for modern SaaS/startup business metrics.\n\n"
        "STRICT Spoken-Cadence & Anti-Jargon Rules (Write for the Ear, Not a Blog):\n"
        "- STRICTLY BAN robotic essay connectors: NEVER use 'Furthermore', 'Moreover', 'In conclusion', 'In this guide', 'Enter [ToolName]', 'Additionally', or 'However,'.\n"
        "- MANDATE natural contractions (it's, didn't, here's, that's, won't, you're) and spoken transitions ('Here's the catch.', 'Wait—look at the bill.', 'That's why it broke.', 'So he flipped it.').\n"
        "- RHYTHM CONTRAST: alternate short 3-6 word punch sentences with natural 10-15 word spoken thoughts so pitch rises and falls naturally.\n"
        "- Output `narration_beats` as 6 structured beats (`hook`, `problem`, `reveal`, `proof`, `catch`, `cta`), each with `beat`, `style` (acting direction only, NEVER in text), and `text` (at most 2-3 `<short pause>` tags across the whole script before major twists). Also output clean `spoken_narration` with all `<...>` tags stripped.\n"
        "- HARD-BANNED CORPORATE PR BUZZWORDS (never use): 'latency barrier', 'heavy neural tasks', 'silicon accelerators', 'enterprise APIs', 'raw embeddings', 'context windows', 'seamless integration', 'game-changer', 'paradigm shift', 'revolutionizing'.\n"
        "- NAMED-PROOF SCRIPT GATE: NEVER write vague unnamed scripts relying on 'a device', 'new reports', or 'extraction tools' without explicitly naming the actual tool, product, company, or source from SOURCE MATERIAL (e.g., Cellebrite, GrayKey, OpenCode, RustDesk).\n"
        "- BANNED FILLER & COMMENT-BAIT PHRASES: 'Here is the twist', 'breaking their entire business model today', 'In today's fast-paced world', 'Drop your thoughts below and subscribe', 'Comment below', 'Let me know in the comments', 'Like and subscribe', 'Save this before you forget', 'Wait till the end', 'Stop scrolling', 'Hey guys', 'Welcome back'.\n"
        "- Show one concrete puzzle, then trace a single artifact through the explanation. "
        "Give each step a visible action, a consequence and a reason to care. "
        "Separate commands into individual sentences. End with a practical check or limitation. "
        "Use only evidence in the source. Avoid abstract commentary.\n"
        "- Zero markdown, zero sound-effect brackets.\n"
        "- Keep the final line under twelve words. Leave room for the payoff."
    )

    commands = list(dict.fromkeys(re.findall(
        r"\bkubectl logs [\w.-]+ -c [\w-]+(?: --previous)?", source_text
    )))
    if len(commands) > 2 or not any(cmd.endswith(" --previous") for cmd in commands):
        commands = []

    def distance_text(text):
        return abs(len(text.split()) - 160) + sum(180 for cmd in commands if cmd not in text)

    def draft(prompt: str) -> ViralScriptOutput:
        script = call_gemini_structured(client, model, system_prompt, prompt, ViralScriptOutput)
        canonical = strip_speech_tags(script.spoken_narration)
        joined = strip_speech_tags(" ".join(b.text for b in script.narration_beats if b.text))
        if len(joined.split()) >= 20 and distance_text(joined) <= distance_text(canonical):
            script.spoken_narration = joined
        else:
            # A shorter beat summary must never replace a fully written script.
            script.spoken_narration = canonical
            script.narration_beats = []
            sentences = re.split(r"(?<=[.!?])\s+", canonical)
            for i, sentence in enumerate(sentences):
                role = ("hook" if i == 0 else "cta" if i == len(sentences)-1 else
                        "catch" if i == len(sentences)-2 else "problem" if i == 1 else
                        "reveal" if i == 2 else "proof")
                script.narration_beats.append(NarrationBeat(beat=role, style=BEAT_STYLE_DEFAULTS[role], text=sentence))
        return script

    if commands:
        user_prompt += ("\nKeep these CLI examples exactly as supplied, with literal flags. Explain POD and CONTAINER "
                        "as placeholders. Do not insert spaces inside an identifier. " + " | ".join(commands))
    out = draft(user_prompt)
    count = len(out.spoken_narration.split())
    if distance_text(out.spoken_narration) > 15:
        try:
            revised = draft(user_prompt + f"\nThe previous narration was {count} words. Rewrite to 160 words. "
                            "Use 8/23/32/50/30/17 words across the six beats. Explain the demonstration "
                            "and limitations in concrete language. No padding or new factual claims.\n"
                            + out.spoken_narration)
            if distance_text(revised.spoken_narration) < distance_text(out.spoken_narration):
                out = revised
        except Exception as exc:
            print(f"[Director] Length revision unavailable ({type(exc).__name__}).")
    if commands and any(cmd not in out.spoken_narration for cmd in commands):
        # Replace paraphrased commands with the supplied comparison, preserving the other beats.
        proof = " ".join(cmd + "." for cmd in commands)
        replacement = NarrationBeat(beat="proof", style=BEAT_STYLE_DEFAULTS["proof"], text=proof)
        beats = [b for b in out.narration_beats if not re.search(r"kubectl logs|dash dash previous", b.text, re.I)]
        pos = next((i for i, b in enumerate(beats) if b.beat in ("proof", "catch", "cta")), len(beats))
        beats.insert(pos, replacement)
        out.narration_beats = beats
        out.spoken_narration = strip_speech_tags(" ".join(b.text for b in beats))
    cadence_hits = validate_spoken_cadence(out.spoken_narration)
    if cadence_hits:
        print(f"[Director] Spoken-cadence warning (essay connectors detected): {cadence_hits}")
    from worker.opening_hooks import (
        first_sentence,
        generate_and_select_hooks,
        replace_first_sentence,
        score_hook_candidate,
    )
    current_opening = first_sentence(out.spoken_narration)
    raw_candidates: List[Any] = list(out.typed_hook_candidates or []) + list(out.hook_candidates or [])
    if current_opening:
        raw_candidates.append(current_opening)
    hook_sel = generate_and_select_hooks(
        raw_candidates,
        source_text=source_text,
        instructions=instructions,
        format_mode="short_9x16",
        topic=out.title,
    )
    winner_line = str(hook_sel.get("selected_hook") or "").strip()
    current_score = score_hook_candidate(current_opening, source_text=source_text, format_mode="short_9x16")
    should_replace = bool(winner_line) and (
        hook_sel.get("exact_override")
        or bool(current_score.get("rejected_reasons"))
        or (int(hook_sel.get("selected_score") or 0) > int(current_score.get("score") or 0))
    )
    if should_replace and winner_line != current_opening:
        out.spoken_narration = replace_first_sentence(out.spoken_narration, winner_line)
        beats = list(out.narration_beats or [])
        if beats:
            beats[0].text = replace_first_sentence(beats[0].text, winner_line)
            out.narration_beats = beats
            joined = strip_speech_tags(" ".join(b.text for b in beats if getattr(b, "text", "")))
            if joined:
                out.spoken_narration = joined
    out.selected_hook_reason = str(hook_sel.get("selected_hook_reason") or out.selected_hook_reason or "")
    if len(out.hook_candidates) < 3:
        out.hook_candidates = [c["line"] for c in (hook_sel.get("candidates") or []) if c.get("line")][:3]
    out.hook_selection = hook_sel
    print(
        "[HookEngine] Shorts selected "
        f"{hook_sel.get('selected_hook_type') or 'unknown'} "
        f"score={hook_sel.get('selected_score')} "
        f"candidates={len(hook_sel.get('candidates') or [])} "
        f"line={winner_line[:120]!r}"
    )
    return out


TTS_PRONUNCIATION_MAP: tuple[tuple[str, str], ...] = (
    (r"\bn8n\b", "en-eight-en"),
    (r"\bSaaS\b", "sass"),
    (r"\bOllama\b", "oh-lah-mah"),
    (r"\bPostgreSQL\b", "Post gress Q L"),
    (r"\bPostgres\b", "Post gress"),
    (r"\bSQL\b", "sequel"),
    (r"\bCLI\b", "C L I"),
    (r"\bGitHub\b", "Git Hub"),
    (r"\bNetworkChuck\b", "Network Chuck"),
    (r"\bDocker\b", "Docker"),
)

_ALLCAPS_SPOKEN_WORDS = (
    "OWN", "STACK", "LOCK", "FREE", "LINK", "HUMAN", "GUIDE", "TOOL",
    "FAIR", "LIST", "YES", "NO", "APP", "CODE", "SAVE", "TEST",
    "REAL", "FAKE", "WIN", "DROP", "VOTE", "CHECK", "START", "STOP",
    "OPEN", "OVERREACH", "PROFIT", "DEBT", "RISK", "SAFE", "BROKE",
)


def normalize_text_for_tts(narration: str) -> str:
    """Normalize currency, tech acronyms & ALL-CAPS CTA words strictly for TTS audio (keeps original spelling on screen)."""
    out = narration or ""
    # Currency normalization BEFORE acronym map so $500 million -> "500 million dollars"
    out = re.sub(r"\$(\d+(?:\.\d+)?)\s*(million|billion|trillion)\b", r"\1 \2 dollars", out, flags=re.IGNORECASE)
    out = re.sub(r"\$(\d+(?:\.\d+)?)M\b", r"\1 million dollars", out)
    out = re.sub(r"\$(\d+(?:\.\d+)?)B\b", r"\1 billion dollars", out)
    out = re.sub(r"\$(\d+(?:\.\d+)?)/mo\b", r"\1 dollars a month", out, flags=re.IGNORECASE)
    out = re.sub(r"\$0\b", "zero dollars", out)
    # Lowercase pronounceable ALL-CAPS CTA words so the voice speaks them instead of spelling O-W-N (preserves AI, API, PDF, iOS, MDM)
    out = re.sub(
        r"\b(" + "|".join(_ALLCAPS_SPOKEN_WORDS) + r")\b",
        lambda m: m.group(1).lower(),
        out,
    )
    try:
        from worker.tts_pronunciation import normalize_for_tts
    except ImportError:
        from tts_pronunciation import normalize_for_tts
    out = normalize_for_tts(out)
    for pattern, spoken_form in TTS_PRONUNCIATION_MAP:
        out = re.sub(pattern, spoken_form, out, flags=re.IGNORECASE)
    return out


def _run_edge_tts_with_retry(
    text: str,
    out_mp3: Path,
    voice: str,
    rate: str,
    attempts: int = 3,
    base_delay_sec: float = 1.5,
    runner=None,
    sleep_fn=None,
) -> None:
    """Retry transient edge-tts WebSocket drops with bounded exponential backoff."""
    _run = runner or (lambda t, o, v, r: asyncio.run(_run_edge_tts(t, o, v, r)))
    _sleep = sleep_fn or time.sleep
    last_exc: Optional[Exception] = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            _run(text, out_mp3, voice, rate)
            return
        except Exception as exc:
            last_exc = exc
            if attempt >= attempts:
                break
            delay = base_delay_sec * (2 ** (attempt - 1))
            print(f"[AudioTTS] edge-tts attempt {attempt}/{attempts} failed ({type(exc).__name__}: {str(exc)[:100]}); retrying in {delay:.1f}s...")
            _sleep(delay)
    if last_exc is not None:
        raise last_exc

async def _run_edge_tts(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_mp3))


def select_tts_voice_and_rate(narration: str) -> tuple[str, str]:
    """Auto-select authoritative Indian English Edge-TTS voice and measured fallback cadence."""
    explicit_voice = os.getenv("TTS_VOICE", "").strip()
    explicit_rate = os.getenv("TTS_RATE", "").strip()
    india_pattern = re.compile(
        r"\b(india|indian|rbi|rupee|rupees|inr|lakh|lakhs|crore|crores|emi|emis|mumbai|delhi|sensex|nifty|sebi|upi|malhotra)\b",
        re.IGNORECASE,
    )
    if explicit_voice:
        return explicit_voice, explicit_rate or "+3%"
    if india_pattern.search(narration or ""):
        return "en-IN-PrabhatNeural", explicit_rate or "+3%"
    return "en-US-AndrewMultilingualNeural", explicit_rate or "+3%"


def _synthesize_elevenlabs(text: str, out_mp3: Path) -> bool:
    """Tier 1 TTS: Optional ElevenLabs API if ELEVENLABS_API_KEY is configured."""
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        return False
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB").strip() or "pNInz6obpgDQGcFmaJgB"
    model_id = os.getenv("ELEVENLABS_MODEL_ID", "eleven_turbo_v2_5").strip() or "eleven_turbo_v2_5"
    try:
        import requests

        resp = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": model_id,
                "voice_settings": {"stability": 0.45, "similarity_boost": 0.78},
            },
            timeout=25,
        )
        if resp.status_code == 200 and len(resp.content) > 2000:
            out_mp3.write_bytes(resp.content)
            return True
        print(f"[AudioTTS] ElevenLabs HTTP {resp.status_code}; falling back to Tier 2.")
    except Exception as exc:
        print(f"[AudioTTS] ElevenLabs failed ({type(exc).__name__}: {str(exc)[:120]}); falling back to Tier 2.")
    return False


_LAST_TTS_ENGINE = "gemini-3.8-flash-tts"

VOICE_PRESETS: Dict[str, str] = {
    "fenrir_investigative": "Fenrir",
    "charon_storyteller": "Charon",
    "puck_energetic": "Puck",
    "orus_studio": "Orus",
    "kore_modern": "Kore",
}

BEAT_STYLE_DEFAULTS: Dict[str, str] = {
    "hook": "intrigued, crisp storytelling cadence, leaning in with quiet disbelief, medium-brisk pace",
    "problem": "conversational, slightly exasperated, matter-of-fact",
    "reveal": "confident, clear, energetic breakthrough tone",
    "proof": "focused, deliberate emphasis on key numbers, engaging",
    "catch": "candid, grounded, honest friend-to-friend tone",
    "cta": "warm, direct, natural conversational sign-off",
}

BROADCAST_VOCAL_CHAIN = (
    "silenceremove=start_periods=1:start_threshold=-45dB:"
    "stop_periods=-1:stop_duration=0.22:stop_threshold=-46dB,"
    "highpass=f=80,"
    "equalizer=f=180:t=q:w=1.0:g=2.2,"
    "equalizer=f=3200:t=q:w=1.2:g=2.5,"
    "equalizer=f=6800:t=q:w=1.8:g=-2.0,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=8:release=110:makeup=2,"
    "loudnorm=I=-14:TP=-1.5:LRA=7"
)


def get_last_tts_engine() -> str:
    return _LAST_TTS_ENGINE


def _build_wav_from_pcm_or_riff(raw_bytes: bytes, out_wav: Path, sample_rate: int = 24000) -> Path:
    """Write RIFF WAV directly if prefixed with b'RIFF', otherwise wrap 24kHz 16-bit mono PCM."""
    import struct

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if raw_bytes[:4] == b"RIFF":
        out_wav.write_bytes(raw_bytes)
        return out_wav

    num_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * num_channels * (bits_per_sample // 8)
    block_align = num_channels * (bits_per_sample // 8)
    data_size = len(raw_bytes)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    out_wav.write_bytes(header + raw_bytes)
    return out_wav


def _check_wav_sanity(wav_path: Path, min_duration_sec: float = 15.0) -> tuple[bool, str]:
    """Verify WAV duration >= min_duration_sec, non-silent RMS, and no >3.5s dead-air glitches."""
    import math
    import struct
    import wave

    if not wav_path.exists() or wav_path.stat().st_size < 4000:
        return False, "missing or tiny WAV"
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            n_ch = wf.getnchannels()
            n_frames = wf.getnframes()
            if sr <= 0 or n_frames <= 0:
                return False, "empty audio frames"
            dur = n_frames / float(sr)
            if dur < min_duration_sec:
                return False, f"duration {dur:.2f}s < {min_duration_sec:.2f}s"
            raw = wf.readframes(n_frames)
        samples = struct.unpack(f"<{len(raw) // 2}h", raw)
        if not samples:
            return False, "zero samples"
        step = max(1, (sr * n_ch) // 50)  # 20ms windows
        sq_total = sum((s / 32768.0) ** 2 for s in samples) / len(samples)
        rms_db = 20.0 * math.log10(max(math.sqrt(sq_total), 1e-12))
        if rms_db <= -55.0:
            return False, f"silent audio (rms={rms_db:.1f} dBFS)"
        silent_run = 0
        max_silent_sec = 0.0
        for idx in range(0, len(samples), step):
            win = samples[idx : idx + step]
            w_sq = sum((s / 32768.0) ** 2 for s in win) / max(1, len(win))
            w_db = 20.0 * math.log10(max(math.sqrt(w_sq), 1e-12))
            if w_db < -50.0:
                silent_run += len(win)
                max_silent_sec = max(max_silent_sec, silent_run / float(sr * n_ch))
            else:
                silent_run = 0
        if max_silent_sec > 3.5:
            return False, f"dead-air glitch ({max_silent_sec:.2f}s > 3.5s)"
        return True, f"ok ({dur:.2f}s, rms={rms_db:.1f} dBFS)"
    except Exception as exc:
        return False, f"wav parse error: {exc}"


def _tighten_dead_air_wav(
    in_wav: Path,
    out_wav: Path,
    max_gap_ms: int = 480,
    target_gap_ms: int = 240,
) -> Path:
    """Trim overlong silent pauses (>480ms -> ~240ms) on a WAV stem before Whisper alignment."""
    import math
    import shutil
    import struct
    import wave

    try:
        with wave.open(str(in_wav), "rb") as wf:
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw != 2 or sr <= 0:
            shutil.copy2(in_wav, out_wav)
            return out_wav
        samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))
        win_frames = max(1, int(sr * 0.02))  # 20ms frames
        win_samples = win_frames * n_ch
        max_sil_windows = max(1, max_gap_ms // 20)
        keep_half_windows = max(1, (target_gap_ms // 2) // 20)

        out_samples: List[int] = []
        sil_buf: List[List[int]] = []

        def _flush_sil() -> None:
            if not sil_buf:
                return
            if len(sil_buf) > max_sil_windows:
                trimmed = sil_buf[:keep_half_windows] + sil_buf[-keep_half_windows:]
                for w in trimmed:
                    out_samples.extend(w)
            else:
                for w in sil_buf:
                    out_samples.extend(w)
            sil_buf.clear()

        for i in range(0, len(samples), win_samples):
            chunk = samples[i : i + win_samples]
            sq = sum((s / 32768.0) ** 2 for s in chunk) / max(1, len(chunk))
            db = 20.0 * math.log10(max(math.sqrt(sq), 1e-12))
            if db < -46.0:
                sil_buf.append(chunk)
            else:
                _flush_sil()
                out_samples.extend(chunk)
        _flush_sil()

        packed = struct.pack(f"<{len(out_samples)}h", *out_samples)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(n_ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(packed)
        return out_wav
    except Exception:
        shutil.copy2(in_wav, out_wav)
        return out_wav


def _synthesize_gemini_tts(
    narration_or_beats: Any,
    out_wav: Path,
    *,
    model_name: str = "gemini-3.8-flash-tts",
    voice_preset: str = "fenrir_investigative",
    min_duration_sec: float = 15.0,
    client: Any = None,
) -> bool:
    """Synthesize expressive beat-directed voiceover in ONE multi-part v1beta call."""
    import base64

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if client is None and not api_key:
        return False

    try:
        from google import genai
        from google.genai import types
    except Exception as exc:
        print(f"[AudioTTS] google-genai unavailable ({type(exc).__name__}); skipping {model_name}.")
        return False

    voice_name = VOICE_PRESETS.get(voice_preset, "Fenrir")
    beats_input: List[tuple[str, str]] = []
    if isinstance(narration_or_beats, list) and narration_or_beats:
        for b in narration_or_beats:
            if isinstance(b, dict):
                b_key = str(b.get("beat") or "proof").strip().lower()
                b_style = str(b.get("style") or BEAT_STYLE_DEFAULTS.get(b_key, BEAT_STYLE_DEFAULTS["proof"])).strip()
                b_text = normalize_text_for_tts(str(b.get("text") or "").strip())
            else:
                b_key = str(getattr(b, "beat", "proof") or "proof").strip().lower()
                b_style = str(getattr(b, "style", "") or BEAT_STYLE_DEFAULTS.get(b_key, BEAT_STYLE_DEFAULTS["proof"])).strip()
                b_text = normalize_text_for_tts(str(getattr(b, "text", "") or "").strip())
            if b_text:
                beats_input.append((b_style, b_text))
    if not beats_input:
        plain = normalize_text_for_tts(str(narration_or_beats or "").strip())
        if not plain:
            return False
        beats_input.append((BEAT_STYLE_DEFAULTS["reveal"], plain))

    try:
        active_client = client or genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta", "timeout": 45000},
        )
        parts: List[Any] = []
        for style_cue, txt in beats_input:
            part_kwargs: Dict[str, Any] = {"text": txt}
            if hasattr(types, "SpeechMetadata"):
                part_kwargs["speech_metadata"] = types.SpeechMetadata(style=style_cue)
            try:
                parts.append(types.Part(**part_kwargs))
            except Exception:
                parts.append(types.Part(text=txt))

        contents = [types.Content(role="user", parts=parts)] if hasattr(types, "Content") else parts
        cfg = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        )
        resp = active_client.models.generate_content(
            model=model_name,
            contents=contents,
            config=cfg,
        )

        audio_chunks: List[bytes] = []
        for cand in (getattr(resp, "candidates", None) or []):
            content_obj = getattr(cand, "content", None)
            for p in (getattr(content_obj, "parts", None) or []):
                inline = getattr(p, "inline_data", None)
                data_val = getattr(inline, "data", None) if inline is not None else None
                if not data_val:
                    continue
                if isinstance(data_val, str):
                    audio_chunks.append(base64.b64decode(data_val))
                else:
                    audio_chunks.append(bytes(data_val))
        if not audio_chunks:
            print(f"[AudioTTS] {model_name} returned no audio parts; falling back.")
            return False

        raw_bytes = b"".join(audio_chunks)
        _build_wav_from_pcm_or_riff(raw_bytes, out_wav, sample_rate=24000)
        ok, reason = _check_wav_sanity(out_wav, min_duration_sec=min_duration_sec)
        if not ok:
            print(f"[AudioTTS] {model_name} failed sanity check ({reason}); falling back.")
            return False
        return True
    except Exception as exc:
        print(f"[AudioTTS] {model_name} failed ({type(exc).__name__}: {str(exc)[:140]}); falling back.")
        return False


def synthesize_and_clean_audio(
    narration: str,
    work_dir: Path,
    *,
    narration_beats: Optional[List[Any]] = None,
    voice_preset: str = "fenrir_investigative",
    min_duration_sec: float = 15.0,
) -> Path:
    """
    Generate expressive broadcast-EQ voiceover via provider cascade:
    1. gemini-3.8-flash-tts (Primary, multi-part beat acting direction)
    2. gemini-3.8-flash-lite-tts (Secondary)
    3. Optional ElevenLabs (only if ELEVENLABS_API_KEY set)
    4. Edge-TTS (Final Emergency Fallback)
    Preserves original spelling on screen and strips <...> speech tags from Whisper/captions.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_mp3 = work_dir / "voiceover_raw.mp3"
    raw_wav = work_dir / "voiceover_raw.wav"
    trimmed_wav = work_dir / "voiceover_trimmed.wav"
    clean_mp3 = work_dir / "voiceover_en_clean.mp3"

    clean_text = strip_speech_tags(narration)
    tts_narration = normalize_text_for_tts(clean_text)
    voice, rate = select_tts_voice_and_rate(clean_text)
    raw_input: Optional[Path] = None
    engine_used = "edge-tts"
    preset_key = voice_preset if voice_preset in VOICE_PRESETS else "fenrir_investigative"
    gemini_voice = VOICE_PRESETS.get(preset_key, "Fenrir")
    tts_source = narration_beats if narration_beats else narration

    global _LAST_TTS_ENGINE
    if _synthesize_gemini_tts(
        tts_source,
        raw_wav,
        model_name="gemini-3.8-flash-tts",
        voice_preset=preset_key,
        min_duration_sec=min_duration_sec,
    ):
        raw_input = _tighten_dead_air_wav(raw_wav, trimmed_wav)
        engine_used = f"gemini-3.8-flash-tts:{gemini_voice}"
    elif _synthesize_gemini_tts(
        tts_source,
        raw_wav,
        model_name="gemini-3.8-flash-lite-tts",
        voice_preset=preset_key,
        min_duration_sec=min_duration_sec,
    ):
        raw_input = _tighten_dead_air_wav(raw_wav, trimmed_wav)
        engine_used = f"gemini-3.8-flash-lite-tts:{gemini_voice}"
    elif _synthesize_elevenlabs(tts_narration, raw_mp3):
        raw_input = raw_mp3
        engine_used = "elevenlabs"
    else:
        try:
            _run_edge_tts_with_retry(tts_narration, raw_mp3, voice, rate, attempts=3)
        except Exception:
            fallback_voice = "en-IN-NeerjaNeural" if "en-IN" in voice else "en-US-BrianMultilingualNeural"
            voice = fallback_voice
            _run_edge_tts_with_retry(tts_narration, raw_mp3, voice, rate, attempts=3)
        raw_input = raw_mp3
        engine_used = f"edge-tts:fallback:{voice}@{rate}"

    _LAST_TTS_ENGINE = engine_used
    (work_dir / "tts_engine.txt").write_text(engine_used, encoding="utf-8")
    print(f"[AudioTTS] Engine={engine_used} (tts_normalized={tts_narration != clean_text})")

    cmd = [
        "ffmpeg", "-y", "-i", str(raw_input),
        "-af", BROADCAST_VOCAL_CHAIN,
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
    def _attach_hook_selection(sb_obj: Any) -> Any:
        hook_sel_val = getattr(script, "hook_selection", None)
        if hook_sel_val:
            if isinstance(sb_obj, dict):
                sb_obj.setdefault("meta", {})["hook_selection"] = hook_sel_val
            else:
                try:
                    object.__setattr__(sb_obj, "hook_selection", hook_sel_val)
                except Exception:
                    pass
        return sb_obj

    if ((render_style or "auto").strip().lower() in ("swiss_studio", "auto")
            and os.getenv("SHORTS_VISUAL_STYLE", "context_mode") == "context_mode"):
        from worker.context_director import direct
        directed = direct(client, script.title, timestamps_data, watermark, instructions)
        if directed:
            return _attach_hook_selection(directed)
    chosen_style = resolve_render_style(render_style, script.title, script.spoken_narration, instructions)
    print(f"[Director] Resolved render_style='{chosen_style}' (requested='{render_style}')")

    if chosen_style == "swiss_studio":
        assets_dir = (work_dir / "hf_project" / "assets") if work_dir else None
        return _attach_hook_selection(generate_swiss_storyboard(
            client=client,
            script_text=script.spoken_narration,
            timestamps_data=timestamps_data,
            watermark=watermark,
            title=script.title,
            instructions=instructions,
            assets_dir=assets_dir,
        ))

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
    return _attach_hook_selection(storyboard)
