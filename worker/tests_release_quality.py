"""Offline regressions for recommendation, scene planning and final delivery."""
import tempfile
import unittest
from pathlib import Path

from worker.audience import audience_profile, ranked_candidates
from worker.delivery import eligible_for_auto_upload, verify_export
from worker.qa_gate import evaluate_storyboard_semantics
from worker.scene_artist import segment_narration_into_beats


class ReleaseQuality(unittest.TestCase):
    def test_unrelated_hits_and_low_samples_do_not_drive_ranking(self):
        rows = [dict(title=t, duration_sec=d, engaged_views=n, avg_view_percentage=95)
                for t, d, n in [("AI tools for real estate", 50, 20000),
                                ("Debug SQL", 400, 200), ("Install Docker", 52, 5),
                                ("Protect SSH keys", 45, 100)]]
        self.assertEqual(audience_profile(rows), {"Security": 75.0})

    def test_require_related_evidence_and_match_short_technical_names(self):
        url = "https://example.org/story"
        ideas = [dict(topic_title=t, source_urls=[u], reach_score=100)
                 for t, u in [("SSH for real estate agents", url), ("Fix Docker", url),
                              ("Fix SSH", url + "/invented"), ("Protect SSH keys", url)]]
        ranked = list(ranked_candidates(ideas, [{"url": url, "title": "SSH update"}], {}))
        self.assertEqual([x[3] for x in ranked], ideas[-1:])

    def test_full_narration_survives_packing_and_last_cut(self):
        words = [dict(word=f"token{i}", start=i*.35, end=i*.35+.31) for i in range(174)]
        beats = segment_narration_into_beats({"words": words}, 4, 6.2)
        self.assertGreaterEqual(len(beats), 10)
        self.assertEqual(" ".join(b["text"] for b in beats), " ".join(w["word"] for w in words))
        for b in beats:
            self.assertTrue(b["text"].strip())
            c = b["cues"]
            self.assertTrue(b["start"] <= c["c1"] < c["c2"] < c["c3"] < c["c4"] < b["end"])

    def test_failed_semantics_block_approval(self):
        for scene in [{"html_content": "<p>fetchup.com</p>"},
                      {"spoken_text": "", "start_sec": 0, "end_sec": 4}]:
            self.assertFalse(evaluate_storyboard_semantics({"scenes": [scene]})["passed"])

    def test_missing_or_failed_report_blocks_auto_upload(self):
        report = dict(passed=True, visual_passed=True, sha256="a"*64, score=92)
        self.assertTrue(eligible_for_auto_upload(report, 92))
        for patch in [dict(passed=False), dict(visual_passed=False), dict(sha256=""), dict(score=91),
                      dict(tts_engine="edge-tts:fallback")]:
            self.assertFalse(eligible_for_auto_upload({**report, **patch}, 92))
        self.assertFalse(eligible_for_auto_upload({}, 88))

    def test_export_guard_uses_final_bytes_and_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "render.mp4"
            p.write_bytes(b"original")
            digest = verify_export(p)
            p.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                verify_export(p, expected_sha256=digest)
            for size in (0, 45_000_001, 50_000_000):
                with p.open("wb") as fp:
                    fp.truncate(size)
                with self.assertRaises(ValueError):
                    verify_export(p, limit=100_000_000)

    def test_security_stories_and_available_documentation(self):
        from unittest.mock import patch, Mock
        from worker.audience import topic, GUIDES, evergreen_candidates
        self.assertEqual(topic("Redis Hijacked: The GitHub Breach"), "Security")
        self.assertEqual(topic("0security: Open Source Security Agents"), "Security")
        with patch("requests.get", side_effect=lambda url, **kw: Mock(
                url=url, ok=url == GUIDES[0][1], text="git bisect")):
            candidates = list(evergreen_candidates())
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["source_urls"], [GUIDES[0][1]])

    def test_command_flags_survive_alignment_and_repair(self):
        from worker.audio_sync import _tokenize_canonical_script
        from engine.scene_repair import repair_scene
        command = "kubectl logs api-pod -c worker --previous"
        self.assertEqual(_tokenize_canonical_script(command), command.split())
        scene = dict(scene_id="scene1", spoken_text=command, start_sec=0, end_sec=5,
                     headline="Find the logs")
        repair_scene(scene, [{"w": word, "t": i*.5} for i, word in enumerate(command.split())])
        self.assertIn('nowrap">--previous</span>', scene["html_content"])
        self.assertIn('nowrap">-c</span>', scene["html_content"])
        self.assertIn("Find the logs", scene["html_content"])
