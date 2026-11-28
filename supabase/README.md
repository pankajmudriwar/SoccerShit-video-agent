# Supabase Backend Setup Guide

This directory contains the database schema, RLS policies, Storage buckets, and Realtime configuration for **Viral ReelShort Studio**.

## Tables
1. **`public.video_jobs`**: Tracks every mobile-submitted prompt or document job through all pipeline stages (`queued -> scripting -> audio -> syncing -> directing -> rendering -> qa_check -> strategizing -> awaiting_review -> uploading -> published | failed`), stores `generated_script`, structured `storyboard_json`, exported `video_public_url` / `thumbnail_public_url`, and editable YouTube Shorts metadata.
2. **`public.youtube_credentials`**: Strict single-row (`id = 1`) OAuth2 refresh/access token store protected by RLS (accessible **only** via `SUPABASE_SERVICE_ROLE_KEY` from the Vercel API backend and GitHub Actions worker).

## Storage Buckets
- **`job-inputs`** (Private): Uploaded `.txt`, `.md`, `.pdf`, `.docx` source documents.
- **`job-exports`** (Public Read): Rendered 1080×1920 MP4 reels and QA verification thumbnails streamed directly in the phone PWA.

## Apply Migration
### Option A: Supabase Dashboard SQL Editor
1. Open your Supabase project -> **SQL Editor** -> **New query**.
2. Paste the full contents of [`migrations/001_init.sql`](./migrations/001_init.sql) and click **Run**.

### Option B: Supabase CLI
```bash
supabase link --project-ref <your-project-ref>
supabase db push
```

## Security Verification Checklist
- `youtube_credentials` has RLS enabled with zero `anon` policies (never exposed to client browsers).
- `video_jobs` allows `anon` read-only (`SELECT`) so live Supabase Realtime updates stream straight to the phone UI, while all `INSERT` / `UPDATE` / `DELETE` operations execute exclusively behind the PIN-authenticated Next.js API routes and GitHub Actions worker using `SUPABASE_SERVICE_ROLE_KEY`.
