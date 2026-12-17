"use client";

import React, { useEffect, useState } from "react";
import { Clock, Loader2, Mic, Music, Sparkles, X } from "lucide-react";
import {
  BGM_STORAGE_KEY,
  DEFAULT_BGM_OPTIONS,
  DEFAULT_BGM_PRESET,
  DEFAULT_VIDEO_CANVAS,
  DEFAULT_VOICE_PRESET,
  VIDEO_CANVAS_OPTIONS,
  VOICE_PRESET_OPTIONS,
  VOICE_STORAGE_KEY,
  fetchBgmOptions,
  type AudioPresetOption,
  type VideoCanvasOption,
} from "@/lib/audioOptions";

export interface StrategyGeneratePayload {
  voice_preset: string;
  bgm_preset: string;
  video_canvas: VideoCanvasOption;
  target_duration_min?: number;
  custom_topic?: string;
}

interface StrategyGenerateModalProps {
  open: boolean;
  topicTitle: string;
  hookSummary: string;
  submitting: boolean;
  errorMsg?: string | null;
  isLongform?: boolean;
  allowCustomTopic?: boolean;
  defaultDurationMin?: number;
  onClose: () => void;
  onConfirm: (payload: StrategyGeneratePayload) => Promise<void> | void;
}

export function StrategyGenerateModal({
  open,
  topicTitle,
  hookSummary,
  submitting,
  errorMsg,
  isLongform = false,
  allowCustomTopic = false,
  defaultDurationMin = 8,
  onClose,
  onConfirm,
}: StrategyGenerateModalProps) {
  const [voicePreset, setVoicePreset] = useState(DEFAULT_VOICE_PRESET);
  const [bgmPreset, setBgmPreset] = useState(DEFAULT_BGM_PRESET);
  const [videoCanvas, setVideoCanvas] = useState<VideoCanvasOption>(DEFAULT_VIDEO_CANVAS);
  const [targetDurationMin, setTargetDurationMin] = useState<number>(defaultDurationMin);
  const [customTopic, setCustomTopic] = useState("");
  const [bgmOptions, setBgmOptions] = useState<AudioPresetOption[]>(DEFAULT_BGM_OPTIONS);

  useEffect(() => {
    if (!open) return;
    try {
      const savedVoice = localStorage.getItem(VOICE_STORAGE_KEY);
      if (savedVoice && VOICE_PRESET_OPTIONS.some((v) => v.value === savedVoice)) {
        setVoicePreset(savedVoice);
      } else {
        setVoicePreset(DEFAULT_VOICE_PRESET);
      }
      const savedBgm = localStorage.getItem(BGM_STORAGE_KEY);
      setBgmPreset(savedBgm || DEFAULT_BGM_PRESET);
    } catch {
      setVoicePreset(DEFAULT_VOICE_PRESET);
      setBgmPreset(DEFAULT_BGM_PRESET);
    }
    setVideoCanvas(DEFAULT_VIDEO_CANVAS);
    setTargetDurationMin(defaultDurationMin || 8);
    setCustomTopic("");

    let cancelled = false;
    fetchBgmOptions().then((opts) => {
      if (!cancelled) setBgmOptions(opts);
    });
    return () => {
      cancelled = true;
    };
  }, [open, defaultDurationMin]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !submitting) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, submitting, onClose]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (allowCustomTopic && !customTopic.trim()) return;
    try {
      localStorage.setItem(VOICE_STORAGE_KEY, voicePreset);
      localStorage.setItem(BGM_STORAGE_KEY, bgmPreset);
    } catch {
      // Ignore storage quota / privacy mode errors
    }
    await onConfirm({
      voice_preset: voicePreset,
      bgm_preset: bgmPreset,
      video_canvas: videoCanvas,
      ...(isLongform ? { target_duration_min: targetDurationMin } : {}),
      ...(allowCustomTopic ? { custom_topic: customTopic.trim() } : {}),
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="strategy-modal-title"
      onClick={() => {
        if (!submitting) onClose();
      }}
    >
      <div
        className="w-full max-w-md rounded-3xl border border-black/10 bg-white p-5 shadow-2xl dark:border-[#1F2937] dark:bg-[#111827] sm:p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-0.5 text-[11px] font-bold text-red-700 dark:bg-red-500/15 dark:text-red-300">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              <span>{isLongform ? "16:9 Long-Form Render" : "Pre-Render Audio & Canvas"}</span>
            </div>
            <h2
              id="strategy-modal-title"
              className="text-base font-extrabold leading-snug text-[#111111] dark:text-[#F8FAFC]"
            >
              {topicTitle}
            </h2>
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label="Close modal"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-black/10 text-[#6B7280] transition hover:bg-gray-100 disabled:opacity-40 dark:border-[#1F2937] dark:text-[#94A3B8] dark:hover:bg-[#1F2937]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {hookSummary && (
          <p className="mt-2.5 rounded-2xl border border-black/10 bg-[#FAFAFA] px-3 py-2 text-xs leading-relaxed text-[#4B5563] dark:border-[#1F2937] dark:bg-[#0F172A] dark:text-[#CBD5E1]">
            {hookSummary}
          </p>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
          {allowCustomTopic && (
            <div>
              <label
                htmlFor="strategy-custom-topic"
                className="mb-1.5 block text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
              >
                Topic, Facts &amp; Reference URLs
              </label>
              <textarea
                id="strategy-custom-topic"
                rows={4}
                required
                disabled={submitting}
                value={customTopic}
                onChange={(e) => setCustomTopic(e.target.value)}
                placeholder="Paste your topic, benchmarks, tool names, and reference URLs..."
                className="studio-textarea text-xs"
              />
            </div>
          )}

          <div>
            <label
              htmlFor="strategy-voice-select"
              className="mb-1.5 flex items-center gap-1.5 text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
            >
              <Mic className="h-3.5 w-3.5 text-red-600 dark:text-red-400" aria-hidden="true" />
              <span>Narrator Voice</span>
            </label>
            <select
              id="strategy-voice-select"
              value={voicePreset}
              disabled={submitting}
              onChange={(e) => setVoicePreset(e.target.value)}
              className="studio-select text-xs font-bold"
            >
              {VOICE_PRESET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="strategy-bgm-select"
              className="mb-1.5 flex items-center gap-1.5 text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
            >
              <Music className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />
              <span>Background Music</span>
            </label>
            <select
              id="strategy-bgm-select"
              value={bgmPreset}
              disabled={submitting}
              onChange={(e) => setBgmPreset(e.target.value)}
              className="studio-select text-xs font-bold"
            >
              {bgmOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {isLongform && (
            <div>
              <label
                htmlFor="strategy-duration-select"
                className="mb-1.5 flex items-center gap-1.5 text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]"
              >
                <Clock className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                <span>Target Length</span>
              </label>
              <select
                id="strategy-duration-select"
                value={targetDurationMin}
                disabled={submitting}
                onChange={(e) => setTargetDurationMin(Number(e.target.value))}
                className="studio-select text-xs font-bold"
              >
                <option value={6}>6 min (~850–950 words)</option>
                <option value={7}>7 min (~980–1,100 words)</option>
                <option value={8}>8 min (~1,100–1,250 words — Default)</option>
              </select>
            </div>
          )}

          {!isLongform && (
            <fieldset>
              <legend className="mb-1.5 text-xs font-extrabold text-[#111111] dark:text-[#F8FAFC]">
                Video Canvas
              </legend>
              <div className="grid grid-cols-2 gap-2">
                {VIDEO_CANVAS_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={submitting}
                    onClick={() => setVideoCanvas(opt.value)}
                    aria-pressed={videoCanvas === opt.value}
                    className={`flex min-h-[44px] flex-col items-center justify-center rounded-2xl border px-2 py-1.5 text-center transition disabled:opacity-50 ${
                      videoCanvas === opt.value
                        ? "border-[#111111] bg-[#111111] text-white dark:border-[#6366F1] dark:bg-[#6366F1]"
                        : "border-black/10 bg-[#FAFAFA] text-[#4B5563] dark:border-[#1F2937] dark:bg-[#0F172A] dark:text-[#94A3B8]"
                    }`}
                  >
                    <span className="text-xs font-extrabold">{opt.label}</span>
                  </button>
                ))}
              </div>
            </fieldset>
          )}

          {errorMsg && (
            <div className="rounded-xl border border-red-300 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 dark:border-red-500/40 dark:bg-red-950/40 dark:text-red-300">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              disabled={submitting}
              onClick={onClose}
              className="min-h-[44px] rounded-full border border-black/10 bg-[#F3F4F6] px-4 py-2 text-xs font-bold text-[#374151] transition hover:bg-gray-200 disabled:opacity-50 dark:border-[#1F2937] dark:bg-[#1F2937] dark:text-[#E5E7EB] dark:hover:bg-[#374151]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-full bg-red-600 px-5 py-2 text-xs font-bold text-white transition hover:bg-red-700 active:scale-95 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>{submitting ? "Starting Render..." : "Start Render"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
