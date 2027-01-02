"""Unit tests for Track 2 cached 3D tech clip library, manifest matcher, and Remotion Loop playback."""

from __future__ import annotations

import hashlib
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from worker.blender3d.assets import tech_library
from worker.clip_library_matcher import (
    attach_cached_3d_clips,
    download_and_verify_clip,
    is_clip_library_enabled,
    select_clip_matches,
)

REPO_ROOT = Path(__file__).resolve().parents[3]

EXPECTED_CLIP_IDS = (
    "gpu_vram_stack",
    "server_rack_pulse",
    "api_packet_flow",
    "database_cylinder",
    "neural_node_graph",
    "container_cluster",
    "cache_hit_miss",
    "context_window_belt",
)


def _sample_manifest(tmp_files: dict[str, Path] | None = None) -> dict:
    clips = []
    for cid in EXPECTED_CLIP_IDS:
        spec = tech_library.CLIP_CATALOG[cid]
        if tmp_files and cid in tmp_files:
            raw = tmp_files[cid].read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            url = f"https://example.test/releases/{cid}.mp4"
            size = len(raw)
        else:
            sha = hashlib.sha256(f"fake-{cid}".encode("utf-8")).hexdigest()
            url = f"https://example.test/releases/{cid}.mp4"
            size = 123456
        clips.append(
            {
                "clip_id": cid,
                "title": spec["title"],
                "style": spec["style"],
                "tags": list(spec["tags"]),
                "keywords": list(spec["keywords"]),
                "duration_sec": 4.0,
                "frame_count": 96,
                "fps": 24,
                "width": 1920,
                "height": 1080,
                "sha256": sha,
                "size_bytes": size,
                "render_sec": 12.3,
                "url": url,
            }
        )
    return {"schema_version": "1.0.0", "clip_count": len(clips), "clips": clips}


class TestTechClipCatalogAndSeamlessMath(unittest.TestCase):
    def test_all_eight_clips_registered_with_unique_tags_and_keywords(self):
        self.assertEqual(tech_library.CLIP_IDS, EXPECTED_CLIP_IDS)
        self.assertEqual(set(tech_library.CLIP_CATALOG.keys()), set(EXPECTED_CLIP_IDS))
        self.assertEqual(set(tech_library._BUILDERS.keys()), set(EXPECTED_CLIP_IDS))

        seen_tag_sets = set()
        seen_keyword_sets = set()
        for cid in EXPECTED_CLIP_IDS:
            spec = tech_library.CLIP_CATALOG[cid]
            self.assertEqual(spec["duration_sec"], 4.0)
            self.assertEqual(spec["frame_count"], 96)
            self.assertEqual(spec["fps"], 24)
            self.assertEqual((spec["width"], spec["height"]), (1920, 1080))
            self.assertIn(spec["style"], ("dark_tech_studio", "clean_lab"))
            tags = tuple(sorted(spec["tags"]))
            kws = tuple(sorted(spec["keywords"]))
            self.assertGreaterEqual(len(tags), 3)
            self.assertGreaterEqual(len(kws), 5)
            self.assertNotIn(tags, seen_tag_sets, f"Duplicate tag set on {cid}")
            self.assertNotIn(kws, seen_keyword_sets, f"Duplicate keyword set on {cid}")
            seen_tag_sets.add(tags)
            seen_keyword_sets.add(kws)

    def test_periodic_helpers_wrap_seamlessly_frame_96_to_0(self):
        n = tech_library.FRAME_COUNT
        self.assertAlmostEqual(tech_library.loop_phase(0, n), 0.0, places=9)
        self.assertAlmostEqual(tech_library.loop_phase(n, n), 0.0, places=9)
        for cycles in (1, 2, 3):
            self.assertAlmostEqual(
                tech_library.periodic_wave(0, n, cycles=cycles),
                tech_library.periodic_wave(n, n, cycles=cycles),
                places=9,
            )
            self.assertAlmostEqual(
                tech_library.periodic_pulse(0, n, cycles=cycles),
                tech_library.periodic_pulse(n, n, cycles=cycles),
                places=9,
            )
        p0 = tech_library.periodic_orbit_pos(0, radius=6.0, elevation_z=2.0, frame_count=n)
        p96 = tech_library.periodic_orbit_pos(n, radius=6.0, elevation_z=2.0, frame_count=n)
        for a, b in zip(p0, p96):
            self.assertAlmostEqual(a, b, places=9)

        t0, y0 = tech_library.eval_stadium_track(0.0)
        t1, y1 = tech_library.eval_stadium_track(1.0)
        for a, b in zip(t0, t1):
            self.assertAlmostEqual(a, b, places=9)
        self.assertAlmostEqual(y0, y1, places=9)

    def test_build_library_manifest_hashes_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for cid in EXPECTED_CLIP_IDS:
                mp4 = root / f"{cid}.mp4"
                mp4.write_bytes(f"mp4-bytes-{cid}".encode("utf-8"))
                (root / f"{cid}.json").write_text(
                    json.dumps({"duration_sec": 4.0, "frame_count": 96, "fps": 24, "render_sec": 7.5}),
                    encoding="utf-8",
                )
            manifest = tech_library.build_library_manifest(
                root,
                base_url="https://example.test/releases/tech-3d-clips-v1",
                release_tag="tech-3d-clips-v1",
            )
            self.assertEqual(manifest["clip_count"], 8)
            out_file = root / "clip_library_manifest.json"
            self.assertTrue(out_file.is_file())
            loaded = json.loads(out_file.read_text(encoding="utf-8"))
            for item in loaded["clips"]:
                actual = hashlib.sha256((root / f"{item['clip_id']}.mp4").read_bytes()).hexdigest()
                self.assertEqual(item["sha256"], actual)
                self.assertEqual(item["render_sec"], 7.5)
                self.assertTrue(item["url"].endswith(f"/{item['clip_id']}.mp4"))


class TestClipLibraryMatcher(unittest.TestCase):
    def test_disabled_by_default_noop(self):
        props = {
            "scenes": [
                {"archetype": "editorial_headline_hook", "headline": "Intro"},
                {"archetype": "mechanism_flow", "headline": "GPU VRAM Memory Stack"},
            ]
        }
        self.assertFalse(is_clip_library_enabled({}))
        self.assertFalse(is_clip_library_enabled({"CLIP_LIBRARY_ENABLED": "false"}))
        with tempfile.TemporaryDirectory() as td:
            res = attach_cached_3d_clips(
                props=props,
                out_dir=Path(td),
                env={},
                manifest_fetcher=lambda _url: (_ for _ in ()).throw(AssertionError("Should not fetch when disabled")),
            )
        self.assertFalse(res["enabled"])
        self.assertEqual(res["attached"], [])
        self.assertNotIn("blenderClip", props["scenes"][1])

    def test_selects_one_to_two_distinct_relevant_clips_and_skips_irrelevant(self):
        manifest = _sample_manifest()
        scenes = [
            {"archetype": "editorial_headline_hook", "headline": "Hook about GPU VRAM", "spoken_text": "Welcome."},
            {"archetype": "mechanism_flow", "headline": "Why Longer Context Windows Fill VRAM", "spoken_text": "Each token sits in the context window belt."},
            {"archetype": "clash_scorecard", "headline": "Team Offsite Lunch Choices", "spoken_text": "Sandwiches versus tacos in the park."},
            {"archetype": "evidence_press_card", "headline": "Postgres Database Storage Report", "spoken_text": "SQL disk benchmarks."},
            {"archetype": "isometric_stack", "headline": "Redis Cache Hit vs Miss Latency", "spoken_text": "L1 cache cuts latency drastically."},
        ]
        matches = select_clip_matches(scenes, manifest["clips"], max_clips=2)
        self.assertEqual(len(matches), 2)
        matched_scenes = [m[0] for m in matches]
        matched_ids = [m[1]["clip_id"] for m in matches]
        # Hook (0), irrelevant lunch (2), and protected evidence card (3) must be skipped.
        self.assertEqual(matched_scenes, [1, 4])
        self.assertEqual(len(set(matched_ids)), 2)
        self.assertIn(matched_ids[0], ("context_window_belt", "gpu_vram_stack"))
        self.assertEqual(matched_ids[1], "cache_hit_miss")

    def test_avoids_duplicate_clip_ids_across_video(self):
        manifest = _sample_manifest()
        scenes = [
            {"archetype": "editorial_headline_hook", "headline": "Hook"},
            {"archetype": "mechanism_flow", "headline": "Docker Container Pods", "spoken_text": "Kubernetes cluster orchestration."},
            {"archetype": "mechanism_flow", "headline": "More Docker Containers", "spoken_text": "Another kubernetes pod cluster."},
        ]
        matches = select_clip_matches(scenes, manifest["clips"], max_clips=2)
        ids = [m[1]["clip_id"] for m in matches]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 1)
        self.assertEqual(ids[0], "container_cluster")

    def test_offline_manifest_silent_fallback_leaves_props_untouched(self):
        props = {
            "scenes": [
                {"archetype": "editorial_headline_hook", "headline": "Hook"},
                {"archetype": "mechanism_flow", "headline": "API Gateway Request Flow"},
            ]
        }
        before = json.loads(json.dumps(props))
        with tempfile.TemporaryDirectory() as td:
            res = attach_cached_3d_clips(
                props=props,
                out_dir=Path(td),
                env={"CLIP_LIBRARY_ENABLED": "true", "CLIP_LIBRARY_MANIFEST_URL": "https://offline.invalid/manifest.json"},
                manifest_fetcher=lambda _url: (_ for _ in ()).throw(OSError("network unreachable")),
            )
        self.assertTrue(res["enabled"])
        self.assertEqual(res["attached"], [])
        self.assertEqual(len(res["warnings"]), 1)
        self.assertEqual(props, before)

    def test_sha256_mismatch_skips_clip_and_leaves_scene_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            src_dir = Path(td) / "src"
            src_dir.mkdir()
            bad_mp4 = src_dir / "api_packet_flow.mp4"
            bad_mp4.write_bytes(b"corrupted-bytes")
            manifest = _sample_manifest()
            # Force manifest expected sha to NOT match corrupted-bytes
            for c in manifest["clips"]:
                if c["clip_id"] == "api_packet_flow":
                    c["sha256"] = "0" * 64
                    c["url"] = "https://example.test/api_packet_flow.mp4"

            props = {
                "scenes": [
                    {"archetype": "editorial_headline_hook", "headline": "Hook"},
                    {"archetype": "mechanism_flow", "headline": "API Gateway Request Flow", "spoken_text": "HTTP packets hit the gateway."},
                ]
            }
            before = json.loads(json.dumps(props))

            def _fake_urlopen(req, timeout=30.0):
                class _Resp:
                    def __init__(self, data: bytes):
                        self._data = data
                        self._sent = False
                    def read(self, _n: int = -1):
                        if self._sent:
                            return b""
                        self._sent = True
                        return self._data
                    def __enter__(self):
                        return self
                    def __exit__(self, *args):
                        return False
                return _Resp(bad_mp4.read_bytes())

            from unittest import mock
            with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
                with self.assertRaises(ValueError) as ctx:
                    download_and_verify_clip(
                        next(c for c in manifest["clips"] if c["clip_id"] == "api_packet_flow"),
                        Path(td) / "dl",
                    )
                self.assertIn("SHA256 mismatch", str(ctx.exception))

                res = attach_cached_3d_clips(
                    props=props,
                    out_dir=Path(td) / "prep",
                    env={"CLIP_LIBRARY_ENABLED": "true"},
                    manifest_fetcher=lambda _url: manifest,
                )
            self.assertEqual(res["attached"], [])
            self.assertEqual(len(res["warnings"]), 1)
            self.assertEqual(props, before)

    def test_successful_attach_verifies_and_copies_to_public_clips(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            good_mp4 = root / "good_db.mp4"
            payload = b"valid-mp4-content-database"
            good_mp4.write_bytes(payload)
            manifest = _sample_manifest({"database_cylinder": good_mp4})
            props = {
                "scenes": [
                    {"archetype": "editorial_headline_hook", "headline": "Hook"},
                    {"archetype": "mechanism_flow", "headline": "Postgres Database Storage Engine", "spoken_text": "SQL disk shard indexing."},
                ]
            }

            class _Resp:
                def __init__(self, data: bytes):
                    self._data = data
                    self._sent = False
                def read(self, _n: int = -1):
                    if self._sent:
                        return b""
                    self._sent = True
                    return self._data
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return False

            from unittest import mock
            with mock.patch("urllib.request.urlopen", return_value=_Resp(payload)):
                res = attach_cached_3d_clips(
                    props=props,
                    out_dir=root / "prep",
                    remotion_public_dir=root / "public",
                    env={"CLIP_LIBRARY_ENABLED": "true"},
                    manifest_fetcher=lambda _url: manifest,
                )
            self.assertEqual(len(res["attached"]), 1)
            self.assertEqual(res["attached"][0]["clip_id"], "database_cylinder")
            clip = props["scenes"][1]["blenderClip"]
            self.assertEqual(clip["src"], "clips/database_cylinder.mp4")
            self.assertEqual(clip["durationSec"], 4.0)
            self.assertTrue(clip["captionSafe"])
            self.assertTrue((root / "public" / "clips" / "database_cylinder.mp4").is_file())


class TestAssetsWorkflowAndSceneContract(unittest.TestCase):
    def test_blender_hybrid_scene_wraps_muted_offthread_video_in_loop(self):
        tsx = (REPO_ROOT / "remotion" / "src" / "scenes" / "BlenderHybridScene.tsx").read_text(encoding="utf-8")
        self.assertIn("Loop", tsx)
        self.assertIn("<Loop durationInFrames={clipFrames}>", tsx)
        self.assertIn("<OffthreadVideo", tsx)
        self.assertIn("muted", tsx)
        self.assertIn("transparent={false}", tsx)
        self.assertIn("staticFile(clip.src)", tsx)
        self.assertIn("simplifiedBadge", tsx)
        self.assertLess(tsx.index("<Loop"), tsx.index("<OffthreadVideo"))
        self.assertLess(tsx.index("</OffthreadVideo>") if "</OffthreadVideo>" in tsx else tsx.index("/>", tsx.index("<OffthreadVideo")), tsx.index("</Loop>"))

    def test_build_workflow_dispatch_only_no_schedule_and_all_clips(self):
        wf_text = (REPO_ROOT / ".github" / "workflows" / "build-3d-clip-library.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", wf_text)
        self.assertIsNone(re.search(r"^\s*schedule\s*:", wf_text, re.M))
        self.assertIsNone(re.search(r"^\s*push\s*:", wf_text, re.M))
        self.assertIsNone(re.search(r"^\s*pull_request\s*:", wf_text, re.M))
        self.assertIn("contents: write", wf_text)
        self.assertIn("tech-3d-clips-v1", wf_text)
        self.assertIn("ffprobe", wf_text)
        self.assertIn("clip_library_manifest.json", wf_text)
        # Ensure all 8 clip IDs are selectable via tech_library.CLIP_IDS and default 'all'
        self.assertIn("from worker.blender3d.assets.tech_library import CLIP_IDS", wf_text)
        self.assertIn('default: "all"', wf_text)

    def test_render_longform_enables_clip_library_via_var_and_keeps_blender3d_false(self):
        lf_wf = (REPO_ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*schedule\s*:", lf_wf, re.M))
        self.assertIn("CLIP_LIBRARY_ENABLED: ${{ vars.CLIP_LIBRARY_ENABLED || 'true' }}", lf_wf)
        self.assertNotIn('CLIP_LIBRARY_ENABLED: "true"', lf_wf)
        self.assertNotIn("CLIP_LIBRARY_ENABLED: 'true'", lf_wf)
        self.assertNotIn('BLENDER3D_ENABLED: "true"', lf_wf)
        self.assertNotIn("BLENDER3D_ENABLED: 'true'", lf_wf)
        self.assertIn("longform_prep/clips", lf_wf)

    def test_longform_pipeline_stages_clips_for_repair_rerenders(self):
        lp_text = (REPO_ROOT / "worker" / "longform_pipeline.py").read_text(encoding="utf-8")
        self.assertIn("stage_prep_media(prep_dir)", lp_text)
        self.assertIn('shutil.copytree(source, ROOT_DIR / "remotion" / "public" / name, dirs_exist_ok=True)', lp_text)
        self.assertLess(lp_text.index("stage_prep_media(prep_dir)"), lp_text.index("layout-repair-"))

    def test_colab_notebook_is_valid_json(self):
        nb_path = REPO_ROOT / "notebooks" / "render_3d_clip_library_colab.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        self.assertIsInstance(nb["cells"], list)
        self.assertGreaterEqual(len(nb["cells"]), 5)
        joined = "\n".join("".join(c.get("source") or []) for c in nb["cells"])
        self.assertIn("worker.blender3d.assets.tech_library", joined)
        self.assertIn("--engine", joined)
        self.assertIn("cycles", joined)
        self.assertIn("tech-3d-clips-v1", joined)


if __name__ == "__main__":
    unittest.main()
