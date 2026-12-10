-- Phase 8: Multilingual Human-Like YouTube Comment Auto-Reply Queue
-- Safe, idempotent migration.

CREATE TABLE IF NOT EXISTS public.yt_comment_replies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  comment_id text UNIQUE NOT NULL,
  video_id text NOT NULL,
  job_id uuid NULL,
  author_name text,
  author_channel_id text,
  original_text text NOT NULL,
  detected_language text DEFAULT 'unknown',
  english_translation text,
  comment_published_at timestamptz NOT NULL,
  scheduled_reply_at timestamptz NOT NULL,
  reply_text text,
  reply_english_gloss text,
  youtube_reply_id text,
  status text NOT NULL DEFAULT 'scheduled' CHECK (
    status IN ('scheduled', 'draft', 'replied', 'skipped_spam', 'skipped_manual', 'failed')
  ),
  skip_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  replied_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_yt_comment_replies_status_sched
  ON public.yt_comment_replies (status, scheduled_reply_at);

CREATE INDEX IF NOT EXISTS idx_yt_comment_replies_video_id
  ON public.yt_comment_replies (video_id);
