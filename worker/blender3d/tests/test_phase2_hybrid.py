"""Phase 2 hybrid & full_3d unit tests (mode guards, fallback semantics, audio bed, Remotion contract)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from worker.blender3d import compositor
from worker.blender3d.hybrid import (
    DEFAULT_MAX_3D_SEC,
    BlenderClipManifest,
    BlenderFull3DFailure,
    handle_shot_failure,
    resolve_blender_mode,
    stage_hybrid_longform_clips,
    validate_mode_for_format,
)
from worker.blender3d.shorts_hybrid import build_shorts_3d_spec, run_shorts_blender_job

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestModeGuardsAndLegacyCompat(unittest.TestCase):
    def test_legacy_job_without_render_mode_defaults_to_motion_graphics(self):
        mode, style, quality, max_sec = resolve_blender_mode(
            {"format_mode": "long_16x9"},
            env={"BLENDER3D_ENABLED": "true"},
        )
        self.assertEqual(mode, "motion_graphics")
        self.assertEqual(style, "warm_explainer")
        self.assertEqual(quality, "standard")
        self.assertEqual(max_sec, DEFAULT_MAX_3D_SEC)

    def test_feature_flag_false_disables_3d_even_if_requested(self):
        for requested in ("hybrid", "full_3d"):
            mode, _, _, _ = resolve_blender_mode(
                {"render_mode": requested, "format_mode": "long_16x9"},
                env={"BLENDER3D_ENABLED": "false"},
            )
            self.assertEqual(mode, "motion_graphics")

        # Also when env var is completely absent
        mode2, _, _, _ = resolve_blender_mode(
            {"render_mode": "full_3d", "format_mode": "short_9x16"},
            env={},
        )
        self.assertEqual(mode2, "motion_graphics")

    def test_full_3d_rejected_on_long_16x9(self):
        with self.assertRaises(ValueError) as ctx:
            resolve_blender_mode(
                {"render_mode": "full_3d", "format_mode": "long_16x9"},
                env={"BLENDER3D_ENABLED": "true"},
            )
        self.assertIn("hybrid", str(ctx.exception).lower())

        with self.assertRaises(ValueError):
            validate_mode_for_format("full_3d", "long_16x9")

    def test_hybrid_and_full_3d_allowed_when_valid(self):
        mode, style, quality, max_sec = resolve_blender_mode(
            {
                "render_mode": "hybrid",
                "format_mode": "long_16x9",
                "blender_style": "industrial_workshop",
                "blender_quality": "cinematic",
                "blender_max_3d_sec": 120,
            },
            env={"BLENDER3D_ENABLED": "true"},
        )
        self.assertEqual(mode, "hybrid")
        self.assertEqual(style, "industrial_workshop")
        self.assertEqual(quality, "cinematic")
        self.assertEqual(max_sec, 60)  # clamped to 5..60

        mode_s, _, _, max_s = resolve_blender_mode(
            {"render_mode": "full_3d", "format_mode": "short_9x16", "blender_max_3d_sec": 1},
            env={"BLENDER3D_ENABLED": "true"},
        )
        self.assertEqual(mode_s, "full_3d")
        self.assertEqual(max_s, 5)  # clamped floor

    def test_invalid_style_and_quality_fall_back_safely(self):
        mode, style, quality, max_sec = resolve_blender_mode(
            {
                "render_mode": "hybrid",
                "format_mode": "short_9x16",
                "blender_style": "neon_evil",
                "blender_quality": "ultra_1000",
                "blender_max_3d_sec": "bad",
            },
            env={"BLENDER3D_ENABLED": "true"},
        )
        self.assertEqual(mode, "hybrid")
        self.assertEqual(style, "warm_explainer")
        self.assertEqual(quality, "standard")
        self.assertEqual(max_sec, DEFAULT_MAX_3D_SEC)


class TestFailureSemanticsAndHybridStaging(unittest.TestCase):
    def test_full_3d_fail_closed_vs_hybrid_warned_fallback(self):
        with self.assertRaises(BlenderFull3DFailure) as ctx:
            handle_shot_failure("full_3d", "shot_02_cutaway", "Cycles OOM")
        self.assertEqual(ctx.exception.shot_id, "shot_02_cutaway")
        self.assertIn("Cycles OOM", ctx.exception.reason)
        self.assertIn("shot_02_cutaway", str(ctx.exception))

        fb = handle_shot_failure("hybrid", "cutaway_1_s01", "timeout after 120s")
        self.assertIsInstance(fb, BlenderClipManifest)
        self.assertTrue(fb.fallback_used)
        self.assertEqual(fb.status, "fallback")
        self.assertEqual(fb.shot_id, "cutaway_1_s01")
        self.assertIn("timeout", fb.error or "")

    def test_stage_hybrid_single_clip_fallback_preserves_other_clip(self):
        props = {
            "scenes": [
                {
                    "archetype": "editorial_headline_hook",
                    "headline": "Opening Hook",
                    "start_sec": 0.0,
                    "end_sec": 8.0,
                    "spoken_text": "Welcome to the breakdown.",
                },
                {
                    "archetype": "mechanism_flow",
                    "headline": "Freewheel Ratchet Hub",
                    "start_sec": 8.0,
                    "end_sec": 18.0,
                    "spoken_text": "Inside the freewheel hub, four pawls ride the ratchet teeth.",
                },
                {
                    "archetype": "isometric_stack",
                    "headline": "GPU Memory Architecture Stack",
                    "start_sec": 18.0,
                    "end_sec": 28.0,
                    "spoken_text": "Hardware stack layers control memory pipeline throughput.",
                },
            ]
        }
        calls = []

        def fake_render(spec, work_dir, cache_dir=None, allow_when_disabled=False):
            shot_id = spec.shots[0].shot_id
            calls.append((shot_id, cache_dir, spec.width, spec.height, spec.fps, spec.total_duration_sec))
            if shot_id.startswith("cutaway_1"):
                raise RuntimeError("Simulated Blender crash on first cutaway")
            fdir = Path(work_dir) / "frames"
            fdir.mkdir(parents=True, exist_ok=True)
            return fdir, {"total_frames": spec.total_frames, "frame_files": ["frame_00001.png"], "cache_hit": True, "blender_version": "4.0.2"}

        def fake_encode(frames_dir, manifest, out_mp4, fps=24, width=1920, height=1080):
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"FAKE_MP4")
            return Path(out_mp4)

        def fake_probe(mp4_path):
            return {
                "duration_sec": 10.0,
                "video": {"codec": "h264", "width": 1920, "height": 1080, "fps": 24.0},
                "audio": {"present": False},
            }

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "prep"
            pub_dir = Path(td) / "public"
            cache_dir = Path(td) / "cache"
            result = stage_hybrid_longform_clips(
                job_id="job-1234",
                props=props,
                out_dir=out_dir,
                remotion_public_dir=pub_dir,
                style="dark_tech_studio",
                quality="preview",
                max_3d_sec=22,
                retry_3d_shot_id="cutaway_1_s01",
                cache_dir=cache_dir,
                render_fn=fake_render,
                encode_fn=fake_encode,
                probe_fn=fake_probe,
                env={"BLENDER3D_ENABLED": "true"},
            )

            self.assertEqual(len(calls), 2)
            # First shot bypassed cache due to retry_3d_shot_id; second kept cache
            self.assertIsNone(calls[0][1])
            self.assertEqual(calls[1][1], cache_dir)
            # Both specs are 1920x1080 @ 24fps and total <= max_3d_sec
            for _, _, w, h, fps, dur in calls:
                self.assertEqual((w, h, fps), (1920, 1080, 24))
                self.assertLessEqual(dur, 22.0)
            self.assertLessEqual(result["total_3d_sec"], 22.0)
            self.assertEqual(result["injected_count"], 1)
            self.assertEqual(len(result["warnings"]), 1)
            self.assertIn("cutaway_1_s01", result["warnings"][0])
            # Hook untouched, failed cutaway untouched, second cutaway got blenderClip
            self.assertNotIn("blenderClip", props["scenes"][0])
            self.assertNotIn("blenderClip", props["scenes"][1])
            clip = props["scenes"][2]["blenderClip"]
            self.assertEqual(clip["src"], "blender3d/cutaway_2_s02.mp4")
            self.assertTrue(clip["captionSafe"])
            self.assertTrue((pub_dir / "blender3d" / "cutaway_2_s02.mp4").is_file())
            self.assertTrue((out_dir / "blender3d" / "manifest.json").is_file())

    def test_stage_hybrid_rejects_audio_bearing_cutaway(self):
        props = {
            "scenes": [
                {"archetype": "mechanism_flow", "headline": "Hub Cutaway", "start_sec": 0.0, "end_sec": 6.0},
            ]
        }

        def fake_render(spec, work_dir, cache_dir=None, allow_when_disabled=False):
            return Path(work_dir), {"total_frames": 24, "frame_files": ["frame_00001.png"]}

        def fake_encode(frames_dir, manifest, out_mp4, **kwargs):
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"FAKE")
            return Path(out_mp4)

        def fake_probe_with_audio(mp4_path):
            return {
                "duration_sec": 6.0,
                "video": {"codec": "h264", "width": 1920, "height": 1080, "fps": 24.0},
                "audio": {"present": True},
            }

        with tempfile.TemporaryDirectory() as td:
            res = stage_hybrid_longform_clips(
                job_id="job-audio-bad",
                props=props,
                out_dir=Path(td),
                render_fn=fake_render,
                encode_fn=fake_encode,
                probe_fn=fake_probe_with_audio,
                env={"BLENDER3D_ENABLED": "true"},
            )
            self.assertEqual(res["injected_count"], 0)
            self.assertTrue(res["clips"][0]["fallback_used"])
            self.assertIn("muted", res["warnings"][0].lower())
            self.assertNotIn("blenderClip", props["scenes"][0])


class TestShortsHybridRouter(unittest.TestCase):
    def _base_job(self):
        return {
            "id": "11111111-2222-3333-4444-555555555555",
            "format_mode": "short_9x16",
            "storyboard_json": {"meta": {}},
        }

    def test_shorts_full_3d_fails_closed_without_upload(self):
        uploaded = []

        def boom_render(*args, **kwargs):
            raise RuntimeError("Blender segfault")

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(BlenderFull3DFailure) as ctx:
                run_shorts_blender_job(
                    sb=object(),
                    job=self._base_job(),
                    work_dir=Path(td),
                    render_mode="full_3d",
                    script_fn=lambda: ("Gear Test", "How gears lock and coast inside a hub."),
                    tts_fn=lambda text, wd: Path(wd) / "vo.wav",
                    whisper_fn=lambda wav, ts, txt: {"duration_sec": 12.0, "words": []},
                    render_fn=boom_render,
                    upload_fn=lambda *a: uploaded.append(a),
                    status_fn=lambda *a, **kw: None,
                )
        self.assertEqual(ctx.exception.shot_id, "shot_01_reveal")
        self.assertIn("segfault", ctx.exception.reason)
        self.assertEqual(uploaded, [])

    def test_shorts_hybrid_single_clip_fallback_records_warning_and_awaits_review(self):
        statuses = []

        def boom_render(*args, **kwargs):
            raise RuntimeError("Blender binary missing")

        with tempfile.TemporaryDirectory() as td:
            res = run_shorts_blender_job(
                sb=object(),
                job=self._base_job(),
                work_dir=Path(td),
                render_mode="hybrid",
                style="clean_lab",
                quality="preview",
                script_fn=lambda: ("Ratchet Cutaway", "Four pawls click against twenty-four teeth."),
                tts_fn=lambda text, wd: Path(wd) / "vo.wav",
                whisper_fn=lambda wav, ts, txt: {"duration_sec": 12.0, "words": []},
                render_fn=boom_render,
                composite_fn=lambda **kw: (kw["out_mp4"].write_bytes(b"MP4"), kw["out_mp4"])[1],
                upload_fn=lambda sb, jid, mp4, th: (f"{jid}/b3d.mp4", "https://example.test/v.mp4", None),
                status_fn=lambda *a, **kw: statuses.append(kw),
            )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["warnings"]), 1)
        self.assertTrue(res["shots"][0]["fallback_used"])
        self.assertEqual(statuses[-1]["status"], "awaiting_review")
        meta = statuses[-1]["extra"]["storyboard_json"]["meta"]
        self.assertEqual(meta["render_mode"], "hybrid")
        self.assertEqual(len(meta["blender3d_warnings"]), 1)

    def test_build_shorts_3d_spec_uses_9x16_and_minus24_bgm(self):
        spec = build_shorts_3d_spec(
            job_id="abc123",
            title="Freewheel Hub",
            narration="Pedal forward to lock. Coast to hear the pawls click.",
            total_duration_sec=18.0,
            quality="standard",
        )
        self.assertEqual((spec.aspect, spec.width, spec.height, spec.fps), ("9:16", 1080, 1920, 24))
        self.assertEqual(spec.bgm_volume_db, -24.0)
        self.assertFalse(spec.provenance.public_upload)


class TestAudioBedAndRemotionContracts(unittest.TestCase):
    def test_compositor_bgm_leveling_and_filter_order(self):
        self.assertEqual(compositor.RESTING_BGM_TARGET_DBFS, -24.0)
        self.assertEqual(compositor.MAX_OUTPUT_SIZE_MB, 45.0)
        self.assertIn("loudnorm=I=-14.0:TP=-2.0:LRA=9", compositor.AUDIO_MASTER_FILTER)
        self.assertIn("alimiter=limit=0.794:attack=5:release=50:level=0", compositor.AUDIO_MASTER_FILTER)
        self.assertLess(
            compositor.AUDIO_MASTER_FILTER.index("loudnorm="),
            compositor.AUDIO_MASTER_FILTER.index("alimiter="),
        )
        self.assertEqual(compositor.AAC_ENCODE_AF, "apad,alimiter=limit=0.84:attack=5:release=50:level=0")

        # Verify level_wav_to_rms_dbfs brings synthesized BGM bed cleanly to ~-24.0 dBFS
        with tempfile.TemporaryDirectory() as td:
            bgm = compositor.synthesize_warm_ambient_bed(Path(td) / "bgm.wav", duration_sec=2.0, gain_db=-12.0)
            leveled_rms = compositor.level_wav_to_rms_dbfs(bgm, target_rms_dbfs=-24.0)
            self.assertAlmostEqual(leveled_rms, -24.0, delta=0.25)

        # Verify compositor reuses worker.sfx_synth.measure_wav_rms_dbfs when importable
        from worker import sfx_synth

        self.assertIs(compositor._shared_measure_wav_rms_dbfs, sfx_synth.measure_wav_rms_dbfs)

    def test_remotion_hybrid_scene_offthread_video_is_muted(self):
        scene_tsx = (REPO_ROOT / "remotion" / "src" / "scenes" / "BlenderHybridScene.tsx").read_text(encoding="utf-8")
        self.assertIn("<OffthreadVideo", scene_tsx)
        self.assertIn("muted", scene_tsx)
        self.assertIn("staticFile(clip.src)", scene_tsx)
        self.assertIn("simplifiedBadge", scene_tsx)

        lf_tsx = (REPO_ROOT / "remotion" / "src" / "InsiderForceLongform.tsx").read_text(encoding="utf-8")
        self.assertIn("BlenderHybridScene", lf_tsx)
        self.assertIn("scene.blenderClip", lf_tsx)

    def test_props_schema_optional_blender_clip(self):
        types_ts = (REPO_ROOT / "remotion" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("blenderClip: z", types_ts)
        self.assertIn("src: z.string()", types_ts)
        self.assertIn("startSec: z.number().nonnegative().optional()", types_ts)
        self.assertIn("durationSec: z.number().positive()", types_ts)
        self.assertIn("captionSafe: z.boolean().optional()", types_ts)
        self.assertIn("simplifiedBadge: z.string().optional()", types_ts)

        # Also check TS syntax via Node 22 stripTypeScriptTypes if available
        js = (
            "import fs from 'node:fs'; import {stripTypeScriptTypes} from 'node:module';"
            "for (const p of ['remotion/src/types.ts','remotion/src/scenes/BlenderHybridScene.tsx','remotion/src/InsiderForceLongform.tsx']) {"
            "const src = fs.readFileSync(p, 'utf8');"
            "if (p.endsWith('.ts')) stripTypeScriptTypes(src);"
            "}"
        )
        res = subprocess.run(["node", "--input-type=module", "-e", js], cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, msg=res.stderr)


if __name__ == "__main__":
    unittest.main()
