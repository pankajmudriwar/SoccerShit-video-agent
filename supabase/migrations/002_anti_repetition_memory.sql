-- ============================================================================
-- VIRAL REELSHORT STUDIO — ANTI-REPETITION MEMORY MIGRATION (002_anti_repetition_memory.sql)
-- Strictly idempotent migration for CLI or Supabase Dashboard SQL Editor.
-- Adds theme_id, transition_pack, and scene_signature to public.video_jobs.
-- ============================================================================

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS theme_id text DEFAULT 'editorial_matte';

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS transition_pack text DEFAULT 'whip_slide';

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS scene_signature jsonb DEFAULT '[]'::jsonb;

CREATE INDEX IF NOT EXISTS idx_video_jobs_theme_id
  ON public.video_jobs (theme_id);

CREATE INDEX IF NOT EXISTS idx_video_jobs_created_status
  ON public.video_jobs (created_at DESC, status);
