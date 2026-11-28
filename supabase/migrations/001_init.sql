-- ============================================================================
-- VIRAL REELSHORT STUDIO — SUPABASE INITIAL MIGRATION (001_init.sql)
-- Tables: public.video_jobs, public.youtube_credentials
-- Storage: job-inputs (private), job-exports (public read)
-- Realtime: enabled on public.video_jobs
-- ============================================================================

create extension if not exists pgcrypto;

-- 1. Auto-update timestamp helper
create or replace function public.handle_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- 2. Main video_jobs table
create table if not exists public.video_jobs (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),

  source_type text not null check (source_type in ('text', 'file')),
  raw_text text,
  source_file_path text,
  instructions text,
  watermark_text text not null default 'SoccerShit',

  publish_mode text not null default 'review_before_upload'
    check (publish_mode in ('review_before_upload', 'auto_unlisted', 'auto_public')),

  status text not null default 'queued'
    check (status in (
      'queued', 'scripting', 'audio', 'syncing', 'directing',
      'rendering', 'qa_check', 'strategizing', 'awaiting_review',
      'uploading', 'published', 'failed'
    )),

  progress_percent integer not null default 0
    check (progress_percent >= 0 and progress_percent <= 100),
  current_step_log text,
  error_message text,

  generated_script text,
  storyboard_json jsonb,

  video_storage_path text,
  video_public_url text,
  thumbnail_public_url text,

  yt_title text,
  yt_description text,
  yt_tags text[],
  yt_pinned_comment text,
  yt_category_id text not null default '28',
  yt_video_id text,
  yt_url text
);

drop trigger if exists trg_video_jobs_updated_at on public.video_jobs;
create trigger trg_video_jobs_updated_at
  before update on public.video_jobs
  for each row execute function public.handle_updated_at();

create index if not exists idx_video_jobs_created_at on public.video_jobs (created_at desc);
create index if not exists idx_video_jobs_status on public.video_jobs (status);

-- 3. Single-row secure YouTube OAuth2 token store
create table if not exists public.youtube_credentials (
  id integer primary key default 1 check (id = 1),
  channel_id text,
  channel_title text,
  refresh_token text not null,
  access_token text,
  token_expiry timestamptz,
  updated_at timestamptz not null default now()
);

drop trigger if exists trg_youtube_credentials_updated_at on public.youtube_credentials;
create trigger trg_youtube_credentials_updated_at
  before update on public.youtube_credentials
  for each row execute function public.handle_updated_at();

-- 4. Row Level Security (Strict by default)
alter table public.video_jobs enable row level security;
alter table public.youtube_credentials enable row level security;

-- Allow browser clients with anon key to subscribe via Realtime & read job metadata,
-- while blocking all anon writes (all mutations go through PIN-authenticated Server API
-- or GitHub Actions worker using SUPABASE_SERVICE_ROLE_KEY).
drop policy if exists "video_jobs_public_read" on public.video_jobs;
create policy "video_jobs_public_read"
  on public.video_jobs
  for select
  to anon, authenticated
  using (true);

-- youtube_credentials has ZERO anon/authenticated policies: strictly service_role only!

-- 5. Storage Buckets
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  (
    'job-inputs',
    'job-inputs',
    false,
    26214400, -- 25 MB limit
    array[
      'text/plain',
      'text/markdown',
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    ]
  ),
  (
    'job-exports',
    'job-exports',
    true,
    209715200, -- 200 MB limit
    array['video/mp4', 'image/png', 'image/jpeg']
  )
on conflict (id) do update set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit;

-- Public read policy on job-exports for mobile HTML5 <video> streaming & thumbnails
drop policy if exists "job_exports_public_read" on storage.objects;
create policy "job_exports_public_read"
  on storage.objects
  for select
  to public
  using (bucket_id = 'job-exports');

-- 6. Enable Supabase Realtime on video_jobs
do $$
begin
  if not exists (
    select 1
    from pg_publication_tables
    where pubname = 'supabase_realtime'
      and schemaname = 'public'
      and tablename = 'video_jobs'
  ) then
    alter publication supabase_realtime add table public.video_jobs;
  end if;
end $$;
