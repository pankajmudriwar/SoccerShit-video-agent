"""Shorts hook clip library: manifest compatibility, selection, FFmpeg graph, register CLI."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from worker.clip_library_matcher import (
    _validate_manifest_entry,
    select_clip_matches,
    select_shorts_hook_clip,
)
from worker.shorts_clip_hook import (
    build_shorts_hook_ffmpeg_cmd,
    build_shorts_hook_filtergraph,
    hook_window_seconds,
    prepare_shorts_hook_clip,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entry(clip_id: str, keywords, orientation=None, sha=None) -> dict:
    item = {
        "clip_id": clip_id,
        "title": clip_id.replace("_", " "),
        "keywords": list(keywords),
        "tags": [],
        "duration_sec": 4.0,
        "sha256": sha or _sha(clip_id),
        "url": f"https://example.test/{clip_id}.mp4",
        "width": 1080 if orientation == "9:16" else 1920,
        "height": 1920 if orientation == "9:16" else 1080,
    }
    if orientation:
        item["orientation"] = orientation
    return item


class TestManifestBackwardCompatibility(unittest.TestCase):
    def test_existing_longform_clip_without_orientation_defaults_to_16x9(self):
        raw = _entry("gpu_vram_stack", ["vram", "gpu", "memory"])
        self.assertNotIn("orientation", raw)
        validated = _validate_manifest_entry(raw)
        self.assertIsNotNone(validated)
        self.assertEqual(validated["orientation"], "16:9")
        self.assertEqual(validated["clip_id"], "gpu_vram_stack")
        self.assertEqual(validated["sha256"], raw["sha256"])

    def test_longform_matcher_ignores_vertical_clips(self):
        clips = [
            _entry("gpu_vram_stack", ["vram", "gpu", "memory"]),
            _entry("gpu_vertical", ["vram", "gpu", "memory"], orientation="9:16"),
        ]
        scenes = [
            {"archetype": "editorial_headline_hook", "headline": "Hook"},
            {"archetype": "mechanism_flow", "headline": "GPU VRAM memory stack", "spoken_text": "VRAM bandwidth"},
        ]
        matches = select_clip_matches(scenes, clips, max_clips=2)
        self.assertEqual([m[1]["clip_id"] for m in matches], ["gpu_vram_stack"])


class TestShortsPreferenceOrder(unittest.TestCase):
    def test_prefers_vertical_then_landscape_then_miss(self):
        clips = [
            _entry("gpu_vram_stack", ["vram", "gpu", "memory"]),
            _entry("gpu_hook_vertical", ["vram", "gpu", "hook"], orientation="9:16"),
            _entry("cache_hit_miss", ["cache", "redis", "latency"]),
        ]
        vertical = select_shorts_hook_clip("Why GPU VRAM fills during long context", clips)
        self.assertIsNotNone(vertical)
        self.assertEqual(vertical[0]["clip_id"], "gpu_hook_vertical")
        self.assertEqual(vertical[0]["orientation"], "9:16")

        landscape_only = [c for c in clips if c["clip_id"] != "gpu_hook_vertical"]
        landscape = select_shorts_hook_clip("Why GPU VRAM fills during long context", landscape_only)
        self.assertEqual(landscape[0]["clip_id"], "gpu_vram_stack")
        self.assertEqual(landscape[0]["orientation"], "16:9")

        miss = select_shorts_hook_clip("Sourdough starter hydration notes", clips)
        self.assertIsNone(miss)

    def test_bad_sha_or_download_falls_back_without_raising(self):
        storyboard = {
            "title": "GPU VRAM limits",
            "scenes": [{
                "headline": "GPU VRAM",
                "spoken_text": "GPU memory fills with VRAM pressure",
                "start_sec": 0.0,
                "end_sec": 4.2,
                "cut_sec": 4.2,
            }],
        }
        manifest = {"clips": [_entry("gpu_vram_stack", ["vram", "gpu", "memory"])]}

        def _boom(_entry, _dest):
            raise ValueError("SHA256 mismatch for gpu_vram_stack")

        with tempfile.TemporaryDirectory() as td:
            result = prepare_shorts_hook_clip(
                storyboard,
                Path(td),
                env={"SHORTS_CLIP_LIBRARY_ENABLED": "true"},
                manifest_fetcher=lambda _url: manifest,
                clip_downloader=_boom,
            )
        self.assertFalse(result["matched"])
        self.assertIn("SHA256", result["warning"])
        self.assertIn("SHORTS_MOTION_V2", result["warning"])

    def test_hook_window_is_bounded_to_first_beat_and_six_seconds(self):
        start, end = hook_window_seconds({
            "scenes": [{"start_sec": 0.0, "end_sec": 9.5, "cut_sec": 9.5}]
        })
        self.assertEqual(start, 0.0)
        self.assertEqual(end, 6.0)
        start, end = hook_window_seconds({
            "scenes": [{"start_sec": 0.0, "end_sec": 3.4, "cut_sec": 3.4}]
        })
        self.assertEqual((start, end), (0.0, 3.4))


class TestFfmpegFiltergraph(unittest.TestCase):
    def test_graph_is_muted_cropped_scrimmed_and_overlaid(self):
        graph = build_shorts_hook_filtergraph(0.0, 4.2, base_duration=28.0)
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920", graph)
        self.assertIn("drawbox=", graph)
        self.assertIn("black@0.40", graph)
        self.assertIn("overlay=0:0", graph)
        self.assertIn("concat=n=2:v=1:a=0", graph)
        cmd = build_shorts_hook_ffmpeg_cmd(
            Path("base.mp4"),
            Path("clip.mp4"),
            Path("overlay_%05d.png"),
            Path("out.mp4"),
            0.0,
            4.2,
            base_duration=28.0,
        )
        self.assertIn("-stream_loop", cmd)
        self.assertIn("-an", cmd)
        self.assertLess(cmd.index("-an"), cmd.index("clip.mp4"))
        self.assertIn("yuv420p", " ".join(cmd))
        self.assertNotIn("<video", graph)


class TestRegisterClipDryRun(unittest.TestCase):
    def test_dry_run_sha256_and_manifest_upsert_roundtrip(self):
        spec = importlib.util.spec_from_file_location(
            "register_clip", REPO_ROOT / "scripts" / "register_clip.py"
        )
        register_clip = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(register_clip)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp4 = root / "gpu_hook_vertical.mp4"
            # PR Verify does not install ffmpeg. SHA256 is computed from these bytes;
            # ffprobe is covered separately when the binary is present.
            mp4.write_bytes(b"fake-vertical-hook-mp4-bytes")
            manifest_path = root / "clip_library_manifest.json"
            original = {
                "schema_version": "1.0.0",
                "release_tag": "tech-3d-clips-v1",
                "clip_count": 1,
                "clips": [_entry("gpu_vram_stack", ["vram", "gpu", "memory"])],
            }
            manifest_path.write_text(json.dumps(original, indent=2) + "\n", encoding="utf-8")
            expected = hashlib.sha256(mp4.read_bytes()).hexdigest()

            def _run(keywords: str) -> str:
                buf = io.StringIO()
                with mock.patch.object(
                    register_clip,
                    "probe_mp4",
                    return_value={"duration_sec": 1.0, "width": 1080, "height": 1920},
                ), contextlib.redirect_stdout(buf):
                    code = register_clip.main([
                        "--file", str(mp4),
                        "--id", "gpu_hook_vertical",
                        "--keywords", keywords,
                        "--orientation", "9:16",
                        "--title", "GPU hook vertical",
                        "--manifest", str(manifest_path),
                    ])
                self.assertEqual(code, 0)
                return buf.getvalue()

            first_out = _run("gpu,vram,hook")
            self.assertIn(f"sha256={expected}", first_out)
            self.assertIn("dry-run: release upload skipped", first_out)
            self.assertIn("gh release upload tech-3d-clips-v1", first_out)
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["clips"][0], original["clips"][0])
            added = loaded["clips"][1]
            self.assertEqual(added["clip_id"], "gpu_hook_vertical")
            self.assertEqual(added["orientation"], "9:16")
            self.assertEqual(added["sha256"], expected)
            self.assertEqual(loaded["clip_count"], 2)

            # Upsert replaces only the matching id and keeps the Long-Form entry verbatim.
            _run("gpu,vram,hook,vertical")
            again = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(again["clips"][0], original["clips"][0])
            self.assertEqual(again["clip_count"], 2)
            self.assertEqual(again["clips"][1]["keywords"], ["gpu", "vram", "hook", "vertical"])

    def test_ffprobe_rejects_missing_file(self):
        spec = importlib.util.spec_from_file_location(
            "register_clip", REPO_ROOT / "scripts" / "register_clip.py"
        )
        register_clip = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(register_clip)
        with self.assertRaises(SystemExit):
            register_clip.probe_mp4(Path("/tmp/definitely-missing-clip.mp4"))


class TestWorkflowFlag(unittest.TestCase):
    def test_render_job_defaults_shorts_clip_library_on(self):
        text = (REPO_ROOT / ".github" / "workflows" / "render-job.yml").read_text(encoding="utf-8")
        self.assertIn("SHORTS_CLIP_LIBRARY_ENABLED: ${{ vars.SHORTS_CLIP_LIBRARY_ENABLED || 'true' }}", text)
        self.assertNotRegex(text, r"(?m)^\s*schedule\s*:")


if __name__ == "__main__":
    unittest.main()
