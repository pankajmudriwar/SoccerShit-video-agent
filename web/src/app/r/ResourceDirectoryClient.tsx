"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, ExternalLink, Search, Star } from "lucide-react";

export interface DirectoryResourceItem {
  name: string;
  url: string;
  official_domain?: string | null;
  github_stars?: string | null;
  license?: string | null;
}

export interface DirectoryEntry {
  id: string;
  title: string;
  keyword: string;
  summary: string;
  youtubeUrl: string | null;
  createdAt: string;
  items: DirectoryResourceItem[];
}

export function ResourceDirectoryClient({ entries }: { entries: DirectoryEntry[] }) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => {
      if (e.title.toLowerCase().includes(q) || e.keyword.toLowerCase().includes(q)) {
        return true;
      }
      return e.items.some(
        (i) =>
          i.name.toLowerCase().includes(q) ||
          (i.official_domain ?? "").toLowerCase().includes(q) ||
          i.url.toLowerCase().includes(q),
      );
    });
  }, [entries, query]);

  return (
    <div className="space-y-5">
      <div className="relative">
        <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6B7280]" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search any tool, repo, or video title..."
          className="w-full rounded-2xl border border-black/10 bg-white py-3.5 pl-11 pr-4 text-sm font-medium text-[#111114] shadow-sm outline-none transition focus:border-[#2563EB] focus:ring-2 focus:ring-[#2563EB]/20"
        />
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-[24px] border border-white/85 bg-white p-8 text-center shadow-sm">
          <p className="text-sm font-bold text-[#111114]">No matching tools or Shorts found.</p>
          <p className="mt-1 text-xs text-[#6B7280]">Try a different keyword or clear the search box.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((entry) => (
            <article
              key={entry.id}
              className="rounded-[24px] border border-white/85 bg-white p-5 shadow-[0_18px_48px_rgba(15,23,42,0.06)]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="rounded-full bg-[#111114] px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white">
                  {entry.keyword}
                </span>
                <span className="text-[11px] font-semibold text-[#6B7280]">
                  {new Date(entry.createdAt).toLocaleDateString("en-US", {
                    month: "short",
                    day: "numeric",
                    year: "numeric",
                  })}
                </span>
              </div>

              <h2 className="mt-2.5 text-lg font-black tracking-tight text-[#111114]">
                {entry.title}
              </h2>
              {entry.summary && (
                <p className="mt-1 text-xs font-medium text-[#6B7280]">{entry.summary}</p>
              )}

              <div className="mt-3 flex flex-wrap gap-2">
                {entry.items.map((item) => (
                  <a
                    key={`${entry.id}-${item.name}-${item.url}`}
                    href={item.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-xl border border-black/10 bg-[#F9FAFB] px-3 py-1.5 text-xs font-bold text-[#111114] transition hover:border-[#2563EB]/40 hover:bg-[#EFF6FF]"
                  >
                    <span>{item.name}</span>
                    {item.github_stars && (
                      <span className="inline-flex items-center gap-0.5 text-[11px] text-[#92400E]">
                        <Star className="h-3 w-3 fill-current" />
                        {item.github_stars}
                      </span>
                    )}
                    <ExternalLink className="h-3 w-3 text-[#6B7280]" />
                  </a>
                ))}
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <Link
                  href={`/r/${entry.id}`}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-3.5 py-2 text-xs font-extrabold text-white transition hover:bg-[#1D4ED8]"
                >
                  <span>Open Full Stack</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
                {entry.youtubeUrl && (
                  <a
                    href={entry.youtubeUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-xl border border-black/10 bg-white px-3.5 py-2 text-xs font-bold text-[#111114] hover:bg-[#F3F4F6]"
                  >
                    <span>Watch Short</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
