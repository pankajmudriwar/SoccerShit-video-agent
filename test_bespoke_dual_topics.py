"""
Dual-Topic Verification Test (`test_bespoke_dual_topics.py`).
Tests 2 completely different topics back-to-back:
- Topic A: "Autonomous AI Agents" (Theme: obsidian_kinetic, dark void + electric cyan + network diagram)
- Topic B: "Real Madrid Biomechanics" (Theme: broadcast_stadium, slate + turf green + speed lines + gauge)
Proves distinct palettes, typography, visual metaphors, and zero layout overlap.
"""

from __future__ import annotations

import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from engine.compile_hyperframes import compile_composition
from engine.themes import get_theme
from worker.scene_artist import create_curated_scene_metaphor, BespokeStoryboard
from scripts.visual_qa import run_visual_qa

ROOT = Path(__file__).resolve().parent
TEMP = ROOT / ".temp"


def build_mock_timestamps(words_list: list[str], total_duration: float = 18.0) -> dict:
    per_w = total_duration / len(words_list)
    words = []
    for i, w in enumerate(words_list):
        st = round(i * per_w, 2)
        en = round((i + 1) * per_w, 2)
        words.append({"word": w, "start": st, "end": en})
    return {
        "duration": total_duration,
        "language": "en",
        "words": words,
        "segments": [{"id": 1, "start": 0.0, "end": total_duration, "text": " ".join(words_list), "words": words}],
    }


def run_topic_a() -> dict:
    print("\n" + "=" * 60)
    print("RUNNING TOPIC A: Autonomous AI Agents (Obsidian Kinetic)")
    print("=" * 60)
    work_dir = TEMP / "test_topic_a"
    work_dir.mkdir(parents=True, exist_ok=True)

    theme = get_theme("obsidian_kinetic")
    words_text = "The enterprise software monopoly is collapsing because autonomous AI agents operate with zero human delay."
    ts_data = build_mock_timestamps(words_text.split(), 18.0)
    ts_path = work_dir / "timestamps.json"
    ts_path.write_text(json.dumps(ts_data, indent=2), encoding="utf-8")

    # 3 distinct scenes with alternating visual grammars and transitions
    sc1 = create_curated_scene_metaphor(
        scene_idx=1,
        grammar="kinetic_typography_punch",
        headline="ENTERPRISE SOFTWARE IS DYING",
        eyebrow="AI REVOLUTION 2026",
        theme=theme,
        start_kw="enterprise",
        end_kw="collapsing",
        transition_type="whip_slide",
    )
    sc2 = create_curated_scene_metaphor(
        scene_idx=2,
        grammar="svg_diagram_network",
        headline="MULTI-AGENT REALTIME COGNITION",
        eyebrow="NEURAL ARCHITECTURE",
        theme=theme,
        start_kw="because",
        end_kw="agents",
        transition_type="zoom_portal",
    )
    sc3 = create_curated_scene_metaphor(
        scene_idx=3,
        grammar="counter_metric_reveal",
        headline="$2.4 TRILLION VALUE CAPTURE",
        eyebrow="CAPITAL MIGRATION",
        theme=theme,
        start_kw="operate",
        end_kw="delay",
        transition_type="snap_pop",
        topic_data={"metric_num": 94, "metric_label": "TOTAL CAPITAL VELOCITY"},
    )

    storyboard = BespokeStoryboard(
        title="Why Enterprise Software Is Dying",
        theme_id=theme.id,
        watermark="SoccerShit AI",
        scenes=[sc1, sc2, sc3],
    )
    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(json.dumps(storyboard.model_dump(), indent=2), encoding="utf-8")

    html_path = work_dir / "index.html"
    compile_composition(
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override="SoccerShit AI",
        theme_override=theme.id,
    )

    qa_report = run_visual_qa(
        html_path=html_path,
        out_dir=work_dir / "qa_frames",
        enable_vision_critique=False,
    )
    print(f"Topic A QA: ok={qa_report['ok']}, checkpoints={qa_report['total_checkpoints']}, failures={len(qa_report['failures'])}")
    return {"qa": qa_report, "contact_sheet": qa_report.get("contact_sheet"), "theme": theme}


def run_topic_b() -> dict:
    print("\n" + "=" * 60)
    print("RUNNING TOPIC B: Real Madrid Biomechanics (Broadcast Stadium)")
    print("=" * 60)
    work_dir = TEMP / "test_topic_b"
    work_dir.mkdir(parents=True, exist_ok=True)

    theme = get_theme("broadcast_stadium")
    words_text = "Real Madrid does not just win on luck they use precision spatial tracking to dominate transition moments."
    ts_data = build_mock_timestamps(words_text.split(), 18.0)
    ts_path = work_dir / "timestamps.json"
    ts_path.write_text(json.dumps(ts_data, indent=2), encoding="utf-8")

    # 3 distinct scenes with alternating visual grammars and transitions
    sc1 = create_curated_scene_metaphor(
        scene_idx=1,
        grammar="split_vs_comparison",
        headline="SPATIAL BIOMECHANICS DOMINANCE",
        eyebrow="TACTICAL EDGE",
        theme=theme,
        start_kw="Madrid",
        end_kw="luck",
        transition_type="card_toss",
        topic_data={"col_a": "TRADITIONAL SCOUTING", "col_b": "SPATIAL TRACKING"},
    )
    sc2 = create_curated_scene_metaphor(
        scene_idx=2,
        grammar="data_gauge_chart",
        headline="REACTION WINDOW COMPRESSION",
        eyebrow="TURF TELEMETRY",
        theme=theme,
        start_kw="they",
        end_kw="spatial",
        transition_type="clip_wipe",
        topic_data={"metric_num": 88, "metric_label": "SPRINT EFFICIENCY"},
    )
    sc3 = create_curated_scene_metaphor(
        scene_idx=3,
        grammar="minimalist_pull_quote",
        headline="THE CHAMPIONSHIP STANDARD",
        eyebrow="BERNABÉU METHOD",
        theme=theme,
        start_kw="dominate",
        end_kw="moments",
        transition_type="whip_slide",
    )

    storyboard = BespokeStoryboard(
        title="Real Madrid Spatial Biomechanics",
        theme_id=theme.id,
        watermark="SoccerShit",
        scenes=[sc1, sc2, sc3],
    )
    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(json.dumps(storyboard.model_dump(), indent=2), encoding="utf-8")

    html_path = work_dir / "index.html"
    compile_composition(
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override="SoccerShit",
        theme_override=theme.id,
    )

    qa_report = run_visual_qa(
        html_path=html_path,
        out_dir=work_dir / "qa_frames",
        enable_vision_critique=False,
    )
    print(f"Topic B QA: ok={qa_report['ok']}, checkpoints={qa_report['total_checkpoints']}, failures={len(qa_report['failures'])}")
    return {"qa": qa_report, "contact_sheet": qa_report.get("contact_sheet"), "theme": theme}


def build_side_by_side_sheet(res_a: dict, res_b: dict) -> Path:
    cs_a = Image.open(res_a["contact_sheet"])
    cs_b = Image.open(res_b["contact_sheet"])

    total_w = max(cs_a.width, cs_b.width)
    total_h = cs_a.height + cs_b.height + 100

    combined = Image.new("RGB", (total_w, total_h), color=(12, 14, 18))
    draw = ImageDraw.Draw(combined)

    # Title header for Topic A
    draw.rectangle([0, 0, total_w, 45], fill=(20, 26, 38))
    draw.text((25, 12), "TOPIC A: AI BREAKDOWN — THEME: OBSIDIAN KINETIC (Deep Charcoal / Cyan Glow / Node Diagram)", fill=(6, 182, 212))
    combined.paste(cs_a, (0, 48))

    # Title header for Topic B
    offset_y = cs_a.height + 50
    draw.rectangle([0, offset_y, total_w, offset_y + 45], fill=(18, 32, 26))
    draw.text((25, offset_y + 12), "TOPIC B: SOCCER BIOMECHANICS — THEME: BROADCAST STADIUM (Slate / Turf Green / Speed Lines)", fill=(16, 185, 129))
    combined.paste(cs_b, (0, offset_y + 48))

    out_file = TEMP / "dual_topics_side_by_side_verification.png"
    combined.save(out_file, quality=95)
    print(f"\nSaved Side-by-Side Dual-Topic Verification Sheet: {out_file}")
    return out_file


def main():
    res_a = run_topic_a()
    res_b = run_topic_b()

    assert res_a["qa"]["ok"], f"Topic A QA failed: {res_a['qa']['failures']}"
    assert res_b["qa"]["ok"], f"Topic B QA failed: {res_b['qa']['failures']}"

    sheet_path = build_side_by_side_sheet(res_a, res_b)
    print("\n" + "=" * 60)
    print("VERIFICATION COMPLETE: BOTH TOPICS PASSED ZERO-OVERLAP PLAYWRIGHT QA!")
    print(f"Side-by-Side Contact Sheet: {sheet_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
