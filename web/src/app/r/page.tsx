import { Youtube } from "lucide-react";
import { getSupabaseAdmin } from "@/lib/supabase";
import {
  ResourceDirectoryClient,
  type DirectoryEntry,
  type DirectoryResourceItem,
} from "./ResourceDirectoryClient";

export const dynamic = "force-dynamic";

interface StoredBundle {
  title?: string;
  keyword?: string;
  summary?: string;
  items?: DirectoryResourceItem[];
}

export default async function PublicResourceDirectoryPage() {
  const sb = getSupabaseAdmin();
  const { data: jobs } = await sb
    .from("video_jobs")
    .select("id, yt_title, topic, youtube_video_id, status, created_at, storyboard_json")
    .order("created_at", { ascending: false })
    .limit(80);

  const entries: DirectoryEntry[] = [];
  for (const job of jobs || []) {
    if (job.status === "cancelled" || job.status === "failed") continue;
    const meta = (job.storyboard_json as { meta?: { resource_bundle?: StoredBundle } } | null)?.meta;
    const bundle = meta?.resource_bundle;
    const items = bundle?.items || [];
    if (!bundle || items.length === 0) continue;
    entries.push({
      id: job.id,
      title: bundle.title || job.yt_title || job.topic || "Featured Stack",
      keyword: bundle.keyword || "STACK",
      summary: bundle.summary || "",
      youtubeUrl: job.youtube_video_id ? `https://youtube.com/shorts/${job.youtube_video_id}` : null,
      createdAt: job.created_at,
      items,
    });
  }

  const channelUrl = process.env.NEXT_PUBLIC_YOUTUBE_CHANNEL_URL || "https://www.youtube.com";

  return (
    <main className="min-h-screen bg-[#F5F5F7] px-4 py-8 text-[#111114]">
      <div className="mx-auto max-w-xl space-y-6">
        <header className="rounded-[28px] border border-white/85 bg-white p-6 shadow-[0_24px_60px_rgba(15,23,42,0.08)]">
          <div className="flex items-center justify-between gap-3">
            <span className="inline-flex items-center rounded-full bg-[#111114] px-3 py-1 text-[11px] font-extrabold uppercase tracking-wider text-white">
              Official Resource Hub
            </span>
            <a
              href={channelUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-full bg-[#FEF2F2] px-3 py-1 text-xs font-extrabold text-[#DC2626] hover:bg-[#FEE2E2]"
            >
              <Youtube className="h-3.5 w-3.5" />
              <span>Channel</span>
            </a>
          </div>
          <h1 className="mt-3 text-2xl font-black tracking-tight text-[#111114]">
            Every Tool, Repo &amp; Link From Our Shorts
          </h1>
          <p className="mt-1.5 text-sm font-medium text-[#6B7280]">
            Bookmark this page or tap any video card below to grab verified GitHub repos, official links, and commands.
          </p>
        </header>

        <ResourceDirectoryClient entries={entries} />
      </div>
    </main>
  );
}
