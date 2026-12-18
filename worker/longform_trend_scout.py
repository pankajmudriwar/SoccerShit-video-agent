"""
InsiderForce-Style Long-Form Trend Scout (`worker/longform_trend_scout.py`).
Completely isolated from the 9:16 Shorts pipeline.
Fetches live GitHub Trending & Hacker News developer signals + existing Supabase Shorts
topics, then scores 5 ranked 5-6.5 minute investigative explainer pitches across 4 formats:
  1. business_moat_breakdown
  2. hidden_mechanism_explainer
  3. industry_clash_showdown
  4. systemic_shift_documentary
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

import requests
from pydantic import BaseModel, Field

try:
    from worker.llm_router import call_with_fallback
except ImportError:
    from llm_router import call_with_fallback


FormatType = Literal[
    "business_moat_breakdown",
    "hidden_mechanism_explainer",
    "industry_clash_showdown",
    "systemic_shift_documentary",
]


class LongformPitch(BaseModel):
    title: str
    format_type: FormatType
    target_duration_min: int = Field(default=6, ge=5, le=7)
    watch_hour_score: int = Field(default=90, ge=1, le=100)
    paradox_hook: str
    open_loop_question: str
    unspoken_catch: str
    thumbnail_metric: str
    thumbnail_circled_word: str
    act_outline: List[str] = Field(min_length=6, max_length=6)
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
    """Query Supabase video_jobs for recent Shorts topics to connect into long-form stories."""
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
            "title": "How Open-Source Desktop Agents Are Breaking the $200/Mo SaaS Seat Model",
            "format_type": "business_moat_breakdown",
            "target_duration_min": 6,
            "watch_hour_score": 94,
            "paradox_hook": "Enterprise automation vendors charge $200 per seat for brittle cloud bots while lightweight local accessibility-tree agents finish the same workflows in 14 milliseconds.",
            "open_loop_question": "If local models are this fast, why are Fortune 500 buyers still signing six-figure cloud contracts?",
            "unspoken_catch": "Local inference eliminates token bills, but compliance, audit trails, and OS permission prompts still create real enterprise friction.",
            "thumbnail_metric": "$200 → $0",
            "thumbnail_circled_word": "BROKEN",
            "act_outline": [
                "The $200 Seat Paradox",
                "The Hidden Cloud Tax",
                "Inside the Accessibility Tree Trick",
                "Margin Math & Benchmark Proof",
                "The Enterprise Governance Catch",
                "Who Wins Next Year",
            ],
            "source_urls": repo_urls[:3],
            "related_shorts_topics": shorts_topics[:3],
        },
        {
            "title": "The 14ms Trick Making Vision-Only AI Agents Obsolete",
            "format_type": "hidden_mechanism_explainer",
            "target_duration_min": 6,
            "watch_hour_score": 92,
            "paradox_hook": "Streaming 1080p screenshots to a multimodal model burns 2 seconds per click—yet a 30-year-old OS accessibility API skips pixels entirely.",
            "open_loop_question": "What happens the moment an app hides its UI inside a custom canvas?",
            "unspoken_catch": "Accessibility trees fail on WebGL canvases and legacy Electron apps, forcing hybrid fallbacks.",
            "thumbnail_metric": "26X FASTER",
            "thumbnail_circled_word": "NO PIXELS",
            "act_outline": [
                "The 2-Second Screenshot Tax",
                "Why Pixel Agents Misfire",
                "How Native UI Trees Work",
                "OSWorld Speed & Cost Proof",
                "Where UI Trees Go Blind",
                "The Hybrid Verdict",
            ],
            "source_urls": (repo_urls + hn_urls)[:3],
            "related_shorts_topics": shorts_topics[:2],
        },
        {
            "title": "Closed AI Wrappers vs Local Swarms: Who Owns the Margin in 2026?",
            "format_type": "industry_clash_showdown",
            "target_duration_min": 6,
            "watch_hour_score": 91,
            "paradox_hook": "Closed AI startups spent billions building mega-models, only to watch open-weight routers undercut their API pricing by 85% overnight.",
            "open_loop_question": "Which layer of the stack actually keeps pricing power when intelligence commoditizes?",
            "unspoken_catch": "Self-hosting shifts API spend into GPU ops and quantization maintenance.",
            "thumbnail_metric": "85% MARGIN",
            "thumbnail_circled_word": "SQUEEZE",
            "act_outline": [
                "The 85% Price Collapse",
                "How Wrapper Margins Worked",
                "The Open-Weight Routing Shift",
                "Unit Economics Side-by-Side",
                "The Hidden GPU Ops Catch",
                "Where Moat Actually Lives",
            ],
            "source_urls": hn_urls[:3],
            "related_shorts_topics": shorts_topics[1:4],
        },
        {
            "title": "Why Single-Prompt AI Agents Keep Stalling at Step 5",
            "format_type": "systemic_shift_documentary",
            "target_duration_min": 6,
            "watch_hour_score": 89,
            "paradox_hook": "Handing one frontier model 40 tools drops task completion below 35%—yet splitting the exact same model into narrow roles pushes reliability past 90%.",
            "open_loop_question": "Why does adding more context actually make a single agent dumber?",
            "unspoken_catch": "Multi-agent handoffs add orchestration latency unless state schemas stay strictly bounded.",
            "thumbnail_metric": "35% → 90%",
            "thumbnail_circled_word": "CONTEXT ROT",
            "act_outline": [
                "The Step-5 Failure Cliff",
                "Tool Overload & Context Rot",
                "Bounded Role Separation",
                "Production Reliability Numbers",
                "The Handoff Latency Catch",
                "The 3-Rule Agent Verdict",
            ],
            "source_urls": repo_urls[:3],
            "related_shorts_topics": shorts_topics[:2],
        },
        {
            "title": "The Quiet Consolidation Killing the 4-Database AI Stack",
            "format_type": "systemic_shift_documentary",
            "target_duration_min": 6,
            "watch_hour_score": 87,
            "paradox_hook": "AI startups routinely pay for Postgres, Redis, Pinecone, and Snowflake before shipping a single user—when embedded engines now handle all four in one process.",
            "open_loop_question": "At what scale does single-node consolidation finally hit a wall?",
            "unspoken_catch": "Embedded engines shine under 100GB, but multi-region write concurrency still demands distributed stores.",
            "thumbnail_metric": "4 → 1 STACK",
            "thumbnail_circled_word": "CONSOLIDATED",
            "act_outline": [
                "The 4-Bill Infrastructure Trap",
                "Why Latency Multiplies Across Hops",
                "Zero-Copy Embedded Engines",
                "Throughput & Cloud Bill Math",
                "The Multi-Write Scale Catch",
                "When to Consolidate vs Split",
            ],
            "source_urls": (repo_urls + hn_urls)[:3],
            "related_shorts_topics": shorts_topics[:2],
        },
    ]


_TUTORIAL_LEAK_RE = re.compile(
    r"\b(?:git clone|pip install|npm install|nano \.env|vim \.env|systemctl|systemd|supervisord|pm2(?:\s+start)?|zero_to_prod_build)\b",
    re.IGNORECASE,
)


def _sanitize_pitch(pitch: Dict[str, Any]) -> Dict[str, Any]:
    """Strip any tutorial commands or zero_to_prod_build leakage from scouted pitches."""
    out = dict(pitch)
    if out.get("format_type") not in (
        "business_moat_breakdown",
        "hidden_mechanism_explainer",
        "industry_clash_showdown",
        "systemic_shift_documentary",
    ):
        out["format_type"] = "hidden_mechanism_explainer"
    for k in ("title", "paradox_hook", "open_loop_question", "unspoken_catch", "thumbnail_metric", "thumbnail_circled_word"):
        out[k] = _TUTORIAL_LEAK_RE.sub("", str(out.get(k) or "")).strip()
    out["act_outline"] = [_TUTORIAL_LEAK_RE.sub("", str(a or "")).strip() or f"Act {i + 1}" for i, a in enumerate((out.get("act_outline") or [])[:6])]
    while len(out["act_outline"]) < 6:
        out["act_outline"].append(f"Act {len(out['act_outline']) + 1}")
    return out


def scout_longform_trends(
    sb: Any = None,
    topic_hint: str = "",
    persist_to_supabase: bool = True,
) -> Dict[str, Any]:
    """
    Pull live GitHub Trending + HN signals + recent Shorts topics and generate
    5 InsiderForce-style investigative explainer pitches (ZERO coding tutorials).
    """
    gh_repos = fetch_github_trending_repos(limit=10, timeout=15)
    hn_stories = fetch_hacker_news_top(limit=12, timeout=15)
    shorts_topics = fetch_recent_shorts_topics(sb, limit=25)

    pitches: Optional[List[Dict[str, Any]]] = None
    model_used = "fallback_deterministic"

    prompt = (
        "You are an InsiderForce / Founder-Wise investigative tech, AI & business documentary strategist.\n"
        "Analyze these live developer signals and channel Shorts topics, then output EXACTLY 5 ranked "
        "5-to-6.5 minute investigative explainer pitches across ONLY these 4 formats:\n"
        "- business_moat_breakdown\n"
        "- hidden_mechanism_explainer\n"
        "- industry_clash_showdown\n"
        "- systemic_shift_documentary\n\n"
        "STRICT RULE: NEVER propose coding tutorials, 'build from scratch', or 'step-by-step setup' guides.\n"
        f"Optional user topic hint: {topic_hint or '(none)'}\n\n"
        f"GitHub Trending (last 7d): {json.dumps(gh_repos[:8], ensure_ascii=False)}\n\n"
        f"Hacker News Top Stories: {json.dumps(hn_stories[:10], ensure_ascii=False)}\n\n"
        f"Existing Channel Shorts Topics: {json.dumps(shorts_topics[:15], ensure_ascii=False)}\n\n"
        "Return strict JSON matching schema: {\"pitches\": [...]}.\n"
        "Each pitch MUST have: title, format_type, target_duration_min (5-7, default 6), watch_hour_score (1-100), "
        "paradox_hook, open_loop_question, unspoken_catch, thumbnail_metric (2-3 words max), "
        "thumbnail_circled_word (1-2 uppercase words), act_outline (EXACTLY 6 story acts), source_urls, related_shorts_topics."
    )

    try:
        parsed = call_with_fallback(
            role="story_writer",
            system_instruction="You are an InsiderForce investigative documentary strategist. Return strict JSON matching the schema.",
            user_input=prompt,
            schema_cls=LongformScoutOutput,
            timeout_sec=45.0,
        )
        if isinstance(parsed, LongformScoutOutput):
            pitches = [p.model_dump() for p in parsed.pitches]
            model_used = "gemini-4-hydrogen"
    except Exception as exc:
        print(f"[LongformScout] LLM scoring fallback triggered: {type(exc).__name__}: {exc}")

    if not pitches:
        pitches = _fallback_pitches(gh_repos, hn_stories, shorts_topics)

    pitches = [_sanitize_pitch(p) for p in pitches]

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
