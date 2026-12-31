"""Focused offline unit tests for Content Engine v2 Trend Scout & Proof-Ready Gate."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from contextlib import redirect_stdout

from worker.audience import (
    CONTENT_PILLAR_WEIGHTS,
    _parse_feed_entries,
    allocate_by_pillar_weights,
    classify_content_pillar,
    compute_freshness_score,
    extract_concrete_proof,
    extract_repo_name,
    is_vaporware_or_rumor,
    pillar_quota_targets,
)
from worker.longform_trend_scout import (
    LongformPitch,
    _compact_text,
    _fallback_pitches,
    _persist_longform_result,
    apply_proof_ready_gate,
    main as scout_main,
    scout_longform_trends,
)


def _iso_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")


def _fake_http(mapping: dict[str, tuple[int, str]]):
    def _get(url: str, timeout: float = 5.0, headers=None, max_bytes: int = 262_144):
        status, body = mapping.get(url, (404, ""))
        return SimpleNamespace(
            ok=(200 <= status < 300),
            status_code=status,
            text=body,
            url=url,
            headers={},
        )
    return _get


class TrendScoutV2Tests(unittest.TestCase):
    def test_pillar_weights_and_quotas(self) -> None:
        self.assertAlmostEqual(sum(CONTENT_PILLAR_WEIGHTS.values()), 1.0, places=6)
        self.assertEqual(
            pillar_quota_targets(20),
            {
                "Open-Source AI Tools": 7,
                "Practical Dev Tutorials": 5,
                "AI Agent Engineering": 4,
                "Cloud & DevOps": 3,
                "Verified Dev News": 1,
            },
        )
        self.assertEqual(
            classify_content_pillar("Ollama local LLM weights MIT license", "https://github.com/ollama/ollama"),
            "Open-Source AI Tools",
        )
        self.assertEqual(
            classify_content_pillar("Build MCP tool-calling coding agents", "https://github.com/acme/agent-mcp"),
            "AI Agent Engineering",
        )
        self.assertEqual(
            classify_content_pillar("Kubernetes Docker CI/CD BGP outage", "https://blog.cloudflare.com/post"),
            "Cloud & DevOps",
        )

    def test_vaporware_and_rumor_rejection(self) -> None:
        self.assertIsNotNone(is_vaporware_or_rumor("Rumor: GPT-7 leaked internally"))
        self.assertIsNotNone(is_vaporware_or_rumor("OpenAI might release a secret agent next month"))
        self.assertIsNotNone(is_vaporware_or_rumor("This AI tool changes everything"))
        self.assertIsNotNone(
            is_vaporware_or_rumor("New tool demo", "Join the waitlist only for early access", "https://example.org/app")
        )
        self.assertIsNotNone(
            is_vaporware_or_rumor("Cool trick", "Some thread", "https://reddit.com/r/programming/abc")
        )
        # Technical leak fixes (memory leak / BGP route leak) are legitimate!
        self.assertIsNone(is_vaporware_or_rumor("Fix a memory leak in Node.js HTTP server", "", "https://nodejs.org/blog"))
        self.assertIsNone(is_vaporware_or_rumor("Preventing BGP route leaks with RPKI", "", "https://blog.cloudflare.com/bgp"))

    def test_extract_concrete_proof_variants(self) -> None:
        cmd = extract_concrete_proof("Quickstart: `pip install docling` to parse PDFs", "https://github.com/docling/docling")
        self.assertTrue(cmd["has_proof"])
        self.assertEqual(cmd["proof_kind"], "command")
        self.assertIn("pip install docling", cmd["implementation_preview"])

        code = extract_concrete_proof("Example:\n```python\nprint('hello world')\n```", "https://docs.python.org/3/")
        self.assertTrue(code["has_proof"])
        self.assertEqual(code["proof_kind"], "code")

        bench = extract_concrete_proof(
            "In our local server benchmark the runtime achieved 42% faster startup under steady load.",
            "https://example.org/runtime",
        )
        self.assertTrue(bench["has_proof"])
        self.assertEqual(bench["proof_kind"], "benchmark")

        repo = extract_concrete_proof(
            "Lightweight vector store",
            "https://github.com/acme/vecstore",
            fallback_desc="Embedded vector search engine written in Rust",
            license_name="Apache-2.0",
            stars=1450,
        )
        self.assertTrue(repo["has_proof"])
        self.assertEqual(repo["proof_kind"], "repo_capability")
        self.assertIn("Apache-2.0", repo["implementation_preview"])

        none_proof = extract_concrete_proof("Thoughts on software.", "https://randomblog.invalid/essay", fallback_desc="Opinion piece")
        self.assertFalse(none_proof["has_proof"])

    def test_freshness_score_boundaries(self) -> None:
        self.assertEqual(compute_freshness_score(_iso_days_ago(2))[0], 1.0)
        self.assertGreaterEqual(compute_freshness_score(_iso_days_ago(12))[0], 0.85)
        self.assertGreaterEqual(compute_freshness_score(_iso_days_ago(25))[0], 0.70)
        self.assertEqual(compute_freshness_score(_iso_days_ago(90))[0], 0.0)
        self.assertEqual(compute_freshness_score("")[0], 0.0)
        # Evergreen official docs with reproducible commands are allowed
        self.assertGreater(compute_freshness_score(_iso_days_ago(400), evergreen=True, has_command=True)[0], 0.0)

    def test_apply_proof_ready_gate_rejects_bad_and_accepts_verified(self) -> None:
        fresh = _iso_days_ago(3)
        good_url = "https://github.com/acme/fastlint"
        dead_url = "https://github.com/acme/dead-repo"
        stale_url = "https://docs.example.org/old-post"
        login_url = "https://github.com/login"

        http_fn = _fake_http({
            good_url: (200, "<html>" + ("x" * 200) + " Install with: pip install fastlint</html>"),
            dead_url: (404, ""),
            stale_url: (200, "<html>" + ("y" * 200) + " Benchmark shows 30% faster linting.</html>"),
            login_url: (200, "<html>" + ("z" * 200) + " sign in</html>"),
        })
        base_pitch = {
            "title": "acme/fastlint: Fast Python linter",
            "format_type": "hidden_mechanism_explainer",
            "paradox_hook": "Fastlint catches bugs before CI runs.",
            "open_loop_question": "How does its AST cache work?",
            "unspoken_catch": "Check plugin compatibility.",
            "thumbnail_metric": "REAL PROOF",
            "thumbnail_circled_word": "FAST",
            "act_outline": [f"Act {i}" for i in range(1, 7)],
        }

        # Dead 404 rejected
        ok, reason, _ = apply_proof_ready_gate(
            {**base_pitch, "source_urls": [dead_url], "proof_source_url": dead_url},
            {dead_url: {"freshness_date": fresh, "description": "Python linter"}},
            verify_cache={},
            http_fn=http_fn,
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "http_404")

        # Stale rejected
        ok, reason, _ = apply_proof_ready_gate(
            {**base_pitch, "title": "Old release", "source_urls": [stale_url], "proof_source_url": stale_url},
            {stale_url: {"freshness_date": _iso_days_ago(120), "description": "Old release note"}},
            verify_cache={},
            http_fn=http_fn,
        )
        self.assertFalse(ok)
        self.assertTrue((reason or "").startswith("freshness_stale_"))

        # Login wall rejected
        ok, reason, _ = apply_proof_ready_gate(
            {**base_pitch, "source_urls": [login_url], "proof_source_url": login_url},
            {login_url: {"freshness_date": fresh}},
            verify_cache={},
            http_fn=http_fn,
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "login_wall")

        # Rumor rejected
        ok, reason, _ = apply_proof_ready_gate(
            {**base_pitch, "title": "Leaked GPT-7 benchmarks", "source_urls": [good_url], "proof_source_url": good_url},
            {good_url: {"freshness_date": fresh}},
            verify_cache={},
            http_fn=http_fn,
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "rumor_or_vaporware")

        # Valid HTTP-200 fresh proof-ready pitch accepted with complete contract
        ok, reason, enriched = apply_proof_ready_gate(
            {**base_pitch, "source_urls": [good_url], "proof_source_url": good_url},
            {good_url: {"freshness_date": fresh, "description": "Fast Python linter", "stars": 1200, "license": "MIT"}},
            verify_cache={},
            http_fn=http_fn,
        )
        self.assertTrue(ok, msg=f"Unexpected reject: {reason}")
        self.assertIsNone(reason)
        self.assertEqual(enriched["repo_name"], "acme/fastlint")
        self.assertIn("pip install fastlint", enriched["implementation_preview"])
        self.assertEqual(enriched["freshness_date"], fresh)
        self.assertGreaterEqual(enriched["proof_score"], 85)
        for field in (
            "title", "hook", "why_watch", "key_takeaway", "proof_source_url",
            "repo_name", "implementation_preview", "freshness_date", "proof_score",
            "pillar", "source_urls", "why_now",
        ):
            self.assertIn(field, enriched)
        LongformPitch(**enriched)

    def test_parse_rss_and_atom_feeds(self) -> None:
        rss = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>Node.js v22.12.0 Release</title>
            <link>https://nodejs.org/en/blog/release/v22.12.0</link>
            <description>Official Node.js v22.12.0 runtime update with require(esm) enabled.</description>
            <pubDate>Tue, 29 Dec 2026 12:00:00 GMT</pubDate>
          </item>
          <item>
            <title>Rumor: GPT-7 leaked benchmark</title>
            <link>https://example.org/rumor</link>
            <description>Unconfirmed leak</description>
            <pubDate>Tue, 29 Dec 2026 12:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        parsed_rss = _parse_feed_entries(rss, "Practical Dev Tutorials", "Node.js Releases")
        self.assertEqual(len(parsed_rss), 1)
        self.assertEqual(parsed_rss[0]["freshness_date"], "2026-12-29")
        self.assertTrue(parsed_rss[0]["has_proof"])

        atom = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>ollama v0.6.1</title>
            <link rel="alternate" href="https://github.com/ollama/ollama/releases/tag/v0.6.1"/>
            <updated>2026-12-30T10:00:00Z</updated>
            <content>Run `ollama run qwen3` locally with improved quantization.</content>
          </entry>
        </feed>"""
        parsed_atom = _parse_feed_entries(atom, "Open-Source AI Tools", "Ollama Releases")
        self.assertEqual(len(parsed_atom), 1)
        self.assertEqual(parsed_atom[0]["repo_name"], "ollama/ollama")
        self.assertIn("ollama run qwen3", parsed_atom[0]["implementation_preview"])

    def test_persist_longform_inserts_when_table_empty_and_updates_when_row_exists(self) -> None:
        # Empty table -> INSERT
        sb_empty = MagicMock()
        table_empty = sb_empty.table.return_value
        table_empty.select.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = SimpleNamespace(data=None)
        _persist_longform_result(sb_empty, {"pitches": []})
        table_empty.insert.assert_called_once()
        table_empty.update.assert_not_called()

        # Existing row -> UPDATE
        sb_existing = MagicMock()
        table_existing = sb_existing.table.return_value
        table_existing.select.return_value.order.return_value.limit.return_value.maybe_single.return_value.execute.return_value = SimpleNamespace(
            data={"id": "run-123", "raw_brief": {"other": True}}
        )
        _persist_longform_result(sb_existing, {"pitches": [{"title": "x"}]})
        table_existing.update.assert_called_once()
        table_existing.insert.assert_not_called()

    def test_compact_text_word_boundary_and_extract_repo_name(self) -> None:
        self.assertEqual(_compact_text("Real-world benchmarks for AI agents", 24), "Real-world benchmarks")
        self.assertEqual(extract_repo_name("https://github.com/ollama/ollama/releases/tag/v0.6"), "ollama/ollama")
        self.assertEqual(extract_repo_name("https://github.com/trending?since=daily"), "")

    def test_scout_end_to_end_filters_dead_rumor_and_supports_dry_run_cli(self) -> None:
        fresh = _iso_days_ago(2)
        gh_items = [
            {
                "name": "acme/open-rag",
                "repo_name": "acme/open-rag",
                "stars": 1800,
                "description": "Local RAG pipeline for AI agents with Apache-2.0 license",
                "url": "https://github.com/acme/open-rag",
                "proof_source_url": "https://github.com/acme/open-rag",
                "license": "Apache-2.0",
                "freshness_date": fresh,
                "pillar": "Open-Source AI Tools",
                "implementation_preview": "pip install open-rag",
                "proof_kind": "command",
                "has_proof": True,
                "source_type": "github_search",
            },
            {
                "name": "acme/dead-tool",
                "repo_name": "acme/dead-tool",
                "stars": 900,
                "description": "Broken AI repository returning 404",
                "url": "https://github.com/acme/dead-tool",
                "proof_source_url": "https://github.com/acme/dead-tool",
                "license": "MIT",
                "freshness_date": fresh,
                "pillar": "Open-Source AI Tools",
                "implementation_preview": "pip install dead-tool",
                "proof_kind": "command",
                "has_proof": True,
                "source_type": "github_search",
            },
        ]
        rss_items = [
            {
                "title": "Cloudflare BGP route optimization update",
                "description": "Cloudflare network update reducing BGP failover latency by 25% in production tests.",
                "url": "https://blog.cloudflare.com/bgp-opt",
                "proof_source_url": "https://blog.cloudflare.com/bgp-opt",
                "freshness_date": fresh,
                "pillar": "Cloud & DevOps",
                "implementation_preview": "25% faster BGP failover",
                "proof_kind": "benchmark",
                "has_proof": True,
                "score": 85,
            }
        ]
        http_fn = _fake_http({
            "https://github.com/acme/open-rag": (200, "<html>" + ("a" * 200) + " pip install open-rag</html>"),
            "https://github.com/acme/dead-tool": (404, ""),
            "https://blog.cloudflare.com/bgp-opt": (200, "<html>" + ("b" * 200) + " 25% faster BGP failover</html>"),
        })

        with (
            patch("worker.longform_trend_scout.fetch_github_trending_repos", return_value=gh_items),
            patch("worker.longform_trend_scout.fetch_hacker_news_top", return_value=[]),
            patch("worker.longform_trend_scout.fetch_general_tech_feeds", return_value=rss_items),
            patch("worker.longform_trend_scout.evergreen_candidates", return_value=[]),
            patch("worker.longform_trend_scout.call_with_fallback", side_effect=RuntimeError("offline")),
        ):
            res = scout_longform_trends(
                sb=None,
                persist_to_supabase=False,
                verify_urls=True,
                skip_llm=True,
                target_count=5,
                http_fn=http_fn,
            )

        urls = [p["proof_source_url"] for p in res["pitches"]]
        self.assertIn("https://github.com/acme/open-rag", urls)
        self.assertIn("https://blog.cloudflare.com/bgp-opt", urls)
        self.assertNotIn("https://github.com/acme/dead-tool", urls)
        self.assertGreaterEqual(res["rejected_reasons_count"].get("http_404", 0), 1)

        # CLI --dry-run --json test
        buf = io.StringIO()
        with (
            patch("worker.longform_trend_scout.run_dry_run", return_value=res),
            redirect_stdout(buf),
        ):
            rc = scout_main(["--dry-run", "--json", "--top", "2"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(len(parsed["pitches"]), 2)

    def test_trend_strategist_imports_and_fallback_pitches_clean(self) -> None:
        from worker.trend_strategist import StrategyIdeaOutput

        idea = StrategyIdeaOutput(
            topic_title="Cut Docker rebuild times",
            angle_brief="Layer package.json before copying source.",
            why_now="Practical Dev Tutorials • Verified live signal",
            source_urls=["https://docs.docker.com/build/cache/optimize/"],
            hook_options=["One edit broke cache", "Stop reinstalling deps", "Check your Dockerfile"],
            reach_score=85,
            proof_source_url="https://docs.docker.com/build/cache/optimize/",
            freshness_date="2026-12-30",
            proof_score=91,
            pillar="Cloud & DevOps",
        )
        self.assertEqual(idea.proof_score, 91)
        self.assertEqual(idea.pillar, "Cloud & DevOps")

        # Fallback pitches never emit zero_to_prod_build and always have 6 acts
        pitches = _fallback_pitches(
            [{"name": "example/tool", "url": "https://github.com/example/tool", "description": "Trace Kubernetes deployments"}],
            [],
            [],
        )
        self.assertEqual(len(pitches), 1)
        self.assertNotEqual(pitches[0]["format_type"], "zero_to_prod_build")
        self.assertEqual(len(pitches[0]["act_outline"]), 6)

    def test_allocate_by_pillar_weights_respects_diversity(self) -> None:
        cands = (
            [{"title": f"os-{i}", "pillar": "Open-Source AI Tools", "proof_score": 90 - i} for i in range(5)]
            + [{"title": f"tut-{i}", "pillar": "Practical Dev Tutorials", "proof_score": 88 - i} for i in range(3)]
            + [{"title": "agent-0", "pillar": "AI Agent Engineering", "proof_score": 85}]
            + [{"title": "cloud-0", "pillar": "Cloud & DevOps", "proof_score": 84}]
        )
        picked = allocate_by_pillar_weights(cands, target=5)
        self.assertEqual(len(picked), 5)
        pillars = {p["pillar"] for p in picked}
        self.assertIn("Open-Source AI Tools", pillars)
        self.assertIn("Practical Dev Tutorials", pillars)
        self.assertIn("AI Agent Engineering", pillars)
        self.assertIn("Cloud & DevOps", pillars)


if __name__ == "__main__":
    unittest.main()
