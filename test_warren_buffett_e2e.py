"""
End-to-End Local Verification on the Warren Buffett Narration (`test_warren_buffett_e2e.py`).
Tests:
1. Real edge-tts + FFmpeg loudnorm audio generation
2. Real faster-whisper word-level timestamp alignment
3. Director Agent theme selection (must select warm_documentary, NEVER editorial_matte)
4. Real Gemini per-scene bespoke generation (3-zone vertical layout, inline SVGs, GSAP motion)
5. Playwright Visual QA + vertical coverage (>= 60%, bottom >= 1120px) + topic relevance + Vision Critique
6. Saves contact_sheet.png for visual inspection
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "worker"))
sys.path.append(str(ROOT / "engine"))
sys.path.append(str(ROOT / "scripts"))
sys.path.append(str(ROOT))

from config import get_genai_client
from director_agent import (
    ViralScriptOutput,
    extract_word_timestamps,
    pass2_direct_storyboard,
    synthesize_and_clean_audio,
)
from visual_qa import self_healing_qa_loop

BUFFETT_NARRATION = (
    "On December 1st, 2026, the world lost a man worth nearly $160 billion. "
    "Warren Buffett started with $2.95 buying Coca-Cola bottles, and by age 14, he bought farmland. "
    "In 1965, he took over a failing textile mill called Berkshire Hathaway and compounded it by 6,000,000%. "
    "Yet he lived in the same $31,000 Omaha house he bought in 1958, and drank five Cherry Cokes a day. "
    "While Wall Street chased Apple and hype, he proved you don't need genius timing—patience builds empires."
)


def main() -> int:
    work_dir = ROOT / ".temp" / "warren_buffett_test"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    hf_dir = work_dir / "hf_project"
    assets_dir = hf_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    print("1. Synthesizing studio voiceover...")
    clean_mp3 = synthesize_and_clean_audio(BUFFETT_NARRATION, work_dir)
    shutil.copy2(clean_mp3, assets_dir / "voiceover_en_clean.mp3")

    print("2. Extracting faster-whisper word timestamps...")
    ts_path = work_dir / "timestamps.json"
    ts_data = extract_word_timestamps(clean_mp3, ts_path)
    print(f"   Duration: {ts_data['duration']}s, words: {ts_data['total_words']}")

    print("3. Directing bespoke scenes with Gemini...")
    genai_client = get_genai_client()
    script_obj = ViralScriptOutput(
        title="The $160 Billion Patience Empire: Warren Buffett",
        spoken_narration=BUFFETT_NARRATION,
        theme_recommendation="warm_documentary",
        visual_notes="Historical biographical documentary style with Berkshire compounding curve, 1958 Omaha house, and Cherry Coke facts.",
    )
    storyboard = pass2_direct_storyboard(
        client=genai_client,
        script=script_obj,
        timestamps_data=ts_data,
        instructions="Biographical finance story with historical warm documentary aesthetic.",
        watermark="SoccerShit",
    )
    print(f"   Selected Theme: {storyboard.theme_id}, Scenes: {len(storyboard.scenes)}")
    assert storyboard.theme_id != "editorial_matte", f"Expected non-editorial_matte theme, got {storyboard.theme_id}"

    for sc in storyboard.scenes:
        dur = sc.end_sec - sc.start_sec
        print(f"   - {sc.scene_id} [{sc.start_sec:.2f}s->{sc.end_sec:.2f}s ({dur:.2f}s)] {sc.visual_grammar} | '{sc.headline}' | trans={sc.transition_type}")

    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
    html_path = hf_dir / "index.html"

    print("4. Compiling HTML & running Self-Healing Playwright + Vision Visual QA...")
    qa_ok, qa_report = self_healing_qa_loop(
        html_path=html_path,
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_path=clean_mp3,
        watermark="SoccerShit",
        max_retries=2,
        genai_client=genai_client,
    )

    print(f"   QA Result: ok={qa_ok}, checkpoints={qa_report.get('total_checkpoints')}, failures={len(qa_report.get('failures', []))}")
    if qa_report.get("failures"):
        print("   Failures:", json.dumps(qa_report["failures"], indent=2))
    print(f"   Contact Sheet: {qa_report.get('contact_sheet')}")
    print(f"   Font Status: {json.dumps(qa_report.get('font_status'))}")
    print(f"   Vision Critique: {json.dumps(qa_report.get('vision_critique'))}")

    assert qa_ok, f"Visual QA failed: {qa_report.get('failures')}"
    return 0


if __name__ == "__main__":
    sys.exit(main())
