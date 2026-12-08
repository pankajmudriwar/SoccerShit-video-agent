-- ============================================================================
-- VIRAL REELSHORT STUDIO — JOB CANCELLATION & RUNNER TRACKING (005)
-- Strictly idempotent migration for CLI or Supabase Dashboard SQL Editor.
-- ============================================================================

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS github_run_id bigint;

ALTER TABLE public.video_jobs
  ADD COLUMN IF NOT EXISTS cancelled_at timestamptz;

-- Ensure video_jobs.status CHECK constraint allows 'cancelled'
DO $$
DECLARE
  c_name text;
BEGIN
  FOR c_name IN
    SELECT conname
    FROM pg_constraint
    WHERE conrelid = 'public.video_jobs'::regclass
      AND contype = 'c'
      AND pg_get_constraintdef(oid) ILIKE '%status%'
  LOOP
    EXECUTE format('ALTER TABLE public.video_jobs DROP CONSTRAINT IF EXISTS %I', c_name);
  END LOOP;

  ALTER TABLE public.video_jobs
    ADD CONSTRAINT video_jobs_status_check
    CHECK (status IN (
      'queued',
      'scripting',
      'audio',
      'syncing',
      'directing',
      'rendering',
      'qa_check',
      'strategizing',
      'awaiting_review',
      'uploading',
      'published',
      'failed',
      'cancelled'
    ));
END $$;
