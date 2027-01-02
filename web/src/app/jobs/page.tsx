"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight, Loader2, RefreshCw, RotateCcw, Square } from "lucide-react";
import { StatusBadge } from "@/components/StatusBadge";
import { ACTIVE_NON_TERMINAL_STATUSES } from "@/lib/staleJobReaper";
import { getSupabaseBrowser } from "@/lib/supabase";
import type { VideoJob } from "@/lib/types";

export default function JobsQueuePage() {
  const [jobs, setJobs] = useState<VideoJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadJobs = async () => {
    try {
      const res = await fetch("/api/jobs", { cache: "no-store" });
      if (res.ok) {
        const data = (await res.json()) as { jobs: VideoJob[] };
        setJobs(data.jobs || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();

    let channel: ReturnType<ReturnType<typeof getSupabaseBrowser>["channel"]> | null = null;
    try {
      const sb = getSupabaseBrowser();
      channel = sb
        .channel("video-jobs-feed")
        .on(
          "postgres_changes",
          { event: "*", schema: "public", table: "video_jobs" },
          (payload) => {
            if (payload.eventType === "INSERT") {
              const newJob = payload.new as VideoJob;
              setJobs((prev) => [newJob, ...prev.filter((j) => j.id !== newJob.id)]);
            } else if (payload.eventType === "UPDATE") {
              const updated = payload.new as VideoJob;
              setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
            } else if (payload.eventType === "DELETE") {
              const oldRow = payload.old as { id?: string };
              if (oldRow?.id) {
                setJobs((prev) => prev.filter((j) => j.id !== oldRow.id));
              }
            }
          }
        )
        .subscribe();
    } catch {
      // Realtime optional if browser env vars aren't configured yet
    }

    return () => {
      if (channel) {
        channel.unsubscribe();
      }
    };
  }, []);

  const handleCancelJob = async (e: React.MouseEvent, jobId: string) => {
    e.preventDefault();
    e.stopPropagation();
    if (busyJobId) return;
    if (!window.confirm("Halt this render?")) return;
    setBusyJobId(jobId);
    setActionError(null);
    try {
      const res = await fetch(`/api/jobs/${jobId}/cancel`, { method: "POST" });
      const data = (await res.json()) as { error?: string; job?: VideoJob };
      if (!res.ok) {
        setActionError(data.error || "Failed to halt job.");
      } else if (data.job) {
        setJobs((prev) => prev.map((j) => (j.id === jobId ? data.job! : j)));
      }
      await loadJobs();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to halt job.");
    } finally {
      setBusyJobId(null);
    }
  };

  const handleRetryJob = async (e: React.MouseEvent, job: VideoJob) => {
    e.preventDefault();
    e.stopPropagation();
    if (busyJobId) return;
    setBusyJobId(job.id);
    setActionError(null);
    try {
      const meta = (job.storyboard_json as { meta?: { format_mode?: string } } | null)?.meta;
      const isLongform = meta?.format_mode === "long_16x9";
      const res = await fetch("/api/trigger", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jobId: job.id,
          eventType: isLongform ? "render_longform" : "render_video",
          renderStyle: job.render_style,
        }),
      });
      const data = (await res.json()) as { error?: string };
      if (!res.ok) {
        setActionError(data.error || "Failed to re-queue render.");
      }
      await loadJobs();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to re-queue render.");
    } finally {
      setBusyJobId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between px-1">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-[#111111]">
            Render Queue
          </h1>
          <p className="text-xs font-semibold text-[#6B7280]">
            Real-time progress synced from Supabase
          </p>
        </div>
        <button
          type="button"
          onClick={loadJobs}
          aria-label="Refresh job queue"
          className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-black/10 bg-white px-4 py-2 text-xs font-bold text-[#111111] shadow-sm active:scale-95"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Refresh</span>
        </button>
      </div>

      {actionError && (
        <div className="rounded-2xl border border-red-200 bg-[#FEE2E2] px-4 py-2.5 text-xs font-bold text-[#991B1B]">
          {actionError}
        </div>
      )}

      {loading ? (
        <div className="studio-card p-6 text-center text-sm font-semibold text-[#6B7280]">
          Loading studio queue...
        </div>
      ) : jobs.length === 0 ? (
        <div className="studio-card p-8 text-center">
          <p className="text-base font-bold text-[#111111]">No video jobs yet.</p>
          <p className="mt-1 text-sm text-[#6B7280]">
            Create your first 9:16 Short in the Create tab.
          </p>
          <Link
            href="/"
            className="mt-4 inline-flex min-h-[48px] items-center rounded-full bg-[#111111] px-6 py-2.5 text-sm font-extrabold text-white"
          >
            Create New Reel
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => {
            const titleText =
              job.yt_title ||
              (job.raw_text ? job.raw_text.slice(0, 56) : job.source_file_path?.split("/").pop()) ||
              "Untitled Reel";
            return (
              <Link
                key={job.id}
                href={`/jobs/${job.id}`}
                className="studio-card flex items-center gap-3.5 p-4 transition active:scale-[0.99]"
              >
                {job.thumbnail_public_url ? (
                  <img
                    src={job.thumbnail_public_url}
                    alt=""
                    className="h-20 w-12 shrink-0 rounded-xl border border-black/10 object-cover"
                  />
                ) : (
                  <div className="flex h-20 w-12 shrink-0 items-center justify-center rounded-xl border border-black/10 bg-[#EFEFEF] text-xs font-black text-[#6B7280]">
                    9:16
                  </div>
                )}

                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="truncate text-sm font-extrabold text-[#111111]">
                      {titleText}
                    </h2>
                    <StatusBadge status={job.status} />
                  </div>

                  <progress
                    aria-label={`Progress for ${titleText}`}
                    className="studio-progress"
                    value={job.progress_percent}
                    max={100}
                  />

                  <div className="flex items-center justify-between gap-2 text-xs text-[#6B7280]">
                    <span className="truncate font-medium">
                      {job.current_step_log || `Status: ${job.status}`}
                    </span>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {job.theme_id && (
                        <span className="rounded-full bg-[#EFEFEF] px-2 py-0.5 font-mono text-[10px] font-bold text-[#4B5563]">
                          {job.theme_id}
                        </span>
                      )}
                      <span className="font-mono font-bold text-[#111111]">
                        {job.progress_percent}%
                      </span>
                      {ACTIVE_NON_TERMINAL_STATUSES.has(String(job.status || "").toLowerCase()) && (
                        <button
                          type="button"
                          disabled={busyJobId === job.id}
                          onClick={(e) => handleCancelJob(e, job.id)}
                          className="inline-flex items-center gap-1 rounded-full border border-red-300 bg-red-50 px-2.5 py-1 text-[11px] font-bold text-[#991B1B] transition hover:bg-red-100 disabled:opacity-50"
                        >
                          {busyJobId === job.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <Square className="h-2.5 w-2.5 fill-current" />
                          )}
                          <span>Stop</span>
                        </button>
                      )}
                      {(job.status === "cancelled" ||
                        job.status === "failed" ||
                        (job.status === "queued" && job.progress_percent <= 2)) && (
                        <button
                          type="button"
                          disabled={busyJobId === job.id}
                          onClick={(e) => handleRetryJob(e, job)}
                          className="inline-flex items-center gap-1 rounded-full border border-black/15 bg-white px-2.5 py-1 text-[11px] font-bold text-[#111111] transition hover:bg-neutral-100 disabled:opacity-50"
                        >
                          {busyJobId === job.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <RotateCcw className="h-3 w-3" />
                          )}
                          <span>Retry</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>

                <ChevronRight className="h-5 w-5 shrink-0 text-[#6B7280]" aria-hidden="true" />
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
