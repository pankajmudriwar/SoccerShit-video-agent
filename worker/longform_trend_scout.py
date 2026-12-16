"""
Long-Form Trend Scout & Watch-Hour Strategy Engine (`worker/longform_trend_scout.py`).
Completely isolated from the 9:16 Shorts pipeline.
Fetches live GitHub Trending & Hacker News developer signals + existing Supabase Shorts
topics, then scores 5 ranked 6-9 minute long-form video pitches via gemini-4-hydrogen.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

import requests
from pydantic import BaseModel, Field

try:
    from worker.llm_router import call_with_fallback
except ImportError:
    from llm_router import call_with_fallback


FormatType = Literal[
    "top_tools_listicle",
    "head_to_head_showdown",
    "paradigm_shift_deep_dive",
    "zero_to_prod_build",
]


class LongformPitch(BaseModel):
    title: str
    format_type: FormatType
    target_duration_min: int = Field(default=8, ge=6, le=10)
    watch_hour_score: int = Field(default=88, ge=1, le=100)
    hook_paradox: str
    open_loop_payoff: str
    thumbnail_metric: str
    thumbnail_circled_word: str
    chapter_outline: List[str] = Field(min_length=6, max_length=8)
    source_urls: List[str] = Field(default_factory=list)
    related_shorts_topics: List[str] = Field(default_factory=list)


class LongformScoutOutput(BaseModel):
    pitches: List[LongformPitch] = Field(min_length=5, max_length=5)


def fetch_github_trending_repos(limit: int = 10, timeout: int = 15) -> List[Dict[str, Any]]:
    """Fetch trending AI/dev repos created in the last 7 days via GitHub Search API."""
    since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    url = (
        "https://api.github.com/search/repositories"
        f"?q=created:>{since}+topic:ai&sort=stars&order=desc&per_page={max(1, min(limit, 20))}"
    )
    headers = {"Accept": "application/vnd.github+json"}
    gh_token = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        if not r.ok:
            return []
        items = (r.json() or {}).get("items") or []
        return [
            {
                "name": str(it.get("full_name") or ""),
                "stars": int(it.get("stargazers_count") or 0),
                "description": str(it.get("description") or "")[:160],
                "url": str(it.get("html_url") or ""),
                "language": str(it.get("language") or ""),
            }
            for it in items[:limit]
            if it.get("full_name")
        ]
    except Exception as exc:
        print(f"[LongformScout] GitHub trending fetch warning: {exc}")
        return []


def fetch_hacker_news_top(limit: int = 15, timeout: int = 15) -> List[Dict[str, Any]]:
    """Fetch top Hacker News developer stories with strict timeout & graceful fallback."""
    try:
        r = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=timeout,
        )
        if not r.ok:
            return []
        ids = (r.json() or [])[: max(limit * 2, 20)]
        stories: List[Dict[str, Any]] = []
        for sid in ids:
            if len(stories) >= limit:
                break
            try:
                ir = requests.get(
                    f"https://hacker-news.firebaseio.com/v0/item/{sid}.json",
                    timeout=min(timeout, 6),
                )
                if not ir.ok:
                    continue
                item = ir.json() or {}
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                stories.append({
                    "title": title,
                    "score": int(item.get("score") or 0),
                    "url": str(item.get("url") or f"https://news.ycombinator.com/item?id={sid}"),
                })
            except Exception:
                continue
        return stories
    except Exception as exc:
        print(f"[LongformScout] Hacker News fetch warning: {exc}")
        return []


def fetch_recent_shorts_topics(sb: Any, limit: int = 25) -> List[str]:
    """Query Supabase video_jobs for recent Shorts topics to bundle into mega-guides."""
    if sb is None:
        return []
    try:
        res = (
            sb.table("video_jobs")
            .select("yt_title, raw_text, status")
            .neq("status", "cancelled")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        topics: List[str] = []
        for row in res.data or []:
            t = str(row.get("yt_title") or "").strip()
            if not t:
                raw = str(row.get("raw_text") or "").strip().splitlines()
                t = raw[0][:100] if raw else ""
            if t and t not in topics:
                topics.append(t)
        return topics
    except Exception as exc:
        print(f"[LongformScout] Supabase Shorts history warning: {exc}")
        return []


def _fallback_pitches(
    gh_repos: List[Dict[str, Any]],
    hn_stories: List[Dict[str, Any]],
    shorts_topics: List[str],
) -> List[Dict[str, Any]]:
    repo_urls = [r["url"] for r in gh_repos[:4] if r.get("url")]
    hn_urls = [s["url"] for s in hn_stories[:3] if s.get("url")]
    return [
        {
            "title": "7 Open-Source AI Tools Replacing $600/Month SaaS in 2026",
            "format_type": "top_tools_listicle",
            "target_duration_min": 8,
            "watch_hour_score": 94,
            "hook_paradox": "Teams are paying $600/month for cloud AI wrappers when 7 local-first open-source tools do the same work at $0 API lock-in.",
            "open_loop_payoff": "In the final chapter we combine all 7 into one zero-cost local stack that boots in 90 seconds.",
            "thumbnail_metric": "$600 → $0",
            "thumbnail_circled_word": "REPLACED",
            "chapter_outline": [
                "The $600/Month SaaS Trap",
                "Tool 1-2: Local Inference & Embeddings",
                "Tool 3-4: Autonomous Workflow Orchestration",
                "Tool 5-6: Browser & Code Agents",
                "Tool 7: Zero-Config Vector Memory",
                "The Complete 90-Second Local Stack",
            ],
            "source_urls": repo_urls[:4],
            "related_shorts_topics": shorts_topics[:3],
        },
        {
            "title": "AgentJam vs CrewAI vs LangGraph: Real Benchmark & Architecture Breakdown",
            "format_type": "head_to_head_showdown",
            "target_duration_min": 8,
            "watch_hour_score": 91,
            "hook_paradox": "Most multi-agent frameworks burn 4x more tokens on coordination than actual work.",
            "open_loop_payoff": "At the end we reveal the latency-vs-reliability matrix from running the identical task across all three.",
            "thumbnail_metric": "4X FASTER",
            "thumbnail_circled_word": "BENCHMARK",
            "chapter_outline": [
                "Why Multi-Agent Benchmarks Lie",
                "Architecture 1: Graph State Machines",
                "Architecture 2: Role-Based Crews",
                "Architecture 3: Lightweight MCP Swarms",
                "Token Cost & Latency Head-to-Head",
                "Which One Should You Ship?",
            ],
            "source_urls": (repo_urls + hn_urls)[:4],
            "related_shorts_topics": shorts_topics[:2],
        },
        {
            "title": "Why Single AI Agents Keep Failing — And How Multi-Agent Swarms Fixed It",
            "format_type": "paradigm_shift_deep_dive",
            "target_duration_min": 7,
            "watch_hour_score": 89,
            "hook_paradox": "Giving one LLM 40 tools drops task accuracy below 35% — splitting it into 3 narrow agents pushes it past 90%.",
            "open_loop_payoff": "In chapter 6 we walk through the exact handoff protocol that eliminates context rot.",
            "thumbnail_metric": "35% → 90%",
            "thumbnail_circled_word": "SWARMS",
            "chapter_outline": [
                "The Context Rot Cliff",
                "Why Monolithic Prompts Break at Step 5",
                "The Planner-Worker-Verifier Pattern",
                "Deterministic Tool Contracts",
                "Real Failure Logs vs Swarm Recovery",
                "The 3-Rule Swarm Architecture",
            ],
            "source_urls": hn_urls[:3],
            "related_shorts_topics": shorts_topics[1:4],
        },
        {
            "title": "Complete Local-First AI Coding Stack Setup From Scratch",
            "format_type": "zero_to_prod_build",
            "target_duration_min": 9,
            "watch_hour_score": 88,
            "hook_paradox": "You can run a private coding copilot with repo-wide indexing on a normal laptop with zero cloud telemetry.",
            "open_loop_payoff": "In the final build step we wire automated PR reviews directly into your local terminal.",
            "thumbnail_metric": "100% LOCAL",
            "thumbnail_circled_word": "ZERO CLOUD",
            "chapter_outline": [
                "Hardware Reality Check (8GB vs 16GB)",
                "Step 1: Quantized Coding Model Setup",
                "Step 2: Local Codebase Indexing",
                "Step 3: IDE & CLI Agent Integration",
                "Step 4: Automated Test & Diff Loop",
                "Daily Workflow & Speed Benchmarks",
            ],
            "source_urls": repo_urls[:3],
            "related_shorts_topics": shorts_topics[:2],
        },
        {
            "title": "5 Developer Databases Quietly Replacing Postgres + Redis + Pinecone",
            "format_type": "top_tools_listicle",
            "target_duration_min": 7,
            "watch_hour_score": 86,
            "hook_paradox": "Modern AI apps are collapsing 4 separate database bills into single embedded engines.",
            "open_loop_payoff": "We show the exact single-file migration checklist in the final chapter.",
            "thumbnail_metric": "4 → 1 DB",
            "thumbnail_circled_word": "COLLAPSED",
            "chapter_outline": [
                "Why 4-Database Stacks Slow Teams Down",
                "Embedded Analytics With DuckDB",
                "Zero-Infra Vector Search",
                "Edge SQLite Replication",
                "Memory & Latency Tradeoffs",
                "When to Consolidate vs Split",
            ],
            "source_urls": (repo_urls + hn_urls)[:3],
            "related_shorts_topics": shorts_topics[:2],
        },
    ]


def scout_longform_trends(
    sb: Any = None,
    topic_hint: str = "",
    persist_to_supabase: bool = True,
) -> Dict[str, Any]:
    """
    Pull live GitHub Trending + HN signals + recent Shorts topics and generate
    5 watch-hour-scored long-form pitches across all 4 high-retention formats.
    """
    gh_repos = fetch_github_trending_repos(limit=10, timeout=15)
    hn_stories = fetch_hacker_news_top(limit=12, timeout=15)
    shorts_topics = fetch_recent_shorts_topics(sb, limit=25)

    pitches: Optional[List[Dict[str, Any]]] = None
    model_used = "fallback_deterministic"

    prompt = (
        "You are a YouTube Long-Form Watch-Hour Strategist for a developer & AI engineering channel.\n"
        "Analyze these live developer signals and existing Shorts topics, then output EXACTLY 5 ranked "
        "6-to-9 minute long-form video pitches covering ALL 4 formats:\n"
        "- top_tools_listicle\n"
        "- head_to_head_showdown\n"
        "- paradigm_shift_deep_dive\n"
        "- zero_to_prod_build\n\n"
        f"Optional user topic hint: {topic_hint or '(none)'}\n\n"
        f"GitHub Trending (last 7d): {json.dumps(gh_repos[:8], ensure_ascii=False)}\n\n"
        f"Hacker News Top Stories: {json.dumps(hn_stories[:10], ensure_ascii=False)}\n\n"
        f"Existing Channel Shorts Topics (bundle related ones so Shorts can link to Long-Form): "
        f"{json.dumps(shorts_topics[:15], ensure_ascii=False)}\n\n"
        "Return strict JSON matching schema: {\"pitches\": [...]}.\n"
        "Each pitch must have: title, format_type, target_duration_min (6-10), watch_hour_score (1-100), "
        "hook_paradox, open_loop_payoff, thumbnail_metric (2-3 words max), thumbnail_circled_word (1 word), "
        "chapter_outline (6-8 short chapter titles), source_urls, related_shorts_topics."
    )

    try:
        resp = call_with_fallback(
            role="story_writer",
            contents=prompt,
            response_schema=LongformScoutOutput,
            temperature=0.4,
            max_output_tokens=4096,
        )
        raw_text = getattr(resp, "text", "") or ""
        if raw_text:
            parsed = LongformScoutOutput.model_validate_json(raw_text)
            pitches = [p.model_dump() for p in parsed.pitches]
            model_used = str(getattr(resp, "_router_model", "gemini-4-hydrogen"))
    except Exception as exc:
        print(f"[LongformScout] LLM scoring fallback triggered: {exc}")

    if not pitches:
        pitches = _fallback_pitches(gh_repos, hn_stories, shorts_topics)

    result = {
        "scouted_at": datetime.now(timezone.utc).isoformat(),
        "model_used": model_used,
        "signals_count": {"github": len(gh_repos), "hacker_news": len(hn_stories), "shorts": len(shorts_topics)},
        "pitches": pitches,
    }

    if persist_to_supabase and sb is not None:
        try:
            latest = (
                sb.table("yt_strategy_runs")
                .select("id, raw_brief")
                .order("created_at", desc=True)
                .limit(1)
                .maybe_single()
                .execute()
            )
            row = latest.data if latest else None
            if row and row.get("id"):
                brief = dict(row.get("raw_brief") or {})
                brief["longform_scout"] = result
                sb.table("yt_strategy_runs").update({"raw_brief": brief}).eq("id", row["id"]).execute()
        except Exception as db_exc:
            print(f"[LongformScout] Non-fatal Supabase persist warning: {db_exc}")

    return result
