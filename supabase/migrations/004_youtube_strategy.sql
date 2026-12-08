-- ============================================================================
-- VIRAL REELSHORT STUDIO — CLOSED-LOOP YOUTUBE STRATEGY & ANALYTICS (004)
-- Strictly idempotent migration for CLI or Supabase Dashboard SQL Editor.
-- ============================================================================

ALTER TABLE public.youtube_credentials
  ADD COLUMN IF NOT EXISTS granted_scopes text DEFAULT '';

CREATE TABLE IF NOT EXISTS public.yt_video_insights (
  youtube_video_id text PRIMARY KEY,
  video_job_id uuid REFERENCES public.video_jobs(id) ON DELETE SET NULL,
  title text NOT NULL,
  published_at timestamptz,
  duration_sec integer NOT NULL DEFAULT 0,
  render_style text DEFAULT 'unknown',
  views integer NOT NULL DEFAULT 0,
  engaged_views integer NOT NULL DEFAULT 0,
  hook_hold_ratio numeric(6,4) NOT NULL DEFAULT 0,
  estimated_minutes_watched numeric(10,2) NOT NULL DEFAULT 0,
  avg_view_duration_sec numeric(8,2) NOT NULL DEFAULT 0,
  avg_view_percentage numeric(6,2) NOT NULL DEFAULT 0,
  subscribers_gained integer NOT NULL DEFAULT 0,
  likes integer NOT NULL DEFAULT 0,
  comments_count integer NOT NULL DEFAULT 0,
  shares integer NOT NULL DEFAULT 0,
  retention_curve jsonb NOT NULL DEFAULT '[]'::jsonb,
  top_comments jsonb NOT NULL DEFAULT '[]'::jsonb,
  synced_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_yt_video_insights_published
  ON public.yt_video_insights (published_at DESC);

CREATE INDEX IF NOT EXISTS idx_yt_video_insights_views
  ON public.yt_video_insights (engaged_views DESC, views DESC);

CREATE TABLE IF NOT EXISTS public.yt_strategy_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at timestamptz NOT NULL DEFAULT now(),
  channel_id text,
  videos_analyzed integer NOT NULL DEFAULT 0,
  summary_diagnosis text NOT NULL,
  winning_patterns jsonb NOT NULL DEFAULT '[]'::jsonb,
  avoid_patterns jsonb NOT NULL DEFAULT '[]'::jsonb,
  best_render_style text NOT NULL DEFAULT 'swiss_studio',
  channel_metrics jsonb NOT NULL DEFAULT '{}'::jsonb,
  trend_signals jsonb NOT NULL DEFAULT '{}'::jsonb,
  raw_brief jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_yt_strategy_runs_created
  ON public.yt_strategy_runs (created_at DESC);

CREATE TABLE IF NOT EXISTS public.yt_content_ideas (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  strategy_run_id uuid REFERENCES public.yt_strategy_runs(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  rank_order integer NOT NULL DEFAULT 1,
  topic_title text NOT NULL,
  angle_brief text NOT NULL,
  why_now text NOT NULL,
  source_urls jsonb NOT NULL DEFAULT '[]'::jsonb,
  recommended_style text NOT NULL DEFAULT 'swiss_studio',
  hook_options jsonb NOT NULL DEFAULT '[]'::jsonb,
  reach_score integer NOT NULL DEFAULT 75,
  status text NOT NULL DEFAULT 'suggested',
  video_job_id uuid REFERENCES public.video_jobs(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_yt_content_ideas_created
  ON public.yt_content_ideas (created_at DESC, rank_order ASC);

-- Read-only public select policies (writes go exclusively through service_role API/worker)
ALTER TABLE public.yt_video_insights ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.yt_strategy_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.yt_content_ideas ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "yt_video_insights_read" ON public.yt_video_insights;
CREATE POLICY "yt_video_insights_read"
  ON public.yt_video_insights FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "yt_strategy_runs_read" ON public.yt_strategy_runs;
CREATE POLICY "yt_strategy_runs_read"
  ON public.yt_strategy_runs FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "yt_content_ideas_read" ON public.yt_content_ideas;
CREATE POLICY "yt_content_ideas_read"
  ON public.yt_content_ideas FOR SELECT TO anon, authenticated USING (true);
