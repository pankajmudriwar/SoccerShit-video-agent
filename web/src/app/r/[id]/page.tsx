import { notFound } from "next/navigation";
import { ExternalLink, Star, Terminal, Youtube } from "lucide-react";
import { getSupabaseAdmin } from "@/lib/supabase";
import { CopyCommandButton } from "./CopyCommandButton";

export const dynamic = "force-dynamic";

interface ResourceItem {
  name: string;
  url: string;
  description?: string;
  github_stars?: string | null;
  license?: string | null;
  quick_command?: string | null;
}

interface ResourceBundle {
  title?: string;
  keyword?: string;
  summary?: string;
  items?: ResourceItem[];
}

export default async function PublicResourcePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!id || id.length < 8) {
    notFound();
  }

  const sb = getSupabaseAdmin();
  const { data: job, error } = await sb
    .from("video_jobs")
    .select("id, yt_title, status, storyboard_json")
    .eq("id", id)
    .maybeSingle();

  if (error || !job) {
    notFound();
  }

  const meta = (job.storyboard_json as { meta?: { resource_bundle?: ResourceBundle } } | null)?.meta;
  const bundle = meta?.resource_bundle;
  const items = bundle?.items || [];

  if (!bundle || items.length === 0) {
    notFound();
  }

  const channelUrl = process.env.NEXT_PUBLIC_YOUTUBE_CHANNEL_URL || "https://www.youtube.com";

  return (
    <main className="min-h-screen bg-[#F5F5F7] px-4 py-8 text-[#111114]">
      <div className="mx-auto max-w-xl space-y-5">
        <header className="rounded-[28px] border border-white/85 bg-white p-6 shadow-[0_24px_60px_rgba(15,23,42,0.08)]">
          <div className="mb-2 inline-flex items-center gap-2 rounded-full bg-[#111114] px-3 py-1 text-[11px] font-extrabold uppercase tracking-wider text-white">
            <span>{bundle.keyword ? `Keyword: ${bundle.keyword}` : "Verified Stack"}</span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-[#111114]">
            {bundle.title || job.yt_title || "Featured Resource Stack"}
          </h1>
          <p className="mt-1.5 text-sm font-medium text-[#6B7280]">
            {bundle.summary || "Official repositories, links, and setup commands from the Short."}
          </p>
        </header>

        <section className="space-y-4">
          {items.map((item) => (
            <article
              key={`${item.name}-${item.url}`}
              className="rounded-[24px] border border-white/85 bg-white p-5 shadow-[0_18px_48px_rgba(15,23,42,0.06)]"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-lg font-extrabold text-[#111114]">{item.name}</h2>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    {item.github_stars && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#FEF3C7] px-2.5 py-0.5 text-xs font-extrabold text-[#92400E]">
                        <Star className="h-3 w-3 fill-current" />
                        <span>{item.github_stars}</span>
                      </span>
                    )}
                    {item.license && (
                      <span className="rounded-full bg-[#DBEAFE] px-2.5 py-0.5 text-xs font-extrabold text-[#1D4ED8]">
                        {item.license}
                      </span>
                    )}
                  </div>
                </div>
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#111114] px-4 py-2 text-xs font-extrabold text-white transition hover:bg-black"
                >
                  <span>Open Link</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>

              {item.description && (
                <p className="mt-3 text-sm font-medium leading-relaxed text-[#4B5563]">
                  {item.description}
                </p>
              )}

              {item.quick_command && (
                <div className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-[#F5F5F7] px-3.5 py-2.5">
                  <div className="flex min-w-0 items-center gap-2 font-mono text-xs font-semibold text-[#111114]">
                    <Terminal className="h-3.5 w-3.5 shrink-0 text-[#6B7280]" />
                    <code className="truncate">{item.quick_command}</code>
                  </div>
                  <CopyCommandButton command={item.quick_command} />
                </div>
              )}
            </article>
          ))}
        </section>

        <footer className="pt-2 text-center">
          <a
            href={channelUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-full bg-[#DC2626] px-6 py-3 text-sm font-extrabold text-white shadow-lg transition hover:bg-[#B91C1C]"
          >
            <Youtube className="h-4 w-4" />
            <span>Subscribe on YouTube</span>
          </a>
        </footer>
      </div>
    </main>
  );
}
