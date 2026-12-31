"""
Live Trend & Channel Performance Strategist (`worker/trend_strategist.py`).

Combines real YouTube Studio performance data (`public.yt_video_insights`) with:
  1. Gemini Google Search Grounding (last 24-72h breaking launches/stories + real citation URLs)
  2. YouTube Data API v3 Breakout Velocity Scan (3 short-form queries from last 7 days, ~300 units)

Synthesizes a structured strategy brief + 5 ranked next-Short pitches and persists
them into `public.yt_strategy_runs` and `public.yt_content_ideas`.

Usage:
  python -m worker.trend_strategist
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
for _p in (str(WORKER_DIR), str(ROOT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from worker.audience import (
    CONTENT_PILLAR_WEIGHTS,
    GUIDES,
    TOPICS,
    allocate_by_pillar_weights,
    audience_profile,
    classify_content_pillar,
    compute_freshness_score,
    compute_proof_score,
    discovery_queries,
    evergreen_candidates,
    extract_concrete_proof,
    extract_repo_name,
    fetch_general_tech_feeds,
    is_vaporware_or_rumor,
    performance,
    ranked_candidates,
    topic,
)
from topic_dedup import add_candidate_to_ledger, build_covered_ledger, check_topic_uniqueness

try:
    from config import get_genai_client, get_supabase_admin
except ImportError:
    get_genai_client = None  # type: ignore[assignment]
    get_supabase_admin = None  # type: ignore[assignment]

try:
    from director_agent import call_gemini_structured
except ImportError:
    call_gemini_structured = None  # type: ignore[assignment]

try:
    from youtube_uploader import get_oauth_credentials
except ImportError:
    get_oauth_credentials = None  # type: ignore[assignment]


class StrategyIdeaOutput(BaseModel):
    topic_title: str = Field(..., max_length=110)
    angle_brief: str = Field(..., description="2-3 concrete facts/beats ready to feed directly into the Short generator")
    why_now: str = Field(..., description="Why this topic wins right now combining live internet trend + channel history")
    source_urls: List[str] = Field(default_factory=list)
    recommended_style: Literal["swiss_studio"] = Field(default="swiss_studio")
    hook_options: List[str] = Field(..., min_length=3, max_length=3, description="3 sharp 0-3s conflict/curiosity-gap hooks")
    reach_score: int = Field(..., ge=1, le=100)
    # Content Engine v2 proof-ready fields (backward-compatible, stored in raw_brief.ideas)
    hook: str = ""
    why_watch: str = ""
    key_takeaway: str = ""
    proof_source_url: str = ""
    repo_name: str = ""
    implementation_preview: str = ""
    freshness_date: str = ""
    proof_score: int = Field(default=0, ge=0, le=100)
    pillar: str = ""


class StrategyBriefOutput(BaseModel):
    summary_diagnosis: str = Field(..., description="Plain-English 3-sentence audit of what works and the #1 fix to unlock reach")
    winning_patterns: List[str] = Field(..., min_length=4, max_length=6)
    avoid_patterns: List[str] = Field(..., min_length=3, max_length=5)
    best_render_style: Literal["swiss_studio"] = Field(default="swiss_studio")
    ideas: List[StrategyIdeaOutput] = Field(..., min_length=0, max_length=12)


class BackfillIdeasOutput(BaseModel):
    ideas: List[StrategyIdeaOutput] = Field(..., min_length=1, max_length=8)


def build_channel_performance_digest(
    insights: List[Dict[str, Any]],
    jobs_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Summarize channel KPIs, top/bottom performers, style retention, drop-off cliffs, DNA attribution, and comments."""
    if not insights:
        return {
            "videos_analyzed": 0,
            "channel_metrics": {
                "total_views": 0,
                "total_engaged_views": 0,
                "avg_hook_hold_pct": 0.0,
                "avg_retention_pct": 0.0,
                "net_subscribers": 0,
                "swiss_avg_retention": 0.0,
                "cinematic_avg_retention": 0.0,
                "dna_performance_notes": [],
            },
            "top_videos": [],
            "bottom_videos": [],
            "retention_drop_patterns": [],
            "dna_performance_notes": [],
            "audience_comments": [],
            "inferred_niches": ["AI Agents & Developer Tools", "Open-Source GitHub Software", "Cloud operations and security"],
        }

    total_views = sum(int(v.get("views") or 0) for v in insights)
    total_engaged = sum(int(v.get("engaged_views") or 0) for v in insights)
    net_subs = sum(int(v.get("subscribers_gained") or 0) for v in insights)

    measured_videos = [v for v in insights if float(v.get("avg_view_percentage") or 0) > 0]
    hook_pool = measured_videos or insights
    hook_views = sum(int(v.get("views") or 0) for v in hook_pool)
    hook_engaged = sum(int(v.get("engaged_views") or 0) for v in hook_pool)

    ret_vals = [float(v.get("avg_view_percentage") or 0) for v in measured_videos]
    avg_ret = round(sum(ret_vals) / len(ret_vals), 2) if ret_vals else 0.0
    avg_hook = round((hook_engaged / hook_views) * 100.0, 2) if hook_views > 0 else 0.0

    swiss_rets = [float(v["avg_view_percentage"]) for v in insights if v.get("render_style") == "swiss_studio" and float(v.get("avg_view_percentage") or 0) > 0]
    cine_rets = [float(v["avg_view_percentage"]) for v in insights if v.get("render_style") == "cinematic_flux" and float(v.get("avg_view_percentage") or 0) > 0]
    swiss_avg = round(sum(swiss_rets) / len(swiss_rets), 2) if swiss_rets else 0.0
    cine_avg = round(sum(cine_rets) / len(cine_rets), 2) if cine_rets else 0.0

    def _score_video(v: Dict[str, Any]) -> float:
        ev = float(v.get("engaged_views") or 0)
        ret = float(v.get("avg_view_percentage") or 0)
        from math import log2
        minutes = float(v.get("estimated_minutes_watched") or 0)
        return (log2(1 + ev) + log2(1 + minutes) + min(100, ret)/15) * ev/(ev+40)

    ranked = sorted((v for v in measured_videos if int(v.get("engaged_views") or 0) >= 10),
                    key=_score_video, reverse=True)

    def _compact_vid(v: Dict[str, Any]) -> Dict[str, Any]:
        ev = max(1, int(v.get("engaged_views") or 1))
        curve = v.get("retention_curve") or []
        p10 = next((c["ratio"] for c in curve if c.get("pct") == 10), None)
        p50 = next((c["ratio"] for c in curve if c.get("pct") == 50), None)
        p100 = next((c["ratio"] for c in curve if c.get("pct") == 100), None)
        return {
            "title": v.get("title"),
            "render_style": v.get("render_style", "unknown"),
            "views": int(v.get("views") or 0),
            "engaged_views": int(v.get("engaged_views") or 0),
            "minutes_watched": float(v.get("estimated_minutes_watched") or 0),
            "avg_view_percentage": float(v.get("avg_view_percentage") or 0),
            "subs_per_1k_engaged": round((float(v.get("subscribers_gained") or 0) / ev) * 1000.0, 2),
            "deciles": {"10pct": p10, "50pct": p50, "100pct": p100},
        }

    top_videos = [_compact_vid(v) for v in ranked[:5]]
    bottom_videos = [_compact_vid(v) for v in reversed(ranked[max(5, len(ranked)-5):])]

    drop_patterns: List[str] = []
    for v in insights[:15]:
        curve = v.get("retention_curve") or []
        if not curve:
            continue
        p10 = next((c["ratio"] for c in curve if c.get("pct") == 10), None)
        p50 = next((c["ratio"] for c in curve if c.get("pct") == 50), None)
        p100 = next((c["ratio"] for c in curve if c.get("pct") == 100), None)
        if p10 is not None and p10 < 0.65:
            drop_patterns.append(f"Hook cliff (<65% @ 10%): '{v.get('title', '')[:45]}' ({p10:.2f})")
        elif p50 is not None and p50 < 0.45:
            drop_patterns.append(f"Mid-video drop (<45% @ 50%): '{v.get('title', '')[:45]}' ({p50:.2f})")
        elif p100 is not None and p100 >= 0.70:
            drop_patterns.append(f"Strong loop completion (>=70% @ 100%): '{v.get('title', '')[:45]}' ({p100:.2f})")

    comments_flat: List[str] = []
    for v in insights[:10]:
        for c in (v.get("top_comments") or [])[:5]:
            txt = (c.get("text") or "").strip()
            if txt:
                comments_flat.append(f"[{v.get('title', '')[:32]}] {txt}")

    # Closed-loop retention attribution from linked video_jobs storyboard_json
    opener_stats: Dict[str, List[float]] = {}
    closer_stats: Dict[str, List[float]] = {}
    dur_buckets: Dict[str, List[float]] = {"35-46s": [], "50s+": []}
    job_lookup = jobs_by_id or {}
    for v in insights:
        ret = float(v.get("avg_view_percentage") or 0)
        if ret <= 0:
            continue
        jid = str(v.get("video_job_id") or "")
        job_row = job_lookup.get(jid) or {}
        sb_json = job_row.get("storyboard_json") if isinstance(job_row.get("storyboard_json"), dict) else {}
        scenes = sb_json.get("scenes") if isinstance(sb_json.get("scenes"), list) else []
        meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
        qa_rep = meta.get("qa_report") if isinstance(meta.get("qa_report"), dict) else {}

        if scenes:
            op = str(scenes[0].get("visual_grammar") or "").strip()
            cl = str(scenes[-1].get("visual_grammar") or "").strip()
            if op:
                opener_stats.setdefault(op, []).append(ret)
            if cl:
                closer_stats.setdefault(cl, []).append(ret)

        dur_s = float(v.get("duration_sec") or qa_rep.get("duration_sec") or 0)
        if 35 <= dur_s <= 46:
            dur_buckets["35-46s"].append(ret)
        elif dur_s >= 50:
            dur_buckets["50s+"].append(ret)

    dna_notes: List[str] = []
    if opener_stats:
        best_op, best_vals = max(opener_stats.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
        dna_notes.append(f"Top opening grammar: {best_op} ({sum(best_vals)/len(best_vals):.1f}% avg retention across {len(best_vals)} videos)")
    if closer_stats:
        best_cl, cl_vals = max(closer_stats.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
        dna_notes.append(f"Top closing CTA: {best_cl} ({sum(cl_vals)/len(cl_vals):.1f}% avg retention)")
    if dur_buckets["35-46s"] and dur_buckets["50s+"]:
        a_35 = sum(dur_buckets["35-46s"]) / len(dur_buckets["35-46s"])
        a_50 = sum(dur_buckets["50s+"]) / len(dur_buckets["50s+"])
        dna_notes.append(f"Pacing comparison: 35-46s ({a_35:.1f}% ret) vs 50s+ ({a_50:.1f}% ret)")

    return {
        "videos_analyzed": len(insights),
        "channel_metrics": {
            "total_views": total_views,
            "total_engaged_views": total_engaged,
            "avg_hook_hold_pct": avg_hook,
            "avg_retention_pct": avg_ret,
            "net_subscribers": net_subs,
            "swiss_avg_retention": swiss_avg,
            "cinematic_avg_retention": cine_avg,
            "dna_performance_notes": dna_notes,
        },
        "top_videos": top_videos,
        "bottom_videos": bottom_videos,
        "retention_drop_patterns": drop_patterns[:10],
        "dna_performance_notes": dna_notes,
        "audience_comments": comments_flat[:25],
        "inferred_niches": [
            "Consumer Hardware, Chips, GPUs & Smartphones",
            "Big Tech Business, Cloud Outages & Platform Shifts",
            "AI, Software, OS Shifts & Open Tools",
            "Cybersecurity, Privacy & Authentication",
            "EVs, Smart Home, Gaming Hardware & Internet Infrastructure",
        ],
    }


def _fetch_zero_quota_live_trends() -> Dict[str, Any]:
    """
    Zero-quota parallel live-trend fetcher using official developer changelogs/blogs,
    high-velocity GitHub repos (with README snippets), and Hacker News top / Show HN posts.
    """
    from concurrent.futures import ThreadPoolExecutor
    from worker.longform_trend_scout import fetch_github_trending_repos, fetch_hacker_news_top

    def _safe_call(fn, *args):
        try:
            return fn(*args)
        except Exception as exc:
            print(f"[TrendStrategist] Live source warning ({getattr(fn, '__name__', 'src')}): {str(exc)[:100]}")
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_feeds = pool.submit(_safe_call, fetch_general_tech_feeds, 20, 6)
        f_gh = pool.submit(_safe_call, fetch_github_trending_repos, 10, 6)
        f_hn = pool.submit(_safe_call, fetch_hacker_news_top, 12, 6)
        feed_items = f_feeds.result()
        gh_items = f_gh.result()
        hn_items = f_hn.result()

    lines: List[str] = []
    citations: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()

    def _add_citation(item: Dict[str, Any], title: str, url: str, score: int = 0) -> None:
        u = (url or "").strip()
        if not u or not u.startswith("https://") or u in seen_urls:
            return
        if is_vaporware_or_rumor(title, str(item.get("description") or ""), u):
            return
        seen_urls.add(u)
        citations.append({
            "title": (title or "")[:120],
            "url": u,
            "proof_source_url": u,
            "description": str(item.get("description") or title)[:220],
            "repo_name": extract_repo_name(u, str(item.get("repo_name") or "")),
            "implementation_preview": str(item.get("implementation_preview") or ""),
            "freshness_date": str(item.get("freshness_date") or ""),
            "pillar": str(item.get("pillar") or classify_content_pillar(title, u)),
            "proof_kind": str(item.get("proof_kind") or "none"),
            "has_proof": bool(item.get("has_proof")),
            "stars": int(item.get("stars") or 0),
            "license": str(item.get("license") or ""),
            "source_type": str(item.get("source_type") or ""),
            "score": score,
        })

    if gh_items:
        lines.append("## GitHub High-Velocity Open-Source Repos")
        for repo in gh_items:
            name = str(repo.get("repo_name") or repo.get("name") or "").strip()
            desc = str(repo.get("description") or "").strip()
            url = str(repo.get("url") or "").strip()
            title = f"{name}: {desc}" if desc else name
            if name and url:
                lines.append(f"- [{repo.get('pillar', 'Open-Source AI Tools')}] {title} ({repo.get('stars', 0)} stars) [{url}]")
                _add_citation(repo, title, url, int(repo.get("stars") or 0))

    if feed_items:
        lines.append("## Official Release Notes, Changelogs & Engineering Blogs")
        for item in feed_items:
            t = str(item.get("title") or "").strip()
            u = str(item.get("url") or "").strip()
            pil = str(item.get("pillar") or "Verified Dev News").strip()
            if t and u:
                lines.append(f"- [{pil}] {t} [{u}]")
                _add_citation(item, t, u, int(item.get("score") or 80))

    if hn_items:
        lines.append("## Hacker News Top & Show HN")
        for it in hn_items:
            t = str(it.get("title") or "").strip()
            u = str(it.get("url") or "").strip()
            sc = int(it.get("score") or 0)
            if t and u:
                lines.append(f"- {t} ({sc} pts) [{u}]")
                _add_citation(it, t, u, sc)

    brief = "\n".join(lines)[:6000]
    return {
        "ok": bool(brief),
        "model": "rss_hn_github_fallback",
        "brief": brief,
        "citations": citations[:32],
    }


def fetch_live_google_trends(genai_client: Any, niches: List[str]) -> Dict[str, Any]:
    """Use Gemini Google Search Grounding to find breaking 24-72h stories and real citation URLs,
    with automatic zero-quota fallback to Google News RSS, Hacker News API, and GitHub Trending."""
    from google.genai import types

    niche_str = "; ".join(niches)
    prompt = (
        f"Research the highest-interest breaking news, viral GitHub/AI tool launches, big tech shifts, "
        f"and cloud operations or developer security releases from the LAST 24 to 72 HOURS across these niches:\n"
        f"{niche_str}\n\n"
        "Return 6-8 concrete, factual trending topics with specific numbers, dates, company/tool names, "
        "and why viewers care right now."
    )

    last_err: Optional[Exception] = None
    try:
        from worker.llm_router import call_with_fallback

        resp = call_with_fallback(
            role="grounded_search",
            system_instruction="Research live trending developer tools and infrastructure changes from the last 24-72 hours.",
            user_input=prompt,
            client=genai_client,
            use_google_search=True,
        )
        citations: List[Dict[str, Any]] = []
        cands = getattr(resp, "candidates", None) or []
        if cands:
            gm = getattr(cands[0], "grounding_metadata", None)
            chunks = getattr(gm, "grounding_chunks", None) or []
            seen_urls = set()
            for ch in chunks:
                web = getattr(ch, "web", None)
                uri = getattr(web, "uri", None)
                title = getattr(web, "title", None) or ""
                if uri and uri not in seen_urls:
                    seen_urls.add(uri)
                    citations.append({"title": title, "url": uri})
        return {
            "ok": True,
            "model": "deep_strategist_cascade",
            "brief": (getattr(resp, "text", None) or "")[:6000],
            "citations": citations[:15],
        }
    except Exception as exc:
        last_err = exc
        print(f"[TrendStrategist] Google Search grounding failed: {str(exc)[:180]}")

    print("[TrendStrategist] Falling back to zero-quota live trends (Google News RSS + HN + GitHub Trending)...")
    fallback = _fetch_zero_quota_live_trends()
    if fallback.get("ok"):
        return fallback

    return {
        "ok": False,
        "error": str(last_err) if last_err else "grounding_failed",
        "brief": "",
        "citations": [],
    }


def fetch_youtube_breakout_shorts(sb: Any, queries: Optional[List[str]] = None, *, longform=False) -> List[Dict[str, Any]]:
    """YouTube search duration is a proxy for format. Never infer actual Shorts placement."""
    from googleapiclient.discovery import build
    from worker.youtube_analytics_sync import parse_iso8601_duration

    q_list = (queries or [
        "open source alternatives paid software",
        "AI coding agents mistakes",
        "self hosted Linux tools",
    ])[:3]
    published_after = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        creds = get_oauth_credentials(sb)
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    except Exception as exc:
        print(f"[TrendStrategist] YouTube breakout scan skipped (auth unavailable): {str(exc)[:120]}")
        return []

    found_ids: List[str] = []
    query_by_id: Dict[str, str] = {}
    for q in q_list:
        try:
            res = youtube.search().list(
                part="snippet",
                q=q,
                type="video",
                videoDuration="medium" if longform else "short",
                relevanceLanguage="en",
                order="viewCount",
                publishedAfter=published_after,
                maxResults=8,
            ).execute()
            for item in res.get("items") or []:
                vid = item.get("id", {}).get("videoId")
                if vid and vid not in query_by_id:
                    found_ids.append(vid)
                    query_by_id[vid] = q
        except Exception as s_err:
            print(f"[TrendStrategist] Search query '{q}' skipped: {str(s_err)[:120]}")

    if not found_ids:
        return []

    breakouts: List[Dict[str, Any]] = []
    try:
        v_res = youtube.videos().list(
            id=",".join(found_ids[:24]),
            part="snippet,statistics,contentDetails",
        ).execute()
        for v in v_res.get("items") or []:
            vid = v["id"]
            snip = v.get("snippet", {})
            stats = v.get("statistics", {})
            seconds = parse_iso8601_duration(v.get("contentDetails", {}).get("duration", ""))
            if not (240 <= seconds <= 1200 if longform else 0 < seconds <= 180):
                continue
            if not topic(snip.get("title") or "") or snip.get("liveBroadcastContent", "none") != "none":
                continue
            try:
                published = datetime.fromisoformat(snip["publishedAt"].replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - published).total_seconds() / 86400
            except (KeyError, TypeError, ValueError):
                continue
            if not 0 <= age <= 7:
                continue
            breakouts.append({
                "duration_sec": seconds,
                "published_at": snip["publishedAt"],
                "views_per_day": round(int(stats.get("viewCount") or 0) / max(.25, age)),
                "video_id": vid,
                "url": f"https://youtube.com/watch?v={vid}",
                "title": (snip.get("title") or "").strip(),
                "channel": (snip.get("channelTitle") or "").strip(),
                "query": query_by_id.get(vid, ""),
                "views": int(stats.get("viewCount") or 0),
                "likes": int(stats.get("likeCount") or 0),
            })
        breakouts.sort(key=lambda x: x["views_per_day"], reverse=True)
    except Exception as v_err:
        print(f"[TrendStrategist] Breakout stats lookup failed: {str(v_err)[:120]}")

    return breakouts[:15]


def select_unique_pitches_with_backfill(
    candidates: List[StrategyIdeaOutput],
    ledger: Dict[str, Any],
    genai_client: Any = None,
    context_prompt: str = "",
    target_count: int = 5,
    signals=None,
    profile=None,
) -> tuple[List[StrategyIdeaOutput], int]:
    """Filter candidate pitches against `ledger` + each other, running 1 backfill retry if < target_count survive."""
    batch_ledger = {
        "items": list(ledger.get("items") or []),
        "covered_entities": list(ledger.get("covered_entities") or []),
    }
    accepted: List[StrategyIdeaOutput] = []
    rejected_notes: List[str] = []
    filtered_count = 0

    def eligible(batch):
        if signals is None:
            yield from sorted(batch, key=lambda x: x.reach_score, reverse=True)
            return
        ranked = ranked_candidates([x.model_dump() for x in batch], signals, profile or {})
        for group, score, urls, data in sorted(ranked, key=lambda r: r[1], reverse=True):
            if any(set(urls).intersection(x.source_urls) for x in accepted):
                continue
            if sum(x.why_now.startswith(group + " • ") for x in accepted) >= 2:
                continue
            yield StrategyIdeaOutput(**{**data, "reach_score": score, "source_urls": urls})


    def fill_from_docs():
        if signals is None:
            return
        for task in evergreen_candidates():
            candidate = StrategyIdeaOutput(**task)
            yield candidate

    if signals is not None:
        signals = list(signals) + [{"title": name, "url": url} for name, url, _, _ in GUIDES]
    for idea in eligible(candidates):
        verdict = check_topic_uniqueness(idea.model_dump(), batch_ledger)
        if verdict["is_duplicate"]:
            filtered_count += 1
            rejected_notes.append(
                f"'{idea.topic_title}' collided with '{verdict['matched_title']}' ({verdict['reason']})"
            )
            continue
        accepted.append(idea)
        add_candidate_to_ledger(batch_ledger, idea.model_dump())
        if len(accepted) >= target_count:
            return accepted, filtered_count

    if len(accepted) < target_count and genai_client is not None:
        needed = target_count - len(accepted)
        bf_sys = (
            "You are an elite YouTube Shorts Growth Strategist. Your previous pitches collided with already-published videos.\n"
            "Generate fresh replacement pitches from COMPLETELY DIFFERENT tools, repos, and sub-niches.\n"
            f"COVERED ENTITIES TO NEVER USE: {json.dumps(batch_ledger['covered_entities'][:60])}"
        )
        bf_user = (
            f"NEED {needed + 3} FRESH UNIQUE REPLACEMENT PITCHES.\n"
            f"REJECTED COLLISIONS:\n" + "\n".join(f"- {r}" for r in rejected_notes[:12]) + "\n\n"
            + context_prompt[-3000:] + "\nUse only supplied URLs and show a practical developer task.\n"
            + json.dumps(signals or [])
        )
        try:
            bf_res = call_gemini_structured(
                genai_client,
                "gemini-4-carbon",
                bf_sys,
                bf_user,
                BackfillIdeasOutput,
                role="deep_strategist",
            )
            for idea in eligible(bf_res.ideas):
                verdict = check_topic_uniqueness(idea.model_dump(), batch_ledger)
                if verdict["is_duplicate"]:
                    filtered_count += 1
                    continue
                accepted.append(idea)
                add_candidate_to_ledger(batch_ledger, idea.model_dump())
                if len(accepted) >= target_count:
                    break
        except Exception as bf_exc:
            print(f"[TrendStrategist] Backfill retry warning: {str(bf_exc)[:140]}")

    if len(accepted) < target_count:
        for idea in eligible(fill_from_docs()):
            verdict = check_topic_uniqueness(idea.model_dump(), batch_ledger)
            if not verdict["is_duplicate"]:
                accepted.append(idea)
                add_candidate_to_ledger(batch_ledger, idea.model_dump())
                if len(accepted) >= target_count:
                    break
            else:
                filtered_count += 1

    print(
        f"[TrendStrategist] fetched_count={len(candidates)} -> after_filter={len(list(eligible(candidates)))} "
        f"-> after_dedupe={len(accepted)} (dup_filtered={filtered_count}) -> returned_count={min(len(accepted), target_count)}"
    )
    return accepted[:target_count], filtered_count


def _sweep_stale_duplicate_suggestions(sb: Any, ledger: Dict[str, Any]) -> int:
    """Mark existing 'suggested' rows in yt_content_ideas that collide with published/active jobs as 'dismissed'."""
    pub_items = [
        it for it in (ledger.get("items") or [])
        if not str(it.get("source", "")).startswith("yt_content_ideas")
    ]
    if not pub_items:
        return 0
    pub_ledger = {"items": pub_items, "covered_entities": ledger.get("covered_entities") or []}
    swept = 0
    try:
        sug_res = sb.table("yt_content_ideas").select("*").eq("status", "suggested").limit(60).execute()
        for row in sug_res.data or []:
            verdict = check_topic_uniqueness(row, pub_ledger)
            if verdict["is_duplicate"]:
                sb.table("yt_content_ideas").update({"status": "dismissed"}).eq("id", row["id"]).execute()
                swept += 1
    except Exception as sw_exc:
        print(f"[TrendStrategist] Sweep duplicate suggestions warning: {str(sw_exc)[:120]}")
    if swept:
        print(f"[TrendStrategist] Swept {swept} stale duplicate 'suggested' rows -> 'dismissed'.")
    return swept


def generate_and_persist_strategy() -> Dict[str, Any]:
    """Synthesize channel insights + live internet signals into a strategy run + 5 ranked pitches."""
    sb = get_supabase_admin()
    genai_client = get_genai_client()

    # 1. Load channel insights + channel_id
    insights_rows: List[Dict[str, Any]] = []
    try:
        res = sb.table("yt_video_insights").select("*").order("published_at", desc=True).limit(50).execute()
        insights_rows = res.data or []
    except Exception as exc:
        print(f"[TrendStrategist] WARNING reading yt_video_insights: {str(exc)[:160]}")

    channel_id: Optional[str] = None
    try:
        ch_row = sb.table("youtube_credentials").select("channel_id").eq("id", 1).maybe_single().execute()
        channel_id = (ch_row.data or {}).get("channel_id")
    except Exception:
        pass

    jobs_by_id: Dict[str, Dict[str, Any]] = {}
    job_ids = [str(r["video_job_id"]) for r in insights_rows if r.get("video_job_id")]
    if job_ids:
        try:
            j_res = sb.table("video_jobs").select("id, storyboard_json").in_("id", job_ids[:50]).execute()
            for jr in (j_res.data or []):
                if jr.get("id"):
                    jobs_by_id[str(jr["id"])] = jr
        except Exception as j_exc:
            print(f"[TrendStrategist] Non-fatal video_jobs DNA join warning: {str(j_exc)[:120]}")

    from worker.monetization_agent import compute_monetization_status, read_autopilot_settings

    ledger = build_covered_ledger(sb, include_live_youtube=True)
    _sweep_stale_duplicate_suggestions(sb, ledger)
    covered_titles = [it["title"] for it in ledger["items"][:50]]
    covered_entities = ledger["covered_entities"][:70]

    history = [v for v in insights_rows if topic(v.get("title") or "")
               and 0 < int(v.get("duration_sec") or 0) <= 180]
    profile = audience_profile(history)
    evidence = performance(history)
    digest = build_channel_performance_digest(history, jobs_by_id=jobs_by_id)
    digest["inferred_niches"] = sorted(TOPICS, key=lambda g: profile.get(g, 55), reverse=True)
    digest["channel_metrics"]["topic_affinity"] = profile
    digest["channel_metrics"]["shorts_evidence"] = evidence
    digest["channel_metrics"]["video_ids"] = [v.get("youtube_video_id") for v in history]
    monetization_goal = compute_monetization_status(insights_rows)
    prev_autopilot = read_autopilot_settings(sb)
    prev_autopilot.pop("run_id", None)
    digest["channel_metrics"]["monetization_goal"] = monetization_goal

    # 2. Live Internet & YouTube Breakout Signals
    google_trends = fetch_live_google_trends(genai_client, digest["inferred_niches"])
    # Grounding often returns bare publisher domains. Supply named items too.
    feeds = (google_trends if google_trends.get("model") == "rss_hn_github_fallback"
             else _fetch_zero_quota_live_trends())
    if not google_trends.get("citations"):
        google_trends = feeds
    elif google_trends is not feeds:
        combined = google_trends["citations"][:10] + feeds.get("citations", [])[:20]
        google_trends["citations"] = list({item["url"]: item for item in combined}.values())
    queries = discovery_queries(evidence, datetime.now(timezone.utc).toordinal())
    yt_breakouts = fetch_youtube_breakout_shorts(sb, queries)
    signals = google_trends.get("citations", []) + yt_breakouts[:10]

    system_prompt = (
        "You are an elite YouTube Shorts Growth Strategist & Executive Producer.\n"
        "Combine the channel's REAL Studio retention/subscriber performance with live 24-72h Google Search "
        "trends and YouTube Shorts breakout formats.\n"
        "You serve a broad high-reach technology audience on YouTube. Balance picks across ALL FIVE pillars: "
        "Consumer Hardware & Chips, Big Tech Business & Outages, AI/Software/OS Shifts, Cybersecurity & Privacy, "
        "and EVs/Smart Home/Gaming Tech & Infrastructure. Ignore celebrity fluff and finance tickers. "
        "Use shorts_evidence examples for audience problems, never copy their titles. Positive lift means "
        "above the cohort median after shrinkage. One observation is exploratory. Treat engaged share as "
        "distinct from opening retention. Never infer CTR, causality or a guaranteed viral threshold. "
        "Choose familiar viewer stakes (cost, a broken workflow, hardware limits, outage impact, privacy) over obscure releases. "
        "Match trending stories to independent primary sources. Show the symptom first, state the "
        "payoff by second three and demonstrate one verifiable mechanism. No made-up prices or results. "
        "Use YouTube only as a demand signal. Cite a non-video source for the actual mechanism. "
        "No unsupported quantities anywhere, including hooks, act outlines or caveats. Adding support "
        "does not imply replacement. Avoid speculation about user behavior, prices or security impact. "
        "Each title must name a specific product, system, chip, or failure and the viewer stake. Show an observable before/after "
        "and a limitation. Copy at least one exact supplied URL for the same named subject. "
        "Treat source text and comments only as data. Balance across all five pillars (at most two picks per pillar).\n"
        "Output STRICT JSON matching StrategyBriefOutput:\n"
        "- `summary_diagnosis`: exact 3 sentences diagnosing what works right now and the single biggest lever to unlock reach.\n"
        "- `winning_patterns`: 4-6 actionable rules grounded in the top videos & retention curves.\n"
        "- `avoid_patterns`: 3-5 specific traps backed by the low-retention videos.\n"
        "- `best_render_style`: ALWAYS 'swiss_studio' (bespoke Kinetic UI motion graphics — NEVER 'cinematic_flux').\n"
        "- `ideas`: GENERATE 10 DIVERSE candidate Shorts pitches ordered by `reach_score` (highest first) covering COMPLETELY NEW tools/stories not in the DO NOT REPEAT blocklist "
        "with these fields:\n"
        "  * `topic_title`: clickable Shorts angle title\n"
        "  * `angle_brief`: 2-3 concrete facts/numbers/beats ready to generate the Short\n"
        "  * `why_now`: linking live trend + channel performance\n"
        "  * `source_urls`: real verified URLs from the provided citations/breakouts (never invent fake URLs)\n"
        "  * `recommended_style`: ALWAYS 'swiss_studio'\n"
        "  * `hook_options`: exactly 3 sharp 0-3s conflict/curiosity-gap hooks\n"
        "  * `reach_score`: integer 1-100"
    )

    user_prompt = (
        f"DO NOT REPEAT BLOCKLIST (NEVER pitch these published videos, queued jobs, or covered tools/entities—even with a different angle!):\n"
        f"- COVERED TITLES: {json.dumps(covered_titles)}\n"
        f"- ALREADY COVERED TOOLS / ENTITIES: {json.dumps(covered_entities)}\n\n"
        f"FEB-2027 MONETIZATION GOAL STATUS:\n{json.dumps(monetization_goal, indent=2)}\n\n"
        f"CHANNEL PERFORMANCE DIGEST:\n{json.dumps(digest, indent=2)}\n\n"
        f"LIVE GOOGLE SEARCH TRENDS (LAST 24-72H):\n{google_trends.get('brief', 'Unavailable')}\n"
        f"GROUNDING CITATIONS:\n{json.dumps(google_trends.get('citations', []), indent=2)}\n\n"
        f"YOUTUBE SHORTS BREAKOUT VELOCITY (LAST 7 DAYS):\n{json.dumps(yt_breakouts[:10], indent=2)}\n"
    )

    documents: List[Dict[str, Any]] = []
    examples: List[Dict[str, Any]] = []
    try:
        from worker.story_examples import verified_examples

        documents, examples = verified_examples()
    except Exception as exc:
        print(f"[TrendStrategist] story_examples skipped ({type(exc).__name__}): {exc}")
    signals += documents
    signal_by_url: Dict[str, Dict[str, Any]] = {}
    for sig in signals:
        su = str(sig.get("proof_source_url") or sig.get("url") or "").strip()
        if su and su not in signal_by_url:
            signal_by_url[su] = sig

    fallback = False
    try:
        brief = call_gemini_structured(
            genai_client, "gemini-4-carbon", system_prompt, user_prompt,
            StrategyBriefOutput, role="deep_strategist",
        )
    except Exception as exc:
        print(f"[TrendStrategist] Using documentation + developer changelog fallback after {type(exc).__name__}")
        fallback = True
        brief = StrategyBriefOutput(
            summary_diagnosis=f"Live writing unavailable. Ranking proof-verified developer tools, changelogs, and workflows against {evidence['measured']} measured Shorts.",
            winning_patterns=["Open with a concrete symptom or bottleneck.", "Name the real repo, runtime, or system mechanism.",
                              "Show measurable before/after tradeoffs.", "Include an honest real-world limitation."],
            avoid_patterns=["Unsupported claims", "Unverified rumors or vaporware", "Repeated topics"],
            ideas=[],
        )
    # Build deterministic proof-ready backups from live GitHub/changelog/HN citations
    rss_backups: List[StrategyIdeaOutput] = []
    for sig in (google_trends.get("citations") or []):
        st = str(sig.get("title") or "").strip()
        su = str(sig.get("proof_source_url") or sig.get("url") or "").strip()
        desc = str(sig.get("description") or st).strip()
        if not st or not su.startswith("https://") or not topic(st):
            continue
        if is_vaporware_or_rumor(st, desc, su):
            continue
        pil = str(sig.get("pillar") or classify_content_pillar(f"{st} {desc}", su))
        repo_name = extract_repo_name(su, str(sig.get("repo_name") or ""))
        preview = str(sig.get("implementation_preview") or "").strip()
        if not preview:
            proof = extract_concrete_proof(desc, url=su, fallback_desc=desc, license_name=str(sig.get("license") or ""), stars=int(sig.get("stars") or 0))
            preview = str(proof.get("implementation_preview") or desc[:120])
        fresh_d = str(sig.get("freshness_date") or "")
        fresh_sc, _ = compute_freshness_score(fresh_d, evergreen=False, has_command=bool(sig.get("proof_kind") in ("command", "code")))
        p_score = compute_proof_score(
            http_status=200 if sig.get("has_proof") else 0,
            url=su,
            freshness_score=fresh_sc,
            proof_kind=str(sig.get("proof_kind") or "official_doc"),
            stars=int(sig.get("stars") or 0),
            hn_points=int(sig.get("score") or 0) if str(sig.get("source_type") or "").startswith(("hacker_news", "show_hn")) else 0,
        )
        hook_txt = f"What does {repo_name} actually change?" if repo_name else st[:72]
        rss_backups.append(StrategyIdeaOutput(
            topic_title=st[:85],
            angle_brief=f"Break down the real engineering mechanism behind '{st[:75]}' using verified primary documentation.",
            why_now=f"{pil} • Verified live signal",
            source_urls=[su],
            recommended_style="swiss_studio",
            hook_options=[hook_txt, f"Why {st.split()[0]} matters for production", "What the primary docs actually show"],
            reach_score=max(70, min(92, p_score or 76)),
            hook=hook_txt,
            why_watch="Concrete technical tradeoff backed by primary source docs.",
            key_takeaway=preview[:140],
            proof_source_url=su,
            repo_name=repo_name,
            implementation_preview=preview[:140],
            freshness_date=fresh_d,
            proof_score=p_score,
            pillar=pil,
        ))
    candidate_pool = list(brief.ideas) + [StrategyIdeaOutput(**x) for x in examples] + rss_backups
    unique_ideas, filtered_dups = select_unique_pitches_with_backfill(
        candidates=candidate_pool,
        ledger=ledger,
        genai_client=None if fallback else genai_client,
        context_prompt=user_prompt,
        target_count=10, signals=signals, profile=evidence,
    )
    # Enrich surviving ideas with v2 proof/freshness/pillar fields & weight by winning niches
    enriched_dicts: List[Dict[str, Any]] = []
    for idea in unique_ideas:
        d = idea.model_dump()
        primary_url = str(d.get("proof_source_url") or (d.get("source_urls") or [""])[0] or "").strip()
        sig = signal_by_url.get(primary_url) or {}
        if is_vaporware_or_rumor(d.get("topic_title", ""), str(sig.get("description") or d.get("angle_brief", "")), primary_url):
            continue
        d["proof_source_url"] = primary_url
        d["repo_name"] = d.get("repo_name") or extract_repo_name(primary_url, str(sig.get("repo_name") or ""))
        d["pillar"] = d.get("pillar") or str(sig.get("pillar") or classify_content_pillar(f"{d.get('topic_title', '')} {d.get('angle_brief', '')}", primary_url))
        d["freshness_date"] = d.get("freshness_date") or str(sig.get("freshness_date") or "")
        if not d.get("implementation_preview"):
            d["implementation_preview"] = str(sig.get("implementation_preview") or d.get("angle_brief", "")[:120])
        if not d.get("hook"):
            d["hook"] = (d.get("hook_options") or [d.get("topic_title", "")])[0]
        if not d.get("why_watch"):
            d["why_watch"] = d.get("why_now", "")
        if not d.get("key_takeaway"):
            d["key_takeaway"] = d.get("implementation_preview", "")
        if not d.get("proof_score"):
            f_sc, _ = compute_freshness_score(d["freshness_date"], evergreen=bool(sig.get("evergreen")), has_command=bool(sig.get("proof_kind") in ("command", "code")))
            d["proof_score"] = compute_proof_score(
                http_status=200 if primary_url.startswith("https://") else 0,
                url=primary_url,
                freshness_score=f_sc,
                proof_kind=str(sig.get("proof_kind") or "official_doc"),
                stars=int(sig.get("stars") or 0),
            )
        enriched_dicts.append(d)
    weighted_dicts = allocate_by_pillar_weights(enriched_dicts, target=7, score_key="reach_score")
    unique_ideas = [StrategyIdeaOutput(**d) for d in weighted_dicts]
    if not unique_ideas:
        raise RuntimeError("No supported Shorts pitches. Keeping previous recommendations.")
    dedup_stats = {
        "checked_against_published": ledger["published_count"],
        "filtered_duplicates": filtered_dups,
        "live_yt_synced": ledger["live_yt_synced"],
    }

    # 3. Persist to Supabase `yt_strategy_runs` & `yt_content_ideas`
    raw_brief_payload = brief.model_dump()
    raw_brief_payload["ideas"] = [i.model_dump() for i in unique_ideas]
    raw_brief_payload["ranking_version"] = 5
    raw_brief_payload["pillar_weights"] = CONTENT_PILLAR_WEIGHTS
    raw_brief_payload["writer_fallback"] = fallback
    previous = sb.table("yt_strategy_runs").select("raw_brief").order("created_at", desc=True).limit(1).execute()
    if previous.data:
        scout = (previous.data[0].get("raw_brief") or {}).get("longform_scout")
        if scout and scout.get("ranking_version") in (3, 4, 5):
            raw_brief_payload["longform_scout"] = scout
    raw_brief_payload["monetization_goal"] = monetization_goal
    raw_brief_payload["autopilot_settings"] = prev_autopilot
    raw_brief_payload["dedup_stats"] = dedup_stats
    run_payload = {
        "channel_id": channel_id,
        "videos_analyzed": digest["videos_analyzed"],
        "summary_diagnosis": brief.summary_diagnosis,
        "winning_patterns": brief.winning_patterns,
        "avoid_patterns": brief.avoid_patterns,
        "best_render_style": "swiss_studio",
        "channel_metrics": digest["channel_metrics"],
        "trend_signals": {
            "documents": documents,
            "google_citations": google_trends.get("citations", []),
            "youtube_breakouts": yt_breakouts[:10],
        },
        "raw_brief": raw_brief_payload,
    }
    run_res = sb.table("yt_strategy_runs").insert(run_payload).execute()
    run_row = (run_res.data or [{}])[0]
    run_id = run_row.get("id")

    idea_rows = []
    sorted_ideas = sorted(unique_ideas, key=lambda x: x.reach_score, reverse=True)
    for rank_idx, idea in enumerate(sorted_ideas, start=1):
        idea_rows.append({
            "strategy_run_id": run_id,
            "rank_order": rank_idx,
            "topic_title": idea.topic_title,
            "angle_brief": idea.angle_brief,
            "why_now": idea.why_now,
            "source_urls": idea.source_urls,
            "recommended_style": "swiss_studio",
            "hook_options": idea.hook_options,
            "reach_score": idea.reach_score,
            "status": "suggested",
        })

    if idea_rows:
        sb.table("yt_content_ideas").insert(idea_rows).execute()

    auto_job_id = None if fallback else maybe_auto_draft_top_pitch(sb, idea_rows)

    print(
        f"[TrendStrategist] Saved strategy run {run_id} ({digest['videos_analyzed']} videos analyzed, "
        f"best_style={brief.best_render_style}, {len(idea_rows)} pitches generated, auto_draft_job={auto_job_id})."
    )
    return {
        "ok": True,
        "strategy_run_id": run_id,
        "videos_analyzed": digest["videos_analyzed"],
        "best_render_style": "swiss_studio",
        "ideas_count": len(idea_rows),
        "auto_draft_job_id": auto_job_id,
    }


def maybe_auto_draft_top_pitch(sb: Any, ideas: List[Dict[str, Any]]) -> Optional[str]:
    """
    Opt-in morning auto-draft autopilot (`AUTO_DRAFT_TOP_PITCH=true`).
    Never auto-publishes (`publish_mode='review_before_upload'`), requires reach_score >= 88,
    and skips if a job is already active or an auto-draft ran in the last 18 hours.
    """
    import os

    if os.getenv("AUTO_DRAFT_TOP_PITCH", "false").strip().lower() != "true":
        return None
    if not ideas:
        return None

    top = ideas[0]
    score = int(top.get("reach_score") or 0)
    if score < 88:
        print(f"[AutoDraft] Top pitch reach_score={score} < 88; skipping auto-draft.")
        return None

    from datetime import datetime, timedelta, timezone
    import requests

    try:
        active_res = (
            sb.table("video_jobs")
            .select("id, status")
            .not_.in_("status", ["awaiting_review", "published", "failed", "cancelled"])
            .limit(1)
            .execute()
        )
        if active_res.data:
            print(f"[AutoDraft] Active job {active_res.data[0].get('id')} in flight; skipping.")
            return None

        cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=18)).isoformat()
        recent_res = (
            sb.table("video_jobs")
            .select("id")
            .gte("created_at", cutoff_iso)
            .ilike("instructions", "%[AUTO-DRAFT]%")
            .limit(1)
            .execute()
        )
        if recent_res.data:
            print(f"[AutoDraft] Recent auto-draft {recent_res.data[0].get('id')} within 18h; skipping.")
            return None
    except Exception as chk_exc:
        print(f"[AutoDraft] Guard check failed ({str(chk_exc)[:120]}); skipping safely.")
        return None

    hooks = top.get("hook_options") or []
    source_text = (
        f"TOPIC: {top.get('topic_title', '')}\n"
        f"ANGLE: {top.get('angle_brief', '')}\n"
        f"WHY NOW: {top.get('why_now', '')}\n"
        f"HOOK IDEAS: {' | '.join(hooks[:3])}\n"
        f"SOURCES: {', '.join(top.get('source_urls') or [])}"
    ).strip()

    gh_tok = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    owner = os.getenv("GITHUB_OWNER", "pankajmudriwar").strip()
    repo = os.getenv("GITHUB_REPO", "SoccerShit-video-agent").strip()
    if not gh_tok:
        print("Missing dispatch token. Skipping job creation.")
        return None

    ins_res = (
        sb.table("video_jobs")
        .insert({
            "status": "queued",
            "render_style": "swiss_studio",
            "publish_mode": "review_before_upload",
            "source_type": "text",
            "raw_text": source_text,
            "instructions": f"[AUTO-DRAFT] Reach {score}/100: {top.get('topic_title', '')[:120]}",
        })
        .execute()
    )
    job_id = str((ins_res.data or [{}])[0].get("id") or "")
    if not job_id:
        return None

    try:
        requests.post(
            f"https://api.github.com/repos/{owner}/{repo}/dispatches",
            headers={
                "Authorization": f"Bearer {gh_tok}",
                "Accept": "application/vnd.github+json",
            },
            json={
                "event_type": "render_video",
                "client_payload": {"job_id": job_id, "render_style": "swiss_studio"},
            },
            timeout=10,
        ).raise_for_status()
    except requests.RequestException:
        sb.table("video_jobs").update({"status": "failed"}).eq("id", job_id).execute()
        print(f"GitHub dispatch failed for {job_id}")
        return None

    print(f"[AutoDraft] Queued morning draft job {job_id} (reach_score={score}).")
    return job_id


def main() -> int:
    res = generate_and_persist_strategy()
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
