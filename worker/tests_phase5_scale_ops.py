"""
Phase 5 verification suite:
1. HFMotion.blurReveal in engine/motion_lib.js caps blur <= 6px and sets filter: "none" on completion.
2. build_youtube_upload_body sets privacyStatus="private" + publishAt for future scheduled_publish_at,
   and privacyStatus="public" when publishing immediately.
3. maybe_auto_draft_top_pitch respects AUTO_DRAFT_TOP_PITCH="false", skips reach_score < 88,
   and skips when an active/recent auto-draft job exists.
4. extract_cover_poster produces a valid 1080x1920 JPEG from a synthetic MP4.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.render_pipeline import extract_cover_poster
from worker.trend_strategist import maybe_auto_draft_top_pitch
from worker.youtube_uploader import build_youtube_upload_body


class TestPhase5ScaleOps(unittest.TestCase):
    def test_blur_reveal_capped_at_6px_and_clears_filter(self):
        js_src = (ROOT_DIR / "engine" / "motion_lib.js").read_text(encoding="utf-8")
        self.assertIn("Math.min(6,", js_src)
        self.assertIn('filter: "none"', js_src)
        self.assertIn('clearProps: "willChange"', js_src)

    def test_youtube_upload_body_scheduled_vs_immediate(self):
        future_iso = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sched_job = {
            "id": "job-sched-1",
            "yt_title": "Scheduled Short",
            "yt_description": "Test description",
            "yt_tags": ["AI", "Shorts"],
            "storyboard_json": {"meta": {"scheduled_publish_at": future_iso}},
        }
        body_sched = build_youtube_upload_body(sched_job)
        self.assertEqual(body_sched["status"]["privacyStatus"], "private")
        self.assertEqual(body_sched["status"]["publishAt"], future_iso)

        immed_job = {
            "id": "job-immed-1",
            "yt_title": "Immediate Short",
            "yt_description": "Test description",
            "yt_tags": ["AI", "Shorts"],
            "storyboard_json": {"meta": {}},
        }
        body_immed = build_youtube_upload_body(immed_job)
        self.assertEqual(body_immed["status"]["privacyStatus"], "public")
        self.assertNotIn("publishAt", body_immed["status"])

    def test_auto_draft_gates(self):
        mock_sb = MagicMock()
        old_flag = os.environ.get("AUTO_DRAFT_TOP_PITCH")
        try:
            # 1. Default false -> returns None immediately
            os.environ["AUTO_DRAFT_TOP_PITCH"] = "false"
            self.assertIsNone(maybe_auto_draft_top_pitch(mock_sb, [{"reach_score": 95, "topic_title": "Test"}]))

            # 2. Below reach_score=88 -> returns None
            os.environ["AUTO_DRAFT_TOP_PITCH"] = "true"
            self.assertIsNone(maybe_auto_draft_top_pitch(mock_sb, [{"reach_score": 84, "topic_title": "Low"}]))

            # 3. Active job in flight -> returns None without inserting
            active_exec = MagicMock()
            active_exec.data = [{"id": "active-1", "status": "rendering"}]
            mock_sb.table.return_value.select.return_value.not_.in_.return_value.limit.return_value.execute.return_value = active_exec
            self.assertIsNone(maybe_auto_draft_top_pitch(mock_sb, [{"reach_score": 92, "topic_title": "Hot"}]))
            mock_sb.table.return_value.insert.assert_not_called()
        finally:
            if old_flag is None:
                os.environ.pop("AUTO_DRAFT_TOP_PITCH", None)
            else:
                os.environ["AUTO_DRAFT_TOP_PITCH"] = old_flag

    def test_extract_cover_poster_1080x1920(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            mp4_path = tmp_dir / "sample.mp4"
            poster_jpg = tmp_dir / "poster.jpg"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=540x960:rate=15:duration=1.5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(mp4_path),
                ],
                check=True,
                capture_output=True,
            )
            ok = extract_cover_poster(mp4_path, poster_jpg, timestamp_sec=0.25)
            self.assertTrue(ok)
            self.assertTrue(poster_jpg.exists())
            with Image.open(poster_jpg) as im:
                self.assertEqual(im.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main(verbosity=2)
