"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ExternalLink,
  Flame,
  Loader2,
  RefreshCw,
  Sparkles,
  TrendingUp,
  Video,
  XCircle,
} from "lucide-react";
import type {
  YtContentIdea,
  YtStrategyRun,
  YtVideoInsight,
} from "@/lib/types";

interface StrategyApiResponse {
  strategyRun: YtStrategyRun | null;
  insights: YtVideoInsight[];
  ideas: YtContentIdea[];
  schemaPending?: boolean;
  error?: string;
}

function formatCompact(num: number | undefined | null): string {
  const n = Number(num ?? 0);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(Math.round(n));
}

function formatStyleLabel(style: string | null | undefined): string {
  if (style === "swiss_studio") return "Kinetic UI (Swiss)";
  if (style === "cinematic_flux") return "Cinematic Visuals";
  return "Auto Style";
}

function safeHostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "Source";
  }
}

export default function StrategyPage() {
  const router = useRouter();
  const [data, setData] = useState<StrategyApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [selectedHooks, setSelectedHooks] = useState<Record<string, string>>({});
  const [queuingIdeaId, setQueuingIdeaId] = useState<string | null>(null);

  const loadStrategy = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/strategy", { cache: "no-store" });
      const json = (await res.json()) as StrategyApiResponse;
      if (!res.ok && json.error) {
        setErrorMsg(json.error);
      }
      setData(json);

      setSelectedHooks((prev) => {
        const next = { ...prev };
        for (const idea of json.ideas ?? []) {
          if (!next[idea.id] && Array.isArray(idea.hook_options) && idea.hook_options.length > 0) {
            next[idea.id] = idea.hook_options[0];
          }
        }
        return next;
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to fetch strategy insights");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStrategy();
  }, [loadStrategy]);

  async function handleRefreshStrategy() {
    setRefreshing(true);
    setRefreshMessage(null);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/strategy/refresh", { method: "POST" });
      const json = (await res.json()) as { ok?: boolean; message?: string };
      if (!res.ok || !json.ok) {
        setErrorMsg(json.message ?? "Failed to dispatch strategy refresh.");
      } else {
        setRefreshMessage(
          json.message ??
            "Studio sync & trend strategist started in GitHub Actions. Reload in ~60 seconds."
        );
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Refresh request failed");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleQueueIdea(idea: YtContentIdea) {
    setQueuingIdeaId(idea.id);
    setErrorMsg(null);
    try {
      const chosenHook =
        selectedHooks[idea.id] ??
        (Array.isArray(idea.hook_options) && idea.hook_options.length > 0
          ? idea.hook_options[0]
          : "");

      const res = await fetch("/api/strategy/queue-idea", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ideaId: idea.id,
          selectedHook: chosenHook,
        }),
      });
      const json = (await res.json()) as {
        ok?: boolean;
        error?: string;
        job?: { id: string };
      };
      if (!res.ok || !json.ok || !json.job?.id) {
        setErrorMsg(json.error ?? "Failed to queue Short job.");
        setQueuingIdeaId(null);
        return;
      }

      router.push(`/jobs/${json.job.id}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to queue Short job");
      setQueuingIdeaId(null);
    }
  }

  const run = data?.strategyRun ?? null;
  const metrics = run?.channel_metrics ?? {};
  const insights = data?.insights ?? [];
  const ideas = data?.ideas ?? [];

  const totalViews =
    metrics.total_views ?? insights.reduce((acc, v) => acc + (v.views || 0), 0);
  const totalEngaged =
    metrics.total_engaged_views ??
    insights.reduce((acc, v) => acc + (v.engaged_views || 0), 0);
  const avgHookHold =
    metrics.avg_hook_hold_pct ??
    (insights.length > 0
      ? insights.reduce((acc, v) => {
          const r = Number(v.hook_hold_ratio || 0);
          return acc + (r <= 1 ? r * 100 : r);
        }, 0) / insights.length
      : 0);
  const avgRetention =
    metrics.avg_retention_pct ??
    (insights.length > 0
      ? insights.reduce((acc, v) => acc + (v.avg_view_percentage || 0), 0) /
        insights.length
      : 0);
  const netSubs =
    metrics.net_subscribers ??
    insights.reduce((acc, v) => acc + (v.subscribers_gained || 0), 0);

  return (
    <div className="space-y-4">
      <div className="studio-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-red-500" />
            <h1 className="text-lg font-bold tracking-tight">
              Studio Insights &amp; Viral Strategist
            </h1>
          </div>
          <p className="mt-0.5 text-xs text-zinc-400">
            Closed-loop YouTube Analytics + live trend grounding for high-reach Shorts.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefreshStrategy}
          disabled={refreshing}
          className="inline-flex items-center gap-2 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-red-500 disabled:opacity-60"
        >
          {refreshing ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" />
          )}
          Sync Studio &amp; Refresh Trends
        </button>
      </div>

      {data?.schemaPending && (
        <div className="studio-card border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-200">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-amber-400" />
            Strategy tables not yet initialized in Supabase
          </div>
          <p className="mt-1 text-amber-200/80">
            Run <code>supabase/migrations/004_youtube_strategy.sql</code> in your Supabase SQL
            Editor, reconnect YouTube with Analytics in{" "}
            <Link href="/settings" className="underline">
              Settings
            </Link>
            , then click Sync Studio &amp; Refresh Trends.
          </p>
        </div>
      )}

      {refreshMessage && (
        <div className="studio-card border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {refreshMessage}
        </div>
      )}

      {errorMsg && (
        <div className="studio-card border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">
          {errorMsg}
        </div>
      )}

      {loading ? (
        <div className="studio-card flex items-center justify-center gap-2 p-8 text-sm text-zinc-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading YouTube Studio insights...
        </div>
      ) : (
        <>
          {/* Channel Pulse Cards */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            <div className="studio-card p-3">
              <div className="text-[11px] text-zinc-400">Total Views</div>
              <div className="mt-1 text-lg font-bold">{formatCompact(totalViews)}</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[11px] text-zinc-400">Engaged Views</div>
              <div className="mt-1 text-lg font-bold">{formatCompact(totalEngaged)}</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[11px] text-zinc-400">Avg Hook Hold</div>
              <div className="mt-1 text-lg font-bold">{avgHookHold.toFixed(1)}%</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[11px] text-zinc-400">Avg Retention</div>
              <div className="mt-1 text-lg font-bold">{avgRetention.toFixed(1)}%</div>
            </div>
            <div className="studio-card col-span-2 p-3 sm:col-span-1">
              <div className="text-[11px] text-zinc-400">Net Subscribers</div>
              <div className="mt-1 text-lg font-bold text-emerald-400">
                +{formatCompact(netSubs)}
              </div>
            </div>
          </div>

          {/* Style Comparison + AI Diagnosis */}
          <div className="studio-card space-y-3 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Sparkles className="h-4 w-4 text-amber-400" />
                Channel AI Diagnosis
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                {typeof metrics.swiss_avg_retention === "number" && (
                  <span className="rounded-full border border-zinc-700 bg-zinc-900 px-2.5 py-0.5 text-zinc-300">
                    Swiss UI: {metrics.swiss_avg_retention.toFixed(1)}% ret.
                  </span>
                )}
                {typeof metrics.cinematic_avg_retention === "number" && (
                  <span className="rounded-full border border-zinc-700 bg-zinc-900 px-2.5 py-0.5 text-zinc-300">
                    Cinematic: {metrics.cinematic_avg_retention.toFixed(1)}% ret.
                  </span>
                )}
                {run?.best_render_style && (
                  <span className="rounded-full border border-red-500/40 bg-red-500/15 px-2.5 py-0.5 font-medium text-red-300">
                    Winner: {formatStyleLabel(run.best_render_style)}
                  </span>
                )}
              </div>
            </div>

            {run ? (
              <>
                <p className="text-sm leading-relaxed text-zinc-200">
                  {run.summary_diagnosis}
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3">
                    <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Winning Patterns
                    </div>
                    <ul className="space-y-1 text-xs text-zinc-300">
                      {(run.winning_patterns ?? []).map((pat, i) => (
                        <li key={i}>• {pat}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 p-3">
                    <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-rose-300">
                      <XCircle className="h-3.5 w-3.5" />
                      Avoid Patterns
                    </div>
                    <ul className="space-y-1 text-xs text-zinc-300">
                      {(run.avoid_patterns ?? []).map((pat, i) => (
                        <li key={i}>• {pat}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </>
            ) : (
              <p className="text-xs text-zinc-400">
                No strategy brief yet. Connect YouTube with Analytics in{" "}
                <Link href="/settings" className="text-red-400 underline">
                  Settings
                </Link>{" "}
                and click <strong>Sync Studio &amp; Refresh Trends</strong> to generate your
                first channel diagnosis and 5 ranked viral pitches.
              </p>
            )}
          </div>

          {/* 5 Ranked Next-Video Pitch Cards */}
          <div className="space-y-3">
            <div className="flex items-center justify-between px-1">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <Flame className="h-4 w-4 text-orange-400" />
                Recommended Next Shorts
              </h2>
              <span className="text-xs text-zinc-400">{ideas.length} ranked pitches</span>
            </div>

            {ideas.length === 0 ? (
              <div className="studio-card p-6 text-center text-xs text-zinc-400">
                No content pitches generated yet. Trigger a sync above to analyze live
                trends.
              </div>
            ) : (
              ideas.map((idea) => {
                const isQueuing = queuingIdeaId === idea.id;
                const chosenHook =
                  selectedHooks[idea.id] ?? idea.hook_options?.[0] ?? "";

                return (
                  <div key={idea.id} className="studio-card space-y-3 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-semibold text-zinc-200">
                            #{idea.rank_order}
                          </span>
                          <span className="rounded-full border border-orange-500/30 bg-orange-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-orange-300">
                            Reach Score {idea.reach_score}
                          </span>
                          <span className="rounded-full border border-sky-500/30 bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
                            {formatStyleLabel(idea.recommended_style)}
                          </span>
                        </div>
                        <h3 className="text-base font-bold text-zinc-100">
                          {idea.topic_title}
                        </h3>
                      </div>

                      {idea.video_job_id ? (
                        <Link
                          href={`/jobs/${idea.video_job_id}`}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25"
                        >
                          View Job
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleQueueIdea(idea)}
                          disabled={isQueuing}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-red-500 disabled:opacity-60"
                        >
                          {isQueuing ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Video className="h-3.5 w-3.5" />
                          )}
                          Generate This Short
                        </button>
                      )}
                    </div>

                    <p className="text-xs leading-relaxed text-zinc-300">
                      {idea.angle_brief}
                    </p>

                    {idea.why_now && (
                      <div className="rounded-lg border border-zinc-800 bg-zinc-900/70 px-3 py-2 text-xs text-zinc-300">
                        <span className="font-semibold text-zinc-200">Why now: </span>
                        {idea.why_now}
                      </div>
                    )}

                    {Array.isArray(idea.hook_options) && idea.hook_options.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
                          Choose Opening Hook
                        </div>
                        <div className="space-y-1.5">
                          {idea.hook_options.map((hook, idx) => (
                            <label
                              key={idx}
                              className={`flex cursor-pointer items-start gap-2 rounded-xl border p-2.5 text-xs transition ${
                                chosenHook === hook
                                  ? "border-red-500/60 bg-red-500/10 text-zinc-100"
                                  : "border-zinc-800 bg-zinc-900/50 text-zinc-300 hover:border-zinc-700"
                              }`}
                            >
                              <input
                                type="radio"
                                name={`hook-${idea.id}`}
                                value={hook}
                                checked={chosenHook === hook}
                                onChange={() =>
                                  setSelectedHooks((prev) => ({
                                    ...prev,
                                    [idea.id]: hook,
                                  }))
                                }
                                className="mt-0.5 accent-red-500"
                              />
                              <span>{hook}</span>
                            </label>
                          ))}
                        </div>
                      </div>
                    )}

                    {Array.isArray(idea.source_urls) && idea.source_urls.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {idea.source_urls.map((url, idx) => (
                          <a
                            key={idx}
                            href={url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-200"
                          >
                            {safeHostname(url)}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {/* Synced Video Insights */}
          {insights.length > 0 && (
            <div className="studio-card space-y-2.5 p-4">
              <h2 className="text-sm font-semibold text-zinc-200">
                Top Synced Channel Videos
              </h2>
              <div className="divide-y divide-zinc-800/80">
                {insights.slice(0, 10).map((video) => (
                  <div
                    key={video.youtube_video_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium text-zinc-100">
                        {video.title}
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                        <span>{formatCompact(video.views)} views</span>
                        <span>•</span>
                        <span>{formatCompact(video.engaged_views)} engaged</span>
                        {video.render_style && (
                          <>
                            <span>•</span>
                            <span className="text-sky-300">
                              {formatStyleLabel(video.render_style)}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-[11px]">
                      <span className="rounded-md bg-zinc-900 px-2 py-1 text-zinc-300">
                        Hook{" "}
                        {(
                          Number(video.hook_hold_ratio || 0) <= 1
                            ? Number(video.hook_hold_ratio || 0) * 100
                            : Number(video.hook_hold_ratio || 0)
                        ).toFixed(0)}
                        %
                      </span>
                      <span className="rounded-md bg-zinc-900 px-2 py-1 text-zinc-300">
                        Ret {Number(video.avg_view_percentage || 0).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
