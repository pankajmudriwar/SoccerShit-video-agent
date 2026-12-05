"""
End-to-End Verification Script: Media-First Cinematic Shorts Engine (`test_amazon_ergo_cinematic.py`):
1. Uses tightened ~45-50s Amazon Ergo 1.1T script featuring:
   Trojan horse, Trainium3 silicon, razor and blades, neurosurgeon applying a band-aid,
   100% vs 0%, $1.41 vs $0.19, 626 GB weights, and closing CTA.
2. Directs fast 2.8s-4.5s scenes with alternating full-bleed camera presets & zero wavy dot SVGs.
3. Generates 1080x1920 editorial visuals via Cloudflare Workers AI (FLUX.2 Klein 4B -> FLUX.1 Schnell).
4. Mixes snappy micro-SFX + -14 LUFS master audio.
5. Runs Playwright + Vision Critique QA checking:
   - Loaded <img class="scene-bg-image"> & visible headline at t=st+0.15s (zero blank opening frames)
   - Hero-region pixel diffs (y=140..1480) across st+0.15s -> mid -> en-0.25s
   - Zero "SoccerShit" watermark leak, zero `100% %` double suffixes, monotonic counters, spaced phrase captions
6. Saves `.temp/amazon_ergo_cinematic_contact_sheet.png` and `.temp/amazon_ergo_cinematic.mp4` (< 42 MB).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
WORKER_DIR = ROOT_DIR / "worker"
for p in (str(ROOT_DIR), str(WORKER_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from audio_mix import mix_studio_audio  # noqa: E402
from config import get_channel_watermark, get_genai_client  # noqa: E402
from director_agent import extract_word_timestamps, synthesize_and_clean_audio  # noqa: E402
from engine.themes import detect_theme_for_topic, get_theme  # noqa: E402
from render_pipeline import _prepare_isolated_hf_project, _render_frames_with_playwright, enforce_mp4_size_limit  # noqa: E402
from scene_artist import generate_bespoke_scenes  # noqa: E402
from visual_assets import generate_scene_images  # noqa: E402
from scripts.visual_qa import self_healing_qa_loop  # noqa: E402

AMAZON_ERGO_CINEMATIC_SCRIPT = (
    "Why would Amazon burn a billion dollars? They are giving away a massive AI model for free. "
    "Ergo isn't charity. It's a one trillion dollar Trojan horse targeting Nvidia's AI chip moat. "
    "This 1.1 trillion parameter monster hits 2,200 tokens per second. It runs on custom Trainium3 silicon. "
    "Closed labs hoard 100% control with 0% weight access. Instead, Amazon plays the classic razor and blades cloud game. "
    "Paying frontier API prices for simple routing is absurd. It's like hiring a neurosurgeon to apply a band-aid. "
    "Download the 626 gigabyte weights yourself. Slash token cost from $1.41 to $0.19, and own your compute stack. "
    "Drop your thoughts below and subscribe!"
)


def main() -> int:
    work_dir = ROOT_DIR / ".temp" / "amazon_ergo_cinematic_e2e"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    print("1. Synthesizing audio + extracting & ground-truth aligning timestamps...")
    audio_path = synthesize_and_clean_audio(AMAZON_ERGO_CINEMATIC_SCRIPT, work_dir)
    ts_path = work_dir / "timestamps.json"
    ts_data = extract_word_timestamps(audio_path, ts_path, canonical_script=AMAZON_ERGO_CINEMATIC_SCRIPT)
    total_dur = float(ts_data.get("duration") or 0.0)
    print(f"   Duration: {total_dur:.2f}s | Words: {len(ts_data.get('words', []))}")

    print("2. Directing fast 2.8-4.5s scenes + concrete image prompts (no SoccerShit watermark)...")
    client = get_genai_client()
    theme_id = detect_theme_for_topic("Amazon Ergo 1.1T Trojan Horse Strategy", AMAZON_ERGO_CINEMATIC_SCRIPT)
    assert theme_id == "obsidian_kinetic", f"Expected obsidian_kinetic, got {theme_id}"
    theme = get_theme(theme_id)
    watermark = get_channel_watermark("")
    assert "soccershit" not in watermark.lower(), f"Stale watermark leaked: {watermark}"

    storyboard = generate_bespoke_scenes(
        client=client,
        script_text=AMAZON_ERGO_CINEMATIC_SCRIPT,
        timestamps_data=ts_data,
        theme=theme,
        watermark=watermark,
        title="Amazon Ergo 1.1T: The $1T Trojan Horse Strategy",
    )

    scenes = storyboard.scenes
    avg_len = round(sum(s.end_sec - s.start_sec for s in scenes) / max(1, len(scenes)), 2)
    print(f"   Theme: {theme.id} | Scenes: {len(scenes)} | Avg Scene Length: {avg_len:.2f}s")
    for s in scenes:
        print(
            f"   - {s.scene_id} [{s.start_sec:.2f}s->{s.end_sec:.2f}s ({s.end_sec - s.start_sec:.2f}s)] "
            f"{s.visual_grammar} | cam={s.camera_preset} | mode={s.surface_mode} | '{s.headline}' | img={s.image_filename}"
        )

    sb_path = work_dir / "storyboard.json"
    sb_dict = storyboard.model_dump()
    sb_path.write_text(json.dumps(sb_dict, indent=2), encoding="utf-8")

    print("3. Mixing studio micro-SFX + ambient pad (-14 LUFS)...")
    cut_times = [s.cut_sec for s in scenes[:-1]]
    pop_times = [s.pop_sec for s in scenes]
    master_audio = mix_studio_audio(
        voiceover_mp3=audio_path,
        cut_times=cut_times,
        pop_times=pop_times,
        work_dir=work_dir,
        theme_id=theme.id,
    )

    hf_dir = _prepare_isolated_hf_project(work_dir, master_audio)

    print("4. Generating bespoke 1080x1920 images via Cloudflare FLUX...")
    asset_report = generate_scene_images(
        scenes=sb_dict["scenes"],
        assets_dir=hf_dir / "assets",
        theme_id=theme.id,
        max_workers=3,
    )
    print(
        f"   Cloudflare Assets: count={asset_report['count']}, models={asset_report['models_used']}, "
        f"avg_sec={asset_report['avg_sec_per_image']}s/img, total={asset_report['total_sec']}s"
    )

    print("5. Compiling & running Multi-Checkpoint Image, Motion & Brand QA (t=st+0.15s, mid, en-0.25s)...")
    html_path = hf_dir / "index.html"
    qa_ok, qa_report = self_healing_qa_loop(
        html_path=html_path,
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_path=master_audio,
        watermark=watermark,
        max_retries=2,
        genai_client=client,
    )
    print(f"   QA Result: ok={qa_ok}, checkpoints={qa_report.get('total_checkpoints')}, failures={len(qa_report.get('failures', []))}")
    print("   Hero-Region Motion Pixel Diffs (y=140..1480):")
    for sid, md in (qa_report.get("motion_diffs") or {}).items():
        print(f"     * {sid}: early->mid={md['early_to_mid']:.3f}, mid->late={md['mid_to_late']:.3f} (min={md['min_diff']:.3f}, max={md['max_diff']:.3f})")
    if qa_report.get("failures"):
        print("   Failures:", json.dumps(qa_report["failures"], indent=2))
    assert qa_ok, f"Visual QA failed: {qa_report.get('failures')}"

    sheet_src = Path(qa_report["contact_sheet"])
    sheet_dst = ROOT_DIR / ".temp" / "amazon_ergo_cinematic_contact_sheet.png"
    shutil.copy2(sheet_src, sheet_dst)
    print(f"   Contact Sheet saved: {sheet_dst}")

    print("6. Rendering final verification MP4 (<42 MB check)...")
    out_mp4 = ROOT_DIR / ".temp" / "amazon_ergo_cinematic.mp4"
    _render_frames_with_playwright(html_path=html_path, audio_path=master_audio, out_mp4=out_mp4, fps=30)
    size_mb = enforce_mp4_size_limit(out_mp4)
    assert size_mb <= 42.0, f"MP4 exceeded 42 MB: {size_mb:.2f} MB"

    print(
        f"ALL CHECKS PASSED! Duration={total_dur:.2f}s | Scenes={len(scenes)} (avg {avg_len:.2f}s) | "
        f"Models={asset_report['models_used']} ({asset_report['avg_sec_per_image']}s/img) | "
        f"MP4={out_mp4} ({size_mb:.2f} MB) | Sheet={sheet_dst}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
