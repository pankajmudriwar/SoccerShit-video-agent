-- ============================================================================
-- VIRAL REELSHORT STUDIO — CHECKPOINT STORAGE MIGRATION (008)
-- Private bucket for resumable stage checkpoints. Idempotent.
-- Production code also falls back to currently allowed MIME types if this
-- migration has not been applied yet.
-- ============================================================================

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  (
    'job-checkpoints',
    'job-checkpoints',
    false,
    209715200,
    array[
      'application/json',
      'application/gzip',
      'application/octet-stream',
      'text/plain',
      'video/mp4',
      'image/jpeg',
      'image/png'
    ]
  )
on conflict (id) do update set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

-- Expand job-exports so JSON/gzip checkpoints can land if the private bucket is absent.
update storage.buckets
set allowed_mime_types = array[
  'video/mp4',
  'image/png',
  'image/jpeg',
  'application/json',
  'application/gzip',
  'application/octet-stream',
  'text/plain'
]
where id = 'job-exports';
