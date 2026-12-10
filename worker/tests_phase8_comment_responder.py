"""
Phase 8 verification suite (`worker/tests_phase8_comment_responder.py`):
1. Duplicate prevention (`comment_id` uniqueness) and skipping comments already answered by `own_channel_id`.
2. Randomized human delay lands strictly inside [20, 95] minutes and never replies immediately.
3. Multilingual grounded reply generation passes `resource_knowledge` context, rejects spam/troll comments,
   and strips raw `https://` spam blasts while preserving exact tool names/domains.
4. Daily Pacific-Time quota guardrail stops at MAX_COMMENT_REPLIES_PER_DAY and halts cleanly on HTTP 403 quotaExceeded
   without losing scheduled rows.
"""
import os
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.comment_responder import (
    CommentReplyPlan,
    compute_scheduled_reply_at,
    dispatch_due_replies,
    generate_multilingual_reply,
    poll_and_queue_comments,
)


class _FakeTableQuery:
    def __init__(self, rows, table_name):
        self._rows = rows
        self._table_name = table_name
        self._filters = []
        self._op = "select"
        self._payload = None
        self._limit = None

    def select(self, *args, **kwargs):
        self._op = "select"
        return self

    def insert(self, payload):
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload):
        self._op = "update"
        self._payload = payload
        return self

    def eq(self, col, val):
        self._filters.append(("eq", col, val))
        return self

    @property
    def not_(self):
        return self

    def is_(self, *args, **kwargs):
        return self

    def gte(self, col, val):
        self._filters.append(("gte", col, val))
        return self

    def lt(self, col, val):
        self._filters.append(("lt", col, val))
        return self

    def lte(self, col, val):
        self._filters.append(("lte", col, val))
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, n):
        self._limit = n
        return self

    def _matches(self, r):
        for kind, col, val in self._filters:
            rv = r.get(col)
            if kind == "eq" and rv != val:
                return False
            if kind == "gte" and (rv is None or rv < val):
                return False
            if kind == "lt" and (rv is None or rv >= val):
                return False
            if kind == "lte" and (rv is None or rv > val):
                return False
        return True

    def execute(self):
        res = MagicMock()
        if self._op == "insert":
            row = dict(self._payload)
            row.setdefault("id", f"row-{len(self._rows) + 1}")
            self._rows.append(row)
            res.data = [row]
            return res
        if self._op == "update":
            updated = []
            for r in self._rows:
                if self._matches(r):
                    r.update(self._payload)
                    updated.append(r)
            res.data = updated
            return res
        matched = [r for r in self._rows if self._matches(r)]
        if self._limit is not None:
            matched = matched[: self._limit]
        res.data = matched
        return res


class _FakeSupabase:
    def __init__(self, jobs=None, insights=None, comment_replies=None):
        self.tables = {
            "video_jobs": list(jobs or []),
            "yt_video_insights": list(insights or []),
            "yt_comment_replies": list(comment_replies or []),
        }

    def table(self, name):
        return _FakeTableQuery(self.tables.setdefault(name, []), name)


class TestPhase8CommentResponder(unittest.TestCase):
    def test_randomized_human_delay_bounds(self):
        pub = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
        now = datetime(2026, 12, 10, 12, 2, 0, tzinfo=timezone.utc)
        rng = random.Random(42)
        for _ in range(30):
            sched = compute_scheduled_reply_at(pub, now_utc=now, min_minutes=20, max_minutes=95, rng=rng)
            delta_pub_min = (sched - pub).total_seconds() / 60.0
            delta_now_min = (sched - now).total_seconds() / 60.0
            self.assertGreaterEqual(delta_pub_min, 20.0)
            self.assertLessEqual(delta_pub_min, 95.0)
            self.assertGreaterEqual(delta_now_min, 5.0)

    def test_duplicate_prevention_and_manual_reply_skip(self):
        now = datetime(2026, 12, 10, 15, 0, 0, tzinfo=timezone.utc)
        pub_recent = (now - timedelta(minutes=10)).isoformat()
        sb = _FakeSupabase(
            jobs=[{
                "id": "job-1",
                "youtube_video_id": "vid_abc",
                "yt_title": "Free RustDesk Remote Tool",
                "yt_description": "Self-host remote desktop",
                "storyboard_json": {
                    "meta": {
                        "resource_bundle": {
                            "title": "Free RustDesk",
                            "items": [{"name": "RustDesk", "official_domain": "rustdesk.com", "github_repo": "rustdesk/rustdesk"}],
                            "resource_knowledge": {
                                "video_summary": "Shows RustDesk as a free open-source TeamViewer alternative.",
                                "items": [{"name": "RustDesk", "official_domain": "rustdesk.com", "github_repo": "rustdesk/rustdesk"}],
                                "common_qa": [],
                            },
                        }
                    }
                },
            }],
            comment_replies=[{"comment_id": "c_dup", "video_id": "vid_abc", "status": "replied"}],
        )

        mock_yt = MagicMock()
        mock_yt.commentThreads.return_value.list.return_value.execute.return_value = {
            "items": [
                # Duplicate comment -> must be ignored
                {"snippet": {"topLevelComment": {"id": "c_dup", "snippet": {"authorChannelId": {"value": "u1"}, "publishedAt": pub_recent, "textOriginal": "link?"}}}, "replies": {"comments": []}},
                # Own comment -> must be ignored
                {"snippet": {"topLevelComment": {"id": "c_own", "snippet": {"authorChannelId": {"value": "OWN_CH"}, "publishedAt": pub_recent, "textOriginal": "Links in bio!"}}}, "replies": {"comments": []}},
                # Already manually answered by creator -> skipped_manual
                {
                    "snippet": {"topLevelComment": {"id": "c_manual", "snippet": {"authorChannelId": {"value": "u2"}, "authorDisplayName": "Asha", "publishedAt": pub_recent, "textOriginal": "Name?"}}},
                    "replies": {"comments": [{"snippet": {"authorChannelId": {"value": "OWN_CH"}}}]},
                },
                # Fresh Hindi comment -> scheduled
                {"snippet": {"topLevelComment": {"id": "c_new", "snippet": {"authorChannelId": {"value": "u3"}, "authorDisplayName": "Rahul", "publishedAt": pub_recent, "textOriginal": "Bhai link kaha milega?"}}}, "replies": {"comments": []}},
            ]
        }

        fake_plan = CommentReplyPlan(
            is_spam_or_troll=False,
            detected_language="Hinglish",
            english_translation="Bro where will I get the link?",
            asks_for_link_or_resource=True,
            reply_text="Bhai tool ka naam RustDesk hai (github.com/rustdesk/rustdesk), clickable link channel bio mein hai!",
            reply_english_gloss="Bro the tool is RustDesk, clickable link is in the channel bio!",
        )
        with patch("worker.comment_responder.call_with_fallback", return_value=fake_plan):
            summary = poll_and_queue_comments(sb, mock_yt, own_channel_id="OWN_CH", now_utc=now)

        self.assertEqual(summary["queued"], 1)
        self.assertEqual(summary["skipped_manual"], 1)
        statuses = {r["comment_id"]: r["status"] for r in sb.tables["yt_comment_replies"]}
        self.assertEqual(statuses["c_manual"], "skipped_manual")
        self.assertEqual(statuses["c_new"], "scheduled")
        self.assertNotIn("c_own", statuses)

    def test_grounded_reply_strips_https_and_rejects_spam(self):
        vctx = {
            "title": "Free RustDesk",
            "description": "Open source remote desktop",
            "resource_knowledge": {
                "video_summary": "RustDesk replaces TeamViewer for free.",
                "items": [{"name": "RustDesk", "official_domain": "rustdesk.com", "github_repo": "rustdesk/rustdesk"}],
            },
        }
        with patch(
            "worker.comment_responder.call_with_fallback",
            return_value=CommentReplyPlan(
                is_spam_or_troll=False,
                detected_language="Spanish",
                english_translation="Where can I download it?",
                asks_for_link_or_resource=True,
                reply_text="Se llama RustDesk en https://rustdesk.com, y todos los enlaces están en la bio del canal!",
                reply_english_gloss="It is called RustDesk at rustdesk.com, and all links are in the channel bio!",
            ),
        ) as mock_llm:
            plan = generate_multilingual_reply(vctx, "¿Dónde lo descargo?", author_name="Carlos")
        self.assertFalse(plan.is_spam_or_troll)
        self.assertNotIn("https://", plan.reply_text)
        self.assertIn("rustdesk.com", plan.reply_text)
        self.assertIn("resource_knowledge", mock_llm.call_args.kwargs["user_input"])

        with patch(
            "worker.comment_responder.call_with_fallback",
            return_value=CommentReplyPlan(
                is_spam_or_troll=True,
                skip_reason="crypto_whatsapp_scam",
                detected_language="English",
                english_translation="DM me on WhatsApp for crypto profits",
                reply_text="Ignore this",
            ),
        ):
            spam_plan = generate_multilingual_reply(vctx, "DM me on WhatsApp +12345 for crypto profits")
        self.assertTrue(spam_plan.is_spam_or_troll)
        self.assertEqual(spam_plan.reply_text, "")

    def test_pt_daily_quota_guardrail_and_403_quota_exceeded_halt(self):
        now = datetime(2026, 12, 10, 18, 0, 0, tzinfo=timezone.utc)
        due_time = (now - timedelta(minutes=5)).isoformat()

        # 1. PT daily cap reached -> 0 dispatched
        sb_capped = _FakeSupabase(
            comment_replies=[
                {"comment_id": "sent_1", "status": "replied", "replied_at": now.isoformat()},
                {"comment_id": "due_1", "status": "scheduled", "scheduled_reply_at": due_time, "reply_text": "Try RustDesk!"},
            ]
        )
        with patch.dict(os.environ, {"MAX_COMMENT_REPLIES_PER_DAY": "1"}):
            res_cap = dispatch_due_replies(sb_capped, MagicMock(), own_channel_id="OWN", now_utc=now, sleep_fn=lambda _: None)
        self.assertTrue(res_cap["quota_halted"])
        self.assertEqual(res_cap["replied"], 0)
        self.assertEqual(sb_capped.tables["yt_comment_replies"][1]["status"], "scheduled")

        # 2. HTTP 403 quotaExceeded halts cleanly without marking scheduled row failed
        sb_403 = _FakeSupabase(
            comment_replies=[
                {"comment_id": "due_2", "status": "scheduled", "scheduled_reply_at": due_time, "reply_text": "Try RustDesk!"},
            ]
        )
        yt_403 = MagicMock()
        yt_403.comments.return_value.list.return_value.execute.return_value = {"items": []}
        err_403 = RuntimeError("403 quotaExceeded")
        err_403.status_code = 403  # type: ignore[attr-defined]
        yt_403.comments.return_value.insert.return_value.execute.side_effect = err_403

        with patch.dict(os.environ, {"MAX_COMMENT_REPLIES_PER_DAY": "50"}):
            res_403 = dispatch_due_replies(sb_403, yt_403, own_channel_id="OWN", now_utc=now, sleep_fn=lambda _: None)
        self.assertTrue(res_403["quota_halted"])
        self.assertEqual(sb_403.tables["yt_comment_replies"][0]["status"], "scheduled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
