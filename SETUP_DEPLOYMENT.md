# Viral ReelShort Studio — Cloud Deployment Checklist

Follow these 5 setup steps to run your autonomous Phone-to-YouTube Shorts studio end-to-end.

---

## Step 1: Supabase Project Setup
1. Create a Supabase project at [supabase.com](https://supabase.com).
2. Open **SQL Editor → New Query**, paste [`supabase/migrations/001_init.sql`](./supabase/migrations/001_init.sql), and click **Run**.
3. Verify in **Database → Replication** that `video_jobs` is included in `supabase_realtime`, and in **Storage** that buckets `job-inputs` (private) and `job-exports` (public) exist.
4. Copy your keys from **Settings → API**:
   - Project URL (`SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_URL`)
   - `anon public` key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`)
   - `service_role` key (`SUPABASE_SERVICE_ROLE_KEY`)

---

## Step 2: Google Cloud & YouTube Data API v3 OAuth Setup
1. Open [Google Cloud Console](https://console.cloud.google.com/), create/select a project, and enable **YouTube Data API v3**.
2. Configure **OAuth consent screen** (External; add your Google account under Test Users while in testing, or publish the app). Add scopes:
   - `https://www.googleapis.com/auth/youtube.upload`
   - `https://www.googleapis.com/auth/youtube.force-ssl`
3. Under **Credentials → Create Credentials → OAuth client ID** (Application type: **Web application**):
   - Add Authorized redirect URI: `https://YOUR_VERCEL_DOMAIN.vercel.app/api/youtube/callback`
   - Add local test redirect URI (optional): `http://localhost:3000/api/youtube/callback`
4. Copy `Client ID` (`YOUTUBE_CLIENT_ID`) and `Client secret` (`YOUTUBE_CLIENT_SECRET`).

---

## Step 3: GitHub Repository & Cloud Worker Secrets
1. Push this repository to GitHub (private repository recommended).
2. Create a Fine-Grained Personal Access Token (`GITHUB_PAT`) under **GitHub Settings → Developer settings → Personal access tokens** scoped to this repo with:
   - **Actions:** Read and write
   - **Contents:** Read and write (required for `repository_dispatch`)
3. In your GitHub repository go to **Settings → Secrets and variables → Actions** and add the **Secrets** listed in `.env.example`:
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `GEMINI_API_KEY`
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
4. Optional **Variables**: `GEMINI_MODEL` (`gemini-4-hydrogen`), `GEMINI_FAST_MODEL` (`gemini-3.5-flash-lite`).

---

## Step 4: Deploy Mobile PWA to Vercel
1. Import this GitHub repository into [Vercel](https://vercel.com) and set **Root Directory** to `web`.
2. Add all Vercel environment variables from `.env.example`:
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `NEXT_PUBLIC_APP_URL`
   - `APP_ACCESS_PIN`
   - `SESSION_SECRET`
   - `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_PAT`
   - `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`
3. Deploy! Once live, ensure your Google OAuth redirect URI matches `https://<your-vercel-domain>/api/youtube/callback`.

---

## Step 5: Install on Android & Connect Channel
1. Open your Vercel URL in Chrome on Android, log in with `APP_ACCESS_PIN`.
2. Tap **Install App** (or Chrome menu **Add to Home screen**) to install as a standalone PWA.
3. Open **Settings → Connect YouTube Channel** and complete the Google OAuth consent flow once.
4. Go to **Create**, paste a prompt or attach a `.pdf`/`.docx`/`.txt`, tap **Generate Viral Reel**, watch the live pipeline progress on your phone, review the 9:16 preview & edit SEO metadata, and tap **Publish to YouTube Now**.
