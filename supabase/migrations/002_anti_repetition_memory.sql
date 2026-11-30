-- ============================================================================
-- VIRAL REELSHORT STUDIO — ANTI-REPETITION MEMORY MIGRATION (002_anti_repetition_memory.sql)
-- Adds theme_id, transition_pack, and scene_signature to public.video_jobs
-- Enables autonomous anti-repetition memory across consecutive reels.
-- ============================================================================

alter table public.video_jobs
  add column if not exists theme_id text default 'editorial_matte',
  add column if not exists transition_pack text default 'whip_slide',
  add column if not exists scene_signature jsonb default '[]'::jsonb;

create index if not exists idx_video_jobs_theme_id on public.video_jobs (theme_id);
create index if not exists idx_video_jobs_created_status on public.video_jobs (created_at desc, status);
