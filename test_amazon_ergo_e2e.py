"""
End-to-End Verification Script for Amazon Ergo 1.1T Continuous Motion Upgrade (`test_amazon_ergo_e2e.py`):
1. Synthesizes English voiceover + extracts & ground-truth aligns Whisper timestamps.
2. Directs word-synced `obsidian_kinetic` scenes across dark/light/cobalt contrast shifts
   with sentence-locked cuts and 4 sub-beat cues (`c1..c4`) + living SVG telemetry.
3. Mixes voiceover + procedural micro-SFX (-14 LUFS).
4. Runs Playwright Multi-Checkpoint QA (t=st+0.35s, mid, en-0.35s) verifying:
   - Static-Hold Pixel Diff scores (zero frozen slides)
   - Monotonic counter check (zero backwards glitches)
   - Caption spacing check (zero concatenated words)
   - Zero stale 2024 hallucinations & 3-mode contrast shifts
5. Renders final MP4 (< 42 MB) & saves contact sheet for visual inspection.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
WORKER_DIR = ROOT_DIR / "worker"
for p in (str(ROOT_DIR), str(WORKER_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from config import get_genai_client  # noqa: E402
from director_agent import extract_word_timestamps, synthesize_and_clean_audio  # noqa: E402
from engine.themes import detect_theme_for_topic, get_theme  # noqa: E402
from render_pipeline import _prepare_isolated_hf_project, _render_frames_with_playwright, enforce_mp4_size_limit  # noqa: E402
from scene_artist import generate_bespoke_scenes  # noqa: E402
from audio_mix import mix_studio_audio  # noqa: E402
from scripts.visual_qa import self_healing_qa_loop  # noqa: E402

AMAZON_ERGO_SCRIPT = (
    "Why is Jeff Bezos celebrating an Amazon model most developers missed? "
    "Amazon just launched Ergo, a 1.1 trillion parameter model. "
    "It tears through execution at 2,200 tokens per second on AWS Nitro and Trainium3. "
    "Closed models hoard 100% control with 0% weight visibility. "
    "Meanwhile Ergo slashes cost from $1.41 down to $0.19 per million tokens. "
    "You can download all 626 gigabytes for self-hosting on a lightning-fast private cluster. "
    "Every edge belongs to teams that own their stack. Drop your thoughts below and subscribe!"
)


def main() -> int:
    work_dir = ROOT_DIR / ".temp" / "amazon_ergo_e2e"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    print("1. Synthesizing voiceover + extracting & ground-truth aligning timestamps...")
    audio_path = synthesize_and_clean_audio(AMAZON_ERGO_SCRIPT, work_dir)
    ts_path = work_dir / "timestamps.json"
    ts_data = extract_word_timestamps(audio_path, ts_path, canonical_script=AMAZON_ERGO_SCRIPT)
    print(f"   Duration: {ts_data.get('duration')}s | Aligned words: {len(ts_data.get('words', []))}")

    print("2. Directing sentence-locked, word-synced scenes in obsidian_kinetic...")
    client = get_genai_client()
    theme_id = detect_theme_for_topic("Amazon Ergo 1.1T AI Model", AMAZON_ERGO_SCRIPT)
    assert theme_id == "obsidian_kinetic", f"Expected obsidian_kinetic theme, got {theme_id}"
    theme = get_theme(theme_id)

    storyboard = generate_bespoke_scenes(
        client=client,
        script_text=AMAZON_ERGO_SCRIPT,
        timestamps_data=ts_data,
        theme=theme,
        watermark="SoccerShit",
        title="Amazon Ergo 1.1T: 2,200 Tokens/Sec & $0.19 Cost",
    )

    modes = [s.surface_mode for s in storyboard.scenes]
    layouts = [s.visual_grammar for s in storyboard.scenes]
    print(f"   Theme: {theme.id} | Scenes: {len(storyboard.scenes)}")
    print(f"   Surface modes: {modes}")
    print(f"   Layout modes : {layouts}")

    assert "high_contrast_light" in modes, f"Expected high_contrast_light contrast shift in {modes}"
    assert "bold_accent" in modes or "primary" in modes, f"Expected diverse modes in {modes}"
    for i in range(1, len(layouts)):
        assert layouts[i] != layouts[i - 1], f"Repeated adjacent layout {layouts[i]}"

    for sc in storyboard.scenes:
        # Check sentence-locked termination (should never slice mid-clause)
        assert sc.spoken_text.strip().rstrip("\"'”’)").endswith((".", "!", "?", ";", "—", ",")), (
            f"Mid-sentence scene cut detected in {sc.scene_id}: '{sc.spoken_text}'"
        )
        assert "2024" not in sc.html_content, f"Stale 2024 year leaked into {sc.scene_id}"
        print(
            f"   - {sc.scene_id} [{sc.start_sec:.2f}s->{sc.end_sec:.2f}s cut@{sc.cut_sec:.2f}s] "
            f"{sc.visual_grammar} | {sc.surface_mode} | cues={sc.cues} | '{sc.headline}'"
        )

    sb_path = work_dir / "storyboard.json"
    sb_dict = storyboard.model_dump()
    sb_path.write_text(json.dumps(sb_dict, indent=2), encoding="utf-8")

    print("3. Mixing studio micro-SFX + ambient pad (-14 LUFS)...")
    cut_times = [s.cut_sec for s in storyboard.scenes[:-1]]
    pop_times = [s.pop_sec for s in storyboard.scenes]
    master_audio = mix_studio_audio(
        voiceover_mp3=audio_path,
        cut_times=cut_times,
        pop_times=pop_times,
        work_dir=work_dir,
        theme_id=theme.id,
    )

    print("4. Compiling & running Multi-Checkpoint Motion, Counter & Caption QA...")
    hf_dir = _prepare_isolated_hf_project(work_dir, master_audio)
    html_path = hf_dir / "index.html"

    qa_ok, qa_report = self_healing_qa_loop(
        html_path=html_path,
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_path=master_audio,
        watermark="SoccerShit",
        max_retries=2,
        genai_client=client,
    )
    print(f"   QA Result: ok={qa_ok}, checkpoints={qa_report.get('total_checkpoints')}, failures={len(qa_report.get('failures', []))}")
    print("   Motion Pixel Diffs per Scene:")
    for sid, md in (qa_report.get("motion_diffs") or {}).items():
        print(f"     * {sid}: early->mid={md['early_to_mid']:.3f}, mid->late={md['mid_to_late']:.3f} (min={md['min_diff']:.3f}, max={md['max_diff']:.3f})")
    if qa_report.get("failures"):
        print("   Failures:", json.dumps(qa_report["failures"], indent=2))
    assert qa_ok, f"Visual QA failed: {qa_report.get('failures')}"

    sheet_src = Path(qa_report["contact_sheet"])
    sheet_dst = ROOT_DIR / ".temp" / "amazon_ergo_contact_sheet.png"
    shutil.copy2(sheet_src, sheet_dst)
    print(f"   Contact Sheet saved: {sheet_dst}")

    print("5. Rendering final verification MP4 (<42 MB check)...")
    out_mp4 = ROOT_DIR / ".temp" / "amazon_ergo_v1.mp4"
    _render_frames_with_playwright(html_path=html_path, audio_path=master_audio, out_mp4=out_mp4, fps=30)
    size_mb = enforce_mp4_size_limit(out_mp4)
    assert size_mb <= 42.0, f"MP4 exceeded 42 MB: {size_mb:.2f} MB"
    print(f"ALL CHECKS PASSED! MP4={out_mp4} ({size_mb:.2f} MB) | Sheet={sheet_dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
