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
  schemaErrorDetail?: string;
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
  const measuredInsights = insights.filter((v) => Number(v.avg_view_percentage || 0) > 0);
  const hookPool = measuredInsights.length > 0 ? measuredInsights : insights;
  const avgHookHold =
    metrics.avg_hook_hold_pct ??
    (hookPool.length > 0
      ? hookPool.reduce((acc, v) => {
          const r = Number(v.hook_hold_ratio || 0);
          return acc + (r <= 1 ? r * 100 : r);
        }, 0) / hookPool.length
      : 0);
  const avgRetention =
    metrics.avg_retention_pct ??
    (measuredInsights.length > 0
      ? measuredInsights.reduce((acc, v) => acc + (v.avg_view_percentage || 0), 0) /
        measuredInsights.length
      : 0);
  const netSubs =
    metrics.net_subscribers ??
    insights.reduce((acc, v) => acc + (v.subscribers_gained || 0), 0);

  return (
    <div className="space-y-4 text-[#111111]">
      <div className="studio-card flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
        <div>
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-red-600" />
            <h1 className="text-lg font-extrabold tracking-tight text-[#111111]">
              Studio Insights &amp; Viral Strategist
            </h1>
          </div>
          <p className="mt-0.5 text-xs text-gray-600">
            Closed-loop YouTube Analytics + live trend grounding for high-reach Shorts.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefreshStrategy}
          disabled={refreshing}
          className="inline-flex items-center gap-2 rounded-xl bg-[#111111] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-black/85 disabled:opacity-60"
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
        <div className="studio-card border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
          <div className="flex items-center gap-2 font-bold text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            Strategy tables not found on connected Supabase project
          </div>
          <p className="mt-1 text-amber-900">
            Run <code>supabase/migrations/004_youtube_strategy.sql</code> followed by{" "}
            <code>NOTIFY pgrst, &apos;reload schema&apos;;</code> in the Supabase SQL Editor for
            the same project configured in <code>SUPABASE_URL</code>.
          </p>
          {data.schemaErrorDetail && (
            <p className="mt-1.5 rounded-lg bg-amber-100/80 px-2.5 py-1 font-mono text-[11px] text-amber-900">
              {data.schemaErrorDetail}
            </p>
          )}
        </div>
      )}

      {refreshMessage && (
        <div className="studio-card border-emerald-300 bg-emerald-50 p-3.5 text-xs font-medium text-emerald-900">
          {refreshMessage}
        </div>
      )}

      {errorMsg && (
        <div className="studio-card border-red-300 bg-red-50 p-3.5 text-xs font-medium text-red-900">
          {errorMsg}
        </div>
      )}

      {loading ? (
        <div className="studio-card flex items-center justify-center gap-2 p-8 text-sm text-gray-600">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading YouTube Studio insights...
        </div>
      ) : (
        <>
          {/* Channel Pulse Cards */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            <div className="studio-card p-3.5">
              <div className="text-[11px] font-medium text-gray-500">Total Views</div>
              <div className="mt-1 text-xl font-extrabold text-[#111111]">
                {formatCompact(totalViews)}
              </div>
            </div>
            <div className="studio-card p-3.5">
              <div className="text-[11px] font-medium text-gray-500">Engaged Views</div>
              <div className="mt-1 text-xl font-extrabold text-[#111111]">
                {formatCompact(totalEngaged)}
              </div>
            </div>
            <div className="studio-card p-3.5">
              <div className="text-[11px] font-medium text-gray-500">Avg Hook Hold</div>
              <div className="mt-1 text-xl font-extrabold text-[#111111]">
                {avgHookHold.toFixed(1)}%
              </div>
            </div>
            <div className="studio-card p-3.5">
              <div className="text-[11px] font-medium text-gray-500">Avg Retention</div>
              <div className="mt-1 text-xl font-extrabold text-[#111111]">
                {avgRetention.toFixed(1)}%
              </div>
            </div>
            <div className="studio-card col-span-2 p-3.5 sm:col-span-1">
              <div className="text-[11px] font-medium text-gray-500">Net Subscribers</div>
              <div className="mt-1 text-xl font-extrabold text-emerald-700">
                +{formatCompact(netSubs)}
              </div>
            </div>
          </div>

          {/* Style Comparison + AI Diagnosis */}
          <div className="studio-card space-y-3 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-bold text-[#111111]">
                <Sparkles className="h-4 w-4 text-amber-600" />
                Channel AI Diagnosis
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                {typeof metrics.swiss_avg_retention === "number" && (
                  <span className="rounded-full border border-gray-200 bg-gray-100 px-2.5 py-0.5 font-medium text-gray-800">
                    Swiss UI: {metrics.swiss_avg_retention.toFixed(1)}% ret.
                  </span>
                )}
                {typeof metrics.cinematic_avg_retention === "number" && (
                  <span className="rounded-full border border-gray-200 bg-gray-100 px-2.5 py-0.5 font-medium text-gray-800">
                    Cinematic: {metrics.cinematic_avg_retention.toFixed(1)}% ret.
                  </span>
                )}
                {run?.best_render_style && (
                  <span className="rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 font-semibold text-red-700">
                    Winner: {formatStyleLabel(run.best_render_style)}
                  </span>
                )}
              </div>
            </div>

            {run ? (
              <>
                <p className="text-sm leading-relaxed text-gray-800">
                  {run.summary_diagnosis}
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-3.5">
                    <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-emerald-800">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Winning Patterns
                    </div>
                    <ul className="space-y-1 text-xs text-gray-800">
                      {(run.winning_patterns ?? []).map((pat, i) => (
                        <li key={i}>• {pat}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-2xl border border-rose-200 bg-rose-50/70 p-3.5">
                    <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-rose-800">
                      <XCircle className="h-3.5 w-3.5" />
                      Avoid Patterns
                    </div>
                    <ul className="space-y-1 text-xs text-gray-800">
                      {(run.avoid_patterns ?? []).map((pat, i) => (
                        <li key={i}>• {pat}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </>
            ) : (
              <p className="text-xs text-gray-600">
                No strategy brief yet. Connect YouTube with Analytics in{" "}
                <Link href="/settings" className="font-semibold text-red-600 underline">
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
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#111111]">
                <Flame className="h-4 w-4 text-orange-600" />
                Recommended Next Shorts
              </h2>
              <span className="text-xs font-medium text-gray-600">
                {ideas.length} ranked pitches
              </span>
            </div>

            {ideas.length === 0 ? (
              <div className="studio-card p-6 text-center text-xs text-gray-600">
                No content pitches generated yet. Trigger a sync above to analyze live
                trends.
              </div>
            ) : (
              ideas.map((idea) => {
                const isQueuing = queuingIdeaId === idea.id;
                const chosenHook =
                  selectedHooks[idea.id] ?? idea.hook_options?.[0] ?? "";

                return (
                  <div key={idea.id} className="studio-card space-y-3 p-4 sm:p-5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-[11px] font-bold text-gray-800">
                            #{idea.rank_order}
                          </span>
                          <span className="rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-[11px] font-semibold text-orange-800">
                            Reach Score {idea.reach_score}
                          </span>
                          <span className="rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-800">
                            {formatStyleLabel(idea.recommended_style)}
                          </span>
                        </div>
                        <h3 className="text-base font-extrabold text-[#111111]">
                          {idea.topic_title}
                        </h3>
                      </div>

                      {idea.video_job_id ? (
                        <Link
                          href={`/jobs/${idea.video_job_id}`}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100"
                        >
                          View Job
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleQueueIdea(idea)}
                          disabled={isQueuing}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-red-700 disabled:opacity-60"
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

                    <p className="text-xs leading-relaxed text-gray-700">
                      {idea.angle_brief}
                    </p>

                    {idea.why_now && (
                      <div className="rounded-xl border border-gray-200 bg-gray-50 px-3 py-2 text-xs text-gray-700">
                        <span className="font-bold text-[#111111]">Why now: </span>
                        {idea.why_now}
                      </div>
                    )}

                    {Array.isArray(idea.hook_options) && idea.hook_options.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-500">
                          Choose Opening Hook
                        </div>
                        <div className="space-y-1.5">
                          {idea.hook_options.map((hook, idx) => (
                            <label
                              key={idx}
                              className={`flex cursor-pointer items-start gap-2 rounded-xl border p-2.5 text-xs transition ${
                                chosenHook === hook
                                  ? "border-red-400 bg-red-50 text-[#111111]"
                                  : "border-gray-200 bg-gray-50/70 text-gray-700 hover:border-gray-300"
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
                                className="mt-0.5 accent-red-600"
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
                            className="inline-flex items-center gap-1 rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1 text-[11px] font-medium text-gray-600 transition hover:border-gray-300 hover:text-[#111111]"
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
            <div className="studio-card space-y-2.5 p-4 sm:p-5">
              <h2 className="text-sm font-bold text-[#111111]">
                Top Synced Channel Videos
              </h2>
              <div className="divide-y divide-gray-200">
                {insights.slice(0, 10).map((video) => (
                  <div
                    key={video.youtube_video_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-semibold text-[#111111]">
                        {video.title}
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-gray-500">
                        <span>{formatCompact(video.views)} views</span>
                        <span>•</span>
                        <span>{formatCompact(video.engaged_views)} engaged</span>
                        {video.render_style && (
                          <>
                            <span>•</span>
                            <span className="font-medium text-sky-700">
                              {formatStyleLabel(video.render_style)}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-[11px] font-semibold">
                      <span className="rounded-md bg-gray-100 px-2 py-1 text-gray-800">
                        Hook{" "}
                        {(
                          Number(video.hook_hold_ratio || 0) <= 1
                            ? Number(video.hook_hold_ratio || 0) * 100
                            : Number(video.hook_hold_ratio || 0)
                        ).toFixed(0)}
                        %
                      </span>
                      <span className="rounded-md bg-gray-100 px-2 py-1 text-gray-800">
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
