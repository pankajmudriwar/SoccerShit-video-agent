"""
Unit tests for Track B — Priority 2 (Viral Hook Engine) & Priority 3 (Human-Focused Thumbnails).
Covers:
  - Generic / weak opening rejection and trailing-punctuation trimming
  - 3+ distinct HOOK_TYPES candidate generation, scoring, exact override, zero invented stats
  - Long-Form (<=22w) vs Shorts (<=10w) pacing fit
  - AIScriptWriter routing through opening_hooks
  - director_agent HookCandidate / typed_hook_candidates / hook_selection + PR #29/#30 TTS intact
  - thumbnail_assets rights gate (approved-assets.json, Wikimedia Commons license & story relevance, Pexels, editorial illustration)
  - Shorts & Long-Form 3-candidate generation (1080x1920 / 1280x720, visually distinct, valid scores, anti-repetition rotation, zero hardcoded fake prices/bars)
  - render_pipeline pre-stage context_mode capture
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


def _make_jpeg_bytes(size: tuple[int, int] = (640, 800), color: tuple[int, int, int] = (30, 80, 140)) -> bytes:
    im = Image.new("RGB", size, color)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _mean_pixel_diff(p1: Path, p2: Path) -> float:
    with Image.open(p1) as a, Image.open(p2) as b:
        diff = ImageChops.difference(a.convert("RGB").resize((240, 240)), b.convert("RGB").resize((240, 240)))
        stat = ImageStat.Stat(diff)
        return sum(stat.mean) / 3.0


class ViralHookEngineTests(unittest.TestCase):
    def test_generic_openings_and_punctuated_short_words_banned(self) -> None:
        from worker.opening_hooks import is_weak_opening

        banned = (
            "In today's fast-paced world, teams deploy faster.",
            "Imagine a world where databases run locally.",
            "This changes everything for backend developers.",
            "Here's what nobody tells you about Docker logs.",
            "Did you know Kubernetes keeps previous logs?",
            "Ever wondered why your GPU runs out of memory?",
            "Let's talk about local SQL engines.",
            "This mind-blowing SQL trick saves hours.",
            "Most people don't know this one setting.",
            "You need to see this terminal error.",
            "Welcome back!",
            "In today's video we inspect VRAM.",
            "Stop scrolling!",
            "Wait till the end for the config!",
            "Hello!",
            "Hey.",
            "Stop!",
            "Hi...",
            "Welcome!",
        )
        for line in banned:
            self.assertTrue(is_weak_opening(line), f"Expected weak/generic opening rejected: {line!r}")

        strong = (
            "Don't hit update on Immich v4 just yet.",
            "Your container restarted and silently dropped its crash log.",
            "Why did your local model truncate prompts at 4096 tokens?",
        )
        for line in strong:
            self.assertFalse(is_weak_opening(line), f"Strong grounded hook falsely rejected: {line!r}")

    def test_three_distinct_hook_types_scored_and_ungrounded_stats_rejected(self) -> None:
        from worker.opening_hooks import (
            HOOK_TYPES,
            generate_and_select_hooks,
            score_hook_candidate,
            select_best_hook,
        )

        self.assertGreaterEqual(len(HOOK_TYPES), 9)
        source = (
            "Immich photo backups copy image files, but skip the PostgreSQL database by default. "
            "Without the database dump, restoring your gallery breaks albums and face tags. "
            "Running pg_dump alongside rsync keeps the whole library recoverable."
        )
        # Ungrounded dramatic claim + invented dollar stat must be rejected.
        bad_stat = score_hook_candidate("This saves $5,000/mo on Immich backups.", source_text=source)
        self.assertTrue(any(r.startswith("ungrounded_number") for r in bad_stat["rejected_reasons"]), bad_stat)
        self.assertLessEqual(bad_stat["score"], 29)

        bad_drama = score_hook_candidate("Immich backups just destroyed cloud storage forever.", source_text=source)
        self.assertTrue(any(r.startswith("ungrounded_dramatic_claim") for r in bad_drama["rejected_reasons"]), bad_drama)
        self.assertLessEqual(bad_drama["score"], 29)

        # Even if caller provides only 1 weak line, engine synthesizes >=3 distinct grounded HOOK_TYPES.
        res = generate_and_select_hooks(
            ["In today's fast-paced world, let's talk about backups."],
            source_text=source,
            format_mode="short_9x16",
            topic="Immich backups",
        )
        valid_cands = [c for c in res["candidates"] if not c["rejected_reasons"]]
        distinct_types = {c["hook_type"] for c in valid_cands}
        self.assertGreaterEqual(len(distinct_types), 3, res)
        self.assertNotIn("fast-paced", res["selected_hook"].lower())
        self.assertIn("breakdown", res["candidates"][0])
        for key in ("relevance", "curiosity", "clarity", "visual_potential", "factual_accuracy", "pacing_fit"):
            self.assertIn(key, res["candidates"][0]["breakdown"])

        # select_best_hook alias matches generate_and_select_hooks
        res_alias = select_best_hook(
            [
                {"text": "Your Immich backup skips the database by default.", "hook_type": "contradiction"},
                {"text": "Why do restored Immich galleries lose every album?", "hook_type": "open_question"},
                {"text": "Running pg_dump with rsync keeps Immich recoverable.", "hook_type": "live_demo"},
            ],
            source_text=source,
            format_mode="long_16x9",
        )
        self.assertEqual(res_alias["format_mode"], "long_16x9")
        self.assertGreaterEqual(len({c["hook_type"] for c in res_alias["candidates"]}), 3)

        # Exact user override always wins verbatim.
        exact_res = generate_and_select_hooks(
            ["Hey guys, welcome back!"],
            source_text=source,
            instructions='Opening line: "Don\'t restore Immich without the database dump."',
        )
        self.assertTrue(exact_res["exact_override"])
        self.assertEqual(exact_res["selected_hook"], "Don't restore Immich without the database dump.")

    def test_longform_pacing_rewards_concrete_8_to_22_words(self) -> None:
        from worker.opening_hooks import score_hook_candidate

        src = "Local LLM runtimes cap context windows at 4096 tokens on 24 GiB GPUs unless you override the launch flag."
        lf_hook = (
            "Your local LLM silently cuts prompts at 4096 tokens on a 24 GiB GPU, "
            "and this single launch flag explains why."
        )
        lf_score = score_hook_candidate(lf_hook, source_text=src, format_mode="long_16x9")
        short_score = score_hook_candidate(lf_hook, source_text=src, format_mode="short_9x16")
        self.assertEqual(lf_score["breakdown"]["pacing_fit"], 10, lf_score)
        self.assertGreater(lf_score["breakdown"]["pacing_fit"], short_score["breakdown"]["pacing_fit"])

    def test_ai_script_writer_routes_through_opening_hooks(self) -> None:
        from engine.ai_script_writer import AIScriptWriter
        from worker.opening_hooks import is_weak_opening

        writer = AIScriptWriter(api_key="")
        out = writer.generate_script("In today's fast-paced world, let's talk about phone battery!")
        self.assertFalse(is_weak_opening(out["hook"]), out)
        self.assertGreaterEqual(len(out["hook_candidates"]), 3, out)
        self.assertIn("selected_hook_type", out)
        self.assertIn("hook_selection", out)

    def test_director_agent_hook_metadata_and_tts_preserved(self) -> None:
        fake_dotenv = types.ModuleType("dotenv")
        fake_dotenv.load_dotenv = lambda *a, **k: False
        fake_req = types.ModuleType("requests")
        with patch.dict(sys.modules, {"dotenv": fake_dotenv, "requests": fake_req}):
            import worker.director_agent as da

            self.assertIn("en-eight-en", da.normalize_text_for_tts("Self-host n8n for $0."))
            self.assertIn("zero dollars", da.normalize_text_for_tts("Cost drops to $0."))
            calls = []
            def flaky(t, o, v, r):
                calls.append(1)
                if len(calls) < 2:
                    raise RuntimeError("ws drop")
            da._run_edge_tts_with_retry("hi", Path("/tmp/x.mp3"), "v", "+0%", attempts=3, base_delay_sec=0.0, runner=flaky, sleep_fn=lambda s: None)
            self.assertEqual(len(calls), 2)

            candidate = da.ViralScriptOutput(
                title="Immich Backup Check",
                typed_hook_candidates=[
                    da.HookCandidate(text="Your Immich backup skipped the database.", hook_type="contradiction", reason="Direct gap"),
                    da.HookCandidate(text="Restore failed? Check your Immich database copy.", hook_type="problem_solution"),
                    da.HookCandidate(text="Why do Immich albums disappear after restore?", hook_type="open_question"),
                ],
                spoken_narration="Hey guys, welcome back. Back up both photos and the PostgreSQL database.",
                narration_beats=[
                    da.NarrationBeat(beat="hook", text="Hey guys, welcome back."),
                    da.NarrationBeat(beat="proof", text="Back up both photos and the PostgreSQL database."),
                ],
            )
            with patch.object(da, "fetch_recent_video_styles", return_value=[]), \
                 patch.object(da, "fetch_latest_channel_strategy", return_value=None), \
                 patch.object(da, "call_gemini_structured", return_value=candidate), \
                 patch.object(da, "load_skill_context", return_value=("skill", "[]", "{}")):
                res = da.pass1_generate_script(
                    None,
                    "Immich backups copy photos, but without the PostgreSQL database restore fails.",
                    "",
                    "",
                )
            self.assertNotIn("Hey guys", res.spoken_narration)
            self.assertIsNotNone(res.hook_selection)
            self.assertGreaterEqual(len(res.hook_selection["candidates"]), 3)
            self.assertIn("(", res.selected_hook_reason)


class ThumbnailAssetsRightsGateTests(unittest.TestCase):
    def test_license_gate_and_relevance_matching(self) -> None:
        from worker.thumbnail_assets import (
            is_commercial_allowed_license,
            is_person_relevant_to_story,
            should_feature_human,
        )

        # Commercial-friendly licenses allowed.
        for ok_lic, ok_url in (
            ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"),
            ("Public domain", ""),
            ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
            ("CC-BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/"),
            ("CC BY-SA 4.0", ""),
        ):
            self.assertTrue(is_commercial_allowed_license(ok_lic, ok_url), ok_lic)

        # NC, ND, missing, fair-use, and unknown rejected.
        for bad_lic, bad_url in (
            ("", ""),
            ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
            ("CC-BY-ND 3.0", "https://creativecommons.org/licenses/by-nd/3.0/"),
            ("CC BY-NC-SA 4.0", ""),
            ("Fair use", ""),
            ("Copyrighted", ""),
            ("GPLv2", ""),
        ):
            self.assertFalse(is_commercial_allowed_license(bad_lic, bad_url), bad_lic)

        # Jensen Huang matches NVIDIA story; unrelated public figure rejected.
        nv_src = "NVIDIA CEO Jensen Huang announced new Blackwell GPUs with higher memory bandwidth."
        nv_title = "NVIDIA Blackwell Launch Explained"
        self.assertTrue(is_person_relevant_to_story("Jensen Huang", nv_src, nv_title))
        self.assertFalse(is_person_relevant_to_story("Elon Musk", nv_src, nv_title))
        self.assertFalse(is_person_relevant_to_story("Jensen Huang", nv_src, "PostgreSQL Vacuum Internals"))
        info = should_feature_human(nv_src, nv_title)
        self.assertTrue(info["should_feature"])
        self.assertTrue(info["is_named_person"])
        self.assertEqual(info["subject_name"], "Jensen Huang")

    def test_wikimedia_rejects_nc_and_missing_license_accepts_cc_by(self) -> None:
        from worker.thumbnail_assets import search_wikimedia_person_portrait

        nv_src = "NVIDIA CEO Jensen Huang unveiled Blackwell architecture in San Jose."
        nv_title = "NVIDIA Blackwell Architecture"
        img_bytes = _make_jpeg_bytes((600, 750), (40, 120, 60))

        def mock_bad_json(url, **kw):
            return {
                "query": {
                    "pages": {
                        "1": {
                            "title": "File:Jensen Huang portrait NC.jpg",
                            "imageinfo": [{
                                "url": "https://upload.wikimedia.org/fake_nc.jpg",
                                "mime": "image/jpeg",
                                "width": 800,
                                "height": 1000,
                                "extmetadata": {
                                    "LicenseShortName": {"value": "CC BY-NC 4.0"},
                                    "ImageDescription": {"value": "Jensen Huang speaking"},
                                },
                            }],
                        },
                        "2": {
                            "title": "File:Jensen Huang portrait missing.jpg",
                            "imageinfo": [{
                                "url": "https://upload.wikimedia.org/fake_missing.jpg",
                                "mime": "image/jpeg",
                                "width": 800,
                                "height": 1000,
                                "extmetadata": {
                                    "ImageDescription": {"value": "Jensen Huang portrait"},
                                },
                            }],
                        },
                    }
                }
            }

        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(
                search_wikimedia_person_portrait(
                    "Jensen Huang", nv_src, nv_title, out_dir=Path(tmp),
                    http_get_json=mock_bad_json, http_get_bytes=lambda u, **kw: img_bytes,
                )
            )

            # Unrelated celebrity never even triggers network call.
            called = []
            self.assertIsNone(
                search_wikimedia_person_portrait(
                    "Tom Cruise", nv_src, nv_title, out_dir=Path(tmp),
                    http_get_json=lambda u, **kw: called.append(u) or {},
                    http_get_bytes=lambda u, **kw: img_bytes,
                )
            )
            self.assertEqual(called, [])

            def mock_good_json(url, **kw):
                return {
                    "query": {
                        "pages": {
                            "3": {
                                "title": "File:Jensen Huang Keynote Portrait.jpg",
                                "imageinfo": [{
                                    "url": "https://upload.wikimedia.org/fake_ok.jpg",
                                    "mime": "image/jpeg",
                                    "width": 900,
                                    "height": 1100,
                                    "extmetadata": {
                                        "LicenseShortName": {"value": "CC BY 2.0"},
                                        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/2.0/"},
                                        "Artist": {"value": "Tech Conference Photos"},
                                        "ImageDescription": {"value": "Portrait of Jensen Huang at keynote"},
                                    },
                                }],
                            }
                        }
                    }
                }

            res = search_wikimedia_person_portrait(
                "Jensen Huang", nv_src, nv_title, out_dir=Path(tmp),
                subject_role="CEO",
                http_get_json=mock_good_json, http_get_bytes=lambda u, **kw: img_bytes,
            )
            self.assertIsNotNone(res)
            self.assertEqual(res["source"], "wikimedia_commons")
            self.assertEqual(res["license"], "CC BY 2.0")
            self.assertEqual(res["subject_name"], "Jensen Huang")
            self.assertTrue(res["verified_rights"])
            self.assertIn("Tech Conference Photos", res["credit"])

    def test_approved_assets_manifest_and_pexels_and_illustration(self) -> None:
        from worker.thumbnail_assets import load_approved_local_asset, resolve_thumbnail_subject_asset

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            raw = _make_jpeg_bytes((640, 800), (180, 90, 40))
            portrait = tdir / "jensen.jpg"
            portrait.write_bytes(raw)
            sha = hashlib.sha256(raw).hexdigest()

            manifest = {
                "0": {
                    "approved": True,
                    "rights": "Official Press Kit",
                    "sha256": sha,
                    "credit": "NVIDIA Press Room",
                    "subject": "Jensen Huang",
                    "subject_role": "CEO",
                    "relevance_keywords": ["nvidia", "blackwell"],
                    "file": "jensen.jpg",
                }
            }
            (tdir / "approved-assets.json").write_text(json.dumps(manifest), encoding="utf-8")
            loaded = load_approved_local_asset(tdir, "NVIDIA Blackwell GPUs", "NVIDIA launch", out_dir=tdir / "out")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["source"], "approved_local")
            self.assertEqual(loaded["license"], "Official Press Kit")

            # Tampered sha256 rejected.
            manifest["0"]["sha256"] = "0" * 64
            (tdir / "approved-assets.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIsNone(load_approved_local_asset(tdir, "NVIDIA Blackwell GPUs", "NVIDIA launch"))

            # Unapproved rejected.
            manifest["0"]["sha256"] = sha
            manifest["0"]["approved"] = False
            (tdir / "approved-assets.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIsNone(load_approved_local_asset(tdir, "NVIDIA Blackwell GPUs", "NVIDIA launch"))

            # Pexels path with mocked env + HTTP.
            with patch.dict(os.environ, {"PEXELS_API_KEY": "test_key_placeholder"}):
                px = resolve_thumbnail_subject_asset(
                    source_text="A tired developer debugging a container outage at night.",
                    title="Fixing Container Outages",
                    out_dir=tdir / "px",
                    orientation="portrait",
                    http_get_json=lambda u, **kw: {
                        "photos": [{
                            "id": 99,
                            "width": 1000,
                            "height": 1500,
                            "photographer": "Jane Doe",
                            "url": "https://www.pexels.com/photo/99/",
                            "src": {"large2x": "https://images.pexels.com/99.jpg"},
                        }]
                    },
                    http_get_bytes=lambda u, **kw: raw,
                )
            self.assertEqual(px["source"], "pexels")
            self.assertEqual(px["license"], "Pexels License")
            self.assertIn("Jane Doe", px["credit"])

            # Synthetic editorial illustration fallback.
            def fake_gen(prompt, dest, aspect_ratio="1:1"):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(raw)
                return {"path": str(dest), "model": "mock-nano-banana"}

            ill = resolve_thumbnail_subject_asset(
                source_text="SQL query planner internals.",
                title="Query Planner",
                out_dir=tdir / "ill",
                allow_network=False,
                allow_image_gen=True,
                image_gen_fn=fake_gen,
            )
            self.assertEqual(ill["source"], "editorial_illustration")
            self.assertTrue(ill["illustration"])
            self.assertFalse(ill["is_human"])


class ShortsAndLongformThumbnailTests(unittest.TestCase):
    def test_no_hardcoded_fake_copy_in_thumbnail_modules(self) -> None:
        td_src = (ROOT / "worker" / "thumbnail_designer.py").read_text(encoding="utf-8")
        lf_src = (ROOT / "worker" / "longform_thumbnail.py").read_text(encoding="utf-8")
        for bad in ("$5,000/mo", "CLOUD TAX", "KILL", "and not one query needs a server"):
            self.assertNotIn(bad, td_src, f"Hardcoded copy leaked in thumbnail_designer.py: {bad!r}")
        for bad in ("$600 → $0", "REPLACED", "EXPOSED", "width:92%", "width:68%", "width:34%"):
            self.assertNotIn(bad, lf_src, f"Hardcoded copy/bars leaked in longform_thumbnail.py: {bad!r}")

    def test_shorts_3_distinct_candidates_and_lru_rotation(self) -> None:
        from worker.thumbnail_designer import (
            choose_cover_archetype,
            generate_shorts_cover_candidates,
        )

        # LRU rotation wraps to oldest used, NOT always eligible[0].
        recent_all = ["editorial_card_cover", "versus_clash_split", "swiss_magazine_minimal", "two_subject_comparison"]
        picked = choose_cover_archetype(recent_all, has_github_stars=False, has_captures=False, allow_image_gen=False)
        self.assertEqual(picked, "two_subject_comparison")

        with tempfile.TemporaryDirectory() as tmp:
            out_jpg = Path(tmp) / "poster.jpg"
            res = generate_shorts_cover_candidates(
                out_jpg=out_jpg,
                hook_title="Immich Database Backup Fix",
                badge_text="DEV WORKFLOW",
                brand_name="Immich",
                recent_archetypes=["editorial_card_cover"],
                allow_image_gen=False,
                script_text="Immich stores photo files separately from its PostgreSQL database.",
            )
            self.assertTrue(res["ok"])
            self.assertTrue(out_jpg.exists())
            self.assertLess(out_jpg.stat().st_size, 1_800_000)
            self.assertEqual(len(res["candidate_paths"]), 3)
            self.assertEqual(len(res["candidates_meta"]), 3)
            archs = [m["archetype"] for m in res["candidates_meta"]]
            self.assertEqual(len(set(archs)), 3, archs)
            self.assertNotEqual(res["cover_archetype"], "editorial_card_cover")
            paths = [Path(p) for p in res["candidate_paths"]]
            for p in paths:
                self.assertTrue(p.exists())
                with Image.open(p) as im:
                    self.assertEqual(im.size, (1080, 1920))
            # Verify visual distinction across all 3 pairs.
            self.assertGreater(_mean_pixel_diff(paths[0], paths[1]), 8.0)
            self.assertGreater(_mean_pixel_diff(paths[1], paths[2]), 8.0)
            self.assertGreater(_mean_pixel_diff(paths[0], paths[2]), 8.0)
            for m in res["candidates_meta"]:
                self.assertIn("score", m)
                self.assertIn("breakdown", m)
                self.assertIn("anti_repetition_penalty", m["breakdown"])

    def test_longform_3_distinct_candidates_and_history_filter(self) -> None:
        from worker.longform_thumbnail import (
            LONGFORM_COVER_ARCHETYPES,
            fetch_recent_longform_cover_archetypes,
            generate_longform_thumbnail_candidates,
        )

        self.assertGreaterEqual(len(LONGFORM_COVER_ARCHETYPES), 8)
        fake_sb = MagicMock()
        fake_sb.table.return_value.select.return_value.in_.return_value.order.return_value.limit.return_value.execute.return_value.data = [
            {"id": "j-short", "format_mode": "short_9x16", "storyboard_json": {"meta": {"format_mode": "short_9x16", "cover_archetype": "swiss_magazine_minimal"}}},
            {"id": "j-self", "format_mode": "long_16x9", "storyboard_json": {"meta": {"format_mode": "long_16x9", "cover_archetype": "technical_demo"}}},
            {"id": "j-prev", "format_mode": "long_16x9", "storyboard_json": {"meta": {"format_mode": "long_16x9", "cover_archetype": "documentary_evidence"}}},
        ]
        hist = fetch_recent_longform_cover_archetypes(fake_sb, exclude_job_id="j-self")
        self.assertEqual(hist, ["documentary_evidence"])

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            portrait = tdir / "portrait.jpg"
            portrait.write_bytes(_make_jpeg_bytes((600, 800), (90, 120, 170)))
            out_jpg = tdir / "thumbnail.jpg"
            res = generate_longform_thumbnail_candidates(
                out_path=out_jpg,
                storyboard={
                    "title": "PostgreSQL Vacuum Internals",
                    "hero_tool_name": "PostgreSQL",
                    "thumbnail_category": "DATABASE",
                    "chapters": [{"title": "Dead Tuples"}, {"title": "Freeze Horizon"}, {"title": "Autovacuum Tuning"}],
                },
                source_text="PostgreSQL keeps dead tuples until vacuum clears them safely.",
                recent_archetypes=["documentary_evidence"],
                human_asset={
                    "path": str(portrait),
                    "source": "approved_local",
                    "license": "Official Press Kit",
                    "credit": "Contributor",
                    "subject_name": "Core Maintainer",
                    "subject_role": "Maintainer",
                },
                allow_network=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual((res["width"], res["height"]), (1280, 720))
            self.assertEqual(len(res["candidate_paths"]), 3)
            archs = [m["archetype"] for m in res["candidates_meta"]]
            self.assertEqual(len(set(archs)), 3, archs)
            self.assertNotIn("documentary_evidence", archs)
            paths = [Path(p) for p in res["candidate_paths"]]
            for p in paths:
                self.assertTrue(p.exists())
                with Image.open(p) as im:
                    self.assertEqual(im.size, (1280, 720))
            self.assertGreater(_mean_pixel_diff(paths[0], paths[1]), 8.0)
            self.assertGreater(_mean_pixel_diff(paths[1], paths[2]), 8.0)
            self.assertGreater(_mean_pixel_diff(paths[0], paths[2]), 8.0)

    def test_render_pipeline_fixes_dead_context_mode_check(self) -> None:
        rp_src = (ROOT / "worker" / "render_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('is_context_mode = sb_dict.get("visual_world") == "context_mode"', rp_src)
        self.assertLess(
            rp_src.index("is_context_mode = "),
            rp_src.index("stage(sb_dict)"),
        )
        self.assertIn("cover_meta = generate_shorts_cover_with_meta(", rp_src)
        self.assertNotIn("if is_context_mode else generate_shorts_cover_with_meta(", rp_src)
        self.assertIn('sb_dict["meta"]["format_mode"] = "short_9x16"', rp_src)


if __name__ == "__main__":
    unittest.main()
