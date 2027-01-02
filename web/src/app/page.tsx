"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FileText, Music, Sparkles, Upload } from "lucide-react";
import type {
  AnimationStyle,
  BlenderQuality,
  BlenderStyle,
  FormatMode,
  PublishMode,
  RenderMode,
  RenderStyle,
  SourceType,
} from "@/lib/types";
import { ANIMATION_STYLE_OPTIONS } from "@/lib/animationStyle";
import { Blender3DCreatePanel } from "@/components/Blender3DControls";
import {
  DEFAULT_BLENDER_MAX_3D_SEC,
  DEFAULT_BLENDER_QUALITY,
  DEFAULT_BLENDER_STYLE,
  DEFAULT_RENDER_MODE,
} from "@/lib/blender3d";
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

export default function CreatePage() {
  const router = useRouter();
  const [sourceType, setSourceType] = useState<SourceType>("text");
  const [rawText, setRawText] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [instructions, setInstructions] = useState("");
  const [watermark, setWatermark] = useState("");
  const [renderStyle, setRenderStyle] = useState<RenderStyle>("swiss_studio");
  const [bgmPreset, setBgmPreset] = useState(DEFAULT_BGM_PRESET);
  const [bgmOptions, setBgmOptions] = useState<AudioPresetOption[]>(DEFAULT_BGM_OPTIONS);
  const [voicePreset, setVoicePreset] = useState(DEFAULT_VOICE_PRESET);
  const [videoCanvas, setVideoCanvas] = useState<VideoCanvasOption>(DEFAULT_VIDEO_CANVAS);
  const [formatMode, setFormatMode] = useState<FormatMode>("short_9x16");
  const [animationStyle, setAnimationStyle] = useState<AnimationStyle>("mixed");
  const [renderMode, setRenderMode] = useState<RenderMode>(DEFAULT_RENDER_MODE);
  const [blenderStyle, setBlenderStyle] = useState<BlenderStyle>(DEFAULT_BLENDER_STYLE);
  const [blenderQuality, setBlenderQuality] = useState<BlenderQuality>(DEFAULT_BLENDER_QUALITY);
  const [blenderMax3dSec, setBlenderMax3dSec] = useState<number>(DEFAULT_BLENDER_MAX_3D_SEC);
  const [articleMode,setArticleMode]=useState("manual");
  const [smart,setSmart]=useState(false);
  useEffect(()=>{fetch("/api/article-policy",{cache:"no-store"}).then(r=>r.json()).then(p=>{
    if(p.enabled){setSmart(true);setArticleMode("smart_auto");}
  }).catch(()=>{});},[]);
  async function disableSmart(){
    const r=await fetch("/api/article-policy",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({enabled:false})}).catch(()=>null);
    if(!r?.ok){window.alert("Disable failed. Retry before starting a job.");return;}
    setSmart(false);setArticleMode("manual");
  }
  const [publishMode, setPublishMode] = useState<PublishMode>("review_before_upload");

  useEffect(() => {
    fetchBgmOptions().then(setBgmOptions);
  }, []);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting) return;

    setErrorMessage(null);
    if (sourceType === "text" && !rawText.trim()) {
      setErrorMessage("Please paste your notes, script, or topic ideas.");
      document.getElementById("raw-text-input")?.focus();
      return;
    }
    if (sourceType === "file" && !selectedFile) {
      setErrorMessage("Please attach a .txt, .md, .pdf, or .docx document.");
      document.getElementById("source-file-input")?.focus();
      return;
    }

    setSubmitting(true);
    setStatusMessage("Creating job in Supabase...");

    try {
      const formData = new FormData();
      formData.set("source_type", sourceType);
      if (sourceType === "text") {
        formData.set("raw_text", rawText.trim());
      } else if (selectedFile) {
        formData.set("file", selectedFile);
        if (rawText.trim()) formData.set("raw_text", rawText.trim());
      }
      formData.set("instructions", instructions.trim());
      formData.set("watermark_text", watermark.trim());
      formData.set("render_style", renderStyle);
      formData.set("bgm_preset", bgmPreset);
      formData.set("voice_preset", voicePreset);
      formData.set("video_canvas", videoCanvas);
      formData.set("format_mode", formatMode);
      formData.set("animation_style", animationStyle);
      if (process.env.NEXT_PUBLIC_BLENDER3D_ENABLED === "true") {
        formData.set("render_mode", renderMode);
        formData.set("blender_style", blenderStyle);
        formData.set("blender_quality", blenderQuality);
        formData.set("blender_max_3d_sec", String(blenderMax3dSec));
      }
      formData.set("article_mode",articleMode);
      formData.set("publish_mode", publishMode);

      const createRes = await fetch("/api/jobs", {
        method: "POST",
        body: formData,
      });
      const createData = (await createRes.json()) as {
        job?: { id: string };
        error?: string;
      };

      if (!createRes.ok || !createData.job) {
        throw new Error(createData.error || "Failed to create render job.");
      }

      const jobId = createData.job.id;
      setStatusMessage("Dispatching Cloud Render Worker...");

      const triggerRes = await fetch("/api/trigger", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jobId, eventType: "render_video", renderStyle }),
      });
      const triggerData = (await triggerRes.json()) as { error?: string };
      if (!triggerRes.ok) {
        throw new Error(triggerData.error || "Job created, but cloud dispatch failed.");
      }

      router.push(`/jobs/${jobId}`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Submission failed.");
      setStatusMessage(null);
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="studio-card p-5 sm:p-6">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-black/8 bg-[#EFEFEF] px-3 py-1 text-[11px] font-extrabold uppercase tracking-wider text-[#111111]">
              <span className="h-2 w-2 rounded-full bg-[#C2410C]" />
              New Short Production
            </span>
            <h1 className="mt-2 text-2xl font-black tracking-tight text-[#111111]">
              Turn Notes Into a Viral Short
            </h1>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6" noValidate>
          {/* Input Source Toggle */}
          <fieldset>
            <legend className="mb-2 text-sm font-bold text-[#111111]">
              Source Material Type
            </legend>
            <div className="grid grid-cols-2 gap-2.5">
              <label
                htmlFor="src-text"
                className={`flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-2xl border px-3 py-2.5 text-sm font-bold transition ${
                  sourceType === "text"
                    ? "border-[#111111] bg-[#111111] text-white shadow-sm"
                    : "border-black/10 bg-[#FAFAFA] text-[#4B5563]"
                }`}
              >
                <input
                  id="src-text"
                  type="radio"
                  name="source_mode"
                  value="text"
                  checked={sourceType === "text"}
                  onChange={() => setSourceType("text")}
                  className="visually-hidden"
                />
                <FileText className="h-4 w-4" aria-hidden="true" />
                <span>Paste Text</span>
              </label>

              <label
                htmlFor="src-file"
                className={`flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-2xl border px-3 py-2.5 text-sm font-bold transition ${
                  sourceType === "file"
                    ? "border-[#111111] bg-[#111111] text-white shadow-sm"
                    : "border-black/10 bg-[#FAFAFA] text-[#4B5563]"
                }`}
              >
                <input
                  id="src-file"
                  type="radio"
                  name="source_mode"
                  value="file"
                  checked={sourceType === "file"}
                  onChange={() => setSourceType("file")}
                  className="visually-hidden"
                />
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>Upload File</span>
              </label>
            </div>
          </fieldset>

          {sourceType === "text" ? (
            <div>
              <label
                htmlFor="raw-text-input"
                className="mb-1.5 block text-sm font-bold text-[#111111]"
              >
                Raw Thoughts, Article, or Research <span aria-hidden="true">*</span>
              </label>
              <textarea
                id="raw-text-input"
                name="raw_text"
                rows={6}
                required
                value={rawText}
                onChange={(e) => {
                  setRawText(e.target.value);
                  if (errorMessage) setErrorMessage(null);
                }}
                placeholder="Paste bullet points, newsletter text, tweet thread, or rough voice notes..."
                className="studio-textarea resize-y"
              />
            </div>
          ) : (
            <div className="space-y-3">
              <label
                htmlFor="source-file-input"
                className="block text-sm font-bold text-[#111111]"
              >
                Document (.txt, .md, .pdf, .docx) <span aria-hidden="true">*</span>
              </label>
              <input
                id="source-file-input"
                name="file"
                type="file"
                accept=".txt,.md,.pdf,.docx"
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;
                  setSelectedFile(file);
                  if (errorMessage) setErrorMessage(null);
                }}
                className="studio-input file:mr-3 file:rounded-full file:border-0 file:bg-[#111111] file:px-4 file:py-1.5 file:text-xs file:font-bold file:text-white"
              />
              {selectedFile && (
                <p className="text-xs font-semibold text-[#047857]">
                  Attached: {selectedFile.name} ({Math.max(1, Math.round(selectedFile.size / 1024))} KB)
                </p>
              )}
            </div>
          )}

          {/* Director Instructions */}
          <div>
            <label
              htmlFor="director-instructions"
              className="mb-1.5 block text-sm font-bold text-[#111111]"
            >
              Director Instructions (Angle, Hook &amp; Focus)
            </label>
            <textarea
              id="director-instructions"
              name="instructions"
              rows={3}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g. Target 55s, emphasize the $1.5T figure, contrast hype vs reality, fast contrarian opening."
              className="studio-textarea resize-y"
            />
          </div>

          {/* Watermark */}
          <div>
            <label
              htmlFor="watermark-input"
              className="mb-1.5 block text-sm font-bold text-[#111111]"
            >
              Corner Watermark
            </label>
            <input
              id="watermark-input"
              name="watermark_text"
              type="text"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={32}
              value={watermark}
              onChange={(e) => setWatermark(e.target.value)}
              placeholder="Optional corner handle (leave blank for clean frame)"
              className="studio-input"
            />
          </div>

          {/* Visual Engine Style Segmented Selector */}
          <fieldset>
            <legend className="mb-2 text-sm font-bold text-[#111111]">
              Visual Engine Style
            </legend>
            <div className="grid grid-cols-3 gap-2">
              {[
                {
                  value: "auto" as RenderStyle,
                  label: "Auto",
                  sub: "Studio default",
                },
                {
                  value: "swiss_studio" as RenderStyle,
                  label: "Context Mode",
                  sub: "Animated diagrams",
                },
                {
                  value: "cinematic_flux" as RenderStyle,
                  label: "Cinematic",
                  sub: "Full FLUX",
                },
              ].map((opt) => (
                <label
                  key={opt.value}
                  htmlFor={`style-${opt.value}`}
                  className={`flex min-h-[54px] cursor-pointer flex-col items-center justify-center rounded-2xl border px-2 py-2 text-center transition ${
                    renderStyle === opt.value
                      ? "border-[#111111] bg-[#111111] text-white shadow-sm"
                      : "border-black/10 bg-[#FAFAFA] text-[#4B5563]"
                  }`}
                >
                  <input
                    id={`style-${opt.value}`}
                    type="radio"
                    name="render_style"
                    value={opt.value}
                    checked={renderStyle === opt.value}
                    onChange={() => setRenderStyle(opt.value)}
                    className="visually-hidden"
                  />
                  <span className="text-xs font-extrabold leading-tight">{opt.label}</span>
                  <span
                    className={`mt-0.5 text-[10px] font-semibold ${
                      renderStyle === opt.value ? "text-white/75" : "text-[#9CA3AF]"
                    }`}
                  >
                    {opt.sub}
                  </span>
                </label>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] font-medium text-[#6B7280] dark:text-[#94A3B8]">
              {formatMode === "short_9x16"
                ? "Context Mode pairs illustrated scenes with word-synced captions. Auto also uses this style for Shorts."
                : "Long-form videos use Context Mode in widescreen with animated diagrams and timed captions."}
            </p>
          </fieldset>

          <fieldset>
            <legend className="mb-1.5 text-sm font-bold text-[#111111] dark:text-[#F8FAFC]">
              Animation Style
            </legend>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {ANIMATION_STYLE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setAnimationStyle(opt.value)}
                  aria-pressed={animationStyle === opt.value}
                  className={`flex min-h-[72px] flex-col items-start justify-center rounded-2xl border px-3 py-2 text-left transition ${
                    animationStyle === opt.value
                      ? "border-[#111111] bg-[#111111] text-white"
                      : "border-black/10 bg-[#FAFAFA] text-[#4B5563]"
                  }`}
                >
                  <span className="text-xs font-extrabold">{opt.label}</span>
                  <span className="text-[10px] font-semibold opacity-75">{opt.description}</span>
                </button>
              ))}
            </div>
          </fieldset>

          {/* Format Mode Toggle (Defaults to Short 9:16) */}
          <fieldset>
            <legend className="mb-1.5 text-sm font-bold text-[#111111] dark:text-[#F8FAFC]">
              Video Format
            </legend>
            <div className="grid grid-cols-2 gap-2">
              {[
                { value: "short_9x16" as const, label: "Short (9:16)", sub: "45–85s Vertical" },
                { value: "long_16x9" as const, label: "Long-Form (16:9)", sub: "5–7m target" },
              ].map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setFormatMode(opt.value);
                    if (opt.value === "long_16x9" && renderMode === "full_3d") {
                      setRenderMode("hybrid");
                    }
                  }}
                  aria-pressed={formatMode === opt.value}
                  className={`flex min-h-[48px] flex-col items-center justify-center rounded-2xl border px-2 py-1.5 text-center transition ${
                    formatMode === opt.value
                      ? "border-[#111111] bg-[#111111] text-white dark:border-[#6366F1] dark:bg-[#6366F1]"
                      : "border-black/10 bg-[#FAFAFA] text-[#4B5563] dark:border-[#1F2937] dark:bg-[#0F172A] dark:text-[#94A3B8]"
                  }`}
                >
                  <span className="text-xs font-extrabold">{opt.label}</span>
                  <span className="text-[10px] font-semibold opacity-75">{opt.sub}</span>
                </button>
              ))}
            </div>
          </fieldset>

          {/* Optional Feature-Flagged Blender 3D Engine */}
          <Blender3DCreatePanel
            formatMode={formatMode}
            renderMode={renderMode}
            blenderStyle={blenderStyle}
            blenderQuality={blenderQuality}
            blenderMax3dSec={blenderMax3dSec}
            onRenderModeChange={setRenderMode}
            onBlenderStyleChange={setBlenderStyle}
            onBlenderQualityChange={setBlenderQuality}
            onBlenderMax3dSecChange={setBlenderMax3dSec}
          />

          {/* Background Music & Optional Video Canvas */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="bgm-preset-select"
                className="mb-1.5 flex items-center gap-1.5 text-sm font-bold text-[#111111] dark:text-[#F8FAFC]"
              >
                <Music className="h-4 w-4 text-[#6366F1]" aria-hidden="true" />
                <span>Background Music</span>
              </label>
              <select
                id="bgm-preset-select"
                name="bgm_preset"
                value={bgmPreset}
                onChange={(e) => setBgmPreset(e.target.value)}
                className="studio-select"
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
                htmlFor="voice-preset-select"
                className="mb-1.5 block text-sm font-bold text-[#111111] dark:text-[#F8FAFC]"
              >
                Narrator Voice
              </label>
              <select
                id="voice-preset-select"
                name="voice_preset"
                value={voicePreset}
                onChange={(e) => setVoicePreset(e.target.value)}
                className="studio-select"
              >
                {VOICE_PRESET_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <fieldset className="sm:col-span-2">
              <legend className="mb-1.5 text-sm font-bold text-[#111111] dark:text-[#F8FAFC]">
                Video Canvas
              </legend>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { value: "light_studio" as const, label: "Light Studio", sub: "Default" },
                  { value: "dark_studio" as const, label: "Dark Studio", sub: "Obsidian" },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setVideoCanvas(opt.value)}
                    aria-pressed={videoCanvas === opt.value}
                    className={`flex min-h-[48px] flex-col items-center justify-center rounded-2xl border px-2 py-1.5 text-center transition ${
                      videoCanvas === opt.value
                        ? "border-[#111111] bg-[#111111] text-white dark:border-[#6366F1] dark:bg-[#6366F1]"
                        : "border-black/10 bg-[#FAFAFA] text-[#4B5563] dark:border-[#1F2937] dark:bg-[#0F172A] dark:text-[#94A3B8]"
                    }`}
                  >
                    <span className="text-xs font-extrabold">{opt.label}</span>
                    <span className="text-[10px] font-semibold opacity-75">{opt.sub}</span>
                  </button>
                ))}
              </div>
            </fieldset>
          </div>

          <label className="block space-y-2 text-sm font-semibold">FetchUp companion article
            <select value={articleMode} onChange={e=>setArticleMode(e.target.value)} className="block w-full rounded-xl border bg-white p-3 text-slate-900">
              <option value="manual">Manual · approve exact revision</option>
              <option value="smart_auto">Smart Auto · {smart?"active":"locked for validation"}</option>
              <option value="draft_only">Draft only · never publish</option>
            </select>
            <span className="block text-xs font-normal">Include a primary documentation or GitHub URL with the topic. {smart?"Smart Auto enabled.":"Manual approval required."}</span>
            {smart&&<button type="button" onClick={disableSmart} className="rounded-xl bg-red-800 text-white px-4 py-3">Disable Smart Auto immediately</button>}
          </label>
          {/* Publish Mode Radio Group (2-5 visible options per forms guide) */}
          <fieldset>
            <legend className="mb-2 text-sm font-bold text-[#111111]">
              Publishing Workflow
            </legend>
            <div className="space-y-2">
              {[
                {
                  value: "review_before_upload" as PublishMode,
                  title: "Review Before Upload (Recommended)",
                  desc: "Watch the 9:16 preview & edit YouTube title/tags on your phone first.",
                },
                {
                  value: "auto_unlisted" as PublishMode,
                  title: "Auto-Upload Unlisted",
                  desc: "Automatically publish as Unlisted on YouTube once QA passes.",
                },
                {
                  value: "auto_public" as PublishMode,
                  title: "Auto-Upload Public",
                  desc: "Publish straight to your YouTube Shorts feed hands-free.",
                },
              ].map((opt) => (
                <label
                  key={opt.value}
                  htmlFor={`pub-${opt.value}`}
                  className={`flex min-h-[52px] cursor-pointer items-start gap-3 rounded-2xl border p-3.5 transition ${
                    publishMode === opt.value
                      ? "border-[#111111] bg-[#FAFAFA]"
                      : "border-black/8 bg-white"
                  }`}
                >
                  <input
                    id={`pub-${opt.value}`}
                    type="radio"
                    name="publish_mode"
                    value={opt.value}
                    checked={publishMode === opt.value}
                    onChange={() => setPublishMode(opt.value)}
                    className="mt-1 h-4 w-4 shrink-0"
                  />
                  <div>
                    <span className="block text-sm font-extrabold text-[#111111]">
                      {opt.title}
                    </span>
                    <span className="block text-xs text-[#6B7280]">{opt.desc}</span>
                  </div>
                </label>
              ))}
            </div>
          </fieldset>

          {/* Accessible Live Feedback */}
          <div role="status" aria-live="polite" className="min-h-[20px]">
            {errorMessage && (
              <p className="rounded-2xl border border-red-200 bg-[#FEE2E2] px-4 py-3 text-sm font-bold text-[#991B1B]">
                <span role="img" aria-label="Error">
                  ⚠️
                </span>{" "}
                {errorMessage}
              </p>
            )}
            {statusMessage && !errorMessage && (
              <p className="rounded-2xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm font-bold text-[#4338CA]">
                {statusMessage}
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex min-h-[56px] w-full items-center justify-center gap-2 rounded-full bg-[#111111] px-6 py-3.5 text-base font-extrabold text-white shadow-xl transition active:scale-[0.98] disabled:opacity-60"
          >
            <Sparkles className="h-5 w-5" aria-hidden="true" />
            <span>{submitting ? "Launching Cloud Pipeline..." : "Generate Viral Reel"}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
