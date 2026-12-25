"""End-to-end PRIVATE Hindi Short (1080x1920 @ 24fps, 36s): How a Bicycle Pawl Freewheel Works.

Usage:
  python3 -m worker.blender3d.demos.freewheel_hindi_short --preset draft --out /tmp/freewheel_demo
  python3 -m worker.blender3d.demos.freewheel_hindi_short --preset preview --out /tmp/freewheel_preview

Strict Phase 1 safeguards:
- `public_upload=False`, `private_only=True`
- Zero YouTube uploads, zero `fetchup.xyz` publishes, zero Supabase writes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from worker.blender3d.compositor import composite_and_mux
from worker.blender3d.qa import run_qa_gate
from worker.blender3d.render_worker import run_blender_job
from worker.blender3d.schemas import RenderJobSpec

HINDI_NARRATION_SCRIPT = (
    "पैडल रोको तो भी साइकिल आगे क्यों चलती रहती है? "
    "राज़ पिछले पहिये के इस छोटे हिस्से में छुपा है। "
    "इसे फ्रीव्हील कहते हैं। इसके अंदर तीन मुख्य हिस्से हैं: "
    "दाँतों वाली रैचेट रिंग, ड्राइवर बॉडी, और स्प्रिंग वाले चार पॉल। "
    "जब आप पैडल मारते हैं, पॉल दाँतों में लॉक होकर पहिया घुमाते हैं। "
    "लेकिन जैसे ही पैडल रुकते हैं, दाँत पॉल को पीछे दबा देते हैं — यही है वो मशहूर टिक-टिक आवाज़! "
    "स्प्रिंग हर पॉल को तुरंत वापस खोलता है। एक तरफ लॉक, दूसरी तरफ आज़ाद — कमाल की इंजीनियरिंग!"
)


def build_freewheel_hindi_spec(
    preset: str = "draft",
    fps: int = 24,
    width: int = 1080,
    height: int = 1920,
    samples_override: Optional[int] = None,
) -> RenderJobSpec:
    """Construct the validated 36.0s 9:16 Hindi Short spec for the pawl-type freewheel."""
    spec_dict: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "job_id": "freewheel_hindi_short_v1",
        "title": "साइकिल फ्रीव्हील कैसे काम करता है? (How Freewheel Works)",
        "language": "hi",
        "aspect": "9:16",
        "width": width,
        "height": height,
        "fps": fps,
        "preset": preset,
        "engine": "CYCLES",
        "samples_override": samples_override,
        "seed": 108,
        "bgm_enabled": True,
        "bgm_volume_db": -22.0,
        "watermark_text": "PRIVATE DEMO · BLENDER3D P1",
        "provenance": {
            "author": "blender3d-phase1",
            "private_only": True,
            "public_upload": False,
            "license": "MIT / Repo-Internal",
            "notes": "Private CPU-only Phase 1 verification demo; do not upload publicly.",
        },
        "shots": [
            {
                "shot_id": "s1_bike_reveal",
                "scene_family": "reveal_orbit",
                "duration_sec": 8.0,
                "assets": ["studio_backdrop", "bicycle_assembly"],
                "title_badge": "भाग १ — साइकिल ड्राइवट्रेन",
                "camera": {
                    "lens_mm": 48.0,
                    "distance_scale": 1.0,
                    "azimuth_start_deg": -24.0,
                    "azimuth_end_deg": 6.0,
                    "elevation_start_deg": 14.0,
                    "elevation_end_deg": 9.0,
                },
                "params": {
                    "focus_part": "rear_drivetrain",
                    "push_in_factor": 0.56,
                    "crank_rotations": 0.85,
                },
                "callouts": [
                    {
                        "callout_id": "bike_rear_hub",
                        "text": "फ्रीव्हील हब",
                        "subtext": "अंदर छुपा असली राज़",
                        "start_sec": 3.2,
                        "end_sec": 7.6,
                        "anchor_key": "rear_hub",
                        "fallback_xy": [0.34, 0.50],
                        "label_xy": [0.28, 0.27],
                        "accent_hex": "#EA580C",
                    },
                    {
                        "callout_id": "bike_chain",
                        "text": "चेन ड्राइव",
                        "subtext": "पैडल से पहिये तक ताकत",
                        "start_sec": 4.4,
                        "end_sec": 7.6,
                        "anchor_key": "chain",
                        "fallback_xy": [0.58, 0.53],
                        "label_xy": [0.74, 0.36],
                        "accent_hex": "#0D9488",
                    },
                ],
            },
            {
                "shot_id": "s2_exploded_cutaway",
                "scene_family": "exploded_cutaway",
                "duration_sec": 10.0,
                "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
                "title_badge": "भाग २ — फ्रीव्हील के अंदर",
                "camera": {
                    "lens_mm": 52.0,
                    "distance_scale": 1.06,
                    "azimuth_start_deg": -58.0,
                    "azimuth_end_deg": -34.0,
                    "elevation_start_deg": 18.0,
                    "elevation_end_deg": 12.0,
                },
                "params": {
                    "explode_distance": 0.145,
                    "explode_start_frac": 0.12,
                    "explode_hold_frac": 0.34,
                    "reassemble_end_frac": 0.90,
                    "cutaway_angle_deg": 158.0,
                    "pawl_count": 4,
                    "ratchet_teeth": 24,
                    "ghost_shell_alpha": 0.18,
                },
                "callouts": [
                    {
                        "callout_id": "fw_hub_shell",
                        "text": "हब शेल कटअवे",
                        "subtext": "बाहरी सुरक्षा कवर",
                        "start_sec": 11.0,
                        "end_sec": 15.8,
                        "anchor_key": "hub_shell",
                        "fallback_xy": [0.28, 0.44],
                        "label_xy": [0.25, 0.21],
                        "accent_hex": "#EA580C",
                    },
                    {
                        "callout_id": "fw_ratchet",
                        "text": "रैचेट रिंग (२४ दाँते)",
                        "subtext": "पहिये के साथ घूमती है",
                        "start_sec": 11.5,
                        "end_sec": 15.8,
                        "anchor_key": "ratchet_ring",
                        "fallback_xy": [0.46, 0.46],
                        "label_xy": [0.74, 0.22],
                        "accent_hex": "#0EA5E9",
                    },
                    {
                        "callout_id": "fw_pawls",
                        "text": "४ स्प्रिंग पॉल",
                        "subtext": "ताँबे के लॉकिंग हुक",
                        "start_sec": 12.1,
                        "end_sec": 16.0,
                        "anchor_key": "pawl_hero",
                        "fallback_xy": [0.46, 0.49],
                        "label_xy": [0.76, 0.62],
                        "accent_hex": "#D97706",
                    },
                    {
                        "callout_id": "fw_driver",
                        "text": "ड्राइवर बॉडी",
                        "subtext": "स्प्रॉकेट और पॉल का घर",
                        "start_sec": 12.5,
                        "end_sec": 16.0,
                        "anchor_key": "driver_body",
                        "fallback_xy": [0.42, 0.54],
                        "label_xy": [0.25, 0.63],
                        "accent_hex": "#0D9488",
                    },
                ],
            },
            {
                "shot_id": "s3_engage_vs_coast",
                "scene_family": "mechanical_motion",
                "duration_sec": 10.0,
                "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
                "title_badge": "भाग ३ — लॉक बनाम टिक-टिक",
                "camera": {
                    "lens_mm": 58.0,
                    "distance_scale": 1.14,
                    "azimuth_start_deg": -10.0,
                    "azimuth_end_deg": 4.0,
                    "elevation_start_deg": 5.0,
                    "elevation_end_deg": 2.0,
                },
                "params": {
                    "mode": "engage_then_coast",
                    "engage_frac": 0.42,
                    "engage_rpm": 26.0,
                    "coast_rpm": 24.0,
                    "cutaway_angle_deg": 176.0,
                    "pawl_count": 4,
                    "ratchet_teeth": 24,
                    "show_state_ring": True,
                    "show_direction_arrows": True,
                    "macro_zoom": 1.0,
                },
                "callouts": [
                    {
                        "callout_id": "state_lock_label",
                        "text": "पैडल चालू — लॉक",
                        "subtext": "पॉल दाँतों में फँसे हैं",
                        "start_sec": 18.6,
                        "end_sec": 21.8,
                        "anchor_key": "pawl_0",
                        "fallback_xy": [0.58, 0.46],
                        "label_xy": [0.50, 0.19],
                        "accent_hex": "#10B981",
                    },
                    {
                        "callout_id": "state_coast_label",
                        "text": "पैडल बंद — टिक-टिक!",
                        "subtext": "रैचेट रिंग आज़ाद घूम रही है",
                        "start_sec": 22.8,
                        "end_sec": 27.5,
                        "anchor_key": "ratchet_ring",
                        "fallback_xy": [0.64, 0.44],
                        "label_xy": [0.50, 0.19],
                        "accent_hex": "#F59E0B",
                    },
                ],
            },
            {
                "shot_id": "s4_macro_payoff",
                "scene_family": "mechanical_motion",
                "duration_sec": 8.0,
                "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
                "title_badge": "मैक्रो क्लोज़-अप — वन-वे लॉक",
                "camera": {
                    "lens_mm": 64.0,
                    "distance_scale": 1.0,
                    "azimuth_start_deg": -8.0,
                    "azimuth_end_deg": 2.0,
                    "elevation_start_deg": 4.0,
                    "elevation_end_deg": 1.0,
                },
                "params": {
                    "mode": "macro_coast",
                    "engage_frac": 0.0,
                    "coast_rpm": 18.0,
                    "cutaway_angle_deg": 182.0,
                    "pawl_count": 4,
                    "ratchet_teeth": 24,
                    "show_state_ring": True,
                    "show_direction_arrows": False,
                    "macro_zoom": 1.24,
                },
                "callouts": [
                    {
                        "callout_id": "macro_spring",
                        "text": "लीफ स्प्रिंग",
                        "subtext": "पॉल को तुरंत वापस खोलता है",
                        "start_sec": 29.0,
                        "end_sec": 34.8,
                        "anchor_key": "pawl_spring_0",
                        "fallback_xy": [0.52, 0.50],
                        "label_xy": [0.28, 0.22],
                        "accent_hex": "#0D9488",
                    },
                    {
                        "callout_id": "macro_pawl_tip",
                        "text": "वन-वे लॉक टिप",
                        "subtext": "एक तरफ ताकत, दूसरी तरफ आज़ादी",
                        "start_sec": 30.2,
                        "end_sec": 35.4,
                        "anchor_key": "pawl_0",
                        "fallback_xy": [0.58, 0.44],
                        "label_xy": [0.70, 0.62],
                        "accent_hex": "#D97706",
                    },
                ],
            },
        ],
        "captions": [
            {
                "start_sec": 0.2,
                "end_sec": 4.0,
                "text": "पैडल रोको तो भी साइकिल आगे क्यों चलती है?",
                "phase_badge": "भाग १ — साइकिल ड्राइवट्रेन",
                "accent_hex": "#EA580C",
            },
            {
                "start_sec": 4.0,
                "end_sec": 8.0,
                "text": "राज़ पिछले पहिये के इस छोटे हिस्से में छुपा है!",
                "phase_badge": "भाग १ — साइकिल ड्राइवट्रेन",
                "accent_hex": "#EA580C",
            },
            {
                "start_sec": 8.1,
                "end_sec": 12.6,
                "text": "इसे फ्रीव्हील कहते हैं — अंदर से इसे खोलकर देखें।",
                "phase_badge": "भाग २ — फ्रीव्हील के अंदर",
                "accent_hex": "#0EA5E9",
            },
            {
                "start_sec": 12.6,
                "end_sec": 18.0,
                "text": "रैचेट रिंग, ड्राइवर बॉडी और स्प्रिंग वाले चार पॉल!",
                "phase_badge": "भाग २ — फ्रीव्हील के अंदर",
                "accent_hex": "#D97706",
            },
            {
                "start_sec": 18.1,
                "end_sec": 22.3,
                "text": "पैडल मारते ही पॉल दाँतों में लॉक होकर पहिया घुमाते हैं।",
                "phase_badge": "मोड एक — पावर लॉक",
                "accent_hex": "#10B981",
            },
            {
                "start_sec": 22.3,
                "end_sec": 28.0,
                "text": "पैडल रुकते ही दाँत उन्हें दबाते हैं — यही है टिक-टिक आवाज़!",
                "phase_badge": "मोड दो — फ्रीव्हील कोस्टिंग",
                "accent_hex": "#F59E0B",
            },
            {
                "start_sec": 28.1,
                "end_sec": 32.3,
                "text": "स्प्रिंग हर पॉल को तुरंत वापस खोलकर तैयार रखता है।",
                "phase_badge": "मैक्रो क्लोज़-अप",
                "accent_hex": "#0D9488",
            },
            {
                "start_sec": 32.3,
                "end_sec": 36.0,
                "text": "एक तरफ लॉक, दूसरी तरफ आज़ाद — कमाल की इंजीनियरिंग!",
                "phase_badge": "निष्कर्ष — वन-वे क्लच",
                "accent_hex": "#D97706",
            },
        ],
    }
    return RenderJobSpec.model_validate(spec_dict)


async def _try_synthesize_hindi_tts(out_mp3: Path, text: str = HINDI_NARRATION_SCRIPT) -> Optional[Path]:
    """Attempt edge-tts Hindi voiceover if installed and reachable; return None cleanly otherwise."""
    try:
        import edge_tts
    except ImportError:
        return None
    try:
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        comm = edge_tts.Communicate(text, voice="hi-IN-MadhurNeural", rate="+6%")
        await comm.save(str(out_mp3))
        if out_mp3.is_file() and out_mp3.stat().st_size > 2048:
            return out_mp3
    except Exception as exc:
        print(f"[freewheel_demo] Note: Hindi TTS unavailable ({exc}); continuing with SFX + warm BGM.")
    return None


def build_demo(
    out_dir: Path,
    preset: str = "draft",
    fps: int = 24,
    samples_override: Optional[int] = None,
    resolution_scale_override: Optional[float] = None,
    render_step_override: Optional[int] = None,
    timeout_sec: float = 1800.0,
    cache_dir: Optional[Path] = None,
    try_tts: bool = True,
) -> Dict[str, Any]:
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    spec = build_freewheel_hindi_spec(preset=preset, fps=fps, samples_override=samples_override)
    (out_dir / "job_spec.json").write_text(json.dumps(spec.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[freewheel_demo] Rendering PRIVATE Hindi Short: {spec.width}x{spec.height}@{spec.fps}fps "
        f"({spec.total_duration_sec}s, {spec.total_frames} frames, preset={spec.preset}, "
        f"samples={spec.effective_samples}, res_scale={resolution_scale_override or 'preset'}, "
        f"render_step={render_step_override or 1})",
        flush=True,
    )
    frames_dir, manifest = run_blender_job(
        spec,
        work_dir=out_dir / "blender_work",
        cache_dir=cache_dir,
        timeout_sec=timeout_sec,
        allow_when_disabled=True,
        resolution_scale_override=resolution_scale_override,
        render_step_override=render_step_override,
    )

    narration_path: Optional[Path] = None
    if try_tts:
        narration_path = asyncio.run(_try_synthesize_hindi_tts(out_dir / "narration_hi.mp3"))

    mp4_path = out_dir / "freewheel_hindi_demo_private.mp4"
    composite_and_mux(
        spec=spec,
        frames_dir=frames_dir,
        manifest=manifest,
        output_mp4=mp4_path,
        work_dir=out_dir / "comp_work",
        narration_audio=narration_path,
        crf=19,
    )

    qa_report = run_qa_gate(
        mp4_path=mp4_path,
        manifest=manifest,
        expected_width=spec.width,
        expected_height=spec.height,
        expected_fps=spec.fps,
        expected_duration_range=(34.0, 41.0),
        report_path=out_dir / "qa_report.json",
        contact_sheet_path=out_dir / "contact_sheet.png",
    )
    print(f"[freewheel_demo] MP4 ready: {mp4_path}", flush=True)
    print(f"[freewheel_demo] Contact sheet: {out_dir / 'contact_sheet.png'}", flush=True)
    print(f"[freewheel_demo] QA overall_passed={qa_report['overall_passed']} | summary={qa_report['summary']}", flush=True)
    return qa_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build private Hindi freewheel Blender 3D demo Short")
    parser.add_argument("--out", default="/tmp/freewheel_hindi_demo", help="Output directory")
    parser.add_argument("--preset", choices=("preview", "draft", "production"), default="draft")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--samples", type=int, default=None)
    parser.add_argument("--res-scale", type=float, default=None)
    parser.add_argument("--render-step", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=1800.0)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--no-tts", action="store_true")
    args = parser.parse_args()

    report = build_demo(
        out_dir=Path(args.out),
        preset=args.preset,
        fps=args.fps,
        samples_override=args.samples,
        resolution_scale_override=args.res_scale,
        render_step_override=args.render_step,
        timeout_sec=args.timeout,
        cache_dir=Path(args.cache_dir) if args.cache_dir else None,
        try_tts=not args.no_tts,
    )
    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
