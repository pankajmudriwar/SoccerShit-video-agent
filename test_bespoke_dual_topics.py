"""
Dual-Topic Verification Test (`test_bespoke_dual_topics.py`).
Tests 2 completely different topics back-to-back using real Gemini bespoke scene generation:
- Topic A: "Autonomous AI Agents" (Theme: obsidian_kinetic)
- Topic B: "Real Madrid Biomechanics" (Theme: broadcast_stadium)
Proves distinct palettes, typography, 3-zone vertical fill, and zero layout overlap.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "worker"))
sys.path.append(str(ROOT / "engine"))
sys.path.append(str(ROOT / "scripts"))
sys.path.append(str(ROOT))

from config import get_genai_client
from compile_hyperframes import compile_composition
from themes import get_theme
from scene_artist import generate_bespoke_scenes
from visual_qa import run_visual_qa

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


def run_topic(label: str, folder: str, theme_id: str, title: str, words_text: str, watermark: str) -> dict:
    print("\n" + "=" * 60)
    print(f"RUNNING {label} ({theme_id})")
    print("=" * 60)
    work_dir = TEMP / folder
    work_dir.mkdir(parents=True, exist_ok=True)

    theme = get_theme(theme_id)
    ts_data = build_mock_timestamps(words_text.split(), 18.0)
    ts_path = work_dir / "timestamps.json"
    ts_path.write_text(json.dumps(ts_data, indent=2), encoding="utf-8")

    client = get_genai_client()
    storyboard = generate_bespoke_scenes(
        client=client,
        script_text=words_text,
        timestamps_data=ts_data,
        theme=theme,
        watermark=watermark,
        title=title,
    )
    sb_path = work_dir / "storyboard.json"
    sb_path.write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")

    html_path = work_dir / "index.html"
    compile_composition(
        storyboard_path=sb_path,
        timestamps_path=ts_path,
        audio_src="assets/voiceover_en_clean.mp3",
        out_html_path=html_path,
        watermark_override=watermark,
        theme_override=theme.id,
    )

    qa_report = run_visual_qa(
        html_path=html_path,
        out_dir=work_dir / "qa_frames",
        enable_vision_critique=False,
    )
    print(f"{label} QA: ok={qa_report['ok']}, checkpoints={qa_report['total_checkpoints']}, failures={len(qa_report['failures'])}")
    return {"qa": qa_report, "contact_sheet": qa_report.get("contact_sheet"), "theme": theme}


def build_side_by_side_sheet(res_a: dict, res_b: dict) -> Path:
    cs_a = Image.open(res_a["contact_sheet"])
    cs_b = Image.open(res_b["contact_sheet"])

    total_w = max(cs_a.width, cs_b.width)
    total_h = cs_a.height + cs_b.height + 100

    combined = Image.new("RGB", (total_w, total_h), color=(12, 14, 18))
    draw = ImageDraw.Draw(combined)

    draw.rectangle([0, 0, total_w, 45], fill=(20, 26, 38))
    draw.text((25, 12), "TOPIC A: AI AGENTS — OBSIDIAN KINETIC", fill=(6, 182, 212))
    combined.paste(cs_a, (0, 48))

    offset_y = cs_a.height + 50
    draw.rectangle([0, offset_y, total_w, offset_y + 45], fill=(18, 32, 26))
    draw.text((25, offset_y + 12), "TOPIC B: REAL MADRID BIOMECHANICS — BROADCAST STADIUM", fill=(16, 185, 129))
    combined.paste(cs_b, (0, offset_y + 48))

    out_file = TEMP / "dual_topics_side_by_side_verification.png"
    combined.save(out_file, quality=95)
    print(f"\nSaved Side-by-Side Dual-Topic Verification Sheet: {out_file}")
    return out_file


def main() -> int:
    res_a = run_topic(
        label="TOPIC A",
        folder="test_topic_a",
        theme_id="obsidian_kinetic",
        title="Why Enterprise Software Is Dying",
        words_text="Enterprise software lost $420 billion in market value because autonomous AI agents execute workflows in 12 milliseconds instead of 48 hours.",
        watermark="SoccerShit AI",
    )
    res_b = run_topic(
        label="TOPIC B",
        folder="test_topic_b",
        theme_id="broadcast_stadium",
        title="Real Madrid Spatial Biomechanics",
        words_text="Real Madrid dominates Champions League knockouts using 60Hz spatial tracking sensors that shave 180 milliseconds off sprint reaction times.",
        watermark="SoccerShit",
    )

    assert res_a["qa"]["ok"], f"Topic A QA failed: {res_a['qa']['failures']}"
    assert res_b["qa"]["ok"], f"Topic B QA failed: {res_b['qa']['failures']}"

    sheet_path = build_side_by_side_sheet(res_a, res_b)
    print(f"VERIFICATION COMPLETE: BOTH TOPICS PASSED QA! Sheet: {sheet_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
