"use client";

import React, { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Check,
  ExternalLink,
  RotateCcw,
  Save,
  Send,
  Square,
  X,
  Download,
} from "lucide-react";
import { StatusBadge } from "@/components/StatusBadge";
import { Blender3DJobPanel } from "@/components/Blender3DControls";
import { ACTIVE_NON_TERMINAL_STATUSES } from "@/lib/staleJobReaper";
import { getSupabaseBrowser } from "@/lib/supabase";
import type { VideoJob } from "@/lib/types";
import {
  DEFAULT_BGM_OPTIONS,
  DEFAULT_BGM_PRESET,
  DEFAULT_VIDEO_CANVAS,
  DEFAULT_VOICE_PRESET,
  VOICE_PRESET_OPTIONS,
  fetchBgmOptions,
  type AudioPresetOption,
  type VideoCanvasOption,
} from "@/lib/audioOptions";

const REAUTH_ERR_RE = /reconnect youtube|invalid_grant|\b401\b|reauth|token expired or revoked/i;

export default function JobDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [job, setJob] = useState<VideoJob | null>(null);
  const [loading, setLoading] = useState(true);

  // Editable YouTube metadata state + dirty guard so Realtime never clobbers unsaved edits
  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");
  const [ytTags, setYtTags] = useState<string[]>([]);
  const [tagDraft, setTagDraft] = useState("");
  const [ytComment, setYtComment] = useState("");
  const dirtyFieldsRef = useRef(false);
  const [overrideVisionWarning, setOverrideVisionWarning] = useState(false);

  const [previewUrls, setPreviewUrls] = useState<{
    videoUrl: string | null;
    thumbnailUrl: string | null;
    posterUrl: string | null;
    contactSheetUrl: string | null;
    blender3dThumbs: Record<string, string>;
  } | null>(null);

  const [saving, setSaving] = useState(false);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [customScheduleLocal, setCustomScheduleLocal] = useState("");
  type ArticleState={recovered?:boolean;held?:{wp_title:string;wp_content:string};mode:string;article?:string;validation?:string;wordpress?:string;error?:string;warnings?:string[];revision?:string;qa?:boolean;social?:string;url?:string};
  const [life,setLife]=useState<ArticleState|null>(null);
  useEffect(()=>{
    let live=true;
    async function refresh(){
      try{
        const res=await fetch('/api/jobs/'+id+'/publish-wp?state=1',{cache:'no-store'});
        if(res.ok){const value=await res.json();if(live)setLife(value)}
      }catch{if(live)setLife(null)}
    }
    refresh();
    const timer=setInterval(refresh,15000);
    return ()=>{live=false;clearInterval(timer)};
  },[id]);
  const [review, setReview] = useState<{revision:string; guide:{draft:{wp_title:string;wp_slug:string;seo_description:string;tags:string[]};html:string; evidence:string;image:string;links:{url:string;final:string}[]}} | null>(null);
  const refreshReview = async () => {
    const res = await fetch(`/api/jobs/${id}/publish-wp`,{cache:"no-store"});
    if(res.ok) setReview(await res.json());
  };
  useEffect(() => { setReview(null); setPreviewUrls(null); dirtyFieldsRef.current = false; setOverrideVisionWarning(false); }, [id]);
  const [bgmPreset, setBgmPreset] = useState(DEFAULT_BGM_PRESET);
  const [voicePreset, setVoicePreset] = useState(DEFAULT_VOICE_PRESET);
  const [bgmOptions, setBgmOptions] = useState<AudioPresetOption[]>(DEFAULT_BGM_OPTIONS);
  const [videoCanvas, setVideoCanvas] = useState<VideoCanvasOption>(DEFAULT_VIDEO_CANVAS);
  const [crossPostCopied, setCrossPostCopied] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const syncFormFields = (data: VideoJob) => {
    if (!dirtyFieldsRef.current) {
      setYtTitle((prev) => prev || data.yt_title || "");
      setYtDesc((prev) => prev || data.yt_description || "");
      setYtTags((prev) => (prev.length > 0 ? prev : data.yt_tags || []));
      setYtComment((prev) => prev || data.yt_pinned_comment || "");
    }
    const meta = (data.storyboard_json as { meta?: Record<string, unknown> } | null)?.meta;
    if (meta && typeof meta.bgm_preset === "string" && meta.bgm_preset) {
      setBgmPreset(meta.bgm_preset);
    }
    if (meta && typeof meta.voice_preset === "string" && meta.voice_preset) {
      setVoicePreset(meta.voice_preset);
    }
    if (meta && meta.video_canvas === "dark_studio") {
      setVideoCanvas("dark_studio");
    }
  };

  useEffect(() => {
    fetchBgmOptions().then(setBgmOptions);
  }, []);

  useEffect(() => {
    let active = true;

    const fetchJob = async () => {
      try {
        const res = await fetch(`/api/jobs/${id}`, { cache: "no-store" });
        if (res.ok && active) {
          const data = (await res.json()) as { job: VideoJob };
          setJob(data.job);
          syncFormFields(data.job);
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    fetchJob();

    // Realtime subscription for live pipeline stages
    let channel: ReturnType<ReturnType<typeof getSupabaseBrowser>["channel"]> | null = null;
    try {
      const sb = getSupabaseBrowser();
      channel = sb
        .channel(`video-job-${id}`)
        .on(
          "postgres_changes",
          {
            event: "UPDATE",
            schema: "public",
            table: "video_jobs",
            filter: `id=eq.${id}`,
          },
          (payload) => {
            const updated = payload.new as VideoJob;
            setJob(updated);
            if (!dirtyFieldsRef.current) {
              if (updated.yt_title) setYtTitle(updated.yt_title);
              if (updated.yt_description) setYtDesc(updated.yt_description);
              if (updated.yt_tags) setYtTags(updated.yt_tags);
              if (updated.yt_pinned_comment) setYtComment(updated.yt_pinned_comment);
            }
          }
        )
        .subscribe();
    } catch {
      // Realtime fallback polling handles local dev without anon env
    }

    const pollTimer = setInterval(async () => {
      if (!active) return;
      const res = await fetch(`/api/jobs/${id}`, { cache: "no-store" });
      if (res.ok && active) {
        const data = (await res.json()) as { job: VideoJob };
        setJob(data.job);
      }
    }, 6000);

    return () => {
      active = false;
      clearInterval(pollTimer);
      if (channel) channel.unsubscribe();
    };
  }, [id]);

  useEffect(() => {
    if (!job?.video_storage_path && !job?.video_public_url) return;
    let live = true;
    fetch(`/api/jobs/${id}/preview`, { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (live && data && typeof data === "object") {
          setPreviewUrls(data);
        }
      })
      .catch(() => {
        // Safe fallback to legacy public URLs handled during render
      });
    return () => {
      live = false;
    };
  }, [id, job?.video_storage_path, job?.video_public_url, job?.thumbnail_public_url]);

  const totalTagsChars = ytTags.join(",").length;
  const jobMetaAll = ((job?.storyboard_json as { meta?: Record<string, unknown> } | null)?.meta || {});
  const isLongformJob = jobMetaAll.format_mode === "long_16x9";
  const qaReportMeta = (jobMetaAll.qa_report as { vision_transient_warning?: boolean } | undefined) || {};
  const hasVisionTransientWarning = qaReportMeta.vision_transient_warning === true;

  const handleAddTag = () => {
    const clean = tagDraft.trim().replace(/^#/, "");
    if (!clean) return;
    if (!ytTags.some((t) => t.toLowerCase() === clean.toLowerCase())) {
      dirtyFieldsRef.current = true;
      setYtTags([...ytTags, clean]);
    }
    setTagDraft("");
  };

  const handleSaveEdits = async () => {
    if (saving || !job) return;
    setSaving(true);
    setFeedback(null);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/jobs/${job.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          yt_title: ytTitle,
          yt_description: ytDesc,
          yt_tags: ytTags,
          yt_pinned_comment: ytComment,
        }),
      });
      const data = (await res.json()) as { job?: VideoJob; error?: string };
      if (!res.ok || !data.job) {
        throw new Error(data.error || "Failed to save edits.");
      }
      dirtyFieldsRef.current = false;
      setJob(data.job);
      setFeedback("YouTube metadata saved to Supabase.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleTrigger = async (eventType: "render_video" | "render_longform" | "upload_video") => {
    if (!job || actionLoading) return;
    setErrorMsg(null);
    setFeedback(null);
    setActionLoading(eventType);
    try {
      const resolvedEvent: "render_video" | "render_longform" | "upload_video" =
        eventType === "upload_video"
          ? "upload_video"
          : isLongformJob
            ? "render_longform"
            : eventType;

      // Auto-save any edited metadata before publishing; abort upload if PATCH fails
      if (resolvedEvent === "upload_video") {
        if (hasVisionTransientWarning && !overrideVisionWarning) {
          throw new Error(
            "Vision QA was skipped after a transient timeout. Confirm the override checkbox after inspecting the video."
          );
        }
        const patchRes = await fetch(`/api/jobs/${job.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            yt_title: ytTitle,
            yt_description: ytDesc,
            yt_tags: ytTags,
            yt_pinned_comment: ytComment,
          }),
        });
        if (!patchRes.ok) {
          const patchData = (await patchRes.json().catch(() => ({}))) as { error?: string };
          throw new Error(patchData.error || "Failed to save metadata edits; upload aborted.");
        }
        dirtyFieldsRef.current = false;

        if (hasVisionTransientWarning) {
          const pubRes = await fetch(`/api/jobs/${job.id}/publish`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              yt_title: ytTitle,
              yt_description: ytDesc,
              yt_tags: ytTags,
              yt_pinned_comment: ytComment,
              overrideVisionWarning: true,
            }),
          });
          const pubData = (await pubRes.json().catch(() => ({}))) as { message?: string; error?: string };
          if (!pubRes.ok) {
            throw new Error(pubData.error || "Failed to dispatch YouTube upload.");
          }
          setFeedback(pubData.message || "YouTube upload dispatched.");
          return;
        }
      }

      const res = await fetch("/api/trigger", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jobId: job.id,
          eventType: resolvedEvent,
          renderStyle: job.render_style,
          bgmPreset,
          voicePreset,
          videoCanvas,
        }),
      });
      const data = (await res.json()) as { message?: string; error?: string };
      if (!res.ok) {
        throw new Error(data.error || "Failed to trigger GitHub Actions worker.");
      }
      setFeedback(data.message || "Workflow dispatched.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Dispatch failed.");
    } finally {
      setActionLoading(null);
    }
  };

  const handleRetryStage = async (stage: "prepare" | "render" | "qa" | "upload") => {
    if (!job || actionLoading) return;
    setErrorMsg(null);
    setFeedback(null);
    setActionLoading(`retry_${stage}`);
    try {
      const res = await fetch(`/api/jobs/${job.id}/retry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage }),
      });
      const data = (await res.json()) as { message?: string; error?: string };
      if (!res.ok) {
        throw new Error(data.error || `Failed to retry stage '${stage}'.`);
      }
      setFeedback(data.message || `Retrying stage '${stage}'.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Stage retry failed.");
    } finally {
      setActionLoading(null);
    }
  };

  const handleCancel = async () => {
    if (!job || actionLoading) return;
    if (!window.confirm("Halt this render?")) return;
    setErrorMsg(null);
    setFeedback(null);
    setActionLoading("cancel");
    try {
      const res = await fetch(`/api/jobs/${job.id}/cancel`, { method: "POST" });
      const data = (await res.json()) as { job?: VideoJob; error?: string; githubMessage?: string };
      if (!res.ok) {
        throw new Error(data.error || "Failed to halt render.");
      }
      if (data.job) setJob(data.job);
      setFeedback(data.githubMessage || "Render halted.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Cancel failed.");
    } finally {
      setActionLoading(null);
    }
  };

  const handlePublishWpGuide = async (wpStatus:"preview"|"publish") => {
    if (wpStatus==="publish" && (!review || !window.confirm("I reviewed this exact draft, sources, rights and examples. Publish it on FetchUp now?"))) return;
    if (wpStatus==="preview") setReview(null);
    if (!job || actionLoading) return;
    setErrorMsg(null);
    setFeedback(null);
    setActionLoading("publish_wp_guide");
    try {
      const res = await fetch(`/api/jobs/${job.id}/publish-wp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ wpStatus, approved: wpStatus==="publish", revision:review?.revision }),
      });
      const data = (await res.json()) as { message?: string; error?: string };
      if (!res.ok) {
        throw new Error(data.error || "Failed to dispatch FetchUp guide publish.");
      }
      setFeedback(data.message || "FetchUp guide workflow dispatched.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "FetchUp guide dispatch failed.");
    } finally {
      setActionLoading(null);
    }
  };

  const computeIstPeakSlots = () => {
    const now = Date.now();
    const istOffsetMs = 5.5 * 3600 * 1000;
    const istNow = new Date(now + istOffsetMs);
    const makeIstIso = (dayOffset: number, hourIst: number, minIst: number) => {
      const d = new Date(Date.UTC(istNow.getUTCFullYear(), istNow.getUTCMonth(), istNow.getUTCDate() + dayOffset, hourIst, minIst, 0));
      return new Date(d.getTime() - istOffsetMs).toISOString();
    };
    const todayEvening = makeIstIso(0, 19, 30);
    const nextEvening = new Date(todayEvening).getTime() > now + 10 * 60 * 1000 ? todayEvening : makeIstIso(1, 19, 30);
    return [
      { label: "Next 7:30 PM IST", iso: nextEvening },
      { label: "Tomorrow 8:30 AM IST", iso: makeIstIso(1, 8, 30) },
      { label: "Tomorrow 7:30 PM IST", iso: makeIstIso(1, 19, 30) },
    ];
  };

  const handleSchedulePublish = async (isoUtc: string) => {
    if (!job || actionLoading || !isoUtc) return;
    setErrorMsg(null);
    setFeedback(null);
    setActionLoading("schedule_publish");
    try {
      const res = await fetch(`/api/jobs/${job.id}/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scheduledPublishAt: isoUtc,
          yt_title: ytTitle,
          yt_description: ytDesc,
          yt_tags: ytTags,
          yt_pinned_comment: ytComment,
          ...(hasVisionTransientWarning ? { overrideVisionWarning } : {}),
        }),
      });
      const data = (await res.json()) as { message?: string; error?: string };
      if (!res.ok) throw new Error(data.error || "Failed to schedule YouTube upload.");
      setFeedback(data.message || "Scheduled peak-time YouTube upload dispatched.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Schedule failed.");
    } finally {
      setActionLoading(null);
    }
  };

  if (loading) {
    return (
      <div className="studio-card p-6 text-center text-sm font-semibold text-[#6B7280]">
        Loading job telemetry...
      </div>
    );
  }

  if (!job) {
    return (
      <div className="studio-card p-6 text-center">
        <p className="font-bold text-[#991B1B]">Job not found.</p>
        <Link href="/jobs" className="mt-3 inline-block text-sm font-bold underline">
          Back to Queue
        </Link>
      </div>
    );
  }

  const showReauthLink =
    REAUTH_ERR_RE.test(job.error_message || "") || REAUTH_ERR_RE.test(errorMsg || "");

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-2">
        <Link
          href="/jobs"
          className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-black/10 bg-white px-4 py-2 text-xs font-bold text-[#111111] shadow-sm"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Queue</span>
        </Link>
        <StatusBadge status={job.status} />
      </div>

      {/* Live Progress Card */}
      <section className="studio-card space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-base font-black text-[#111111]">
            {job.yt_title || "Autonomous Production Pipeline"}
          </h1>
          <div className="flex shrink-0 items-center gap-2">
            {job.theme_id && (
              <span className="rounded-full bg-[#EFEFEF] px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#4B5563]">
                {job.theme_id}
              </span>
            )}
            <span className="font-mono text-sm font-extrabold text-[#111111]">
              {job.progress_percent}%
            </span>
          </div>
        </div>

        <progress
          aria-label="Render pipeline completion"
          className="studio-progress"
          value={job.progress_percent}
          max={100}
        />

        <p role="status" aria-live="polite" className="text-xs font-semibold text-[#6B7280]">
          {job.current_step_log || `Current phase: ${job.status}`}
        </p>

        {job.error_message && (
          <div className="space-y-2 rounded-2xl border border-red-200 bg-[#FEE2E2] p-3 text-xs font-bold text-[#991B1B]">
            <p>{job.error_message}</p>
            {showReauthLink && (
              <Link
                href="/settings"
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-[#991B1B] px-3.5 py-1.5 text-[11px] font-extrabold text-white hover:bg-[#7F1D1D]"
              >
                <span>Reconnect YouTube</span>
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </Link>
            )}
          </div>
        )}

        {(job.status === "failed" ||
          job.status === "cancelled" ||
          (job.status === "queued" && job.progress_percent <= 2)) && (
          <div className="space-y-2">
            <button
              type="button"
              disabled={Boolean(actionLoading)}
              onClick={() => handleTrigger(isLongformJob ? "render_longform" : "render_video")}
              className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full border border-black/15 bg-white px-5 py-2 text-xs font-extrabold text-[#111111] transition hover:bg-neutral-100 active:scale-95 disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {actionLoading === "render_video" || actionLoading === "render_longform"
                  ? "Retrying..."
                  : "Retry Render"}
              </span>
            </button>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-bold text-[#6B7280] mr-1">
                Retry Failed Stage:
              </span>
              {(["prepare", "render", "qa", "upload"] as const).map((stg) => (
                <button
                  key={stg}
                  type="button"
                  disabled={
                    Boolean(actionLoading) ||
                    (stg === "upload" && (!job.video_storage_path || Boolean(job.yt_video_id)))
                  }
                  onClick={() => handleRetryStage(stg)}
                  className="rounded-full border border-black/15 bg-[#FAFAFA] px-3 py-1 text-[11px] font-bold capitalize text-[#111111] hover:bg-[#EFEFEF] disabled:opacity-40"
                >
                  {actionLoading === `retry_${stg}` ? `${stg}...` : stg.toUpperCase() === "QA" ? "QA" : stg.charAt(0).toUpperCase() + stg.slice(1)}
                </button>
              ))}
            </div>
          </div>
        )}

        {ACTIVE_NON_TERMINAL_STATUSES.has(String(job.status || "").toLowerCase()) && (
          <button
            type="button"
            disabled={Boolean(actionLoading)}
            onClick={handleCancel}
            className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full border border-red-300 bg-red-50 px-5 py-2 text-xs font-extrabold text-[#991B1B] transition hover:bg-red-100 active:scale-95 disabled:opacity-50"
          >
            <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            <span>{actionLoading === "cancel" ? "Halting Render..." : "Halt / Stop Render"}</span>
          </button>
        )}

        {job.yt_url && (
          <>
            <a
              href={job.yt_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[48px] items-center justify-center gap-2 rounded-full bg-[#047857] px-5 py-2.5 text-sm font-extrabold text-white shadow-md"
            >
              <Check className="h-4 w-4" aria-hidden="true" />
              <span>Watch Published Short on YouTube</span>
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
            </a>
            {/* APK download button */}
            <a
              href="/short-installer.apk"
              download="short-installer.apk"
              className="flex min-h-[48px] items-center justify-center gap-2 rounded-full bg-[#1e40af] px-5 py-2.5 text-sm font-extrabold text-white shadow-md"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              <span>Download APK for Android</span>
            </a>
          </>
        )}
      </section>

      {/* Studio QA & Voice Engine Diagnostics */}
      {(() => {
        const meta = (
          job.storyboard_json as {
            meta?: {
              tts_engine?: string;
              qa_report?: {
                score?: number;
                lufs?: number;
                duration_sec?: number;
                warnings?: string[];
                vision_transient_warning?: boolean;
              };
              resource_bundle?: {
                items?: unknown[];
              };
              poster_url?: string;
              cover_archetype?: string;
              model_telemetry?: {
                primary_model?: string;
                models_used?: string[];
                fallback_events?: Array<{ from?: string; to?: string; reason?: string }>;
              };
              gen_motion_report?: {
                bespoke_count?: number;
                swiss_count?: number;
                emergency_fallback_count?: number;
                rejection_reasons?: string[];
              };
              timings?: {
                total_sec?: number;
                render_sec?: number;
                tts_sec?: number;
              };
            };
          } | null
        )?.meta;
        if (!meta?.tts_engine && !meta?.qa_report && !meta?.resource_bundle?.items?.length) return null;
        const rawEng = (meta.tts_engine || "").trim();
        const eng = rawEng.toLowerCase();
        const engVoice = rawEng.includes(":") ? rawEng.split(":")[1] : "";
        const engLabel = eng.includes("gemini-3.8-flash-lite-tts")
          ? `Gemini 3.8 Lite TTS (${engVoice || "Fenrir"})`
          : eng.includes("gemini-3.8-flash-tts") || eng.includes("gemini")
            ? `Gemini 3.8 TTS (${engVoice || "Fenrir"})`
            : eng.includes("elevenlabs")
              ? "ElevenLabs"
              : eng.includes("edge-tts") ? "Edge-TTS Fallback" : "Legacy voice";
        const qa = meta.qa_report;
        const hasResourceHub = Boolean(meta?.resource_bundle?.items?.length);
        return (
          <section className="studio-card flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs">
            <span className="rounded-full bg-[#111114] px-3 py-1 font-bold text-white">
              Voice: {engLabel}
            </span>
            {qa && (
              <span className="rounded-full bg-[#ECFDF5] px-3 py-1 font-mono font-bold text-[#047857]">
                QA {qa.score ?? 100}/100
                {typeof qa.lufs === "number" ? ` • ${qa.lufs.toFixed(1)} LUFS` : ""}
                {typeof qa.duration_sec === "number" ? ` • ${qa.duration_sec.toFixed(1)}s` : ""}
              </span>
            )}
            {meta.timings?.total_sec && (
              <span className="rounded-full bg-[#EFEFEF] px-3 py-1 font-mono font-semibold text-[#4B5563]">
                Build {meta.timings.total_sec}s
              </span>
            )}
            {meta.model_telemetry?.models_used && meta.model_telemetry.models_used.length > 0 && (
              <span className="rounded-full bg-[#EDE9FE] px-3 py-1 font-bold text-[#5B21B6]">
                {meta.model_telemetry.models_used[0]}
                {meta.model_telemetry.primary_model &&
                meta.model_telemetry.models_used[0] !== meta.model_telemetry.primary_model
                  ? " (Fallback)"
                  : ""}
              </span>
            )}
            {meta.gen_motion_report && (
              <span className="rounded-full bg-[#E0F2FE] px-3 py-1 font-mono font-bold text-[#0369A1]">
                Bespoke: {meta.gen_motion_report.bespoke_count ?? 0}/{(meta.gen_motion_report.bespoke_count ?? 0) + (meta.gen_motion_report.swiss_count ?? 0)} scenes
              </span>
            )}
            {meta.cover_archetype && (
              <span className="rounded-full bg-[#FEF3C7] px-3 py-1 font-bold text-[#92400E]">
                Cover: {meta.cover_archetype}
              </span>
            )}
            {hasResourceHub && (
              <Link
                href={`/r/${job.id}`}
                target="_blank"
                className="inline-flex items-center gap-1 rounded-full bg-[#DBEAFE] px-3 py-1 font-extrabold text-[#1D4ED8] hover:bg-[#BFDBFE]"
              >
                <span>Open Resource Page (/r/{job.id.slice(0, 6)})</span>
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </Link>
            )}
            {qa?.vision_transient_warning && (
              <p className="w-full rounded-xl border border-amber-300 bg-[#FFFBEB] px-3 py-2 text-[11px] font-bold text-[#92400E]">
                Vision QA was skipped due to a transient API timeout/error. Inspect the video and contact sheet before publishing to YouTube.
              </p>
            )}
            {qa?.warnings && qa.warnings.length > 0 && (
              <p
                className={`w-full rounded-xl px-3 py-1.5 text-[11px] font-bold ${
                  qa.warnings.some((w) => w.includes("CRITICAL"))
                    ? "bg-[#FEF2F2] text-[#DC2626]"
                    : "bg-[#FFFBEB] text-[#B45309]"
                }`}
              >
                {qa.warnings.join(" | ")}
              </p>
            )}
          </section>
        );
      })()}

      {/* Blender 3D Pipeline Telemetry & Per-Shot Retry */}
      <Blender3DJobPanel job={job} onJobUpdated={setJob} />

      {/* Video Preview (16:9 Long-Form OR 9:16 Vertical Shorts) */}
      {(previewUrls?.videoUrl || job.video_public_url || job.video_storage_path) && (
        <section className="studio-card space-y-4 p-5">
          {(() => {
            const sbMetaCover = (job.storyboard_json as {
              meta?: { poster_url?: string; format_mode?: string; chapter_timestamps_text?: string };
            } | null)?.meta;
            const isLongform = sbMetaCover?.format_mode === "long_16x9";
            const videoSrc = previewUrls?.videoUrl || job.video_public_url || undefined;
            const thumbSrc = previewUrls?.thumbnailUrl || job.thumbnail_public_url || undefined;
            const posterSrc = previewUrls?.posterUrl || sbMetaCover?.poster_url || undefined;
            const coverUrl = isLongform ? thumbSrc : posterSrc;
            const contactSheetUrl = previewUrls?.contactSheetUrl || undefined;
            const chaptersTxt = sbMetaCover?.chapter_timestamps_text || "";

            if (isLongform) {
              return (
                <>
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-xs font-extrabold uppercase tracking-wider text-[#6B7280] dark:text-[#94A3B8]">
                      Widescreen 16:9 Long-Form Master &amp; 1280×720 Thumbnail
                    </h2>
                    <span className="rounded-full bg-[#EEF2FF] px-2.5 py-0.5 text-[11px] font-extrabold text-[#3730A3]">
                      16:9 Long-Form
                    </span>
                  </div>
                  <div className="grid gap-4 lg:grid-cols-2">
                    <div className="overflow-hidden rounded-2xl border border-black/15 bg-black shadow-xl">
                      <video
                        src={videoSrc}
                        poster={coverUrl}
                        controls
                        playsInline
                        preload="metadata"
                        className="aspect-video w-full object-contain"
                      />
                    </div>
                    {coverUrl && (
                      <div className="overflow-hidden rounded-2xl border border-black/15 bg-[#F5F1E8] shadow-xl">
                        <img
                          src={coverUrl}
                          alt="1280x720 Long-Form Thumbnail"
                          className="aspect-video w-full object-cover"
                        />
                      </div>
                    )}
                  </div>
                  {contactSheetUrl && (
                    <details className="rounded-2xl border border-black/10 bg-[#FAFAFA] p-3">
                      <summary className="cursor-pointer text-xs font-extrabold text-[#111111]">
                        QA Contact Sheet
                      </summary>
                      <img
                        src={contactSheetUrl}
                        alt="QA Contact Sheet"
                        className="mt-2 w-full rounded-xl border border-black/10 object-contain"
                      />
                    </details>
                  )}
                  {chaptersTxt && (
                    <div className="rounded-2xl border border-black/10 bg-[#FAFAFA] p-3.5 dark:border-[#1F2937] dark:bg-[#0F172A]">
                      <div className="mb-1.5 flex items-center justify-between">
                        <span className="text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]">
                          YouTube Chapter Timestamps
                        </span>
                        <button
                          type="button"
                          onClick={() => navigator.clipboard?.writeText(chaptersTxt)}
                          className="rounded-full bg-[#111111] px-3 py-1 text-[11px] font-bold text-white dark:bg-[#6366F1]"
                        >
                          Copy Chapters
                        </button>
                      </div>
                      <pre className="whitespace-pre-wrap font-mono text-xs text-[#334155] dark:text-[#CBD5E1]">
                        {chaptersTxt}
                      </pre>
                    </div>
                  )}
                </>
              );
            }

            return (
              <>
                <h2 className="text-center text-xs font-extrabold uppercase tracking-wider text-[#6B7280]">
                  Mobile 9:16 Master Preview &amp; High-CTR Cover
                </h2>
                <div className={`mx-auto grid gap-4 ${coverUrl ? "max-w-[680px] grid-cols-1 sm:grid-cols-2" : "max-w-[330px] grid-cols-1"}`}>
                  <div className="mx-auto w-full max-w-[330px] overflow-hidden rounded-[28px] border border-black/15 bg-black shadow-2xl">
                    <video
                      src={videoSrc}
                      poster={coverUrl || thumbSrc}
                      controls
                      playsInline
                      preload="metadata"
                      className="aspect-[9/16] w-full object-contain"
                    />
                  </div>
                  {coverUrl && (
                    <div className="mx-auto w-full max-w-[330px] overflow-hidden rounded-[28px] border border-black/15 bg-[#0B0D14] shadow-2xl">
                      <img
                        src={coverUrl}
                        alt="YouTube Shorts High-CTR Cover"
                        className="aspect-[9/16] w-full object-cover"
                      />
                    </div>
                  )}
                </div>
              </>
            );
          })()}

          {/* 1-Tap Cross-Post Pack (Reels / Shorts) */}
          {(() => {
            const sbMeta = (job.storyboard_json as { meta?: { poster_url?: string; resource_bundle?: { items?: unknown[] } } } | null)?.meta;
            const downloadVideoUrl = previewUrls?.videoUrl || job.video_public_url || "#";
            const posterUrl = previewUrls?.posterUrl || previewUrls?.thumbnailUrl || sbMeta?.poster_url || job.thumbnail_public_url;
            const hasHub = Boolean(sbMeta?.resource_bundle?.items?.length);
            const handleCopyCrossPost = async () => {
              const tagsLine = ytTags.slice(0, 5).map((t) => `#${t.replace(/\s+/g, "")}`).join(" ");
              const resLink = hasHub && typeof window !== "undefined" ? `\n\nResources: ${window.location.origin}/r/${job.id}` : "";
              const caption = `${ytTitle}\n\n${ytDesc.split("\n")[0] || ""}\n\n${tagsLine}${resLink}`.trim();
              try {
                await navigator.clipboard.writeText(caption);
                setCrossPostCopied(true);
                setTimeout(() => setCrossPostCopied(false), 1800);
              } catch {
                // ignore clipboard failure
              }
            };
            return (
              <div className="rounded-2xl border border-black/10 bg-[#FAFAFA] p-3.5 space-y-2.5">
                <p className="text-[11px] font-extrabold uppercase tracking-wider text-[#6B7280]">
                  Cross-Post Pack (Reels / Shorts)
                </p>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={downloadVideoUrl}
                    download={`${job.id}.mp4`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-[#111114] px-3.5 py-1.5 text-xs font-bold text-white"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Download MP4</span>
                  </a>
                  {posterUrl && (
                    <a
                      href={posterUrl}
                      download={`${job.id}_poster.jpg`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-black/15 bg-white px-3.5 py-1.5 text-xs font-bold text-[#111114]"
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Cover JPG</span>
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={handleCopyCrossPost}
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-[#DBEAFE] px-3.5 py-1.5 text-xs font-extrabold text-[#1D4ED8]"
                  >
                    <span>{crossPostCopied ? "Copied Reels Pack!" : "Copy Caption + Tags + Link"}</span>
                  </button>
                </div>
              </div>
            );
          })()}
        </section>
      )}

      {/* Editable YouTube Strategist Card */}
      <section className="studio-card space-y-4 p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-black text-[#111111]">
            YouTube Growth Strategist
          </h2>
          <span className="rounded-full bg-[#EFEFEF] px-3 py-1 text-[11px] font-bold text-[#4B5563]">
            Cat #{job.yt_category_id || "28"}
          </span>
        </div>

        {(() => {
          const isLongformJob =
            (job.storyboard_json as { meta?: { format_mode?: string } } | null)?.meta?.format_mode === "long_16x9";
          const titleLimit = isLongformJob ? 100 : 65;
          return (
            <div>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="yt-title" className="text-sm font-bold text-[#111111] dark:text-[#F8FAFC]">
                  {isLongformJob ? "Long-Form Title" : "Shorts Title"}
                </label>
                <span
                  className={`font-mono text-xs font-bold ${
                    ytTitle.length > titleLimit ? "text-[#DC2626]" : "text-[#6B7280]"
                  }`}
                >
                  {ytTitle.length}/{titleLimit}
                </span>
              </div>
              <input
                id="yt-title"
                type="text"
                value={ytTitle}
                onChange={(e) => {
                  dirtyFieldsRef.current = true;
                  setYtTitle(e.target.value);
                }}
                placeholder="Curiosity-driven headline..."
                className="studio-input"
              />
            </div>
          );
        })()}

        <div>
          <label htmlFor="yt-desc" className="mb-1 block text-sm font-bold text-[#111111]">
            Description &amp; Hashtags
          </label>
          <textarea
            id="yt-desc"
            rows={5}
            value={ytDesc}
            onChange={(e) => {
              dirtyFieldsRef.current = true;
              setYtDesc(e.target.value);
            }}
            className="studio-textarea"
          />
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between">
            <label htmlFor="yt-tag-input" className="text-sm font-bold text-[#111111]">
              SEO Tags
            </label>
            <span
              className={`font-mono text-xs font-bold ${
                totalTagsChars > 480 ? "text-[#DC2626]" : "text-[#6B7280]"
              }`}
            >
              {totalTagsChars}/480 chars
            </span>
          </div>

          <div className="mb-2 flex flex-wrap gap-1.5">
            {ytTags.map((tag) => (
              <span
                key={tag}
                className="inline-flex items-center gap-1 rounded-full border border-black/10 bg-[#EFEFEF] px-3 py-1 text-xs font-bold text-[#111111]"
              >
                <span>{tag}</span>
                <button
                  type="button"
                  aria-label={`Remove tag ${tag}`}
                  onClick={() => {
                    dirtyFieldsRef.current = true;
                    setYtTags(ytTags.filter((t) => t !== tag));
                  }}
                  className="rounded-full p-0.5 text-[#6B7280] hover:text-[#991B1B]"
                >
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              </span>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              id="yt-tag-input"
              type="text"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              value={tagDraft}
              onChange={(e) => setTagDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  handleAddTag();
                }
              }}
              placeholder="Add tag..."
              className="studio-input flex-1"
            />
            <button
              type="button"
              onClick={handleAddTag}
              className="min-h-[48px] shrink-0 rounded-2xl border border-black/15 bg-[#EFEFEF] px-4 text-sm font-bold text-[#111111]"
            >
              Add
            </button>
          </div>
        </div>

        <div>
          <label htmlFor="yt-comment" className="mb-1 block text-sm font-bold text-[#111111]">
            Pinned Debate Comment
          </label>
          <textarea
            id="yt-comment"
            rows={2}
            value={ytComment}
            onChange={(e) => {
              dirtyFieldsRef.current = true;
              setYtComment(e.target.value);
            }}
            className="studio-textarea"
          />
        </div>

        <div role="status" aria-live="polite">
          {errorMsg && (
            <div className="space-y-2 rounded-2xl border border-red-200 bg-[#FEE2E2] px-3.5 py-2.5 text-xs font-bold text-[#991B1B]">
              <p>{errorMsg}</p>
              {REAUTH_ERR_RE.test(errorMsg) && (
                <Link
                  href="/settings"
                  className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full bg-[#991B1B] px-3 py-1 text-[11px] font-extrabold text-white"
                >
                  <span>Reconnect YouTube</span>
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </Link>
              )}
            </div>
          )}
          {feedback && (
            <p className="rounded-2xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-bold text-[#047857]">
              {feedback}
            </p>
          )}
        </div>

        {hasVisionTransientWarning && (
          <label className="flex items-start gap-2.5 rounded-2xl border border-amber-300 bg-[#FFFBEB] p-3 text-xs font-bold text-[#92400E]">
            <input
              type="checkbox"
              checked={overrideVisionWarning}
              onChange={(e) => setOverrideVisionWarning(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-amber-400"
            />
            <span>
              I inspected the rendered video and contact sheet after the transient Vision QA timeout and confirm publishing anyway.
            </span>
          </label>
        )}

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <button
            type="button"
            disabled={saving}
            onClick={handleSaveEdits}
            className="flex min-h-[48px] items-center justify-center gap-2 rounded-full border border-black/15 bg-white px-5 py-2.5 text-sm font-extrabold text-[#111111] shadow-sm active:scale-95 disabled:opacity-60"
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            <span>{saving ? "Saving..." : "Save Edits"}</span>
          </button>

          <button
            type="button"
            disabled={
              Boolean(actionLoading) ||
              !job.video_storage_path ||
              (hasVisionTransientWarning && !overrideVisionWarning)
            }
            onClick={() => handleTrigger("upload_video")}
            className="flex min-h-[48px] items-center justify-center gap-2 rounded-full bg-[#111111] px-5 py-2.5 text-sm font-extrabold text-white shadow-md active:scale-95 disabled:opacity-45"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            <span>
              {actionLoading === "upload_video" ? "Dispatching..." : "Publish to YouTube Now"}
            </span>
          </button>
        </div>

        {/* Schedule Peak Slot */}
        <div className="rounded-2xl border border-black/10 bg-[#FAFAFA] p-3.5 space-y-2.5">
          <p className="text-xs font-extrabold text-[#111111]">
            Schedule Peak Slot (IST)
          </p>
          <div className="flex flex-wrap gap-2">
            {computeIstPeakSlots().map((slot) => (
              <button
                key={slot.label}
                type="button"
                disabled={Boolean(actionLoading) || !job.video_storage_path || (hasVisionTransientWarning && !overrideVisionWarning)}
                onClick={() => handleSchedulePublish(slot.iso)}
                className="min-h-[38px] rounded-full border border-black/15 bg-white px-3.5 py-1.5 text-xs font-bold text-[#111111] hover:bg-[#EFEFEF] disabled:opacity-45"
              >
                {slot.label}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="datetime-local"
              value={customScheduleLocal}
              onChange={(e) => setCustomScheduleLocal(e.target.value)}
              className="studio-input flex-1 min-h-[40px] text-xs"
            />
            <button
              type="button"
              disabled={Boolean(actionLoading) || !job.video_storage_path || !customScheduleLocal || (hasVisionTransientWarning && !overrideVisionWarning)}
              onClick={() => {
                if (customScheduleLocal) {
                  handleSchedulePublish(new Date(customScheduleLocal).toISOString());
                }
              }}
              className="min-h-[40px] rounded-full bg-[#1D4ED8] px-4 py-1.5 text-xs font-extrabold text-white disabled:opacity-45"
            >
              Schedule Custom
            </button>
          </div>
        </div>

        {/* FetchUp WordPress Technology Guide */}
        {(() => {
          const sbMeta = ((job.storyboard_json as Record<string, unknown> | null)?.meta || {}) as Record<string, unknown>;
          const plan=(job.storyboard_json as unknown as {motion_plan?:{primary:string;support:string;similarity:number;diversity?:number;window:number;reuse:string;shots:{purpose:string;component:string}[]}}|null)?.motion_plan;
          const fetchupArt = (sbMeta.fetchup_article || null) as {
            wp_post_url?: string;
            wp_post_status?: string;
            word_count?: number;
          } | null;
          return (
            <div className="rounded-2xl border border-black/10 bg-[#FAFAFA] p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-extrabold text-[#111111]">
                  FetchUp Technology Guide
                </p>
                {fetchupArt?.wp_post_url && (
                  <a
                    href={fetchupArt.wp_post_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800 hover:bg-emerald-200"
                  >
                    <span>Open FetchUp Guide ({fetchupArt.wp_post_status || "saved"})</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={!!actionLoading||!!life?.recovered||!!life?.url||life?.wordpress==="verification pending"} onClick={()=>handlePublishWpGuide("preview")} className="rounded-xl px-4 py-3 bg-slate-900 text-white text-sm">{life?.recovered?"Recovered · editor review":life?.error?"Retry guide preparation":"Generate private preview"}</button>
                <button type="button" onClick={refreshReview} className="rounded-xl px-4 py-3 bg-slate-200 text-slate-900 text-sm">Load latest draft</button>
              </div>
              <div className="space-y-1 rounded-xl bg-white p-3 text-sm text-slate-900" aria-live="polite">
                {plan&&<>
                  <p>Direction · {plan.primary} + {plan.support}</p>
                  <p>Diversity · {plan.diversity!=null?plan.diversity+" / 100":plan.window?Math.round(100*(1-plan.similarity))+" / 100 (plan only)":"No comparable history"}</p>
                  <p>{plan.reuse}</p>
                  <details><summary>Scene sequence</summary>{plan.shots.map((s,i)=><p key={i}>{i+1}. {s.purpose} · {s.component}</p>)}</details>
                </>}
                {life?.held&&<details><summary>Held draft · {life.held.wp_title}</summary><iframe title="Read-only held candidate" sandbox="" className="w-full h-96 bg-white" srcDoc={`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><style>body{font:16px/1.6 system-ui;overflow-wrap:anywhere}pre{white-space:pre-wrap}a{pointer-events:none}</style>${life.held.wp_content}`} /></details>}
                <p>Video · {job.status} / Guide · {life?.article||"No recorded preview"}</p>
                <p>Mode · {life?.mode||String(sbMeta.article_mode||"manual")} / Validation · {life?.validation||"Pending"}</p>
                <p>WordPress · {life?.wordpress||fetchupArt?.wp_post_status||"Not published"}</p>
                <p>Social · {job.yt_url?"Published":life?.social||"Not ready"}</p>
                {life?.error&&<p role="alert" className="text-red-800">{life.error}</p>}
                {life?.warnings?.map((w,i)=><p key={i} className="text-amber-800">{w}</p>)}
                {life?.url&&<a className="block break-all underline" href={life.url} target="_blank" rel="noreferrer">{life.url}</a>}
              </div>
              {review && <div className="space-y-3 text-sm text-slate-900">
                <h3 className="font-bold">{review.guide.draft.wp_title}</h3>
                <p>/{review.guide.draft.wp_slug}/ · {review.guide.draft.tags.join(", ")}</p>
                <p>{review.guide.draft.seo_description}</p>
                <iframe title="Private article preview" sandbox="" className="w-full h-96 bg-white" srcDoc={`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><style>body{font:16px/1.6 system-ui;overflow-wrap:anywhere}pre{white-space:pre-wrap}</style>${review.guide.html}`} />
                <p>Review the evidence and confirm version, commands and image rights. Examples have not been executed by the agent.</p>
                {review.guide.links.map(l=><p className="break-all" key={l.url}>{l.url} → {l.final}</p>)}
                {review.guide.image && <p className="break-all">Proposed image · {review.guide.image}</p>}
                <details><summary>Source excerpt</summary><pre className="whitespace-pre-wrap">{review.guide.evidence}</pre></details>
                <button type="button" disabled={!!actionLoading||!life?.qa||life.mode==="draft_only"||life.revision!==review.revision||!!life.url} onClick={()=>handlePublishWpGuide("publish")} className="rounded-xl bg-emerald-800 text-white px-4 py-3">{life?.wordpress==="verification pending"?"Retry verified release":"Approve and publish revision"} {review.revision.slice(0,10)}</button>
              </div>}
            </div>
          );
        })()}

        <div className="grid grid-cols-1 gap-3 rounded-2xl border border-black/8 bg-[#FAFAFA] p-3.5 sm:grid-cols-2 dark:border-[#1F2937] dark:bg-[#0F172A]">
          <div>
            <label
              htmlFor="regen-bgm-select"
              className="mb-1 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
            >
              Background Music
            </label>
            <select
              id="regen-bgm-select"
              value={bgmPreset}
              onChange={(e) => setBgmPreset(e.target.value)}
              className="studio-select min-h-[42px] py-2 text-xs font-bold"
            >
              {bgmOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label
              htmlFor="regen-voice-select"
              className="mb-1 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
            >
              Narrator Voice
            </label>
            <select
              id="regen-voice-select"
              value={voicePreset}
              onChange={(e) => setVoicePreset(e.target.value)}
              className="studio-select min-h-[42px] py-2 text-xs font-bold"
            >
              {VOICE_PRESET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="sm:col-span-2">
            <span className="mb-1 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]">
              Video Canvas
            </span>
            <div className="grid grid-cols-2 gap-1.5">
              {[
                { value: "light_studio" as const, label: "Light Studio" },
                { value: "dark_studio" as const, label: "Dark Studio" },
              ].map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setVideoCanvas(opt.value)}
                  aria-pressed={videoCanvas === opt.value}
                  className={`min-h-[42px] rounded-xl border px-2 text-xs font-extrabold transition ${
                    videoCanvas === opt.value
                      ? "border-[#111111] bg-[#111111] text-white dark:border-[#6366F1] dark:bg-[#6366F1]"
                      : "border-black/10 bg-white text-[#4B5563] dark:border-[#1F2937] dark:bg-[#111827] dark:text-[#94A3B8]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <button
          type="button"
          disabled={Boolean(actionLoading)}
          onClick={() => handleTrigger(isLongformJob ? "render_longform" : "render_video")}
          className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-full border border-black/10 bg-[#EFEFEF] px-5 py-2.5 text-sm font-bold text-[#111111] active:scale-95 disabled:opacity-50 dark:border-[#1F2937] dark:bg-[#1F2937] dark:text-[#F8FAFC]"
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
          <span>
            {actionLoading === "render_video" || actionLoading === "render_longform"
              ? "Re-queuing..."
              : "Regenerate Video"}
          </span>
        </button>
      </section>

      {/* Script & Storyboard Inspector */}
      {(job.generated_script || job.storyboard_json) && (
        <details className="studio-card p-5">
          <summary className="cursor-pointer text-sm font-extrabold text-[#111111]">
            Inspect Generated Script &amp; Storyboard JSON
          </summary>
          {job.generated_script && (
            <div className="mt-3 rounded-2xl bg-[#FAFAFA] p-3.5 text-sm leading-relaxed text-[#111111]">
              {job.generated_script}
            </div>
          )}
          {job.storyboard_json && (
            <pre className="mt-3 max-h-80 overflow-auto rounded-2xl bg-[#141414] p-3.5 font-mono text-xs text-[#7EE787]">
              {JSON.stringify(job.storyboard_json, null, 2)}
            </pre>
          )}
        </details>
      )}
    </div>
  );
}
