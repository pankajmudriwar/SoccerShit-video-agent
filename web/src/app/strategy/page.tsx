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
  AnimationStyle,
  FormatMode,
  LongformPitch,
  YtContentIdea,
  YtStrategyRun,
  YtVideoInsight,
} from "@/lib/types";
import { AnimationStylePicker } from "@/components/AnimationStylePicker";
import {
  StrategyGenerateModal,
  type StrategyGeneratePayload,
} from "@/components/StrategyGenerateModal";

interface ProofMeta {
  proof_source_url?: string | null;
  freshness_date?: string | null;
  proof_score?: number | null;
  pillar?: string | null;
  repo_name?: string | null;
  implementation_preview?: string | null;
  hook?: string | null;
  why_watch?: string | null;
  key_takeaway?: string | null;
}

type StrategyIdeaView = YtContentIdea & ProofMeta;
type LongformPitchView = LongformPitch & ProofMeta;

interface StrategyApiResponse {
  strategyRun: YtStrategyRun | null;
  insights: YtVideoInsight[];
  ideas: StrategyIdeaView[];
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
  if (style === "swiss_studio") return "Context Mode";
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
  const [modalIdea, setModalIdea] = useState<StrategyIdeaView | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [formatTab, setFormatTab] = useState<FormatMode>("short_9x16");
  const [animationStyle, setAnimationStyle] = useState<AnimationStyle>("mixed");
  const [longformPitches, setLongformPitches] = useState<LongformPitchView[]>([]);
  const [scoutingLongform, setScoutingLongform] = useState(false);
  const [longformMsg, setLongformMsg] = useState<string | null>(null);
  const [modalLongformPitch, setModalLongformPitch] = useState<LongformPitch | null>(null);
  const [modalCustomLongform, setModalCustomLongform] = useState(false);
  const [queuingLongform, setQueuingLongform] = useState(false);
  const [autopilotMode, setAutopilotMode] = useState<"off" | "draft_only" | "auto_publish">("off");
  const [autopilotInterval, setAutopilotInterval] = useState<2 | 4 | 6 | 8>(4);
  const [autopilotSaving, setAutopilotSaving] = useState(false);
  const [autopilotMsg, setAutopilotMsg] = useState<string | null>(null);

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
    fetch("/api/strategy/longform", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((lf: { pitches?: LongformPitch[] } | null) => {
        if (Array.isArray(lf?.pitches)) setLongformPitches(lf.pitches);
      })
      .catch(() => {});
    fetch("/api/autopilot", { cache: "no-store" })
      .then((r) => r.json())
      .then((ap: { settings?: { mode?: "off" | "draft_only" | "auto_publish"; interval_hours?: 2 | 4 | 6 | 8 } }) => {
        if (ap.settings?.mode) setAutopilotMode(ap.settings.mode);
        if (ap.settings?.interval_hours) setAutopilotInterval(ap.settings.interval_hours);
      })
      .catch(() => {});
  }, [loadStrategy]);

  async function saveAutopilot(
    nextMode: "off" | "draft_only" | "auto_publish",
    nextInterval: 2 | 4 | 6 | 8,
    runNow = false
  ) {
    setAutopilotSaving(true);
    setAutopilotMsg(null);
    setAutopilotMode(nextMode);
    setAutopilotInterval(nextInterval);
    try {
      const res = await fetch("/api/autopilot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: nextMode, interval_hours: nextInterval, runNow }),
      });
      const json = (await res.json()) as { message?: string; error?: string };
      if (!res.ok) throw new Error(json.error || "Failed to update autopilot.");
      setAutopilotMsg(json.message || "Autopilot updated.");
    } catch (err) {
      setAutopilotMsg(err instanceof Error ? err.message : "Autopilot update failed.");
    } finally {
      setAutopilotSaving(false);
    }
  }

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

  async function handleScoutLongform() {
    setScoutingLongform(true);
    setLongformMsg(null);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/strategy/longform", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "scout" }),
      });
      const json = (await res.json()) as { ok?: boolean; error?: string };
      if (!res.ok || !json.ok) {
        setErrorMsg(json.error ?? "Failed to dispatch long-form trend scout.");
      } else {
        setLongformMsg("Long-form trend scout dispatched to GitHub Actions. Refresh in ~45s to see the new pitches.");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to scout long-form trends");
    } finally {
      setScoutingLongform(false);
    }
  }

  async function handleConfirmQueueIdea(audioPayload: StrategyGeneratePayload) {
    if (modalLongformPitch || modalCustomLongform) {
      setQueuingLongform(true);
      setModalError(null);
      try {
        const targetMins = audioPayload.target_duration_min || modalLongformPitch?.target_duration_min || 6;
        const rawText = modalCustomLongform
          ? String(audioPayload.custom_topic || "").trim()
          : [
              `Long-Form Story Title: ${modalLongformPitch?.title}`,
              `Format: ${modalLongformPitch?.format_type} (${targetMins} min)`,
              `Paradox Hook: ${modalLongformPitch?.paradox_hook || modalLongformPitch?.hook_paradox || ""}`,
              `Open Loop Question: ${modalLongformPitch?.open_loop_question || modalLongformPitch?.open_loop_payoff || ""}`,
              modalLongformPitch?.unspoken_catch ? `Unspoken Catch: ${modalLongformPitch.unspoken_catch}` : "",
              `6-Act Story Outline:\n${((modalLongformPitch?.act_outline || modalLongformPitch?.chapter_outline) || []).map((c, i) => `Act ${i + 1}: ${c}`).join("\n")}`,
              Array.isArray(modalLongformPitch?.source_urls) && modalLongformPitch.source_urls.length > 0
                ? `Reference URLs: ${modalLongformPitch.source_urls.join(", ")}`
                : "",
            ]
              .filter(Boolean)
              .join("\n\n");

        const createRes = await fetch("/api/jobs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source_type: "text",
            raw_text: rawText,
            instructions: `Generate a ${targetMins}-minute 16:9 widescreen deep-dive video grounded strictly in the provided facts and URLs.`,
            render_style: "swiss_studio",
            publish_mode: "review_before_upload",
            format_mode: "long_16x9",
            animation_style: animationStyle,
            target_duration_min: targetMins,
            voice_preset: audioPayload.voice_preset,
            bgm_preset: audioPayload.bgm_preset,
            video_canvas: audioPayload.video_canvas,
            ...(modalLongformPitch ? { longform_pitch: { ...modalLongformPitch, target_duration_min: targetMins } } : {}),
          }),
        });
        const createJson = (await createRes.json()) as { job?: { id: string }; error?: string };
        if (!createRes.ok || !createJson.job?.id) {
          setModalError(createJson.error ?? "Failed to create long-form job.");
          setQueuingLongform(false);
          return;
        }

        const triggerRes = await fetch("/api/trigger", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            jobId: createJson.job.id,
            eventType: "render_video",
            renderStyle: "swiss_studio",
          }),
        });
        const triggerJson = (await triggerRes.json()) as { error?: string };
        if (!triggerRes.ok) {
          setModalError(triggerJson.error ?? "Job created, but render_longform dispatch failed.");
          setQueuingLongform(false);
          return;
        }

        setModalLongformPitch(null);
        setModalCustomLongform(false);
        setQueuingLongform(false);
        router.push(`/jobs/${createJson.job.id}`);
      } catch (err) {
        setModalError(err instanceof Error ? err.message : "Failed to queue long-form video");
        setQueuingLongform(false);
      }
      return;
    }
    if (!modalIdea) return;
    const idea = modalIdea;
    setQueuingIdeaId(idea.id);
    setModalError(null);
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
          voice_preset: audioPayload.voice_preset,
          bgm_preset: audioPayload.bgm_preset,
          video_canvas: audioPayload.video_canvas,
          animation_style: animationStyle,
        }),
      });
      const json = (await res.json()) as {
        ok?: boolean;
        error?: string;
        job?: { id: string };
      };
      if (!res.ok || !json.ok || !json.job?.id) {
        const msg = json.error ?? "Failed to queue Short job.";
        setModalError(msg);
        setErrorMsg(msg);
        setQueuingIdeaId(null);
        return;
      }

      setModalIdea(null);
      setQueuingIdeaId(null);
      router.push(`/jobs/${json.job.id}`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to queue Short job";
      setModalError(msg);
      setErrorMsg(msg);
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

      {/* Format Mode Toggle: Short (9:16) vs Long-Form (16:9) */}
      <div className="grid grid-cols-2 gap-2 rounded-2xl border border-black/10 bg-white p-1.5 dark:border-[#1F2937] dark:bg-[#111827]">
        {[
          { value: "short_9x16" as const, label: "Short (9:16) Strategy" },
          { value: "long_16x9" as const, label: "Long-Form (16:9) Watch-Hour" },
        ].map((tab) => (
          <button
            key={tab.value}
            type="button"
            onClick={() => setFormatTab(tab.value)}
            aria-pressed={formatTab === tab.value}
            className={`min-h-[42px] rounded-xl px-3 py-2 text-xs font-extrabold transition ${
              formatTab === tab.value
                ? "bg-[#111111] text-white dark:bg-[#6366F1]"
                : "text-[#4B5563] hover:bg-gray-100 dark:text-[#94A3B8] dark:hover:bg-[#1F2937]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <AnimationStylePicker value={animationStyle} onChange={setAnimationStyle} />

      {formatTab === "long_16x9" && (
        <section className="space-y-4">
          <div className="studio-card flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
            <div>
              <h2 className="text-base font-extrabold text-[#111111] dark:text-[#F8FAFC]">
                16:9 Investigative Tech &amp; Story Scout (5–6.5 min)
              </h2>
              <p className="mt-0.5 text-xs text-gray-600 dark:text-[#94A3B8]">
                Consumer hardware &amp; chips, big tech outages, cybersecurity, AI/OS shifts &amp; infrastructure—zero fake tutorials.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleScoutLongform}
                disabled={scoutingLongform}
                className="inline-flex items-center gap-2 rounded-xl bg-red-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-red-700 disabled:opacity-60"
              >
                {scoutingLongform ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                Scout Trending Long-Form Ideas
              </button>
              <button
                type="button"
                onClick={() => {
                  setModalError(null);
                  setModalLongformPitch(null);
                  setModalCustomLongform(true);
                }}
                className="inline-flex items-center gap-2 rounded-xl bg-[#111111] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-black/85 dark:bg-[#6366F1]"
              >
                <Video className="h-3.5 w-3.5" />
                Create Custom Long-Form Video
              </button>
            </div>
          </div>

          {longformMsg && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
              {longformMsg}
            </div>
          )}

          {longformPitches.length === 0 ? (
            <div className="studio-card p-6 text-center text-xs text-gray-600">
              No long-form pitches scouted yet. Click <strong>Scout Trending Long-Form Ideas</strong> above.
            </div>
          ) : (
            <div className="space-y-3">
              {longformPitches.map((pitch, idx) => (
                <div key={`${pitch.title}-${idx}`} className="studio-card space-y-3 p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-[11px] font-bold text-gray-800">
                          {pitch.format_type.replace(/_/g, " ")}
                        </span>
                        {pitch.pillar && (
                          <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-800">
                            {pitch.pillar}
                          </span>
                        )}
                        <span className="rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-[11px] font-semibold text-orange-800">
                          Topic score {pitch.watch_hour_score}
                        </span>
                        {typeof pitch.proof_score === "number" && pitch.proof_score > 0 && (
                          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                            Proof {pitch.proof_score}/100
                          </span>
                        )}
                        {pitch.freshness_date && (
                          <span className="rounded-full border border-gray-200 bg-gray-50 px-2.5 py-0.5 text-[11px] font-medium text-gray-700">
                            {pitch.freshness_date}
                          </span>
                        )}
                        <span className="rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-800">
                          ~{pitch.target_duration_min} min (16:9)
                        </span>
                      </div>
                      <h3 className="text-base font-extrabold text-[#111111] dark:text-[#F8FAFC]">
                        {pitch.title}
                      </h3>
                      {pitch.why_now && <p className="text-xs text-gray-500">{pitch.why_now}</p>}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setModalError(null);
                        setModalLongformPitch(pitch);
                      }}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-red-700"
                    >
                      <Video className="h-3.5 w-3.5" />
                      Generate Long-Form Video
                    </button>
                  </div>
                  <p className="text-xs text-gray-700 dark:text-[#CBD5E1]">
                    <strong>Paradox Hook:</strong> {pitch.paradox_hook || pitch.hook_paradox}
                  </p>
                  <p className="text-xs text-gray-600 dark:text-[#94A3B8]">
                    <strong>Open Loop:</strong> {pitch.open_loop_question || pitch.open_loop_payoff}
                  </p>
                  {pitch.implementation_preview && (
                    <div className="rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1.5 font-mono text-[11px] text-gray-800">
                      {pitch.implementation_preview}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-1.5">
                    {((pitch.act_outline || pitch.chapter_outline) || []).map((ch, cIdx) => (
                      <span
                        key={cIdx}
                        className="rounded-lg border border-gray-200 bg-gray-50 px-2 py-1 text-[11px] font-semibold text-gray-700 dark:border-[#1F2937] dark:bg-[#0F172A] dark:text-[#CBD5E1]"
                      >
                        Act {cIdx + 1}: {ch}
                      </span>
                    ))}
                  </div>
                  {pitch.proof_source_url && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      <a
                        href={pitch.proof_source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-800 transition hover:bg-emerald-100"
                      >
                        {pitch.repo_name || safeHostname(pitch.proof_source_url)}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Feb 1, 2027 Monetization Mission Card & Autopilot Control Bar */}
      {(() => {
        const deadlineMs = Date.UTC(2027, 1, 1, 0, 0, 0);
        const daysLeft = Math.max(0, Math.floor((deadlineMs - Date.now()) / (1000 * 60 * 60 * 24)));
        const rawBrief = ((run as { raw_brief?: Record<string, unknown> } | null)?.raw_brief) || {};
        const goal = (rawBrief.monetization_goal as Record<string, unknown> | undefined) || {};
        const curSubs = Number(goal.current_subscribers ?? netSubs ?? 0);
        const curViews = Number(goal.current_engaged_views_90d ?? totalEngaged ?? 0);
        const subsPct = Math.min(100, Math.round((curSubs / 1000) * 100));
        const viewsPct = Math.min(100, Math.round((curViews / 10_000_000) * 100));
        const diagnosis =
          typeof goal.bottleneck_diagnosis === "string" && goal.bottleneck_diagnosis
            ? goal.bottleneck_diagnosis
            : "Compare opening retention on similar-length Shorts.";

        return (
          <section className="studio-card space-y-4 border-2 border-[#111114]/15 bg-white p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DC2626] px-3 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-white">
                  Feb 1, 2027 YPP Mission • {daysLeft} Days Left
                </span>
                <h2 className="mt-1.5 text-base font-black text-[#111114]">
                  Monetization Target: 1,000 Subs + 10M Engaged Views
                </h2>
              </div>
              <div className="text-right font-mono text-xs font-bold text-[#4B5563]">
                Engaged share {avgHookHold.toFixed(1)}% • Avg viewed {avgRetention.toFixed(1)}%
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-2xl bg-[#F5F5F7] p-3">
                <div className="mb-1 flex justify-between text-xs font-extrabold">
                  <span>Subscribers</span>
                  <span className="font-mono">{formatCompact(curSubs)} / 1,000 ({subsPct}%)</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-black/10">
                  <div className="h-full rounded-full bg-[#2563EB]" style={{ width: `${Math.max(2, subsPct)}%` }} />
                </div>
              </div>
              <div className="rounded-2xl bg-[#F5F5F7] p-3">
                <div className="mb-1 flex justify-between text-xs font-extrabold">
                  <span>90-Day Engaged Views</span>
                  <span className="font-mono">{formatCompact(curViews)} / 10M ({viewsPct}%)</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-black/10">
                  <div className="h-full rounded-full bg-[#047857]" style={{ width: `${Math.max(2, viewsPct)}%` }} />
                </div>
              </div>
            </div>

            <p className="rounded-2xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-[#92400E]">
              <strong>Bottleneck Diagnosis:</strong> {diagnosis}
            </p>

            {/* Autopilot Control Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-black/10 bg-[#FAFAFA] p-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-xs font-extrabold text-[#111114]">Autopilot:</span>
                {(
                  [
                    ["off", "Manual"],
                    ["draft_only", "Auto-Draft"],
                    ["auto_publish", "Full Auto-Publish"],
                  ] as const
                ).map(([mKey, mLabel]) => (
                  <button
                    key={mKey}
                    type="button"
                    disabled={autopilotSaving}
                    onClick={() => void saveAutopilot(mKey, autopilotInterval, false)}
                    className={`rounded-full px-3 py-1.5 text-xs font-extrabold transition ${
                      autopilotMode === mKey
                        ? "bg-[#111114] text-white"
                        : "border border-black/10 bg-white text-[#4B5563]"
                    }`}
                  >
                    {mLabel}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {([2, 4, 6] as const).map((hrs) => (
                  <button
                    key={hrs}
                    type="button"
                    disabled={autopilotSaving}
                    onClick={() => void saveAutopilot(autopilotMode, hrs, false)}
                    className={`rounded-full px-3 py-1.5 text-xs font-bold ${
                      autopilotInterval === hrs
                        ? "bg-[#2563EB] text-white"
                        : "border border-black/10 bg-white text-[#4B5563]"
                    }`}
                  >
                    {hrs === 4 ? "Every 4h (Rec)" : `Every ${hrs}h`}
                  </button>
                ))}
                <button
                  type="button"
                  disabled={autopilotSaving}
                  onClick={() => void saveAutopilot(autopilotMode, autopilotInterval, true)}
                  className="rounded-full bg-[#047857] px-3.5 py-1.5 text-xs font-extrabold text-white disabled:opacity-50"
                >
                  {autopilotSaving ? "Running..." : "Run Autopilot Cycle Now"}
                </button>
              </div>
              <p className="w-full text-[11px] font-medium text-[#6B7280]">
                Note: 4h cadence (6 Shorts/day) is recommended; &gt;6/day on small channels can dilute reach.
                {autopilotMsg ? ` • ${autopilotMsg}` : ""}
              </p>
            </div>
          </section>
        );
      })()}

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
              <div className="text-[11px] font-medium text-gray-500">Engaged share</div>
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
                first channel diagnosis and up to five relevant pitches.
              </p>
            )}
          </div>

          {/* 5 Ranked Next-Video Pitch Cards */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="flex items-center gap-2 text-sm font-bold text-[#111111]">
                  <Flame className="h-4 w-4 text-orange-600" />
                  Recommended Next Shorts
                </h2>
                {(() => {
                  const rawB = (run as { raw_brief?: { dedup_stats?: { checked_against_published?: number } } } | null)?.raw_brief;
                  const checkedCount = rawB?.dedup_stats?.checked_against_published;
                  if (typeof checkedCount !== "number") return null;
                  return (
                    <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                      Checked against {checkedCount} published videos
                    </span>
                  );
                })()}
              </div>
              <span className="text-xs font-medium text-gray-600">
                {ideas.length} ranked pitches
              </span>
            </div>

            {ideas.length === 0 ? (
              <div className="studio-card p-6 text-center text-xs text-gray-600">
                No current pitches meet the channel criteria. Sync Studio &amp; Refresh Trends to check new sources.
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
                          {idea.pillar && (
                            <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-800">
                              {idea.pillar}
                            </span>
                          )}
                          <span className="rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-[11px] font-semibold text-orange-800">
                            Topic score {idea.reach_score}
                          </span>
                          {typeof idea.proof_score === "number" && idea.proof_score > 0 && (
                            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                              Proof {idea.proof_score}/100
                            </span>
                          )}
                          {idea.freshness_date && (
                            <span className="rounded-full border border-gray-200 bg-gray-50 px-2.5 py-0.5 text-[11px] font-medium text-gray-700">
                              {idea.freshness_date}
                            </span>
                          )}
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
                          onClick={() => {
                            setModalError(null);
                            setModalIdea(idea);
                          }}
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

                    {idea.implementation_preview && (
                      <div className="rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1.5 font-mono text-[11px] text-gray-800">
                        {idea.implementation_preview}
                      </div>
                    )}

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

                    {(idea.proof_source_url || (Array.isArray(idea.source_urls) && idea.source_urls.length > 0)) && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {idea.proof_source_url && (
                          <a
                            href={idea.proof_source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-800 transition hover:bg-emerald-100"
                          >
                            {idea.repo_name || safeHostname(idea.proof_source_url)}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                        {(idea.source_urls ?? [])
                          .filter((url) => url !== idea.proof_source_url)
                          .map((url, idx) => (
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
                        Engaged share{" "}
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
      <StrategyGenerateModal
        open={Boolean(modalIdea || modalLongformPitch || modalCustomLongform)}
        topicTitle={
          modalCustomLongform
            ? "Create Custom Long-Form Video (16:9)"
            : (modalLongformPitch?.title ?? modalIdea?.topic_title ?? "")
        }
        hookSummary={
          modalCustomLongform
            ? "Paste your topic, business/benchmark facts, and reference URLs. Generates a 6-act InsiderForce documentary."
            : modalLongformPitch
              ? (modalLongformPitch.paradox_hook || modalLongformPitch.hook_paradox || "")
              : modalIdea
                ? (selectedHooks[modalIdea.id] ??
                    (Array.isArray(modalIdea.hook_options) && modalIdea.hook_options.length > 0
                      ? modalIdea.hook_options[0]
                      : modalIdea.angle_brief))
                : ""
        }
        isLongform={Boolean(modalLongformPitch || modalCustomLongform)}
        allowCustomTopic={modalCustomLongform}
        defaultDurationMin={modalLongformPitch?.target_duration_min || 6}
        submitting={queuingLongform || Boolean(modalIdea && queuingIdeaId === modalIdea.id)}
        errorMsg={modalError}
        onClose={() => {
          if (!queuingIdeaId && !queuingLongform) {
            setModalIdea(null);
            setModalLongformPitch(null);
            setModalCustomLongform(false);
            setModalError(null);
          }
        }}
        onConfirm={handleConfirmQueueIdea}
      />
    </div>
  );
}
