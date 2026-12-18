"""
Feb-2027 Monetization Goal Engine & Autonomous Publisher (`worker/monetization_agent.py`).
- Hard-targets Feb 1, 2027 YPP threshold: 1,000 subscribers + 10,000,000 90-day engaged Shorts views.
- Computes live gap, required daily engaged views, and hook-hold bottleneck diagnosis.
- Runs safe autonomous publishing cycles (respecting AUTOPILOT_MODE, AUTOPILOT_INTERVAL_HOURS,
  AUTOPILOT_MIN_QA_SCORE=88, and yielding priority to any active manual job).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.config import get_supabase_admin

TARGET_SUBSCRIBERS = 1000
TARGET_ENGAGED_VIEWS_90D = 10_000_000
YPP_DEADLINE_ISO = "2027-02-01"
DEFAULT_AUTOPILOT_SETTINGS: Dict[str, Any] = {
    "mode": "off",           # "off" | "draft_only" | "auto_publish"
    "interval_hours": 4,     # 2 | 4 | 6 | 8
    "min_qa_score": 88,
}
ACTIVE_JOB_STATUSES = [
    "queued",
    "scripting",
    "audio",
    "syncing",
    "directing",
    "rendering",
    "qa_check",
    "strategizing",
    "uploading",
]


def compute_monetization_status(
    insights: List[Dict[str, Any]],
    channel_stats: Optional[Dict[str, Any]] = None,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute Feb 1, 2027 YPP countdown, subscriber/view gaps, and hook-hold bottleneck diagnosis."""
    now = now_utc or datetime.now(timezone.utc)
    deadline_dt = datetime(2027, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
    days_remaining = max(0, (deadline_dt - now).days)

    stats = channel_stats or {}
    sub_from_stats = int(stats.get("subscriber_count") or 0)
    sub_from_insights = sum(int(v.get("subscribers_gained") or 0) for v in insights)
    current_subs = max(sub_from_stats, sub_from_insights)

    current_engaged_90d = sum(int(v.get("engaged_views") or 0) for v in insights)
    measured = [v for v in insights if float(v.get("avg_view_percentage") or 0) > 0]
    hook_pool = measured or insights
    tot_views = sum(int(v.get("views") or 0) for v in hook_pool)
    tot_eng = sum(int(v.get("engaged_views") or 0) for v in hook_pool)
    avg_hook_hold = round((tot_eng / tot_views) * 100.0, 2) if tot_views > 0 else 0.0
    avg_ret = (
        round(sum(float(v.get("avg_view_percentage") or 0) for v in measured) / len(measured), 2)
        if measured
        else 0.0
    )

    subs_gap = max(0, TARGET_SUBSCRIBERS - current_subs)
    views_gap = max(0, TARGET_ENGAGED_VIEWS_90D - current_engaged_90d)
    req_daily_views = round(views_gap / max(1, days_remaining))

    if avg_hook_hold < 65.0:
        diagnosis = (
            f"Hook Hold {avg_hook_hold:.1f}% is below viral 65% breakout threshold—"
            "show the developer problem in frame one and test an earlier result."
        )
    elif avg_ret < 95.0:
        diagnosis = (
            f"Hook Hold is healthy ({avg_hook_hold:.1f}%), but Avg Retention ({avg_ret:.1f}%) needs tighter 38-44s "
            "storytelling and stronger loop payoffs."
        )
    else:
        diagnosis = (
            f"Retention ({avg_ret:.1f}%) & Hook Hold ({avg_hook_hold:.1f}%) are breakout-ready—"
            "scale upload cadence and double down on top outlier formats."
        )

    return {
        "deadline": YPP_DEADLINE_ISO,
        "days_remaining": days_remaining,
        "target_subscribers": TARGET_SUBSCRIBERS,
        "current_subscribers": current_subs,
        "subs_gap": subs_gap,
        "target_engaged_views_90d": TARGET_ENGAGED_VIEWS_90D,
        "current_engaged_views_90d": current_engaged_90d,
        "engaged_views_gap": views_gap,
        "required_daily_engaged_views": req_daily_views,
        "current_avg_hook_hold": avg_hook_hold,
        "current_avg_retention": avg_ret,
        "target_hook_hold": 65.0,
        "target_retention": 100.0,
        "bottleneck_diagnosis": diagnosis,
    }


def read_autopilot_settings(sb: Any) -> Dict[str, Any]:
    """Read Autopilot settings from latest yt_strategy_runs.raw_brief.autopilot_settings + env overrides."""
    settings = dict(DEFAULT_AUTOPILOT_SETTINGS)
    try:
        res = (
            sb.table("yt_strategy_runs")
            .select("id, raw_brief, channel_metrics")
            .order("created_at", desc=True)
            .limit(1)
            .maybe_single()
            .execute()
        )
        if "topic_affinity" in ((res.data or {}).get("channel_metrics") or {}):
            settings["run_id"] = res.data.get("id")
        raw_brief = (res.data or {}).get("raw_brief")
        if isinstance(raw_brief, dict) and isinstance(raw_brief.get("autopilot_settings"), dict):
            saved = raw_brief["autopilot_settings"]
            if saved.get("mode") in ("off", "draft_only", "auto_publish"):
                settings["mode"] = saved["mode"]
            if saved.get("interval_hours") in (2, 4, 6, 8):
                settings["interval_hours"] = int(saved["interval_hours"])
            if saved.get("min_qa_score") is not None:
                settings["min_qa_score"] = int(saved["min_qa_score"])
    except Exception:
        pass

    env_mode = os.getenv("AUTOPILOT_MODE", "").strip().lower()
    if env_mode in ("paused", "manual", "disabled"):
        settings["mode"] = "off"
    elif env_mode in ("off", "draft_only", "auto_publish"):
        settings["mode"] = env_mode
    env_int = os.getenv("AUTOPILOT_INTERVAL_HOURS", "").strip()
    if env_int.isdigit() and int(env_int) in (2, 4, 6, 8):
        settings["interval_hours"] = int(env_int)
    env_qa = os.getenv("AUTOPILOT_MIN_QA_SCORE", "").strip()
    if env_qa.isdigit():
        settings["min_qa_score"] = int(env_qa)
    return settings


def run_autopilot_cycle(sb: Any = None, now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Execute one autonomous monetization-driven scheduling & publishing cycle.
    Always yields to active manual jobs and enforces interval_hours + min_qa_score.
    """
    import requests

    sb = sb or get_supabase_admin()
    now = now_utc or datetime.now(timezone.utc)
    settings = read_autopilot_settings(sb)
    mode = settings["mode"]
    interval_hours = int(settings["interval_hours"])
    min_qa = int(settings["min_qa_score"])

    if mode == "off":
        print("[Autopilot] Mode is 'off'; exiting cleanly.")
        return {"action": "skipped", "reason": "autopilot_off", "settings": settings}

    # 1. Yield to any active manual or automated job in flight
    active_res = (
        sb.table("video_jobs")
        .select("id, status")
        .in_("status", ACTIVE_JOB_STATUSES)
        .limit(1)
        .execute()
    )
    if active_res.data:
        aid = active_res.data[0].get("id")
        print(f"[Autopilot] Active job {aid} in flight; yielding priority.")
        return {"action": "skipped", "reason": "active_job_in_flight", "active_job_id": aid}

    # 2. Enforce cadence interval_hours since last job creation
    recent_res = (
        sb.table("video_jobs")
        .select("id, created_at, yt_title")
        .order("created_at", desc=True)
        .limit(10)
        .execute()
    )
    recent_jobs = recent_res.data or []
    if recent_jobs and recent_jobs[0].get("created_at"):
        try:
            last_dt = datetime.fromisoformat(str(recent_jobs[0]["created_at"]).replace("Z", "+00:00"))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            if (now - last_dt) < timedelta(hours=interval_hours):
                print(f"[Autopilot] Interval {interval_hours}h not elapsed since {last_dt.isoformat()}; skipping.")
                return {"action": "skipped", "reason": "interval_not_elapsed"}
        except Exception:
            pass

    # 3. Pre-queue duplicate guard: sweep stale 'suggested' pitches against published/active ledger
    from worker.topic_dedup import build_covered_ledger, check_topic_uniqueness

    ledger = build_covered_ledger(sb, include_live_youtube=True)
    pub_items = [
        it for it in (ledger.get("items") or [])
        if str(it.get("source", "")) != "yt_content_ideas:suggested"
    ]
    pub_ledger = {"items": pub_items, "covered_entities": ledger.get("covered_entities") or []}

    def _pick_first_unique(candidates: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        for cand in candidates:
            from worker.audience import topic
            if not cand.get("source_urls") or not topic(f"{cand.get('topic_title', '')} {cand.get('angle_brief', '')}"):
                continue
            verdict = check_topic_uniqueness(cand, pub_ledger)
            if verdict["is_duplicate"]:
                cid = cand.get("id")
                print(
                    f"[Autopilot] Skipping duplicate idea '{cand.get('topic_title')}' "
                    f"(matched '{verdict['matched_title']}', reason={verdict['reason']})."
                )
                if cid:
                    try:
                        sb.table("yt_content_ideas").update({"status": "dismissed"}).eq("id", cid).execute()
                    except Exception:
                        pass
                continue
            return cand
        return None

    def current_ideas(run_id):
        if not run_id:
            return []
        return (sb.table("yt_content_ideas").select("*")
                .eq("strategy_run_id", run_id).eq("status", "suggested")
                .order("reach_score", desc=True).limit(15).execute().data or [])

    chosen = _pick_first_unique(current_ideas(settings.get("run_id")))
    if not chosen:
        from worker.trend_strategist import generate_and_persist_strategy

        refreshed = generate_and_persist_strategy()
        if refreshed.get("auto_draft_job_id"):
            return {"action": "skipped", "reason": "draft_already_queued"}
        chosen = _pick_first_unique(current_ideas(refreshed.get("strategy_run_id")))

    if not chosen:
        print("[Autopilot] No eligible unique suggested pitches available.")
        return {"action": "skipped", "reason": "no_pitches_available"}

    idea_id = chosen.get("id")
    publish_mode = "auto_public" if mode == "auto_publish" else "review_before_upload"
    render_style = "swiss_studio"
    hooks = chosen.get("hook_options") or []
    source_text = (
        f"TOPIC: {chosen.get('topic_title', '')}\n"
        f"ANGLE: {chosen.get('angle_brief', '')}\n"
        f"WHY NOW: {chosen.get('why_now', '')}\n"
        f"HOOK IDEAS: {' | '.join(hooks[:3])}\n"
        f"SOURCES: {', '.join(chosen.get('source_urls') or [])}"
    ).strip()

    gh_tok = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    owner = os.getenv("GITHUB_OWNER", "pankajmudriwar").strip()
    repo = os.getenv("GITHUB_REPO", "SoccerShit-video-agent").strip()
    if not gh_tok:
        print("Missing dispatch token. Skipping job creation.")
        return {"action": "error", "reason": "no_token"}

    ins_res = (
        sb.table("video_jobs")
        .insert({
            "status": "queued",
            "render_style": render_style,
            "publish_mode": publish_mode,
            "source_type": "text",
            "raw_text": source_text,
            "storyboard_json": {"meta": {"min_qa_score": min_qa}},
            "instructions": f"[AUTOPILOT min_qa={min_qa}] {chosen.get('topic_title', '')[:140]}",
        })
        .execute()
    )
    job_id = str((ins_res.data or [{}])[0].get("id") or "")
    if not job_id:
        return {"action": "error", "reason": "insert_failed"}

    try:
        requests.post(
            f"https://api.github.com/repos/{owner}/{repo}/dispatches",
            headers={
                "Authorization": f"Bearer {gh_tok}",
                "Accept": "application/vnd.github+json",
            },
            json={
                "event_type": "render_video",
                "client_payload": {"job_id": job_id, "render_style": render_style},
            },
            timeout=10,
        ).raise_for_status()
    except requests.RequestException:
        sb.table("video_jobs").update({"status": "failed"}).eq("id", job_id).execute()
        print(f"GitHub dispatch failed for {job_id}")
        return {"action": "error", "reason": "dispatch_failed"}

    if idea_id:
        sb.table("yt_content_ideas").update({"status": "queued"}).eq("id", idea_id).execute()

    print(f"[Autopilot] Dispatched job {job_id} (mode={mode}, style={render_style}, min_qa={min_qa}).")
    return {"action": "dispatched", "job_id": job_id, "mode": mode, "idea_id": idea_id}


def main() -> int:
    res = run_autopilot_cycle()
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
