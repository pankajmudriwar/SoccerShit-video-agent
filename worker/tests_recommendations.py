import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from worker.audience import discovery_queries, performance, ranked_candidates
from worker.trend_strategist import fetch_youtube_breakout_shorts


class Recommendations(unittest.TestCase):
    def test_different_problems_on_same_platform_are_distinct(self):
        from worker.topic_dedup import add_candidate_to_ledger, check_topic_uniqueness
        ledger = {"items": [], "covered_entities": []}
        original = "Find the cause of missing logs on Linux"
        add_candidate_to_ledger(ledger, {"topic_title": original})
        self.assertFalse(check_topic_uniqueness("Find a slow SQL query on Linux", ledger)["is_duplicate"])
        self.assertTrue(check_topic_uniqueness(original, ledger)["is_duplicate"])

    def test_history_filters_and_shrinks(self):
        def row(title, n, duration=40, pct=50):
            return dict(title=title, duration_sec=duration, views=n, engaged_views=n,
                        avg_view_percentage=pct, estimated_minutes_watched=n)
        rows = [row("Free SaaS alternative", 600), row("Linux tools", 60), row("Debug Docker", 30),
                row("OpenStack", 20, 400), row("AI tools for real estate", 5000),
                row("Git tutorials", 9), row("GitHub news", 100, pct=0)]
        profile = performance(rows)
        self.assertEqual(profile["measured"], 3)
        self.assertTrue(0 < profile["signals"]["cost savings"]["lift"] < 1)
        self.assertEqual(performance(rows, True)["measured"], 1)
        self.assertFalse(performance(rows[:3], True)["signals"])
        self.assertNotEqual(discovery_queries(profile, 0), discovery_queries(profile, 1))

    def test_demand_is_specific_and_outranks_model_guess(self):
        url = "https://docs.example.org/reference"
        item = dict(topic_title="Fix Docker cache misses", source_urls=[url], reach_score=1)
        doc = dict(url=url, title="Docker cache")
        def score(title, model):
            demand = dict(title=title, views_per_day=20000)
            return next(ranked_candidates([dict(item, reach_score=model)], [doc, demand], {}))[1]
        self.assertGreater(score("Docker cache explained", 1), score("Free Linux tools", 100))
        self.assertFalse(list(ranked_candidates([item], [dict(url=url, title="Linux tools")], {})))

    @patch("worker.trend_strategist.get_oauth_credentials")
    @patch("googleapiclient.discovery.build")
    def test_search_duration_and_velocity(self, build, creds):
        yt = build.return_value
        yt.search.return_value.list.return_value.execute.return_value = {"items": [{"id": {"videoId": "v"}}]}
        def video(vid, duration, hours, views):
            when = datetime.now(timezone.utc) - timedelta(hours=hours)
            return dict(id=vid, snippet=dict(title="Debug Docker", publishedAt=when.isoformat()),
                        statistics=dict(viewCount=views), contentDetails=dict(duration=duration))
        yt.videos.return_value.list.return_value.execute.return_value = {"items": [
            video("slow", "PT50S", 120, 1000), video("fast", "PT40S", 1, 100),
            video("long", "PT6M", 10, 1200), video("gap", "PT3M45S", 10, 1500)]}
        self.assertEqual([x["video_id"] for x in fetch_youtube_breakout_shorts(None)], ["fast", "slow"])
        self.assertEqual([x["video_id"] for x in fetch_youtube_breakout_shorts(None, longform=True)], ["long"])

    @patch("worker.story_examples.requests.get")
    @patch("worker.longform_trend_scout.call_with_fallback", side_effect=TimeoutError)
    @patch("worker.longform_trend_scout.fetch_hacker_news_top", return_value=[])
    @patch("worker.longform_trend_scout.fetch_github_trending_repos", return_value=[])
    def test_scout_without_model(self, github, hackernews, model, get):
        from types import SimpleNamespace
        from worker.longform_trend_scout import scout_longform_trends, LongformPitch
        get.side_effect = lambda url, timeout: SimpleNamespace(
            ok=True, url=url, text="memory context microsoft cancel-in-progress")
        results = scout_longform_trends(sb=None, persist_to_supabase=False)
        self.assertEqual(results["model_used"], "fallback_deterministic")
        self.assertGreaterEqual(len(results["pitches"]), 3)
        for item in results["pitches"]:
            LongformPitch(**item)
            self.assertIn("New channel test", item["why_now"])

    def test_source_support_for_headlines_and_hidden_claims(self):
        from worker.audience import supported_claims
        source = "GitLab now supports another SSH option"
        self.assertFalse(supported_claims({"title": "Why GitLab is Replacing SSH Keys"}, source))
        self.assertFalse(supported_claims({"title": "GitLab SSH", "unspoken_catch": "100x faster"}, source))
        self.assertFalse(supported_claims({"title": "GitLab SSH", "hook_options": ["Only $4.99"]}, source))
        self.assertTrue(supported_claims({"title": "What changed in GitLab SSH?"}, source))

    def test_unrelated_history_cannot_veto_technical_titles(self):
        from worker.topic_dedup import add_candidate_to_ledger, check_topic_uniqueness
        ledger = {"items": [], "covered_entities": []}
        for title in ["Which plate are you stealing first?", "Stop Paying For TeamViewer With This Free Alternative"]:
            add_candidate_to_ledger(ledger, {"topic_title": title})
        pitch = {"topic_title": "Stop paying for stale GitHub Actions runs from AI agents",
                 "hook_options": ["Which test run still matters?"]}
        self.assertFalse(check_topic_uniqueness(pitch, ledger)["is_duplicate"])
