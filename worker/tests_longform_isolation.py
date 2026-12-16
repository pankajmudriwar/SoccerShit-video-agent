import glob
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))


class TestLongformIsolation(unittest.TestCase):
    def test_default_format_mode_is_short_9x16_and_uploader_preserves_shorts(self):
        from worker.youtube_uploader import build_youtube_upload_body

        short_job = {
            "id": "job-short-1",
            "publish_mode": "review_before_upload",
            "yt_title": "DuckDB in 45 Seconds",
            "yt_description": "Local SQL analytics.",
            "yt_tags": ["DuckDB"],
            "storyboard_json": {"meta": {"voice_preset": "fenrir_investigative"}},
        }
        body_short = build_youtube_upload_body(short_job)
        self.assertIn("#Shorts", body_short["snippet"]["description"])
        self.assertEqual(body_short["snippet"]["tags"], ["DuckDB"])

        long_job = {
            "id": "job-long-1",
            "publish_mode": "review_before_upload",
            "yt_title": "7 Open-Source AI Tools Replacing $600/Mo SaaS",
            "yt_description": "Full engineering breakdown.",
            "yt_tags": ["Open Source", "AI"],
            "storyboard_json": {
                "meta": {
                    "format_mode": "long_16x9",
                    "chapter_timestamps_text": "00:00 The $600 Trap\n01:15 Local Inference",
                }
            },
        }
        body_long = build_youtube_upload_body(long_job)
        self.assertNotIn("#shorts", body_long["snippet"]["description"].lower())
        self.assertIn("00:00 The $600 Trap", body_long["snippet"]["description"])
        self.assertIn("01:15 Local Inference", body_long["snippet"]["description"])

    def test_main_routes_default_job_to_shorts_not_longform(self):
        import worker.main as wmain

        fake_sb = MagicMock()
        fake_sb.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data = {
            "id": "job-default-short",
            "status": "queued",
            "source_type": "text",
            "raw_text": "DuckDB short",
            "storyboard_json": {"meta": {}},
        }
        with patch.object(wmain, "get_supabase_admin", return_value=fake_sb), \
             patch("worker.config.get_genai_client", return_value=MagicMock()), \
             patch("worker.main.save_github_run_id"), \
             patch("worker.main.is_job_cancelled", return_value=True), \
             patch("worker.main.process_longform_render_job") as m_lf:
            wmain.process_render_job("job-default-short")
        m_lf.assert_not_called()

    def test_longform_director_generates_6_to_8_chapters_and_00_timestamps(self):
        from worker.longform_director import direct_longform_storyboard

        with patch("worker.longform_director.call_with_fallback", side_effect=RuntimeError("offline")):
            sb = direct_longform_storyboard(
                genai_client=None,
                source_text="7 Open-Source AI Tools Replacing Paid SaaS",
            )
        self.assertEqual(sb["format_mode"], "long_16x9")
        chapters = sb["chapters"]
        self.assertGreaterEqual(len(chapters), 6)
        self.assertLessEqual(len(chapters), 8)
        beat_types = {b["beat_type"] for ch in chapters for b in ch["beats"]}
        self.assertTrue({"if_diagram", "code_walkthrough", "evidence_capture", "chapter_card"}.issubset(beat_types))
        ts_lines = sb["chapter_timestamps_text"].splitlines()
        self.assertTrue(ts_lines[0].startswith("00:00 "))
        self.assertEqual(len(ts_lines), len(chapters))

    def test_longform_thumbnail_renders_1280x720_cleanly(self):
        from worker.longform_thumbnail import generate_longform_thumbnail

        with tempfile.TemporaryDirectory() as tmp:
            out_png = Path(tmp) / "thumb_16x9.png"
            res = generate_longform_thumbnail(
                out_png,
                {
                    "title": "7 Open-Source AI Tools",
                    "hero_tool_name": "Local Stack",
                    "thumbnail_metric": "$600 → $0",
                    "thumbnail_circled_word": "REPLACED",
                    "thumbnail_category": "ARCHITECTURE",
                },
            )
            self.assertTrue(res["ok"])
            with Image.open(out_png) as im:
                self.assertEqual(im.size, (1280, 720))

    def test_workflows_zero_schedule_and_longform_isolated(self):
        wf_files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
        self.assertGreaterEqual(len(wf_files), 5)
        for wf in wf_files:
            parsed = yaml.safe_load(Path(wf).read_text(encoding="utf-8"))
            on_block = parsed.get("on") or parsed.get(True) or {}
            self.assertNotIn("schedule", on_block, f"schedule found in {wf}")

        lf_wf = yaml.safe_load((ROOT / ".github" / "workflows" / "render-longform.yml").read_text(encoding="utf-8"))
        lf_on = lf_wf.get("on") or lf_wf.get(True) or {}
        self.assertEqual(set(lf_on["repository_dispatch"]["types"]), {"render_longform", "scout_longform_trends"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
