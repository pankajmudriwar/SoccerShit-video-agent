"""Comprehensive unit, security, timeout, cache, kinematics, and overlay tests for worker/blender3d."""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pydantic import ValidationError

from worker.blender3d import is_blender3d_enabled
from worker.blender3d.asset_registry import get_asset, get_asset_version_hash, list_assets
from worker.blender3d.assets.freewheel import (
    PAWL_CLEARANCE,
    compute_pawl_lift,
    detect_ratchet_click_times,
    ratchet_tooth_radius,
)
from worker.blender3d.cache import RenderCache, compute_spec_hash, validate_cached_entry
from worker.blender3d.compositor import render_overlay_frame
from worker.blender3d.demos.freewheel_hindi_short import build_freewheel_hindi_spec
from worker.blender3d.render_worker import (
    PNG_MAGIC,
    build_blender_cmd,
    run_blender_job,
    sanitize_subprocess_env,
    verify_render_output,
)
from worker.blender3d.scene_registry import get_framing_profile, list_scene_families
from worker.blender3d.schemas import RenderJobSpec, validate_job_spec


def _minimal_spec(**overrides) -> dict:
    base = {
        "schema_version": "1.0.0",
        "job_id": "unit_test_job",
        "title": "Test Freewheel",
        "language": "hi",
        "aspect": "9:16",
        "width": 1080,
        "height": 1920,
        "fps": 24,
        "preset": "preview",
        "engine": "CYCLES",
        "shots": [
            {
                "shot_id": "shot_1",
                "scene_family": "mechanical_motion",
                "duration_sec": 1.0,
                "assets": ["studio_backdrop", "freewheel_pawl_assembly"],
                "params": {"mode": "macro_coast", "pawl_count": 4, "ratchet_teeth": 24},
            }
        ],
    }
    base.update(overrides)
    return base


class TestSchemasAndSecurity(unittest.TestCase):
    def test_valid_hindi_demo_spec(self):
        spec = build_freewheel_hindi_spec()
        self.assertEqual(spec.width, 1080)
        self.assertEqual(spec.height, 1920)
        self.assertEqual(spec.fps, 24)
        self.assertTrue(35.0 <= spec.total_duration_sec <= 40.0)
        self.assertFalse(spec.provenance.public_upload)
        self.assertTrue(spec.provenance.private_only)
        families = {s.scene_family for s in spec.shots}
        self.assertEqual(families, {"reveal_orbit", "exploded_cutaway", "mechanical_motion"})

    def test_reject_unknown_field(self):
        raw = _minimal_spec(evil_extra="boom")
        with self.assertRaises(ValidationError):
            validate_job_spec(raw)

    def test_reject_public_upload_true(self):
        raw = _minimal_spec(provenance={"public_upload": True, "private_only": True})
        with self.assertRaises(ValidationError):
            validate_job_spec(raw)

    def test_reject_path_traversal_job_id(self):
        with self.assertRaises(ValidationError):
            validate_job_spec(_minimal_spec(job_id="../escape"))

    def test_reject_disallowed_scene_family(self):
        raw = _minimal_spec()
        raw["shots"][0]["scene_family"] = "arbitrary_python"
        with self.assertRaises(ValidationError):
            validate_job_spec(raw)

    def test_reject_unsafe_code_injection_in_title(self):
        with self.assertRaises(ValidationError):
            validate_job_spec(_minimal_spec(title="hello __import__('os').system('id')"))

    def test_reject_endless_camera_spin(self):
        raw = _minimal_spec()
        raw["shots"][0]["camera"] = {"azimuth_start_deg": -90.0, "azimuth_end_deg": 90.0}
        with self.assertRaises(ValidationError):
            validate_job_spec(raw)

    def test_reject_wrong_aspect_dimensions(self):
        with self.assertRaises(ValidationError):
            validate_job_spec(_minimal_spec(aspect="9:16", width=1920, height=1080))
        with self.assertRaises(ValidationError):
            validate_job_spec(_minimal_spec(aspect="16:9", width=1080, height=1920))

    def test_reject_duplicate_shot_id(self):
        raw = _minimal_spec()
        raw["shots"].append(dict(raw["shots"][0]))
        with self.assertRaises(ValidationError):
            validate_job_spec(raw)

    def test_feature_flag_default_off(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BLENDER3D_ENABLED", None)
            self.assertFalse(is_blender3d_enabled())
            with tempfile.TemporaryDirectory() as td:
                with self.assertRaises(PermissionError):
                    run_blender_job(_minimal_spec(), Path(td), allow_when_disabled=False)

    def test_secret_env_stripping(self):
        fake = {
            "PATH": "/usr/bin",
            "SUPABASE_SERVICE_ROLE_KEY": "super-secret",
            "GEMINI_API_KEY": "gk-secret",
            "YOUTUBE_CLIENT_SECRET": "yt-secret",
            "ELEVENLABS_API_KEY": "el-secret",
            "GITHUB_TOKEN": "ghp-secret",
            "WP_APP_PASSWORD": "wp-secret",
            "SAFE_VAR": "ok",
        }
        clean = sanitize_subprocess_env(fake)
        self.assertEqual(clean["SAFE_VAR"], "ok")
        for leaked in (
            "SUPABASE_SERVICE_ROLE_KEY",
            "GEMINI_API_KEY",
            "YOUTUBE_CLIENT_SECRET",
            "ELEVENLABS_API_KEY",
            "GITHUB_TOKEN",
            "WP_APP_PASSWORD",
        ):
            self.assertNotIn(leaked, clean)

    def test_blender_cmd_never_uses_python_expr(self):
        cmd = build_blender_cmd("blender", Path("/tmp/spec.json"), Path("/tmp/out"), Path("/tmp/m.json"))
        self.assertNotIn("--python-expr", cmd)
        self.assertIn("--factory-startup", cmd)
        self.assertIn("--python-exit-code", cmd)


class TestRegistriesAndKinematics(unittest.TestCase):
    def test_asset_registry_metadata(self):
        assets = list_assets()
        self.assertGreaterEqual(len(assets), 3)
        fw = get_asset("freewheel_pawl_assembly")
        self.assertEqual(fw.provenance, "procedural_internal")
        self.assertTrue(all(d > 0 for d in fw.dimensions))
        h1 = get_asset_version_hash(["freewheel_pawl_assembly"])
        h2 = get_asset_version_hash(["freewheel_pawl_assembly", "bicycle_assembly"])
        self.assertNotEqual(h1, h2)

    def test_scene_registry_framing_aspects(self):
        fams = {f.family_id for f in list_scene_families()}
        self.assertEqual(fams, {"reveal_orbit", "exploded_cutaway", "mechanical_motion"})
        p916 = get_framing_profile("exploded_cutaway", "9:16")
        p169 = get_framing_profile("exploded_cutaway", "16:9")
        self.assertGreater(p916.base_distance, p169.base_distance)

    def test_pawl_kinematics_zero_clipping_and_clicks(self):
        tooth_count = 24
        fps = 24
        omega = 30.0 * 2.0 * math.pi / 60.0
        frames_data = []
        min_clearance = 999.0
        for i in range(fps * 3):
            ratchet_cw = omega * (i / float(fps))
            swings = []
            for k in range(4):
                base_cw = (2.0 * math.pi * k) / 4.0
                res = compute_pawl_lift(ratchet_cw, 0.0, base_cw, tooth_count=tooth_count, engaged=False)
                swings.append(res["swing_rad"])
                min_clearance = min(min_clearance, res["clearance"])
            frames_data.append({"swings": swings})

        self.assertGreaterEqual(min_clearance, PAWL_CLEARANCE * 0.99)
        clicks = detect_ratchet_click_times(frames_data, fps=fps, start_time_sec=2.0)
        self.assertGreater(len(clicks), 5)
        self.assertTrue(all(t >= 2.0 for t in clicks))

        # Engaged mode must lock swing_rad == 0.0
        locked = compute_pawl_lift(1.23, 1.23, 0.0, tooth_count=24, engaged=True)
        self.assertEqual(locked["swing_rad"], 0.0)
        # Sawtooth continuity sanity
        self.assertLess(ratchet_tooth_radius(0.08), ratchet_tooth_radius(0.99))


class TestCacheManifestAndTimeout(unittest.TestCase):
    def _make_fake_render_dir(self, base: Path, count: int) -> Path:
        base.mkdir(parents=True, exist_ok=True)
        files = []
        for i in range(1, count + 1):
            name = f"frame_{i:05d}.png"
            (base / name).write_bytes(PNG_MAGIC + b"\x00" * 200)
            files.append(name)
        manifest = {"total_frames": count, "frame_files": files}
        (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return base

    def test_verify_render_output_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as td:
            d = self._make_fake_render_dir(Path(td) / "frames", 4)
            m = verify_render_output(d, d / "manifest.json", 4)
            self.assertEqual(m["total_frames"], 4)

            # Corrupt PNG header
            (d / "frame_00002.png").write_bytes(b"NOTAPNG!" + b"\x00" * 200)
            with self.assertRaises(RuntimeError):
                verify_render_output(d, d / "manifest.json", 4)

            # Wrong frame count
            (d / "frame_00002.png").write_bytes(PNG_MAGIC + b"\x00" * 200)
            with self.assertRaises(RuntimeError):
                verify_render_output(d, d / "manifest.json", 5)

            # Path traversal in manifest
            bad_m = json.loads((d / "manifest.json").read_text())
            bad_m["frame_files"][0] = "../evil.png"
            (d / "manifest.json").write_text(json.dumps(bad_m))
            with self.assertRaises(RuntimeError):
                verify_render_output(d, d / "manifest.json", 4)

    def test_cache_hash_determinism_and_lru_prune(self):
        s1 = validate_job_spec(_minimal_spec())
        s2_cap = validate_job_spec(
            _minimal_spec(captions=[{"start_sec": 0.0, "end_sec": 0.8, "text": "नया कैप्शन"}])
        )
        s3_preset = validate_job_spec(_minimal_spec(preset="draft"))
        # Changing caption text reuses identical 3D render cache!
        self.assertEqual(compute_spec_hash(s1, "4.0.2"), compute_spec_hash(s2_cap, "4.0.2"))
        # Changing preset or Blender version misses cache
        self.assertNotEqual(compute_spec_hash(s1, "4.0.2"), compute_spec_hash(s3_preset, "4.0.2"))
        self.assertNotEqual(compute_spec_hash(s1, "4.0.2"), compute_spec_hash(s1, "4.2.0"))

        with tempfile.TemporaryDirectory() as td:
            src = self._make_fake_render_dir(Path(td) / "src", s1.total_frames)
            cache = RenderCache(Path(td) / "cache", max_bytes=1024 * 1024)
            self.assertIsNone(cache.lookup(s1, "4.0.2"))
            stored = cache.store(s1, "4.0.2", src)
            self.assertTrue(validate_cached_entry(stored, s1.total_frames)[0])
            self.assertEqual(cache.lookup(s2_cap, "4.0.2"), stored)
            # Force tiny max_bytes to test eviction
            cache.max_bytes = 10
            removed = cache.prune()
            self.assertEqual(len(removed), 1)
            self.assertIsNone(cache.lookup(s1, "4.0.2"))

    def test_subprocess_timeout_terminates_cleanly(self):
        # Create a tiny Python stand-in executable that sleeps past timeout
        with tempfile.TemporaryDirectory() as td:
            fake_bin = Path(td) / "slow_blender.py"
            fake_bin.write_text(
                f"#!{sys.executable}\nimport sys, time\nif '--version' in sys.argv:\n print('Blender 4.0.2')\n sys.exit(0)\ntime.sleep(30)\n",
                encoding="utf-8",
            )
            fake_bin.chmod(0o755)
            with self.assertRaises(TimeoutError):
                run_blender_job(
                    _minimal_spec(),
                    work_dir=Path(td) / "work",
                    timeout_sec=1.0,
                    blender_bin=str(fake_bin),
                    allow_when_disabled=True,
                )

    def test_devanagari_overlay_renders_non_empty(self):
        spec = build_freewheel_hindi_spec()
        self.assertEqual(spec.preset, "standard")
        self.assertEqual(spec.engine, "BLENDER_WORKBENCH")
        shot = spec.shots[1]
        meta = {
            "anchor_times": [10.0, 15.0],
            "anchors": {"ratchet_ring": [[0.48, 0.45, 1.0], [0.48, 0.45, 1.0]]},
        }
        ov = render_overlay_frame(
            size=(1080, 1920),
            t_sec=13.0,
            spec=spec,
            shot_meta=meta,
            shot_spec_callouts=shot.callouts,
            shot_title_badge=shot.title_badge,
            active_caption=spec.captions[3],
        )
        self.assertEqual(ov.size, (1080, 1920))
        self.assertEqual(ov.mode, "RGBA")
        alpha_extrema = ov.getchannel("A").getextrema()
        self.assertEqual(alpha_extrema, (0, 255))

    def test_standard_and_cinematic_presets_and_bgm_rms(self):
        from worker.blender3d.compositor import measure_wav_rms_dbfs, synthesize_warm_ambient_bed
        from worker.blender3d.schemas import RENDER_PRESETS

        std = build_freewheel_hindi_spec(preset="standard")
        self.assertEqual(std.engine, "BLENDER_WORKBENCH")
        self.assertEqual(RENDER_PRESETS["standard"]["resolution_scale"], 1.0)
        self.assertEqual(RENDER_PRESETS["standard"]["render_step"], 1)
        self.assertEqual(RENDER_PRESETS["standard"]["aa_samples"], "8")

        cin = build_freewheel_hindi_spec(preset="cinematic")
        self.assertEqual(cin.engine, "CYCLES")
        self.assertGreater(RENDER_PRESETS["cinematic"]["per_frame_timeout_sec"], 0)

        with tempfile.TemporaryDirectory() as td:
            bgm = synthesize_warm_ambient_bed(Path(td) / "bgm.wav", duration_sec=4.0, gain_db=std.bgm_volume_db)
            rms = measure_wav_rms_dbfs(bgm)
            self.assertGreater(rms, -45.0)


if __name__ == "__main__":
    unittest.main()
