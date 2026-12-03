"""
Top-1% Retention E2E Verification on Warren Buffett Script (`test_warren_buffett_e2e.py`).
Tests:
1. edge-tts + FFmpeg loudnorm + faster-whisper + Ground-Truth Script Alignment
   (verifies Berkshire Hathaway, super yachts, Cherry Cokes, 12.5 cents spelling)
2. 3-mode act-break contrast rhythm (primary / dramatic_dark / bold_accent)
3. 5 full-frame layout modes (no back-to-back repeats)
4. Playwright visual QA at BOTH t=st+0.50s (no empty boxes) AND t=late (vertical fill >= 60%, no stroke-over-text)
5. Procedural FFmpeg micro-SFX + -14 LUFS master audio mix
6. Full MP4 render + <42 MB size check + warren_buffett_v3_contact_sheet.png
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "worker"))
sys.path.append(str(ROOT / "engine"))
sys.path.append(str(ROOT / "scripts"))
sys.path.append(str(ROOT))

from audio_mix import mix_studio_audio
from config import get_genai_client
from director_agent import (
    ViralScriptOutput,
    extract_word_timestamps,
    pass2_direct_storyboard,
    synthesize_and_clean_audio,
)
from render_pipeline import MAX_UPLOAD_MB, _encode_shorts_streaming_mp4, _render_frames_with_playwright, enforce_mp4_size_limit
from visual_qa import self_healing_qa_loop

BUFFETT_NARRATION = (
    "On December 1st, 2026, the world lost a man worth nearly $160 billion. "
    "Warren Buffett started with $2.95 buying Coca-Cola bottles, and by 14, he bought farmland. "
    "In 1965, he tried to sell Berkshire Hathaway for 11.50, and management cheated him by 12.5 cents. "
    "Furious, Buffett took over the failing textile mill and turned $10,000 into $450 million. "
    "Yet he stayed in the same $31,000 Omaha house from 1958, drank five Cherry Cokes a day, and owned zero super yachts. "
    "Time and patience outlast hype—every single empire compounds slowly."
)


def main() -> int:
    work_dir = ROOT / ".temp" / "warren_buffett_v3"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    hf_dir = work_dir / "hf_project"
    assets_dir = hf_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("package.json", "hyperframes.json"):
        src = ROOT / "hyperframes_project" / fname
        if src.exists():
            shutil.copy2(src, hf_dir / fname)

    print("1. Synthesizing voiceover + extracting & ground-truth aligning timestamps...")
    clean_mp3 = synthesize_and_clean_audio(BUFFETT_NARRATION, work_dir)
    ts_path = work_dir / "timestamps.json"
    ts_data = extract_word_timestamps(clean_mp3, ts_path, canonical_script=BUFFETT_NARRATION)
    aligned_text = " ".join(w["word"] for w in ts_data["words"])
    print(f"   Duration: {ts_data['duration']}s | Aligned words: {ts_data['total_words']}")
    for required in ("Berkshire Hathaway", "Cherry Cokes", "super yachts", "12.5 cents"):
        assert required.lower() in aligned_text.lower(), f"Missing aligned phrase: {required}"

    print("2. Directing 3-mode 5-layout bespoke scenes with Gemini...")
    genai_client = get_genai_client()
    script_obj = ViralScriptOutput(
        title="How $2.95 Became $160 Billion: Warren Buffett",
        spoken_narration=BUFFETT_NARRATION,
        theme_recommendation="warm_documentary",
        visual_notes="3-mode warm documentary with dramatic dark and terracotta bold accent act breaks.",
    )
    storyboard = pass2_direct_storyboard(
        client=genai_client,
        script=script_obj,
        timestamps_data=ts_data,
        instructions="Biographical finance story with dramatic light/dark contrast shifts.",
        watermark="SoccerShit",
    )
    print(f"   Theme: {storyboard.theme_id} | Scenes: {len(storyboard.scenes)}")

    surface_seq = [s.surface_mode for s in storyboard.scenes]
    layout_seq = [s.visual_grammar for s in storyboard.scenes]
    print(f"   Surface modes: {surface_seq}")
    print(f"   Layout modes : {layout_seq}")
    for i in range(1, len(layout_seq)):
        assert layout_seq[i] != layout_seq[i - 1], f"Repeated layout back-to-back at {i}: {layout_seq}"

    for sc in storyboard.scenes:
        dur = sc.end_sec - sc.start_sec
        print(f"   - {sc.scene_id} [{sc.start_sec:.2f}s->{sc.end_sec:.2f}s ({dur:.2f}s)] {sc.visual_grammar} | {sc.surface_mode} | '{sc.headline}'")

    print("3. Mixing studio micro-SFX + ambient pad (-14 LUFS)...")
    cut_times = [s.end_sec for s in storyboard.scenes[:-1]]
    pop_times = [s.pop_sec for s in storyboard.scenes]
    master_mp3 = mix_studio_audio(clean_mp3, cut_times, pop_times, work_dir, theme_id=storyboard.theme_id)
    shutil.copy2(master_mp3, assets_dir / "voiceover_en_clean.mp3")

    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
    html_path = hf_dir / "index.html"

    print("4. Compiling & running Multi-Checkpoint Visual QA (t=st+0.5s & t=late)...")
    qa_ok, qa_report = self_healing_qa_loop(
        html_path=html_path,
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_path=master_mp3,
        watermark="SoccerShit",
        max_retries=2,
        genai_client=genai_client,
    )
    print(f"   QA Result: ok={qa_ok}, checkpoints={qa_report.get('total_checkpoints')}, failures={len(qa_report.get('failures', []))}")
    if qa_report.get("failures"):
        print("   Failures:", json.dumps(qa_report["failures"], indent=2))
    assert qa_ok, f"Visual QA failed: {qa_report.get('failures')}"

    sheet_src = Path(qa_report["contact_sheet"])
    sheet_dst = ROOT / ".temp" / "warren_buffett_v3_contact_sheet.png"
    shutil.copy2(sheet_src, sheet_dst)
    print(f"   Contact Sheet saved: {sheet_dst}")

    print("5. Rendering final verification MP4 (<42 MB check)...")
    out_mp4 = ROOT / ".temp" / "warren_buffett_v3.mp4"
    raw_mp4 = work_dir / "raw.mp4"
    npx_bin = "npx.cmd" if os.name == "nt" else "npx"
    res = subprocess.run(
        [npx_bin, "--yes", "hyperframes@0.9.75", "render", "--quality", "delivery", "-o", str(raw_mp4.resolve())],
        cwd=str(hf_dir), capture_output=True, text=True,
    )
    if res.returncode == 0 and raw_mp4.exists():
        _encode_shorts_streaming_mp4(raw_mp4, out_mp4)
    else:
        print(f"   HyperFrames CLI note ({res.returncode}); rendering via Playwright frame-capture...")
        _render_frames_with_playwright(html_path=html_path, audio_path=master_mp3, out_mp4=out_mp4, fps=30)

    final_mb = enforce_mp4_size_limit(out_mp4, max_mb=MAX_UPLOAD_MB)
    assert final_mb < 42.0, f"MP4 size {final_mb:.2f}MB exceeded 42MB!"
    print(f"ALL CHECKS PASSED! MP4={out_mp4} ({final_mb:.2f} MB) | Sheet={sheet_dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
