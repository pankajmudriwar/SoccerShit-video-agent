"use client";

import React, { useState } from "react";
import { AlertTriangle, Box, ChevronDown, ChevronUp, RotateCcw } from "lucide-react";
import {
  BLENDER_QUALITY_OPTIONS,
  BLENDER_STYLE_OPTIONS,
  MAX_BLENDER_MAX_3D_SEC,
  MIN_BLENDER_MAX_3D_SEC,
  RENDER_MODE_OPTIONS,
  clampBlenderMax3dSec,
  estimateBlenderResources,
  extractBlenderMeta,
  isSafeMediaUrl,
} from "@/lib/blender3d";
import type {
  BlenderQuality,
  BlenderStyle,
  FormatMode,
  RenderMode,
  VideoJob,
} from "@/lib/types";

export interface Blender3DCreatePanelProps {
  formatMode: FormatMode;
  renderMode: RenderMode;
  blenderStyle: BlenderStyle;
  blenderQuality: BlenderQuality;
  blenderMax3dSec: number;
  durationMin?: number;
  onRenderModeChange: (mode: RenderMode) => void;
  onBlenderStyleChange: (style: BlenderStyle) => void;
  onBlenderQualityChange: (quality: BlenderQuality) => void;
  onBlenderMax3dSecChange: (sec: number) => void;
}

export function Blender3DCreatePanel({
  formatMode,
  renderMode,
  blenderStyle,
  blenderQuality,
  blenderMax3dSec,
  durationMin,
  onRenderModeChange,
  onBlenderStyleChange,
  onBlenderQualityChange,
  onBlenderMax3dSecChange,
}: Blender3DCreatePanelProps) {
  const [open, setOpen] = useState(false);

  if (process.env.NEXT_PUBLIC_BLENDER3D_ENABLED !== "true") {
    return null;
  }

  const isLongform = formatMode === "long_16x9";
  const estimate = estimateBlenderResources({
    formatMode,
    renderMode,
    quality: blenderQuality,
    durationMin,
    max3dSec: blenderMax3dSec,
  });

  const activeLabel =
    RENDER_MODE_OPTIONS.find((opt) => opt.value === renderMode)?.label ??
    "Motion Graphics (Default)";

  return (
    <section className="rounded-2xl border border-black/10 bg-[#FAFAFA] dark:border-[#1F2937] dark:bg-[#0F172A]">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="blender-3d-engine-panel"
        onClick={() => setOpen((prev) => !prev)}
        className="flex min-h-[50px] w-full items-center justify-between gap-2 px-4 py-3 text-left"
      >
        <div className="flex min-w-0 items-center gap-2">
          <Box className="h-4 w-4 shrink-0 text-[#4F46E5]" aria-hidden="true" />
          <span className="text-sm font-extrabold text-[#111111] dark:text-[#F8FAFC]">
            3D Engine
          </span>
          <span className="truncate rounded-full bg-[#EEF2FF] px-2.5 py-0.5 text-[11px] font-bold text-[#3730A3] dark:bg-[#312E81]/40 dark:text-[#C7D2FE]">
            {activeLabel}
          </span>
        </div>
        {open ? (
          <ChevronUp className="h-4 w-4 shrink-0 text-[#6B7280]" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 shrink-0 text-[#6B7280]" aria-hidden="true" />
        )}
      </button>

      {open && (
        <div
          id="blender-3d-engine-panel"
          className="space-y-4 border-t border-black/8 px-4 pb-4 pt-3.5 dark:border-[#1F2937]"
        >
          {/* Render Mode Selector */}
          <fieldset>
            <legend className="mb-2 text-xs font-extrabold uppercase tracking-wider text-[#6B7280] dark:text-[#94A3B8]">
              Render Mode
            </legend>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {RENDER_MODE_OPTIONS.map((opt) => {
                const disabled = opt.value === "full_3d" && isLongform;
                const selected = renderMode === opt.value;
                return (
                  <label
                    key={opt.value}
                    htmlFor={`render-mode-${opt.value}`}
                    className={`flex min-h-[58px] flex-col justify-center rounded-2xl border px-3 py-2 text-left transition ${
                      disabled
                        ? "cursor-not-allowed border-black/5 bg-[#EFEFEF] text-[#9CA3AF] opacity-65 dark:border-[#1F2937] dark:bg-[#111827] dark:text-[#64748B]"
                        : selected
                          ? "cursor-pointer border-[#111111] bg-[#111111] text-white shadow-sm dark:border-[#6366F1] dark:bg-[#6366F1]"
                          : "cursor-pointer border-black/10 bg-white text-[#374151] dark:border-[#1F2937] dark:bg-[#111827] dark:text-[#CBD5E1]"
                    }`}
                  >
                    <input
                      id={`render-mode-${opt.value}`}
                      type="radio"
                      name="render_mode"
                      value={opt.value}
                      checked={selected}
                      disabled={disabled}
                      onChange={() => {
                        if (!disabled) onRenderModeChange(opt.value);
                      }}
                      className="visually-hidden"
                    />
                    <span className="text-xs font-extrabold leading-tight">{opt.label}</span>
                    <span
                      className={`mt-0.5 text-[10px] font-medium ${
                        disabled
                          ? "text-[#9CA3AF]"
                          : selected
                            ? "text-white/75"
                            : "text-[#6B7280] dark:text-[#94A3B8]"
                      }`}
                    >
                      {opt.description}
                    </span>
                  </label>
                );
              })}
            </div>
            {isLongform && (
              <p className="mt-1.5 text-[11px] font-semibold text-[#92400E] dark:text-[#FCD34D]">
                Full 3D Blender is disabled for 16:9 Long-Form videos. Use Hybrid 3D + Motion for
                1–2 targeted mechanical cutaways.
              </p>
            )}
          </fieldset>

          {renderMode !== "motion_graphics" && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {/* Style Preset */}
              <div>
                <label
                  htmlFor="blender-style-select"
                  className="mb-1 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
                >
                  3D Style Preset
                </label>
                <select
                  id="blender-style-select"
                  name="blender_style"
                  value={blenderStyle}
                  onChange={(e) => onBlenderStyleChange(e.target.value as BlenderStyle)}
                  className="studio-select text-xs font-bold"
                >
                  {BLENDER_STYLE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label} ({opt.value})
                    </option>
                  ))}
                </select>
              </div>

              {/* Quality Preset */}
              <div>
                <label
                  htmlFor="blender-quality-select"
                  className="mb-1 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
                >
                  3D Quality Preset
                </label>
                <select
                  id="blender-quality-select"
                  name="blender_quality"
                  value={blenderQuality}
                  onChange={(e) => onBlenderQualityChange(e.target.value as BlenderQuality)}
                  className="studio-select text-xs font-bold"
                >
                  {BLENDER_QUALITY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label} ({opt.value})
                    </option>
                  ))}
                </select>
              </div>

              {/* Max 3D Seconds (Hybrid only) */}
              {renderMode === "hybrid" && (
                <div className="sm:col-span-2">
                  <label
                    htmlFor="blender-max-3d-sec"
                    className="mb-1 flex items-center justify-between text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
                  >
                    <span>Max 3D Cutaway Duration (seconds)</span>
                    <span className="font-mono text-[11px] font-bold text-[#4F46E5]">
                      {clampBlenderMax3dSec(blenderMax3dSec)}s (range {MIN_BLENDER_MAX_3D_SEC}–
                      {MAX_BLENDER_MAX_3D_SEC}s)
                    </span>
                  </label>
                  <input
                    id="blender-max-3d-sec"
                    name="blender_max_3d_sec"
                    type="number"
                    min={MIN_BLENDER_MAX_3D_SEC}
                    max={MAX_BLENDER_MAX_3D_SEC}
                    step={1}
                    value={blenderMax3dSec}
                    onChange={(e) =>
                      onBlenderMax3dSecChange(clampBlenderMax3dSec(e.target.value))
                    }
                    className="studio-input text-xs font-mono font-bold"
                  />
                </div>
              )}
            </div>
          )}

          {/* Live Resource Estimate Badge */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-black/8 bg-white px-3 py-2 text-[11px] dark:border-[#1F2937] dark:bg-[#111827]">
            <span className="font-extrabold uppercase tracking-wider text-[#6B7280] dark:text-[#94A3B8]">
              Resource Estimate
            </span>
            {renderMode === "motion_graphics" ? (
              <span className="rounded-full bg-[#ECFDF5] px-2.5 py-0.5 font-mono font-bold text-[#047857]">
                0 3D frames • Fast 2D pipeline
              </span>
            ) : (
              <span
                className={`rounded-full px-2.5 py-0.5 font-mono font-bold ${
                  estimate.blocked
                    ? "bg-[#FEE2E2] text-[#991B1B]"
                    : blenderQuality === "cinematic"
                      ? "bg-[#FEF3C7] text-[#92400E]"
                      : "bg-[#EEF2FF] text-[#3730A3]"
                }`}
              >
                {estimate.blocked
                  ? "Blocked on 16:9"
                  : `~${estimate.estimatedFrames.toLocaleString()} frames • ~${estimate.runnerMinutes} runner min`}
              </span>
            )}
          </div>

          {estimate.warning && (
            <p
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-amber-200 bg-[#FFFBEB] px-3 py-2 text-[11px] font-semibold text-[#92400E] dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{estimate.warning}</span>
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export interface Blender3DJobPanelProps {
  job: VideoJob;
  onJobUpdated?: (job: VideoJob) => void;
}

const SHOT_STATUS_BADGE: Record<string, string> = {
  completed: "bg-[#ECFDF5] text-[#047857]",
  cached: "bg-[#DBEAFE] text-[#1D4ED8]",
  rendering: "bg-[#EEF2FF] text-[#3730A3]",
  pending: "bg-[#F3F4F6] text-[#4B5563]",
  fallback: "bg-[#FEF3C7] text-[#92400E]",
  failed: "bg-[#FEE2E2] text-[#991B1B]",
};

export function Blender3DJobPanel({ job, onJobUpdated }: Blender3DJobPanelProps) {
  const [retryingShotId, setRetryingShotId] = useState<string | null>(null);
  const [retryFeedback, setRetryFeedback] = useState<string | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);

  const meta = extractBlenderMeta(job.storyboard_json);
  if (!meta.hasBlender3DData) {
    return null;
  }

  const failedShot = meta.shots.find((s) => s.status === "failed" || s.fallback_used);
  const hasFallbackWarning =
    meta.warnings.length > 0 || meta.shots.some((s) => s.fallback_used);

  const handleRetryShot = async (shotId: string) => {
    if (retryingShotId) return;
    setRetryingShotId(shotId);
    setRetryFeedback(null);
    setRetryError(null);
    try {
      const res = await fetch(`/api/jobs/${job.id}/retry-3d`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shot_id: shotId }),
      });
      const data = (await res.json()) as {
        ok?: boolean;
        job?: VideoJob;
        retry_3d_shot_id?: string;
        error?: string;
      };
      if (!res.ok) {
        throw new Error(data.error || "Failed to queue 3D scene retry.");
      }
      if (data.job && onJobUpdated) {
        onJobUpdated(data.job);
      }
      setRetryFeedback(
        `Queued retry for "${data.retry_3d_shot_id || shotId}" (cached shots preserved).`
      );
    } catch (err) {
      setRetryError(err instanceof Error ? err.message : "Retry failed.");
    } finally {
      setRetryingShotId(null);
    }
  };

  return (
    <section className="studio-card space-y-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Box className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          <h2 className="text-xs font-extrabold uppercase tracking-wider text-[#111111] dark:text-[#F8FAFC]">
            Blender 3D Pipeline Telemetry
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold">
          <span className="rounded-full bg-[#111114] px-2.5 py-0.5 text-white">
            mode: {meta.renderMode}
          </span>
          <span className="rounded-full bg-[#EFEFEF] px-2.5 py-0.5 text-[#374151]">
            {meta.blenderStyle}
          </span>
          <span className="rounded-full bg-[#EEF2FF] px-2.5 py-0.5 text-[#3730A3]">
            {meta.blenderQuality}
          </span>
          {meta.renderMode === "hybrid" && (
            <span className="rounded-full bg-[#F3F4F6] px-2.5 py-0.5 font-mono text-[#4B5563]">
              max {meta.max3dSec}s
            </span>
          )}
        </div>
      </div>

      {hasFallbackWarning && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-amber-200 bg-[#FFFBEB] px-3 py-2 text-xs font-semibold text-[#92400E]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-extrabold">Hybrid 3D Fallback Warning</p>
            {meta.warnings.length > 0 ? (
              <p>{meta.warnings.join(" | ")}</p>
            ) : (
              <p>One or more 3D cutaways fell back to 2D motion graphics.</p>
            )}
          </div>
        </div>
      )}

      {meta.retryShotId && (
        <p className="rounded-xl bg-[#EEF2FF] px-3 py-1.5 text-[11px] font-bold text-[#3730A3]">
          Retry marked for shot: <span className="font-mono">{meta.retryShotId}</span>
        </p>
      )}

      {meta.shots.length > 0 && (
        <ul className="space-y-2">
          {meta.shots.map((shot) => {
            const statusKey = shot.fallback_used && shot.status !== "failed" ? "fallback" : shot.status;
            const badgeClass = SHOT_STATUS_BADGE[statusKey] || "bg-[#F3F4F6] text-[#374151]";
            const safeThumb = isSafeMediaUrl(shot.contact_thumb_url)
              ? shot.contact_thumb_url!
              : null;

            return (
              <li
                key={shot.shot_id}
                className="flex items-start gap-3 rounded-2xl border border-black/8 bg-[#FAFAFA] p-2.5 dark:border-[#1F2937] dark:bg-[#0F172A]"
              >
                {safeThumb && (
                  <img
                    src={safeThumb}
                    alt={`3D contact thumbnail for ${shot.shot_id}`}
                    className="h-16 w-16 shrink-0 rounded-xl border border-black/10 object-cover"
                  />
                )}
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="truncate font-mono text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]">
                      {shot.shot_id}
                    </span>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${badgeClass}`}>
                      {shot.status}
                      {shot.fallback_used ? " (fallback)" : ""}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-[#6B7280] dark:text-[#94A3B8]">
                    {typeof shot.duration_sec === "number" && (
                      <span className="font-mono">{shot.duration_sec.toFixed(1)}s</span>
                    )}
                    {shot.spec_hash && (
                      <span className="font-mono">hash:{shot.spec_hash.slice(0, 8)}</span>
                    )}
                  </div>
                  {shot.error && (
                    <p className="text-[11px] font-semibold text-[#991B1B]">{shot.error}</p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {failedShot && (
        <div className="space-y-2">
          <button
            type="button"
            disabled={Boolean(retryingShotId)}
            onClick={() => handleRetryShot(failedShot.shot_id)}
            className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-full border border-indigo-300 bg-indigo-50 px-4 py-2 text-xs font-extrabold text-[#3730A3] transition hover:bg-indigo-100 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              {retryingShotId
                ? `Queueing retry for ${retryingShotId}...`
                : `Retry Failed 3D Scene (${failedShot.shot_id})`}
            </span>
          </button>
        </div>
      )}

      {retryFeedback && (
        <p role="status" className="text-xs font-bold text-[#047857]">
          {retryFeedback}
        </p>
      )}
      {retryError && (
        <p role="alert" className="text-xs font-bold text-[#991B1B]">
          {retryError}
        </p>
      )}
    </section>
  );
}
