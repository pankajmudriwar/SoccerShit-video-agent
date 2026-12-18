"""
Zero-Repetition Topic Deduplication Engine verification suite (`worker/tests_topic_dedup.py`).
Tests:
1. Exact duplicate title detection
2. Rephrased listicle title duplicate detection
3. Same primary hero entity rejection (Exa, Nano Banana)
4. Listicle tool overlap rejection (>= 2 overlapping tools)
5. Genuine novel topic passes (is_duplicate == False)
6. monetization_agent skips duplicate suggested idea & picks next unique idea
7. trend_strategist backfill retry triggers when initial candidates have duplicates and outputs 5 unique pitches
"""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.monetization_agent import run_autopilot_cycle
from worker.topic_dedup import (
    add_candidate_to_ledger,
    check_topic_uniqueness,
    extract_hero_entities,
    extract_meaningful_tokens,
    normalize_title_text,
)
from worker.trend_strategist import BackfillIdeasOutput, StrategyIdeaOutput, select_unique_pitches_with_backfill


def _make_ledger(titles_with_tools):
    ledger = {"items": [], "covered_entities": [], "live_yt_synced": True, "published_count": len(titles_with_tools)}
    for title, tools in titles_with_tools:
        add_candidate_to_ledger(ledger, {"topic_title": title, "tools": tools})
        ledger["items"][-1]["source"] = "yt_video_insights"
    return ledger


def _idea(title: str, score: int = 90) -> StrategyIdeaOutput:
    return StrategyIdeaOutput(
        topic_title=title,
        angle_brief=f"{title} walkthrough.",
        why_now=f"{title} breakout.",
        source_urls=["https://github.com/trending"],
        recommended_style="swiss_studio",
        hook_options=[f"Why {title}", f"Inside {title}", f"Try {title}"],
        reach_score=score,
    )


class TestTopicDedupEngine(unittest.TestCase):
    def test_exact_duplicate_title(self):
        ledger = _make_ledger([("OpenAI Dot Changes Everything", [])])
        res = check_topic_uniqueness("OpenAI Dot Changes Everything!", ledger)
        self.assertTrue(res["is_duplicate"])
        self.assertEqual(res["reason"], "exact_normalized_title_match")

    def test_rephrased_listicle_title_duplicate(self):
        ledger = _make_ledger([("5 Free GitHub Tools That Replace Paid Software", [])])
        res = check_topic_uniqueness("Stop Paying: 5 Open-Source GitHub Alternatives", ledger)
        self.assertTrue(res["is_duplicate"], f"Expected duplicate for rephrased listicle: {res}")

    def test_same_primary_hero_entity_rejected(self):
        ledger = _make_ledger([
            ("Google's Worst Nightmare Raised $500M: Exa", ["exa"]),
            ("Google Nano Banana Runs Locally", ["nano banana"]),
        ])
        r1 = check_topic_uniqueness("Why Exa Search Beats Google For AI", ledger)
        self.assertTrue(r1["is_duplicate"], f"Exa collision missed: {r1}")
        self.assertIn("exa", r1["reason"])

        r2 = check_topic_uniqueness("Nano Banana Offline Image Model", ledger)
        self.assertTrue(r2["is_duplicate"], f"Nano Banana collision missed: {r2}")
        self.assertIn("nano banana", r2["reason"])

    def test_listicle_tool_overlap_rejected(self):
        ledger = _make_ledger([
            ("Self-Host n8n Forever", ["n8n"]),
            ("Local Ollama Setup Guide", ["ollama"]),
        ])
        res = check_topic_uniqueness(
            {
                "topic_title": "4 Underground Dev Stacks To Try",
                "angle_brief": "Featuring n8n, Ollama, Coolify, and PocketBase.",
                "tools": ["n8n", "ollama", "coolify", "pocketbase"],
            },
            ledger,
        )
        self.assertTrue(res["is_duplicate"], f"Listicle tool overlap missed: {res}")

    def test_genuine_novel_topic_passes(self):
        ledger = _make_ledger([
            ("Google's Worst Nightmare Raised $500M: Exa", ["exa"]),
            ("Open-Source n8n Automates Everything", ["n8n"]),
        ])
        res = check_topic_uniqueness("Why Stripe Just Acquired Lemon Squeezy For Creators", ledger)
        self.assertFalse(res["is_duplicate"], f"Novel topic falsely flagged: {res}")

    def test_autopilot_skips_duplicate_and_selects_next_unique(self):
        now_fixed = datetime(2026, 12, 9, 14, 0, 0, tzinfo=timezone.utc)
        old_mode = os.environ.get("AUTOPILOT_MODE")
        os.environ["AUTOPILOT_MODE"] = "draft_only"
        try:
            mock_sb = MagicMock()
            # 1. No active jobs
            mock_sb.table.return_value.select.return_value.in_.return_value.limit.return_value.execute.return_value = MagicMock(data=[])
            # 2. Interval elapsed (last job 8h ago)
            old_iso = (now_fixed - timedelta(hours=8)).isoformat()
            mock_sb.table.return_value.select.return_value.order.return_value.limit.return_value.execute.return_value = MagicMock(
                data=[{"id": "old-1", "created_at": old_iso, "yt_title": "Why Exa Search Beats Google"}]
            )
            # 3. Suggested ideas: #1 is duplicate (Exa), #2 is unique (Coolify)
            dup_idea = {
                "strategy_run_id": "latest", "source_urls": ["https://github.com/example/repo"],
                "id": "idea-dup",
                "topic_title": "Google's Worst Nightmare Raised $500M: Exa",
                "angle_brief": "Exa neural search engine.",
                "why_now": "Trending",
                "hook_options": ["Exa hook"],
                "recommended_style": "swiss_studio",
                "reach_score": 96,
            }
            uniq_idea = {
                "strategy_run_id": "latest", "source_urls": ["https://github.com/example/repo"],
                "id": "idea-uniq",
                "topic_title": "Coolify Replaces Heroku On Any $5 VPS",
                "angle_brief": "Deploy Docker apps without Vercel bills.",
                "why_now": "Self-hosting wave",
                "hook_options": ["Stop paying Vercel"],
                "recommended_style": "swiss_studio",
                "reach_score": 91,
            }
            mock_sb.table.return_value.select.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = MagicMock(data={"id": "latest", "channel_metrics": {"topic_affinity": {}}})
            mock_sb.table.return_value.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = MagicMock(
                data=[dup_idea, uniq_idea]
            )
            mock_sb.table.return_value.insert.return_value.execute.return_value = MagicMock(
                data=[{"id": "new-job-99"}]
            )

            ledger = _make_ledger([("Why Exa Search Beats Google", ["exa"])])
            with patch("worker.topic_dedup.build_covered_ledger", return_value=ledger), patch("requests.post"), patch.dict(os.environ, {"GITHUB_TOKEN": "test"}):
                out = run_autopilot_cycle(sb=mock_sb, now_utc=now_fixed)

            self.assertEqual(out["action"], "dispatched")
            self.assertEqual(out["idea_id"], "idea-uniq")
            self.assertEqual(out["job_id"], "new-job-99")
        finally:
            if old_mode is None:
                os.environ.pop("AUTOPILOT_MODE", None)
            else:
                os.environ["AUTOPILOT_MODE"] = old_mode

    def test_backfill_retry_triggers_and_returns_5_unique_pitches(self):
        ledger = _make_ledger([
            ("Why Exa Search Beats Google", ["exa"]),
            ("Open-Source n8n Automates Everything", ["n8n"]),
        ])
        initial_candidates = [
            _idea("Google's Worst Nightmare: Exa", 95),       # duplicate
            _idea("n8n Replaces Zapier Forever", 94),         # duplicate
            _idea("Coolify Self-Hosts Docker Apps", 92),      # unique #1
            _idea("Coolify Replaces Vercel Bills", 91),       # intra-batch duplicate (coolify)
            _idea("Hoppscotch Replaces Postman Free", 89),    # unique #2
        ]
        backfill_res = BackfillIdeasOutput(ideas=[
            _idea("Vaultwarden Self-Hosted Password Manager", 90),  # unique #3
            _idea("Penpot Vector Design Tool For UI Teams", 88),    # unique #4
            _idea("LocalSend AirDrops Across Any OS", 87),          # unique #5
        ])
        mock_client = MagicMock()
        with patch("worker.trend_strategist.call_gemini_structured", return_value=backfill_res) as mock_call:
            accepted, filtered = select_unique_pitches_with_backfill(
                candidates=initial_candidates,
                ledger=ledger,
                genai_client=mock_client,
                context_prompt="Test context",
                target_count=5,
            )
        mock_call.assert_called_once()
        self.assertEqual(len(accepted), 5)
        self.assertGreaterEqual(filtered, 3)
        titles = [a.topic_title for a in accepted]
        self.assertIn("Coolify Self-Hosts Docker Apps", titles)
        self.assertIn("LocalSend AirDrops Across Any OS", titles)


if __name__ == "__main__":
    unittest.main(verbosity=2)
