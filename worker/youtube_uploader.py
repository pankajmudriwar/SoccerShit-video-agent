"""
YouTube Data API v3 Uploader (`worker/youtube_uploader.py`):
Reads single-row credentials from Supabase `youtube_credentials`, refreshes OAuth2 access
tokens, uploads 1080x1920 MP4 via resumable transfer, optionally posts pinned comment,
and records published YouTube URL back into `video_jobs`.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from worker.config import update_job_status
except ImportError:
    from config import update_job_status

YOUTUBE_REAUTH_HINT = "Reconnect YouTube in Studio Settings (/settings)."
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


class YouTubeReauthError(RuntimeError):
    """Raised when YouTube OAuth2 credentials are missing, expired, or revoked."""


def _parse_token_expiry_utc_naive(raw_expiry: Any) -> Optional[datetime]:
    """Parse ISO token_expiry into a naive UTC datetime compatible with google.oauth2.credentials.Credentials."""
    if not raw_expiry:
        return None
    if isinstance(raw_expiry, datetime):
        dt = raw_expiry
    else:
        text = str(raw_expiry).strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except Exception:
            return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def get_oauth_credentials(sb: Any, require_scopes: Optional[list[str]] = None):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    try:
        from google.auth.exceptions import RefreshError
    except Exception:
        RefreshError = Exception  # type: ignore[assignment,misc]

    res = sb.table("youtube_credentials").select("*").eq("id", 1).limit(1).execute()
    rows = res.data or []
    if not rows:
        raise YouTubeReauthError(
            f"No YouTube credentials stored in Supabase `youtube_credentials`. {YOUTUBE_REAUTH_HINT}"
        )

    row = rows[0]
    client_id = (os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()
    client_secret = (os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()
    refresh_token = (row.get("refresh_token") or "").strip()
    missing = [
        name
        for name, val in (
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("refresh_token", refresh_token),
        )
        if not val
    ]
    if missing:
        raise YouTubeReauthError(
            f"Missing YouTube OAuth credential(s): {', '.join(missing)}. {YOUTUBE_REAUTH_HINT}"
        )

    parsed_expiry = _parse_token_expiry_utc_naive(row.get("token_expiry"))
    creds = Credentials(
        token=row.get("access_token"),
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=require_scopes,
        expiry=parsed_expiry,
    )

    now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    needs_refresh = (
        not creds.token
        or not creds.valid
        or parsed_expiry is None
        or parsed_expiry <= now_utc_naive + timedelta(minutes=2)
    )
    if needs_refresh:
        try:
            creds.refresh(Request())
        except Exception as exc:
            err_low = str(exc).lower()
            is_reauth = (
                (RefreshError is not Exception and isinstance(exc, RefreshError))
                or "invalid_grant" in err_low
                or "invalid_client" in err_low
                or "token has been expired or revoked" in err_low
                or "unauthorized_client" in err_low
            )
            if is_reauth:
                raise YouTubeReauthError(
                    f"YouTube OAuth token expired or revoked ({str(exc)[:180]}). {YOUTUBE_REAUTH_HINT}"
                ) from exc
            raise
        if creds.expiry:
            exp_utc = (
                creds.expiry.replace(tzinfo=timezone.utc)
                if creds.expiry.tzinfo is None
                else creds.expiry.astimezone(timezone.utc)
            )
            expiry_iso = exp_utc.isoformat()
        else:
            expiry_iso = datetime.now(timezone.utc).isoformat()
        sb.table("youtube_credentials").update({
            "access_token": creds.token,
            "token_expiry": expiry_iso,
        }).eq("id", 1).execute()

    return creds


def _get_oauth_credentials(sb: Any):
    return get_oauth_credentials(sb, require_scopes=None)


def post_cta_comment(
    youtube: Any,
    video_id: str,
    comment_text: str,
    job_id: str = "",
    resource_bundle: Optional[Dict[str, Any]] = None,
    fetchup_url: str = "",
) -> bool:
    """Post top-level CTA/resource comment on newly uploaded Short (best-effort, non-fatal)."""
    text = (comment_text or "").strip()
    if not text or not video_id:
        return False
    public_url = (os.getenv("PUBLIC_APP_URL") or "").strip().rstrip("/")
    items = (resource_bundle or {}).get("items") or []
    clean_fetchup = (fetchup_url or "").strip()
    if clean_fetchup:
        if clean_fetchup not in text:
            text = f"{text}\n\nFull guide & links: {clean_fetchup}"
    elif public_url and job_id and items:
        res_link = f"{public_url}/r/{job_id}"
        if res_link not in text:
            text = f"{text}\n\nFree stack & links: {res_link}"
    try:
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": text}},
                }
            },
        ).execute()
        print(f"[YouTube] CTA comment posted on {video_id} (1-tap pin available in YouTube Studio).")
        return True
    except Exception as comment_err:
        print(f"[YouTube] Non-fatal comment insert warning: {comment_err}")
        return False


def post_blog_link_comment_on_short(
    video_id: str,
    wp_post_url: str,
    tool_name: str,
    youtube: Any = None,
    sb: Any = None,
) -> Optional[str]:
    """Post top-level comment on a YouTube Short linking to its FetchUp guide (non-fatal)."""
    vid = (video_id or "").strip()
    url = (wp_post_url or "").strip()
    tool = (tool_name or "this tool").strip()
    if not vid or not url:
        return None
    comment_text = f"Full written setup guide, commands & use cases for {tool}: {url}"
    try:
        if youtube is None:
            from googleapiclient.discovery import build

            creds = _get_oauth_credentials(sb)
            youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        resp = youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": vid,
                    "topLevelComment": {"snippet": {"textOriginal": comment_text}},
                }
            },
        ).execute()
        comment_id = str((resp or {}).get("id") or "").strip()
        print(f"[YouTube] Blog guide comment posted on {vid} (id={comment_id or 'ok'}).")
        return comment_id or "posted"
    except Exception as exc:
        print(f"[YouTube] Non-fatal blog comment warning on {vid}: {exc}")
        return None


def build_youtube_upload_body(
    job: Dict[str, Any],
    privacy_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Build YouTube Data API v3 videos.insert body, supporting future `publishAt` scheduling."""
    from datetime import datetime, timedelta, timezone

    publish_mode = job.get("publish_mode", "review_before_upload")
    if privacy_override:
        privacy_status = privacy_override
    elif publish_mode == "auto_unlisted":
        privacy_status = "unlisted"
    else:
        privacy_status = "public"

    meta = (job.get("storyboard_json") or {}).get("meta") if isinstance(job.get("storyboard_json"), dict) else {}
    raw_sched = str(
        job.get("scheduled_publish_at")
        or (meta.get("scheduled_publish_at") if isinstance(meta, dict) else "")
        or ""
    ).strip()

    scheduled_iso: Optional[str] = None
    if raw_sched:
        try:
            dt = datetime.fromisoformat(raw_sched.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_utc = dt.astimezone(timezone.utc)
            if dt_utc > datetime.now(timezone.utc) + timedelta(minutes=2):
                scheduled_iso = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            scheduled_iso = None

    format_mode = str(
        job.get("format_mode")
        or (meta.get("format_mode") if isinstance(meta, dict) else "")
        or "short_9x16"
    ).strip()
    is_longform = format_mode == "long_16x9"

    title = (job.get("yt_title") or ("Untitled Deep Dive" if is_longform else "Untitled Short")).strip()[:100]
    description = (job.get("yt_description") or ("" if is_longform else "#Shorts")).strip()
    if is_longform:
        chapters_txt = str(
            (meta.get("chapter_timestamps_text") if isinstance(meta, dict) else "")
            or (job.get("storyboard_json") or {}).get("chapter_timestamps_text")
            or ""
        ).strip()
        if chapters_txt and chapters_txt not in description:
            description = f"{description}\n\nChapters:\n{chapters_txt}".strip()
    fetchup_url = str(((meta.get("fetchup_article") or {}) if isinstance(meta, dict) else {}).get("wp_post_url") or "").strip()
    from worker.companion import description as package_description
    if not ((meta or {}).get('fetchup_article') or {}).get('verified'):
        fetchup_url=''
    elif fetchup_url:
        from worker.editorial_review import verify_link
        if verify_link(fetchup_url)!=fetchup_url:
            raise ValueError('Companion destination changed')
    description=package_description(description,fetchup_url)
    if fetchup_url and fetchup_url not in description:
        description = f"{description}\n\nFull guide & links: {fetchup_url}"
    if not is_longform and "#shorts" not in description.lower():
        description = f"{description}\n\n#Shorts"
    tags = job.get("yt_tags") or (["AI", "Developer Tools", "Tutorial"] if is_longform else ["Shorts"])
    category_id = str(job.get("yt_category_id") or "28")

    status_block: Dict[str, Any] = {
        "privacyStatus": "private" if scheduled_iso else privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    if scheduled_iso:
        status_block["publishAt"] = scheduled_iso

    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": status_block,
    }


def set_shorts_custom_thumbnail(
    youtube: Any,
    video_id: str,
    cover_path: Optional[Path] = None,
    poster_url: str = "",
    work_dir: Optional[Path] = None,
    poll_interval_sec: float = 15.0,
) -> bool:
    """
    Poll processingDetails up to 4 times until 'succeeded', then upload custom cover via thumbnails.set.
    Non-fatal on 403/429 so video upload always succeeds.
    """
    import time
    import requests
    from googleapiclient.http import MediaFileUpload

    target_cover = cover_path if (cover_path and cover_path.exists()) else None
    if target_cover is None and poster_url and work_dir is not None:
        try:
            r = requests.get(poster_url, timeout=12)
            if r.ok and len(r.content) > 5000:
                work_dir.mkdir(parents=True, exist_ok=True)
                dl_path = work_dir / f"{video_id}_cover.jpg"
                dl_path.write_bytes(r.content)
                target_cover = dl_path
        except Exception:
            target_cover = None

    if target_cover is None or not target_cover.exists():
        return False

    try:
        for attempt in range(4):
            det = youtube.videos().list(part="processingDetails", id=video_id).execute()
            items = det.get("items") or []
            proc_status = ((items[0].get("processingDetails") or {}).get("processingStatus") if items else "") or ""
            if proc_status == "succeeded" or attempt == 3:
                break
            if poll_interval_sec > 0:
                time.sleep(poll_interval_sec)

        thumb_mime = "image/png" if str(target_cover).lower().endswith(".png") else "image/jpeg"
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(target_cover), mimetype=thumb_mime),
        ).execute()
        print(f"[YouTube] Custom thumbnail set for {video_id} ({thumb_mime}).")
        return True
    except Exception as thumb_err:
        print(f"[YouTube] Non-fatal custom thumbnail warning for {video_id}: {thumb_err}")
        return False


def upload_job_to_youtube(
    sb: Any,
    job: Dict[str, Any],
    work_dir: Path,
    local_mp4_path: Optional[Path] = None,
    privacy_override: Optional[str] = None,
    local_cover_path: Optional[Path] = None,
) -> Dict[str, str]:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    job_id = job["id"]
    if job.get("yt_video_id"):
        print("[YouTube] Existing video recorded. Skipping duplicate upload.")
        return {"yt_video_id": job["yt_video_id"], "yt_url": job.get("yt_url")}
    update_job_status(sb, job_id, status="uploading", progress_percent=92, step_log="Authenticating YouTube OAuth2 & preparing upload...")

    # Download MP4 from Supabase Storage if running in upload-only mode
    if not local_mp4_path or not local_mp4_path.exists():
        storage_path = job.get("video_storage_path")
        if not storage_path:
            raise ValueError(f"Job {job_id} has no rendered video_storage_path to upload.")
        work_dir.mkdir(parents=True, exist_ok=True)
        local_mp4_path = work_dir / f"{job_id}.mp4"
        video_bytes: bytes = sb.storage.from_("job-exports").download(storage_path)
        local_mp4_path.write_bytes(video_bytes)

    from worker.delivery import verify_export
    report = ((job.get("storyboard_json") or {}).get("meta") or {}).get("qa_report") or {}
    expected_sha256 = str(report.get("sha256") or "").strip()
    if not expected_sha256:
        raise ValueError("QA report is missing sha256 digest; refusing upload.")
    verify_export(local_mp4_path, expected_sha256=expected_sha256)
    creds = _get_oauth_credentials(sb)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    body = build_youtube_upload_body(job, privacy_override=privacy_override)
    privacy_status = body["status"]["privacyStatus"]
    scheduled_at = body["status"].get("publishAt")

    step_msg = (
        f"Uploading scheduled Short (publishAt={scheduled_at}) to YouTube..."
        if scheduled_at
        else f"Uploading Short ({privacy_status}) to YouTube..."
    )
    update_job_status(sb, job_id, progress_percent=95, step_log=step_msg)
    media = MediaFileUpload(str(local_mp4_path), mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = 95 + int(status.progress() * 3)
            update_job_status(sb, job_id, progress_percent=min(98, pct))

    sb_json = job.get("storyboard_json") if isinstance(job.get("storyboard_json"), dict) else {}
    sb_meta = sb_json.get("meta") if isinstance(sb_json.get("meta"), dict) else {}
    is_longform = str(job.get("format_mode") or sb_meta.get("format_mode") or "short_9x16").strip() == "long_16x9"

    video_id = response["id"]
    yt_url = f"https://www.youtube.com/watch?v={video_id}" if is_longform else f"https://youtube.com/shorts/{video_id}"

    # Save the remote ID before optional work. A failed accessory must not duplicate a video.
    update_job_status(sb, job_id, progress_percent=98, extra={"yt_video_id":video_id, "yt_url":yt_url})
    if is_longform and not local_cover_path:
        try:
            cover_bytes = sb.storage.from_("job-exports").download(f"{job_id}/thumb_16x9.jpg")
            if cover_bytes.startswith(bytes.fromhex("ffd8")):
                work_dir.mkdir(parents=True, exist_ok=True)
                local_cover_path = work_dir / "longform-cover.jpg"
                local_cover_path.write_bytes(cover_bytes)
        except Exception:
            pass
    # Set custom thumbnail if available (best-effort, non-fatal)
    poster_url = str(
        (job.get("thumbnail_public_url") if is_longform else "")
        or sb_meta.get("poster_url")
        or ""
    )
    custom_thumb_ok = set_shorts_custom_thumbnail(
        youtube,
        video_id,
        cover_path=local_cover_path,
        poster_url=poster_url,
        work_dir=work_dir,
    )

    # Post engagement / keyword CTA as top-level comment (best-effort)
    pinned_comment = (job.get("yt_pinned_comment") or "").strip()
    res_bundle = sb_meta.get("resource_bundle")
    article_meta = dict(sb_meta.get("fetchup_article") or {}) if isinstance(sb_meta.get("fetchup_article"), dict) else {}
    fetchup_url = str(article_meta.get("wp_post_url") or "").strip() if article_meta.get("verified") else ""
    posted = False
    if pinned_comment and (privacy_status in ("public", "unlisted") or scheduled_at):
        posted = post_cta_comment(
            youtube,
            video_id,
            pinned_comment,
            job_id=job_id,
            resource_bundle=res_bundle,
            fetchup_url=fetchup_url,
        )
        if not posted and scheduled_at:
            print(f"[YouTube] Comment deferred on scheduled private video {video_id} until publish time.")

    if (
        fetchup_url
        and article_meta.get("wp_post_status") == "publish"
        and not article_meta.get("blog_comment_id")
        and (privacy_status in ("public", "unlisted") or scheduled_at)
    ):
        tool_nm = str(article_meta.get("tool_name") or job.get("yt_title") or job.get("topic") or "this tool")
        cid = post_blog_link_comment_on_short(video_id, fetchup_url, tool_nm, youtube=youtube, sb=sb)
        if cid:
            article_meta["blog_comment_id"] = cid

    final_msg = f"Scheduled for {scheduled_at} at {yt_url}" if scheduled_at else f"Published live at {yt_url}"
    extra_payload: Dict[str, Any] = {"yt_video_id": video_id, "yt_url": yt_url}
    if sb_json or article_meta:
        next_meta = dict(sb_meta)
        next_meta["custom_thumbnail_set"] = custom_thumb_ok
        next_meta["comment_posted"] = bool(posted)
        if is_longform and sb_meta.get("caption_language") == "en":
            from worker.youtube_captions import upload_english_track
            next_meta["english_captions_uploaded"] = upload_english_track(
                youtube, video_id, sb_json.get("caption_groups") or [], work_dir)
        try:
            results = youtube.videos().list(part="status,snippet",id=video_id).execute().get("items", [])
            if results:
                item = results[0]
                next_meta["youtube_verification"] = {
                    "privacy": item["status"]["privacyStatus"],
                    "channel": item["snippet"]["channelTitle"],
                    "title": item["snippet"]["title"],
                    "tags": len(item["snippet"].get("tags", [])),
                    "description_matches": item["snippet"]["description"].strip() == body["snippet"]["description"].strip(),
                }
        except Exception as exc:
            print("[YouTube] Metadata readback unavailable:", type(exc).__name__)
        if article_meta:
            next_meta["fetchup_article"] = article_meta
        extra_payload["storyboard_json"] = {**sb_json, "meta": next_meta}
    update_job_status(
        sb,
        job_id,
        status="published",
        progress_percent=100,
        step_log=final_msg,
        error_message=None,
        extra=extra_payload,
    )
    try:
        from worker.companion import Companion
        lifecycle=Companion(sb,job)
        if lifecycle.state.get("url") or lifecycle.state.get("mode")=="draft_only":
            lifecycle.record("completed",social="published")
        else:
            lifecycle.record("social_published",social="published before article")
    except Exception as exc:
        print('[Lifecycle] Social receipt unavailable:',type(exc).__name__)
    return {"yt_video_id": video_id, "yt_url": yt_url}
