-- ============================================================================
-- VIRAL REELSHORT STUDIO — RENDER STYLE MIGRATION (003_render_style.sql)
-- Strictly idempotent migration for CLI or Supabase Dashboard SQL Editor.
-- Adds render_style ('auto' | 'swiss_studio' | 'cinematic_flux') to video_jobs.
-- ============================================================================

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS render_style text NOT NULL DEFAULT 'auto';
