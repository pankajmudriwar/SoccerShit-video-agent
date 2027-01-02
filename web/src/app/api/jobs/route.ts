import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";
import { reapStaleJobs } from "@/lib/staleJobReaper";
import { resolveBlenderJobConfig } from "@/lib/blender3d";
import type { AnimationStyle, PublishMode, RenderStyle, SourceType, VideoJob } from "@/lib/types";
import { normalizeAnimationStyle } from "@/lib/animationStyle";

const ALLOWED_EXTS = new Set([".txt", ".md", ".pdf", ".docx"]);
const VALID_RENDER_STYLES = new Set<RenderStyle>(["auto", "swiss_studio", "cinematic_flux"]);

export async function GET() {
  try {
    const sb = getSupabaseAdmin();
    const { data, error } = await sb
      .from("video_jobs")
      .select("*")
      .order("created_at", { ascending: false })
      .limit(40);

    if (error) {
      return NextResponse.json({ error: error.message }, { status: 500 });
    }
    const jobs = await reapStaleJobs(sb, (data || []) as VideoJob[]);
    return NextResponse.json({ jobs });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to fetch jobs" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const sb = getSupabaseAdmin();
    const contentType = request.headers.get("content-type") || "";

    let sourceType: SourceType = "text";
    let rawText: string | null = null;
    let sourceFilePath: string | null = null;
    let instructions: string | null = null;
    let watermarkText = "";
    let renderStyle: RenderStyle = "auto";
    let articleMode="manual";
    let policy: { enabled?: boolean; validatedAt?: string | null } | null = null;
    try {
      const { data: policyFile, error: policyErr } = await sb.storage
        .from("fetchup-editorial")
        .download("policy/smart.json");
      if (!policyErr && policyFile) {
        const parsed = JSON.parse(await policyFile.text());
        if (parsed && typeof parsed === "object") {
          policy = parsed as { enabled?: boolean; validatedAt?: string | null };
        }
      }
    } catch {
      policy = null;
    }
    const mode=(v:unknown)=>v==="draft_only"||v==="smart_auto"||v==="manual"?v:
      policy?.enabled===true&&policy?.validatedAt?"smart_auto":"manual";
    let publishMode: PublishMode = "review_before_upload";
    let bgmPreset = "auto";
    let videoCanvas: "light_studio" | "dark_studio" = "light_studio";
    let voicePreset = "fenrir_investigative";
    let formatMode: "short_9x16" | "long_16x9" = "short_9x16";
    let targetDurationMin: number | undefined;
    let longformPitch: Record<string, unknown> | undefined;
    let rawRenderMode: unknown;
    let rawBlenderStyle: unknown;
    let rawBlenderQuality: unknown;
    let rawBlenderMax3dSec: unknown;
    let animationStyle: AnimationStyle = "mixed";

    if (contentType.includes("multipart/form-data")) {
      const formData = await request.formData();
      const modeField = String(formData.get("source_type") || "text");
      sourceType = modeField === "file" ? "file" : "text";
      rawText = String(formData.get("raw_text") || "").trim() || null;
      instructions = String(formData.get("instructions") || "").trim() || null;
      watermarkText = String(formData.get("watermark_text") || "").trim();
      bgmPreset = String(formData.get("bgm_preset") || "auto").trim() || "auto";
      voicePreset = String(formData.get("voice_preset") || "fenrir_investigative").trim() || "fenrir_investigative";
      videoCanvas =
        String(formData.get("video_canvas") || "light_studio").trim() === "dark_studio"
          ? "dark_studio"
          : "light_studio";
      formatMode =
        String(formData.get("format_mode") || "short_9x16").trim() === "long_16x9"
          ? "long_16x9"
          : "short_9x16";
      const rawDur = Number(formData.get("target_duration_min"));
      rawRenderMode = formData.get("render_mode");
      rawBlenderStyle = formData.get("blender_style");
      rawBlenderQuality = formData.get("blender_quality");
      rawBlenderMax3dSec = formData.get("blender_max_3d_sec");
      animationStyle = normalizeAnimationStyle(formData.get("animation_style"));
      if (Number.isFinite(rawDur) && rawDur >= 2 && rawDur <= 15) {
        targetDurationMin = Math.round(rawDur);
      }

      const styleRaw = String(formData.get("render_style") || "auto").trim() as RenderStyle;
      if (VALID_RENDER_STYLES.has(styleRaw)) {
        renderStyle = styleRaw;
      }

      articleMode=mode(formData.get("article_mode"));
      const pubRaw = String(formData.get("publish_mode") || "review_before_upload");
      if (pubRaw === "auto_unlisted" || pubRaw === "auto_public") {
        publishMode = pubRaw;
      }

      const fileEntry = formData.get("file");
      if (fileEntry && fileEntry instanceof File && fileEntry.size > 0) {
        const fileName = fileEntry.name || "source.txt";
        const dotIdx = fileName.lastIndexOf(".");
        const ext = dotIdx >= 0 ? fileName.slice(dotIdx).toLowerCase() : "";
        if (!ALLOWED_EXTS.has(ext)) {
          return NextResponse.json(
            { error: "Unsupported file format. Please upload .txt, .md, .pdf, or .docx." },
            { status: 400 }
          );
        }

        sourceType = "file";
        const safeBase = fileName.replace(/[^a-zA-Z0-9._-]/g, "_");
        const storagePath = `uploads/${Date.now()}_${crypto.randomUUID().slice(0, 8)}_${safeBase}`;
        const bytes = new Uint8Array(await fileEntry.arrayBuffer());

        const { error: uploadErr } = await sb.storage
          .from("job-inputs")
          .upload(storagePath, bytes, {
            contentType: fileEntry.type || "application/octet-stream",
            upsert: false,
          });

        if (uploadErr) {
          return NextResponse.json(
            { error: `Storage upload failed: ${uploadErr.message}` },
            { status: 500 }
          );
        }
        sourceFilePath = storagePath;
      }
    } else {
      const body = (await request.json()) as {
        source_type?: SourceType;
        raw_text?: string;
        source_file_path?: string;
        instructions?: string;
        watermark_text?: string;
        render_style?: RenderStyle;
        article_mode?:string;
        publish_mode?: PublishMode;
        bgm_preset?: string;
        video_canvas?: string;
        voice_preset?: string;
        format_mode?: string;
        target_duration_min?: number;
        longform_pitch?: Record<string, unknown>;
        render_mode?: unknown;
        blender_style?: unknown;
        blender_quality?: unknown;
        blender_max_3d_sec?: unknown;
        animation_style?: unknown;
      };
      sourceType = body.source_type === "file" ? "file" : "text";
      rawText = body.raw_text?.trim() || null;
      sourceFilePath = body.source_file_path?.trim() || null;
      instructions = body.instructions?.trim() || null;
      watermarkText = body.watermark_text?.trim() || "";
      bgmPreset = body.bgm_preset?.trim() || "auto";
      voicePreset = body.voice_preset?.trim() || "fenrir_investigative";
      videoCanvas = body.video_canvas === "dark_studio" ? "dark_studio" : "light_studio";
      formatMode = body.format_mode === "long_16x9" ? "long_16x9" : "short_9x16";
      if (typeof body.target_duration_min === "number" && body.target_duration_min >= 2 && body.target_duration_min <= 15) {
        targetDurationMin = Math.round(body.target_duration_min);
      }
      rawRenderMode = body.render_mode;
      rawBlenderStyle = body.blender_style;
      rawBlenderQuality = body.blender_quality;
      rawBlenderMax3dSec = body.blender_max_3d_sec;
      animationStyle = normalizeAnimationStyle(body.animation_style);
      if (body.longform_pitch && typeof body.longform_pitch === "object") {
        longformPitch = body.longform_pitch;
      }
      if (body.render_style && VALID_RENDER_STYLES.has(body.render_style)) {
        renderStyle = body.render_style;
      }
      articleMode=mode(body.article_mode);
      if (body.publish_mode === "auto_unlisted" || body.publish_mode === "auto_public") {
        publishMode = body.publish_mode;
      }
    }

    if (sourceType === "text" && !rawText) {
      return NextResponse.json({ error: "Please enter script notes or ideas." }, { status: 400 });
    }
    if (sourceType === "file" && !sourceFilePath) {
      return NextResponse.json({ error: "Please attach a source file." }, { status: 400 });
    }

    if (videoCanvas === "dark_studio" && renderStyle === "auto") {
      renderStyle = "cinematic_flux";
    }

    const blenderResolved = resolveBlenderJobConfig({
      render_mode: rawRenderMode,
      blender_style: rawBlenderStyle,
      blender_quality: rawBlenderQuality,
      blender_max_3d_sec: rawBlenderMax3dSec,
      format_mode: formatMode,
    });
    if (!blenderResolved.ok) {
      return NextResponse.json({ error: blenderResolved.error }, { status: blenderResolved.status });
    }

    const basePayload = {
      source_type: sourceType,
      raw_text: rawText,
      source_file_path: sourceFilePath,
      instructions,
      watermark_text: watermarkText,
      publish_mode: publishMode,
      status: "queued" as const,
      progress_percent: 2,
      current_step_log: "Queued cleanly. Waiting for Cloud Worker trigger...",
      storyboard_json: {
        meta: {
          article_mode:articleMode,
          bgm_preset: bgmPreset,
          video_canvas: videoCanvas,
          voice_preset: voicePreset,
          format_mode: formatMode,
          animation_style: animationStyle,
          render_mode: blenderResolved.config.render_mode,
          blender_style: blenderResolved.config.blender_style,
          blender_quality: blenderResolved.config.blender_quality,
          blender_max_3d_sec: blenderResolved.config.blender_max_3d_sec,
          ...(formatMode === "long_16x9"
            ? {
                target_duration_min: Math.min(7, Math.max(5, targetDurationMin || 6)),
                ...(longformPitch ? { longform_pitch: longformPitch } : {}),
              }
            : {}),
        },
      },
    };

    let { data: job, error: insertErr } = await sb
      .from("video_jobs")
      .insert({ ...basePayload, render_style: renderStyle })
      .select("*")
      .single();

    if (
      insertErr &&
      (insertErr.message?.includes("render_style") ||
        insertErr.message?.includes("PGRST204") ||
        insertErr.code === "42703")
    ) {
      const retryRes = await sb
        .from("video_jobs")
        .insert(basePayload)
        .select("*")
        .single();
      job = retryRes.data;
      insertErr = retryRes.error;
    }

    if (insertErr || !job) {
      return NextResponse.json(
        { error: insertErr?.message || "Failed to insert video job." },
        { status: 500 }
      );
    }

    return NextResponse.json({ job }, { status: 201 });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to create job" },
      { status: 500 }
    );
  }
}
