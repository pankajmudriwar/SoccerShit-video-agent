"""
Phase 8: Multilingual Human-Like YouTube Comment Auto-Reply Agent (`worker/comment_responder.py`).
- Phase A: Poll up to 20 recent/active videos (`commentThreads.list`), skip own/manual/old/duplicate comments,
  generate grounded multilingual replies via `llm_router.call_with_fallback("fast_utility", ...)`, and schedule
  with randomized human-like delay (`[20, 95]` minutes).
- Phase B: Dispatch due replies (`scheduled_reply_at <= now`) with Pacific-Time daily quota guardrail
  (`MAX_COMMENT_REPLIES_PER_DAY=50`), per-run cap (`MAX_REPLIES_PER_RUN=6`), pre-post manual-reply check,
  and graceful `403 quotaExceeded` halt.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from worker.config import get_supabase_admin
from worker.llm_router import call_with_fallback


class CommentReplyPlan(BaseModel):
    is_spam_or_troll: bool = False
    skip_reason: str = ""
    detected_language: str = "English"
    english_translation: str = ""
    asks_for_link_or_resource: bool = False
    reply_text: str = ""
    reply_english_gloss: str = ""


def _parse_iso_dt(val: str) -> datetime:
    cleaned = (val or "").strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_pacific_day_bounds(now_utc: Optional[datetime] = None) -> tuple[str, str]:
    """Return UTC ISO bounds [start, end) for the current America/Los_Angeles (PT) calendar day."""
    ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        pt_tz = ZoneInfo("America/Los_Angeles")
    except Exception:
        pt_tz = timezone(timedelta(hours=-8))
    pt_now = ref.astimezone(pt_tz)
    pt_start = pt_now.replace(hour=0, minute=0, second=0, microsecond=0)
    pt_end = pt_start + timedelta(days=1)
    return pt_start.astimezone(timezone.utc).isoformat(), pt_end.astimezone(timezone.utc).isoformat()


def compute_scheduled_reply_at(
    comment_published_at: datetime,
    now_utc: Optional[datetime] = None,
    min_minutes: Optional[int] = None,
    max_minutes: Optional[int] = None,
    rng: Optional[random.Random] = None,
) -> datetime:
    """
    Compute randomized human-like delay:
      max(now_utc + random(5..15 min), comment_published_at + random(20..95 min))
    """
    r = rng or random
    now_ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    pub_ref = comment_published_at.astimezone(timezone.utc)
    lo = int(min_minutes if min_minutes is not None else os.getenv("COMMENT_DELAY_MIN_MINUTES", "20"))
    hi = int(max_minutes if max_minutes is not None else os.getenv("COMMENT_DELAY_MAX_MINUTES", "95"))
    if hi < lo:
        hi = lo
    from_pub = pub_ref + timedelta(minutes=r.randint(lo, hi))
    from_now = now_ref + timedelta(minutes=r.randint(5, 15))
    return max(from_now, from_pub)


def count_replies_sent_today_pt(sb: Any, now_utc: Optional[datetime] = None) -> int:
    start_iso, end_iso = get_pacific_day_bounds(now_utc)
    try:
        res = (
            sb.table("yt_comment_replies")
            .select("id")
            .eq("status", "replied")
            .gte("replied_at", start_iso)
            .lt("replied_at", end_iso)
            .execute()
        )
        return len(res.data or [])
    except Exception:
        return 0


def build_video_context_map(
    sb: Any,
    youtube: Any = None,
    max_videos: int = 20,
) -> Dict[str, Dict[str, Any]]:
    """
    Collect up to `max_videos` recent/active published videos along with their factual
    `resource_knowledge` (from `video_jobs.storyboard_json.meta.resource_bundle`) or
    fallback `title` + `description` from `yt_video_insights` / YouTube `videos.list`.
    """
    contexts: Dict[str, Dict[str, Any]] = {}

    try:
        jobs_res = (
            sb.table("video_jobs")
            .select("id, youtube_video_id, yt_title, yt_description, topic, storyboard_json, created_at")
            .not_.is_("youtube_video_id", "null")
            .order("created_at", desc=True)
            .limit(max_videos)
            .execute()
        )
        for row in (jobs_res.data or []):
            vid = (row.get("youtube_video_id") or "").strip()
            if not vid:
                continue
            meta = ((row.get("storyboard_json") or {}).get("meta") or {})
            rb = meta.get("resource_bundle") or {}
            fetchup_art = meta.get("fetchup_article") if isinstance(meta.get("fetchup_article"), dict) else {}
            fetchup_url = str(fetchup_art.get("wp_post_url") or "").strip()
            rk = dict(
                rb.get("resource_knowledge")
                or (
                    {
                        "video_summary": rb.get("summary") or row.get("yt_description") or "",
                        "items": rb.get("items") or [],
                        "common_qa": [],
                    }
                    if (rb.get("items") or fetchup_url)
                    else {}
                )
            )
            if fetchup_url:
                clean_domain_path = re.sub(r"^https?://(?:www\.)?", "", fetchup_url).rstrip("/")
                rk["fetchup_guide"] = clean_domain_path or "fetchup.xyz/category/technology"
                rk["fetchup_guide_url"] = fetchup_url
                rk["fetchup_category_url"] = "fetchup.xyz/category/technology"
            contexts[vid] = {
                "video_id": vid,
                "job_id": row.get("id"),
                "title": rb.get("title") or row.get("yt_title") or row.get("topic") or "",
                "description": row.get("yt_description") or "",
                "resource_knowledge": rk,
            }
    except Exception as exc:
        print(f"[CommentResponder] video_jobs lookup warning: {str(exc)[:140]}")

    try:
        ins_res = (
            sb.table("yt_video_insights")
            .select("youtube_video_id, title, description, published_at, engaged_views")
            .order("published_at", desc=True)
            .limit(max_videos)
            .execute()
        )
        for row in (ins_res.data or []):
            vid = (row.get("youtube_video_id") or "").strip()
            if not vid:
                continue
            if vid not in contexts:
                if len(contexts) >= max_videos:
                    continue
                contexts[vid] = {
                    "video_id": vid,
                    "job_id": None,
                    "title": row.get("title") or "",
                    "description": row.get("description") or "",
                    "resource_knowledge": {},
                }
            else:
                if not contexts[vid].get("title"):
                    contexts[vid]["title"] = row.get("title") or ""
                if not contexts[vid].get("description"):
                    contexts[vid]["description"] = row.get("description") or ""
    except Exception as exc:
        print(f"[CommentResponder] yt_video_insights lookup warning: {str(exc)[:140]}")

    # Hydrate missing descriptions for older videos via YouTube videos.list (1 quota unit)
    missing_vids = [
        vid for vid, ctx in contexts.items()
        if not ctx.get("resource_knowledge") and not ctx.get("description")
    ]
    if youtube is not None and missing_vids:
        try:
            v_res = youtube.videos().list(part="snippet", id=",".join(missing_vids[:20])).execute()
            for item in (v_res.get("items") or []):
                vid = item.get("id")
                snip = item.get("snippet") or {}
                if vid in contexts:
                    contexts[vid]["title"] = contexts[vid]["title"] or snip.get("title", "")
                    contexts[vid]["description"] = snip.get("description", "")[:1200]
        except Exception:
            pass

    return contexts


def generate_multilingual_reply(
    video_ctx: Dict[str, Any],
    original_text: str,
    author_name: str = "",
    client: Any = None,
) -> CommentReplyPlan:
    """
    Generate a natural, grounded, multilingual creator reply via `fast_utility` Gemini cascade.
    Never invents URLs, strips raw `https://` spam links, and flags spam/trolls.
    """
    rk = video_ctx.get("resource_knowledge") or {}
    context_json = json.dumps(
        {
            "video_title": video_ctx.get("title", ""),
            "video_description": (video_ctx.get("description") or "")[:900],
            "resource_knowledge": rk,
        },
        ensure_ascii=False,
    )

    system_prompt = (
        "You are a friendly, real tech & finance YouTube Shorts creator replying to viewers from your phone.\n"
        "STRICT RULES:\n"
        "1. MATCH THE VIEWER'S EXACT LANGUAGE AND SCRIPT:\n"
        "   - Hindi Devanagari -> natural Hindi Devanagari\n"
        "   - Hinglish (Hindi in Latin script) -> casual Hinglish\n"
        "   - Spanish -> Spanish; Arabic -> Arabic; Portuguese -> Portuguese; English -> casual English\n"
        "2. SOUND 100% HUMAN:\n"
        "   - 1 to 2 short, warm, conversational sentences (MAX 220 characters).\n"
        "   - Vary openings naturally. NEVER say 'Great question!', 'As an AI', or stiff customer-service phrases.\n"
        "3. SMART RESOURCE / LINK ANSWERING (YOUTUBE SHORTS SPAM-SAFE):\n"
        "   - When asked for the link, app, repo, or how to get it, give ONLY the exact factual tool name and clean searchable domain or GitHub path (preferring `fetchup_guide` like `fetchup.xyz/technology` or `fetchup.xyz/<slug>`, or `github.com/<owner>/<repo>` / official domain from `resource_knowledge`).\n"
        "   - NEVER invent tools, URLs, or facts not in the provided context.\n"
        "   - NEVER put raw `https://` or `http://` links in the reply; when helpful, casually add in the viewer's language that all clickable links are also in the channel profile bio.\n"
        "4. SPAM / TROLL FILTER:\n"
        "   - Mark promo spam, crypto/WhatsApp scams, pure gibberish, or toxic insults as `is_spam_or_troll: true` with a short `skip_reason` and leave `reply_text` empty.\n"
        "5. ALWAYS fill `detected_language`, `english_translation` (clear English translation of the viewer's comment), and `reply_english_gloss` (clear English meaning of your reply)."
    )

    user_prompt = (
        f"VIDEO CONTEXT:\n{context_json}\n\n"
        f"VIEWER ({author_name or 'Viewer'}):\n{original_text}"
    )

    plan: CommentReplyPlan = call_with_fallback(
        role="fast_utility",
        system_instruction=system_prompt,
        user_input=user_prompt,
        schema_cls=CommentReplyPlan,
        client=client,
    )

    if plan.is_spam_or_troll:
        plan.reply_text = ""
        return plan

    cleaned_reply = re.sub(r"https?://", "", (plan.reply_text or "").strip())
    if len(cleaned_reply) > 220:
        cleaned_reply = cleaned_reply[:217].rstrip() + "..."
    plan.reply_text = cleaned_reply
    return plan


def poll_and_queue_comments(
    sb: Any,
    youtube: Any,
    own_channel_id: str,
    client: Any = None,
    max_videos: int = 20,
    now_utc: Optional[datetime] = None,
    rng: Optional[random.Random] = None,
) -> Dict[str, Any]:
    """Phase A: Poll recent videos' top-level comments and queue grounded multilingual replies."""
    now_ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    mode = os.getenv("COMMENT_AUTO_REPLY_MODE", "auto").strip().lower()
    queue_status = "draft" if mode == "draft_only" else "scheduled"

    contexts = build_video_context_map(sb, youtube=youtube, max_videos=max_videos)
    if not contexts:
        return {"videos_polled": 0, "queued": 0, "skipped_manual": 0, "skipped_spam": 0}

    # Fetch existing comment_ids to guarantee idempotency
    existing_ids: set[str] = set()
    try:
        ex_res = sb.table("yt_comment_replies").select("comment_id").execute()
        existing_ids = {r["comment_id"] for r in (ex_res.data or []) if r.get("comment_id")}
    except Exception:
        pass

    queued = 0
    skipped_manual = 0
    skipped_spam = 0
    videos_polled = 0

    for vid, vctx in contexts.items():
        try:
            threads = youtube.commentThreads().list(
                part="snippet,replies",
                videoId=vid,
                maxResults=25,
                order="time",
            ).execute()
            videos_polled += 1
        except Exception as exc:
            print(f"[CommentResponder] commentThreads.list({vid}) skipped: {str(exc)[:120]}")
            continue

        for item in (threads.get("items") or []):
            tlc = (item.get("snippet") or {}).get("topLevelComment") or {}
            cid = tlc.get("id") or item.get("id") or ""
            if not cid or cid in existing_ids:
                continue

            csnip = tlc.get("snippet") or {}
            author_cid = ((csnip.get("authorChannelId") or {}).get("value") or "").strip()
            if own_channel_id and author_cid == own_channel_id:
                continue

            pub_raw = csnip.get("publishedAt") or ""
            try:
                pub_dt = _parse_iso_dt(pub_raw)
            except Exception:
                pub_dt = now_ref

            if (now_ref - pub_dt) > timedelta(days=7):
                continue

            original_text = (csnip.get("textOriginal") or csnip.get("textDisplay") or "").strip()
            if not original_text:
                continue
            author_name = (csnip.get("authorDisplayName") or "Viewer").strip()

            # Check if creator already replied manually
            replies_list = ((item.get("replies") or {}).get("comments") or [])
            already_manual = any(
                (((rep.get("snippet") or {}).get("authorChannelId") or {}).get("value") or "").strip() == own_channel_id
                for rep in replies_list
            )
            if own_channel_id and already_manual:
                sb.table("yt_comment_replies").insert({
                    "comment_id": cid,
                    "video_id": vid,
                    "job_id": vctx.get("job_id"),
                    "author_name": author_name,
                    "author_channel_id": author_cid,
                    "original_text": original_text,
                    "detected_language": "unknown",
                    "comment_published_at": pub_dt.isoformat(),
                    "scheduled_reply_at": now_ref.isoformat(),
                    "status": "skipped_manual",
                    "skip_reason": "creator_already_replied",
                }).execute()
                existing_ids.add(cid)
                skipped_manual += 1
                continue

            try:
                plan = generate_multilingual_reply(vctx, original_text, author_name=author_name, client=client)
            except Exception as exc:
                print(f"[CommentResponder] Reply generation failed for {cid}: {str(exc)[:140]}")
                continue

            sched_dt = compute_scheduled_reply_at(pub_dt, now_utc=now_ref, rng=rng)
            row_status = "skipped_spam" if plan.is_spam_or_troll else queue_status
            sb.table("yt_comment_replies").insert({
                "comment_id": cid,
                "video_id": vid,
                "job_id": vctx.get("job_id"),
                "author_name": author_name,
                "author_channel_id": author_cid,
                "original_text": original_text,
                "detected_language": plan.detected_language or "unknown",
                "english_translation": plan.english_translation or "",
                "comment_published_at": pub_dt.isoformat(),
                "scheduled_reply_at": sched_dt.isoformat(),
                "reply_text": plan.reply_text,
                "reply_english_gloss": plan.reply_english_gloss or "",
                "status": row_status,
                "skip_reason": plan.skip_reason if plan.is_spam_or_troll else None,
            }).execute()
            existing_ids.add(cid)
            if plan.is_spam_or_troll:
                skipped_spam += 1
            else:
                queued += 1

    return {
        "videos_polled": videos_polled,
        "queued": queued,
        "skipped_manual": skipped_manual,
        "skipped_spam": skipped_spam,
    }


def dispatch_due_replies(
    sb: Any,
    youtube: Any,
    own_channel_id: str,
    now_utc: Optional[datetime] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> Dict[str, Any]:
    """Phase B: Post due scheduled replies with PT daily quota guardrail and graceful 403 quota halt."""
    now_ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    max_per_day = int(os.getenv("MAX_COMMENT_REPLIES_PER_DAY", "50"))
    max_per_run = int(os.getenv("MAX_REPLIES_PER_RUN", "6"))
    sleeper = sleep_fn or time.sleep

    sent_today = count_replies_sent_today_pt(sb, now_utc=now_ref)
    remaining_today = max(0, max_per_day - sent_today)
    if remaining_today <= 0:
        return {"replied": 0, "skipped_manual": 0, "quota_halted": True, "reason": "daily_cap_reached"}

    due_limit = min(max_per_run, remaining_today)
    res = (
        sb.table("yt_comment_replies")
        .select("*")
        .eq("status", "scheduled")
        .lte("scheduled_reply_at", now_ref.isoformat())
        .order("scheduled_reply_at", desc=False)
        .limit(due_limit)
        .execute()
    )
    due_rows = res.data or []
    replied = 0
    skipped_manual = 0
    quota_halted = False

    for idx, row in enumerate(due_rows):
        cid = row["comment_id"]
        reply_text = (row.get("reply_text") or "").strip()
        if not reply_text:
            continue

        # Re-check comments.list(parentId=cid) right before posting (1 unit)
        if own_channel_id:
            try:
                existing_replies = youtube.comments().list(
                    part="snippet",
                    parentId=cid,
                    maxResults=20,
                ).execute()
                has_manual = any(
                    (((rep.get("snippet") or {}).get("authorChannelId") or {}).get("value") or "").strip() == own_channel_id
                    for rep in (existing_replies.get("items") or [])
                )
                if has_manual:
                    sb.table("yt_comment_replies").update({
                        "status": "skipped_manual",
                        "skip_reason": "creator_replied_during_delay",
                    }).eq("comment_id", cid).execute()
                    skipped_manual += 1
                    continue
            except Exception:
                pass

        try:
            ins_resp = youtube.comments().insert(
                part="snippet",
                body={"snippet": {"parentId": cid, "textOriginal": reply_text}},
            ).execute()
            sb.table("yt_comment_replies").update({
                "status": "replied",
                "youtube_reply_id": ins_resp.get("id"),
                "replied_at": datetime.now(timezone.utc).isoformat(),
            }).eq("comment_id", cid).execute()
            replied += 1
            if idx + 1 < len(due_rows):
                sleeper(random.uniform(3.0, 9.0))
        except Exception as exc:
            err_low = str(exc).lower()
            status_code = getattr(exc, "status_code", None) or getattr(getattr(exc, "resp", None), "status", None)
            if status_code == 403 and ("quotaexceeded" in err_low or "quota" in err_low):
                print("[CommentResponder] YouTube quotaExceeded (403); halting dispatch cleanly for today.")
                quota_halted = True
                break
            if "403" in err_low and "quotaexceeded" in err_low:
                print("[CommentResponder] YouTube quotaExceeded (403); halting dispatch cleanly for today.")
                quota_halted = True
                break
            sb.table("yt_comment_replies").update({
                "status": "failed",
                "skip_reason": str(exc)[:220],
            }).eq("comment_id", cid).execute()

    return {
        "replied": replied,
        "skipped_manual": skipped_manual,
        "quota_halted": quota_halted,
    }


def run_comment_responder() -> Dict[str, Any]:
    mode = os.getenv("COMMENT_AUTO_REPLY_MODE", "disabled").strip().lower()
    if mode in ("disabled", "off", "false", "0"):
        print(f"[CommentResponder] COMMENT_AUTO_REPLY_MODE='{mode}'; exiting cleanly without polling.")
        return {"disabled": True, "mode": mode}

    from googleapiclient.discovery import build
    from worker.youtube_uploader import get_oauth_credentials

    sb = get_supabase_admin()
    creds = get_oauth_credentials(sb)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    ch_res = youtube.channels().list(part="id", mine=True).execute()
    items = ch_res.get("items") or []
    own_channel_id = items[0]["id"] if items else ""

    poll_summary = poll_and_queue_comments(sb, youtube, own_channel_id)
    dispatch_summary = dispatch_due_replies(sb, youtube, own_channel_id)
    summary = {"poll": poll_summary, "dispatch": dispatch_summary}
    print(f"[CommentResponder] Summary: {json.dumps(summary)}")
    return summary


if __name__ == "__main__":
    run_comment_responder()
