"""
YouTube Studio Insights & Retention Sync Worker (`worker/youtube_analytics_sync.py`).

Reads real YouTube Data API v3 metadata/comments + YouTube Analytics API v2
performance & audience retention deciles for the connected channel, joins each
video back to `public.video_jobs` (`render_style`), and upserts into `public.yt_video_insights`.

Usage:
  python -m worker.youtube_analytics_sync
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
for _p in (str(WORKER_DIR), str(ROOT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from config import get_supabase_admin
from youtube_uploader import get_oauth_credentials

PACIFIC_TZ = ZoneInfo("America/Los_Angeles")


def parse_iso8601_duration(iso_dur: str) -> int:
    """Parse ISO 8601 duration (e.g. 'PT58S', 'PT1M12S', 'PT1H2M3S') into integer seconds."""
    if not iso_dur:
        return 0
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", iso_dur.strip(), re.IGNORECASE)
    if not m:
        return 0
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def compute_hook_hold_ratio(engaged_views: float, views: float) -> float:
    """Safely compute engagedViews / views rounded to 4 decimals (guarded against divide-by-zero)."""
    v = float(views or 0)
    ev = float(engaged_views or 0)
    if v <= 0:
        return 0.0
    return round(max(0.0, min(1.0, ev / v)), 4)


def compress_retention_deciles(rows: List[List[Any]]) -> List[Dict[str, float]]:
    """
    Compress YouTube Analytics `elapsedVideoTimeRatio` (0.0..1.0) & `audienceWatchRatio`
    rows into 10 clean decile checkpoints (`10%..100%`).
    """
    if not rows:
        return []

    buckets: Dict[int, List[float]] = {d: [] for d in range(10, 101, 10)}
    for r in rows:
        if not r or len(r) < 2:
            continue
        try:
            elapsed = float(r[0])
            watch_ratio = float(r[1])
        except (TypeError, ValueError):
            continue
        pct_raw = elapsed * 100.0 if elapsed <= 1.01 else elapsed
        # Snap into nearest upper decile bucket 10, 20, ..., 100
        decile = min(100, max(10, int(((pct_raw + 5.0) // 10) * 10) or 10))
        buckets[decile].append(watch_ratio)

    out: List[Dict[str, float]] = []
    last_val = 1.0
    for d in range(10, 101, 10):
        vals = buckets[d]
        if vals:
            avg_r = round(sum(vals) / len(vals), 4)
            last_val = avg_r
            out.append({"pct": d, "ratio": avg_r})
        elif any(buckets[k] for k in range(d, 101, 10)):
            out.append({"pct": d, "ratio": round(last_val, 4)})
    return out


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())


def _is_scope_or_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "insufficient",
            "insufficientpermissions",
            "yt-analytics",
            "invalid_grant",
            "forbidden",
            "401",
            "403",
        )
    )


def fetch_channel_subscriber_count(youtube: Any) -> int:
    """Fetch live channel subscriberCount via YouTube Data API v3."""
    try:
        ch_res = youtube.channels().list(mine=True, part="statistics").execute()
        items = ch_res.get("items") or []
        if items:
            return int((items[0].get("statistics") or {}).get("subscriberCount") or 0)
    except Exception:
        pass
    return 0


def _fetch_channel_videos_and_comments(youtube: Any, max_videos: int = 50) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    ch_res = youtube.channels().list(mine=True, part="contentDetails,snippet").execute()
    items = ch_res.get("items") or []
    if not items:
        return None, []

    channel_id = items[0].get("id")
    uploads_pl = (
        items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    )
    if not uploads_pl:
        return channel_id, []

    video_ids: List[str] = []
    pl_res = youtube.playlistItems().list(
        playlistId=uploads_pl,
        part="contentDetails",
        maxResults=min(50, max_videos),
    ).execute()
    for p in pl_res.get("items") or []:
        vid = p.get("contentDetails", {}).get("videoId")
        if vid:
            video_ids.append(vid)

    if not video_ids:
        return channel_id, []

    vid_res = youtube.videos().list(
        id=",".join(video_ids[:50]),
        part="snippet,contentDetails,statistics",
    ).execute()

    videos: List[Dict[str, Any]] = []
    for idx, v in enumerate(vid_res.get("items") or []):
        vid = v["id"]
        snip = v.get("snippet", {})
        stats = v.get("statistics", {})
        cdet = v.get("contentDetails", {})

        top_comments: List[Dict[str, Any]] = []
        if idx < 10:
            try:
                ct_res = youtube.commentThreads().list(
                    part="snippet",
                    videoId=vid,
                    order="relevance",
                    maxResults=15,
                    textFormat="plainText",
                ).execute()
                for c in ct_res.get("items") or []:
                    top_c = c.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                    txt = (top_c.get("textDisplay") or "").strip()
                    if txt:
                        top_comments.append({
                            "author": top_c.get("authorDisplayName", "Viewer"),
                            "text": txt[:280],
                            "likes": int(top_c.get("likeCount") or 0),
                        })
            except Exception as c_err:
                if "commentsDisabled" not in str(c_err):
                    print(f"[YTAnalytics] Comment fetch note for {vid}: {str(c_err)[:120]}")

        videos.append({
            "youtube_video_id": vid,
            "title": (snip.get("title") or "Untitled").strip(),
            "published_at": snip.get("publishedAt"),
            "duration_sec": parse_iso8601_duration(cdet.get("duration", "")),
            "v3_views": int(stats.get("viewCount") or 0),
            "v3_likes": int(stats.get("likeCount") or 0),
            "v3_comments": int(stats.get("commentCount") or 0),
            "top_comments": top_comments,
        })

    return channel_id, videos


def _fetch_analytics_metrics(yt_analytics: Any, video_ids: List[str]) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
    now_pt = datetime.now(PACIFIC_TZ).date()
    end_date = (now_pt - timedelta(days=1)).isoformat()
    start_date = (now_pt - timedelta(days=90)).isoformat()

    metrics_full = (
        "views,engagedViews,estimatedMinutesWatched,averageViewDuration,"
        "averageViewPercentage,subscribersGained,likes,comments,shares"
    )
    metrics_fallback = (
        "views,estimatedMinutesWatched,averageViewDuration,"
        "averageViewPercentage,subscribersGained,likes,comments,shares"
    )

    rows_by_vid: Dict[str, Dict[str, Any]] = {}
    scope_warning: Optional[str] = None

    try:
        try:
            rep = yt_analytics.reports().query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                dimensions="video",
                metrics=metrics_full,
                sort="-views",
                maxResults=100,
            ).execute()
            col_names = [h.get("name") for h in (rep.get("columnHeaders") or [])]
        except Exception as metric_exc:
            if _is_scope_or_auth_error(metric_exc):
                raise
            print(f"[YTAnalytics] Retrying Analytics query without engagedViews ({str(metric_exc)[:120]})")
            rep = yt_analytics.reports().query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                dimensions="video",
                metrics=metrics_fallback,
                sort="-views",
                maxResults=100,
            ).execute()
            col_names = [h.get("name") for h in (rep.get("columnHeaders") or [])]

        for row in rep.get("rows") or []:
            rec = dict(zip(col_names, row))
            vid = str(rec.get("video") or "")
            if not vid:
                continue
            views = int(rec.get("views") or 0)
            engaged = int(rec.get("engagedViews") if "engagedViews" in rec else views)
            rows_by_vid[vid] = {
                "views": views,
                "engaged_views": engaged,
                "hook_hold_ratio": compute_hook_hold_ratio(engaged, views),
                "estimated_minutes_watched": round(float(rec.get("estimatedMinutesWatched") or 0), 2),
                "avg_view_duration_sec": round(float(rec.get("averageViewDuration") or 0), 2),
                "avg_view_percentage": round(float(rec.get("averageViewPercentage") or 0), 2),
                "subscribers_gained": int(rec.get("subscribersGained") or 0),
                "likes": int(rec.get("likes") or 0),
                "comments_count": int(rec.get("comments") or 0),
                "shares": int(rec.get("shares") or 0),
                "retention_curve": [],
            }

        # Fetch retention curves for top 15 most recent videos
        for vid in video_ids[:15]:
            try:
                ret_rep = yt_analytics.reports().query(
                    ids="channel==MINE",
                    startDate=start_date,
                    endDate=end_date,
                    dimensions="elapsedVideoTimeRatio",
                    metrics="audienceWatchRatio",
                    filters=f"video=={vid}",
                    sort="elapsedVideoTimeRatio",
                ).execute()
                deciles = compress_retention_deciles(ret_rep.get("rows") or [])
                if vid in rows_by_vid:
                    rows_by_vid[vid]["retention_curve"] = deciles
                else:
                    rows_by_vid[vid] = {"retention_curve": deciles}
            except Exception as ret_err:
                print(f"[YTAnalytics] Retention skip for {vid}: {str(ret_err)[:100]}")

    except Exception as exc:
        if _is_scope_or_auth_error(exc):
            scope_warning = "Reconnect YouTube in Settings to grant Analytics access"
            print(f"[YTAnalytics] WARNING: {scope_warning} ({str(exc)[:180]})")
        else:
            scope_warning = f"Analytics query error: {type(exc).__name__}: {str(exc)[:180]}"
            print(f"[YTAnalytics] WARNING: {scope_warning}")

    return rows_by_vid, scope_warning


def _load_video_jobs_lookup(sb: Any) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    by_yt_id: Dict[str, Dict[str, Any]] = {}
    by_norm_title: Dict[str, Dict[str, Any]] = {}
    try:
        try:
            res = sb.table("video_jobs").select("id, yt_video_id, yt_title, render_style, theme_id").order("created_at", desc=True).limit(150).execute()
        except Exception:
            res = sb.table("video_jobs").select("id, yt_video_id, yt_title").order("created_at", desc=True).limit(150).execute()
        for j in res.data or []:
            if j.get("yt_video_id"):
                by_yt_id[str(j["yt_video_id"])] = j
            if j.get("yt_title"):
                by_norm_title[_norm_title(j["yt_title"])] = j
    except Exception as exc:
        print(f"[YTAnalytics] video_jobs lookup warning: {exc}")
    return by_yt_id, by_norm_title


def sync_youtube_studio_insights(max_videos: int = 50) -> Dict[str, Any]:
    """Run full Data API v3 + Analytics API v2 sync and upsert into `public.yt_video_insights`."""
    from googleapiclient.discovery import build

    sb = get_supabase_admin()
    try:
        creds = get_oauth_credentials(sb)
    except Exception as cred_err:
        if _is_scope_or_auth_error(cred_err):
            msg = "Reconnect YouTube in Settings to grant Analytics access"
            print(f"[YTAnalytics] {msg} ({cred_err})")
            return {"ok": False, "error": msg, "synced_count": 0}
        raise

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    yt_analytics = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)

    channel_id, v3_videos = _fetch_channel_videos_and_comments(youtube, max_videos=max_videos)
    if not v3_videos:
        print("[YTAnalytics] No uploaded videos found on channel.")
        return {"ok": True, "channel_id": channel_id, "synced_count": 0, "scope_warning": None}

    vid_ids = [v["youtube_video_id"] for v in v3_videos]
    analytics_map, scope_warning = _fetch_analytics_metrics(yt_analytics, vid_ids)
    by_yt_id, by_norm_title = _load_video_jobs_lookup(sb)

    records: List[Dict[str, Any]] = []
    for v in v3_videos:
        vid = v["youtube_video_id"]
        a = analytics_map.get(vid, {})
        matched_job = by_yt_id.get(vid) or by_norm_title.get(_norm_title(v["title"]))
        render_style = "unknown"
        job_id = None
        if matched_job:
            job_id = matched_job.get("id")
            rs = (matched_job.get("render_style") or "").strip()
            th = (matched_job.get("theme_id") or "").strip()
            if rs == "swiss_studio" or th == "swiss_studio":
                render_style = "swiss_studio"
            elif rs == "cinematic_flux" or th:
                render_style = "cinematic_flux"

        views = int(a.get("views") if "views" in a else v["v3_views"])
        engaged_views = int(a.get("engaged_views") if "engaged_views" in a else views)
        records.append({
            "youtube_video_id": vid,
            "video_job_id": job_id,
            "title": v["title"],
            "published_at": v["published_at"],
            "duration_sec": v["duration_sec"],
            "render_style": render_style,
            "views": views,
            "engaged_views": engaged_views,
            "hook_hold_ratio": compute_hook_hold_ratio(engaged_views, views),
            "estimated_minutes_watched": float(a.get("estimated_minutes_watched") or 0.0),
            "avg_view_duration_sec": float(a.get("avg_view_duration_sec") or 0.0),
            "avg_view_percentage": float(a.get("avg_view_percentage") or 0.0),
            "subscribers_gained": int(a.get("subscribers_gained") or 0),
            "likes": int(a.get("likes") if "likes" in a else v["v3_likes"]),
            "comments_count": int(a.get("comments_count") if "comments_count" in a else v["v3_comments"]),
            "shares": int(a.get("shares") or 0),
            "retention_curve": a.get("retention_curve") or [],
            "top_comments": v.get("top_comments") or [],
        })

    if records:
        sb.table("yt_video_insights").upsert(records, on_conflict="youtube_video_id").execute()

    print(
        f"[YTAnalytics] Synced {len(records)} video insights for channel={channel_id}"
        + (f" (warning: {scope_warning})" if scope_warning else "")
    )
    return {
        "ok": True,
        "channel_id": channel_id,
        "synced_count": len(records),
        "scope_warning": scope_warning,
    }


def main() -> int:
    res = sync_youtube_studio_insights()
    if not res.get("ok"):
        print(f"[YTAnalytics] Sync finished with warning: {res.get('error')}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
