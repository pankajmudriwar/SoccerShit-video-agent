"""
Lightweight Local Verification for `swiss_studio` Minimalist Kinetic UI Engine (`test_swiss_studio_qa.py`).

Tests WITHOUT heavy local MP4 rendering:
  1. Webpage capture security/quality gate (`validate_captured_webpage`, `is_blocked_or_invented_url`, `capture_webpage_screenshot`)
     strictly rejects 404, login redirects, Cloudflare Turnstile/CAPTCHA, and invented URLs without writing files.
  2. Single closing `artifact_3d_cta` enforcement + non-duplication of spoken sentences (`duplicate_swiss_text` gate).
  3. All upgraded enlarged (`920-950px`) components:
     - hub_spoke_intro ("3 Free Tools")
     - before_after_wipe_slider (Upscayl FLUX photo wipe)
     - shatter_pricing_card (`shatter_break`: Notion $12/month -> 12-shard shatter burst)
     - shatter_pricing_card (`zoom_punch`: Recordly $90/year camera zoom)
     - macos_app_window_demo (blocked/invented URL -> crisp native GSAP-animated `github_pr_diff` mockup)
     - artifact_3d_cta (strictly final closing scene)
  4. Full-width top progress bar verification (`trackWidth >= 950`, `fillRatio >= 0.98` at `totalDuration - 0.1s`).
  5. Playwright multi-checkpoint DOM + motion-diff audit + contact sheet (`swiss_studio_contact_sheet.png`).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
WORKER_DIR = ROOT_DIR / "worker"
for p in (str(WORKER_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from dotenv import load_dotenv

load_dotenv(ROOT_DIR / ".env")

from engine.compile_hyperframes import compile_composition
from engine.swiss_components import (
    Swiss3DCtaSpec,
    SwissChecklistRow,
    SwissPricingSpec,
    SwissScenePlan,
    SwissSliderSpec,
    SwissWindowSpec,
)
from scripts.visual_qa import check_hud_number_grounding, run_visual_qa
from worker.audio_mix import mix_studio_audio
from worker.director_agent import (
    extract_word_timestamps,
    resolve_render_style,
    select_tts_voice_and_rate,
    synthesize_and_clean_audio,
)
from worker.scene_artist import (
    find_hallucinated_hud_numbers,
    generate_swiss_storyboard,
    segment_narration_into_beats,
)
from worker.visual_assets import (
    capture_webpage_screenshot,
    generate_scene_images,
    is_blocked_or_invented_url,
    validate_captured_webpage,
)

TEST_SCRIPT = (
    "Stop paying monthly bills when these three free GitHub tools exist. "
    "Number one, Upscayl turns blurry photos razor sharp cleanly offline. "
    "Number two, AppFlowy shatters Notion's twelve dollar monthly plan completely free. "
    "Number three, Recordly replaces ninety dollar screen recorders with local privacy. "
    "No cloud upload, no subscription, and works across Mac, Windows, and Linux. "
    "Comment guide below to grab all three links."
)

TEST_TITLE = "3 Free GitHub Tools That Replace Paid Software"


def _build_component_plans(beats: list[dict]) -> list[SwissScenePlan]:
    templates = [
        SwissScenePlan(
            component_type="hub_spoke_intro",
            surface_mode="primary",
            kicker="OPEN SOURCE",
            headline="3 Free Tools",
            highlight_words=["free", "GitHub", "tools", "monthly", "bills"],
            center_icon="github",
            orbit_icons=["windows", "apple", "linux", "sliders", "layers", "video"],
        ),
        SwissScenePlan(
            component_type="before_after_wipe_slider",
            surface_mode="elevated_white",
            kicker="Number 01",
            headline="Upscayl AI",
            highlight_words=["Upscayl", "blurry", "razor", "sharp", "offline"],
            center_icon="sliders",
            item_number="01",
            slider=SwissSliderSpec(
                before_label="BEFORE",
                after_label="AFTER",
                after_mode="image",
                image_prompt="Crisp vintage camera lens and sleek aluminum workstation portrait photography",
            ),
        ),
        SwissScenePlan(
            component_type="shatter_pricing_card",
            surface_mode="contrast_slate",
            kicker="Number 02",
            headline="AppFlowy Note",
            highlight_words=["AppFlowy", "shatters", "Notion", "free", "twelve"],
            center_icon="layers",
            item_number="02",
            pricing=SwissPricingSpec(
                plan_name="Notion Plus",
                price="$12/month",
                features=["Per-seat monthly bill", "Cloud storage limits", "Closed proprietary sync"],
                cta_label="Upgrade Workspace",
                effect_mode="shatter_break",
                shatter_trigger_keyword="free",
                replacement_pill="FREE & OPEN SOURCE",
                dark_card=True,
            ),
        ),
        SwissScenePlan(
            component_type="shatter_pricing_card",
            surface_mode="primary",
            kicker="Number 03",
            headline="Recordly Studio",
            highlight_words=["Recordly", "replaces", "ninety", "dollar", "privacy"],
            center_icon="video",
            item_number="03",
            pricing=SwissPricingSpec(
                plan_name="Screen Studio Pro",
                price="$90/year",
                features=["macOS only lock-in", "Annual renewal fee", "Paid team licenses"],
                cta_label="Buy License",
                effect_mode="zoom_punch",
                shatter_trigger_keyword="ninety",
                replacement_pill="LOCAL & FREE",
                dark_card=False,
            ),
        ),
        SwissScenePlan(
            component_type="macos_app_window_demo",
            surface_mode="elevated_white",
            kicker="WORKFLOW UI",
            headline="Local Stack",
            highlight_words=["cloud", "subscription", "Mac", "Windows", "Linux"],
            center_icon="lock",
            window_demo=SwissWindowSpec(
                # Intentionally test rejected URL -> must fall back cleanly to native animated github_pr_diff mockup!
                url="https://github.com/openai/dot",
                window_title="github.com/upscayl",
                mockup_type="github_pr_diff",
                mock_heading="Open-Source Desktop Suite",
                mock_metrics=["No Cloud Upload", "Zero Subscription", "Mac / Win / Linux"],
            ),
        ),
        SwissScenePlan(
            component_type="artifact_3d_cta",
            surface_mode="elevated_white",
            kicker="PLAYBOOK",
            headline="All 3 Links",
            highlight_words=["Comment", "guide", "links", "three"],
            center_icon="book",
            cta_3d=Swiss3DCtaSpec(
                book_title="GITHUB TOOLKIT",
                book_subtitle="FREE STACK GUIDE",
                inside_heading="All 3 Tools Inside",
                inside_points=["Upscayl AI Upscaler", "AppFlowy Workspace", "Recordly Screen Studio"],
                cta_pill='Comment "GUIDE"',
                icon="book",
            ),
        ),
    ]

    out: list[SwissScenePlan] = []
    for i in range(len(beats)):
        if i == len(beats) - 1:
            out.append(templates[-1])
        else:
            out.append(templates[min(i, len(templates) - 2)])
    return out


def _test_capture_gates(tmp_dir: Path) -> None:
    # Blocked / invented URLs rejected before Playwright launch
    assert is_blocked_or_invented_url("https://github.com/openai/dot") is not None
    assert is_blocked_or_invented_url("https://github.com/issues") is not None
    assert is_blocked_or_invented_url("https://github.com/pulls") is not None
    assert is_blocked_or_invented_url("https://example.com/login") is not None

    # Validate HTTP 404, Login Redirects, and Cloudflare Turnstile bodies
    assert validate_captured_webpage(404, "https://github.com/foo/bar", "Not found", "Page not found") == "http_status_404"
    assert validate_captured_webpage(200, "https://github.com/login?return_to=...", "Sign in to GitHub", "Username") is not None
    assert validate_captured_webpage(200, "https://openai.com/", "Just a moment...", "Verify you are human Cloudflare Turnstile") is not None
    assert validate_captured_webpage(200, "https://github.com/upscayl/upscayl", "upscayl/upscayl", "Free and Open Source AI Image Upscaler " * 4) is None

    # Attempt capture on invented URL must return ok=False and NEVER create a JPEG file
    bad_shot = tmp_dir / "should_not_exist.jpg"
    bad_shot.unlink(missing_ok=True)
    res = capture_webpage_screenshot("https://github.com/openai/dot", bad_shot, reuse_existing=False)
    assert res["ok"] is False and not bad_shot.exists(), res


def main() -> int:
    work_dir = ROOT_DIR / ".temp" / "swiss_studio_qa"
    hf_dir = work_dir / "hf_project"
    assets_dir = hf_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify webpage capture rejections + render_style routing + HUD grounding
    _test_capture_gates(work_dir)
    assert resolve_render_style("auto", TEST_TITLE, TEST_SCRIPT, "") == "swiss_studio"
    assert resolve_render_style("auto", "Warren Buffett's $160B Legacy", "A documentary biography of Warren Buffett's century.", "") == "cinematic_flux"
    assert find_hallucinated_hud_numbers('<div id="s5-stat">0%</div><div>Number 01</div>', "", "Growth was seven point nine percent") == []
    assert "+85%" in check_hud_number_grounding([{"raw": "+85% Surge", "val": 85}], "Banks slowed credit")
    assert select_tts_voice_and_rate("RBI repo rate cuts reduce Indian EMI burdens")[0] == "en-IN-PrabhatNeural"

    # 2. Audio + timestamps (reuse cached)
    clean_mp3 = work_dir / "voiceover_en_clean.mp3"
    ts_json = work_dir / "timestamps.json"
    if not clean_mp3.exists() or not ts_json.exists():
        print("[TestSwiss] Synthesizing Edge-TTS + faster-whisper alignment...")
        clean_mp3 = synthesize_and_clean_audio(TEST_SCRIPT, work_dir)
        ts_data = extract_word_timestamps(clean_mp3, ts_json, canonical_script=TEST_SCRIPT)
    else:
        print("[TestSwiss] Reusing cached voiceover & timestamps.json")
        ts_data = json.loads(ts_json.read_text(encoding="utf-8"))

    # 3. Compile Swiss Studio Storyboard (and verify macOS demo fell back cleanly to native UI mockup, zero web_scene JPEG)
    beats = segment_narration_into_beats(ts_data, min_sec=2.6, max_sec=4.6)
    plans = _build_component_plans(beats)
    storyboard = generate_swiss_storyboard(
        client=None,
        script_text=TEST_SCRIPT,
        timestamps_data=ts_data,
        watermark="",
        title=TEST_TITLE,
        planned_overrides=plans,
        assets_dir=assets_dir,
    )
    sb_dict = storyboard.model_dump()
    assert sum(1 for s in sb_dict["scenes"] if s["visual_grammar"] == "artifact_3d_cta") == 1
    assert any("Tests Passed" in s["html_content"] for s in sb_dict["scenes"]), "Native github_pr_diff mockup did not render when blocked URL rejected!"
    assert not any("web_scene_" in s["html_content"] for s in sb_dict["scenes"]), "Blocked URL leaked image ref into HTML!"

    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(json.dumps(sb_dict, indent=2), encoding="utf-8")

    # 4. Generate FLUX slider asset only
    asset_report = generate_scene_images(
        scenes=sb_dict["scenes"],
        assets_dir=assets_dir,
        theme_id="swiss_studio",
        max_workers=2,
        reuse_existing=True,
        script_context=TEST_SCRIPT,
    )
    print(f"[TestSwiss] Visual assets ready: {asset_report['count']} image(s), models={asset_report['models_used']}")

    # 5. Audio mix with Swiss UI clicks + Glass Shatter SFX
    cut_times = [float(s["cut_sec"]) for s in sb_dict["scenes"][:-1]]
    pop_times = [float(s["pop_sec"]) for s in sb_dict["scenes"]]
    click_times = [float(t) for s in sb_dict["scenes"] for t in (s.get("sfx_click_times") or [])]
    shatter_times = [float(t) for s in sb_dict["scenes"] for t in (s.get("sfx_shatter_times") or [])]

    master_audio = mix_studio_audio(
        voiceover_mp3=clean_mp3,
        cut_times=cut_times,
        pop_times=pop_times,
        work_dir=work_dir,
        theme_id="swiss_studio",
        render_style="swiss_studio",
        click_times=click_times,
        shatter_times=shatter_times,
    )
    assert master_audio.exists() and master_audio.stat().st_size > 20_000
    assert (work_dir / "sfx" / "ui_click.wav").exists()
    assert (work_dir / "sfx" / "glass_shatter.wav").exists()
    shutil.copy2(master_audio, assets_dir / "voiceover_en_clean.mp3")

    # 6. Compile HTML & run Playwright multi-checkpoint QA
    html_path = hf_dir / "index.html"
    compile_res = compile_composition(
        storyboard_path=sb_path,
        timestamps_path=ts_json,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override="",
        audio_probe_path=master_audio,
    )
    print(f"[TestSwiss] Compiled HTML ({compile_res['scene_count']} scenes, style={compile_res['render_style']}, dur={compile_res['duration']}s)")

    qa_report = run_visual_qa(
        html_path=html_path,
        out_dir=hf_dir / "qa_frames",
        enable_vision_critique=False,
    )
    cs_src = qa_report.get("contact_sheet")
    artifact_cs = ROOT_DIR / ".temp" / "swiss_studio_contact_sheet.png"
    if cs_src and Path(cs_src).exists():
        shutil.copy2(cs_src, artifact_cs)
        brain_cs = Path(r"C:\Users\PANKAJ\.gemini\antigravity\brain\96289b47-a6a8-4c26-a9e8-a7fe75e0a125\swiss_studio_contact_sheet.png")
        brain_cs.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cs_src, brain_cs)
        print(f"[TestSwiss] Contact sheet saved to: {artifact_cs}")

    pbar = qa_report.get("progress_bar_end") or {}
    print("[TestSwiss] End progress bar metrics:", json.dumps(pbar))
    assert pbar.get("trackWidth", 0) >= 950 and pbar.get("fillRatio", 0) >= 0.98, f"Progress bar failed: {pbar}"
    print("[TestSwiss] Motion pixel diffs:", json.dumps(qa_report.get("motion_diffs"), indent=2))
    print("[TestSwiss] QA failures:", json.dumps(qa_report.get("failures"), indent=2))
    assert qa_report["ok"], f"Playwright QA reported failures: {qa_report['failures']}"
    print("SWISS_STUDIO_LIGHTWEIGHT_QA_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
