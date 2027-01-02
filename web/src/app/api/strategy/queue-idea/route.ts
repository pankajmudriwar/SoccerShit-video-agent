import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { startRenderJob } from "@/lib/jobDispatch";
import { createSupabaseJobStore } from "@/lib/jobDispatchStore";
import type { RenderStyle } from "@/lib/types";
import { normalizeAnimationStyle } from "@/lib/animationStyle";

function isMissingRenderStyleColumn(err: { code?: string; message?: string } | null): boolean {
  if (!err) return false;
  const code = err.code ?? "";
  const msg = (err.message ?? "").toLowerCase();
  return code === "PGRST204" || code === "42703" || msg.includes("render_style");
}

export async function POST(req: NextRequest) {
  try {
    const body = (await req.json()) as {
      ideaId?: string;
      selectedHook?: string;
      voice_preset?: string;
      bgm_preset?: string;
      video_canvas?: string;
      canvas_mode?: string;
      animation_style?: unknown;
    };

    const ideaId = body.ideaId?.trim();
    if (!ideaId) {
      return NextResponse.json({ error: "ideaId is required" }, { status: 400 });
    }

    const sb = getSupabaseAdmin();
    const { data: idea, error: ideaErr } = await sb
      .from("yt_content_ideas")
      .select("*")
      .eq("id", ideaId)
      .maybeSingle();

    if (ideaErr) {
      return NextResponse.json({ error: ideaErr.message }, { status: 500 });
    }
    if (!idea) {
      return NextResponse.json({ error: "Content idea not found" }, { status: 404 });
    }

    const chosenHook =
      body.selectedHook?.trim() ||
      (Array.isArray(idea.hook_options) && idea.hook_options.length > 0
        ? String(idea.hook_options[0])
        : "");

    const voicePreset = body.voice_preset?.trim() || "fenrir_investigative";
    const bgmPreset = body.bgm_preset?.trim() || "auto";
    const rawCanvas = (body.video_canvas ?? body.canvas_mode ?? "light_studio").trim();
    const videoCanvas = rawCanvas === "dark_studio" ? "dark_studio" : "light_studio";

    let recommendedStyle: RenderStyle =
      idea.recommended_style === "swiss_studio" ||
      idea.recommended_style === "cinematic_flux" ||
      idea.recommended_style === "auto"
        ? idea.recommended_style
        : "auto";
    if (videoCanvas === "dark_studio" && recommendedStyle === "auto") {
      recommendedStyle = "cinematic_flux";
    }

    const rawText = [
      `Topic: ${idea.topic_title}`,
      chosenHook ? `Opening Hook: ${chosenHook}` : "",
      `Angle: ${idea.angle_brief}`,
      idea.why_now ? `Why Now: ${idea.why_now}` : "",
      Array.isArray(idea.source_urls) && idea.source_urls.length > 0
        ? `Reference URLs: ${idea.source_urls.join(", ")}`
        : "",
    ]
      .filter(Boolean)
      .join("\n\n");

    const instructions = chosenHook
      ? `Open immediately with this exact hook: "${chosenHook}". Keep pacing punchy for 9:16 YouTube Shorts.`
      : "Keep pacing punchy for 9:16 YouTube Shorts with strong 3-second retention hook.";

    const basePayload = {
      source_type: "text",
      raw_text: rawText,
      instructions,
      watermark_text: "",
      publish_mode: "review_before_upload",
      status: "queued",
      progress_percent: 2,
      storyboard_json: {
        meta: {
          voice_preset: voicePreset,
          bgm_preset: bgmPreset,
          video_canvas: videoCanvas,
          animation_style: normalizeAnimationStyle(body.animation_style),
        },
      },
    };

    let insertRes = await sb
      .from("video_jobs")
      .insert({ ...basePayload, render_style: recommendedStyle })
      .select("*")
      .single();

    if (insertRes.error && isMissingRenderStyleColumn(insertRes.error)) {
      insertRes = await sb.from("video_jobs").insert(basePayload).select("*").single();
    }

    if (insertRes.error || !insertRes.data) {
      return NextResponse.json(
        { error: insertRes.error?.message ?? "Failed to create video job" },
        { status: 500 }
      );
    }

    const job = insertRes.data;
    const started = await startRenderJob(
      createSupabaseJobStore(sb),
      dispatchGitHubWorkflow,
      job.id,
      { renderStyle: recommendedStyle }
    );

    await sb
      .from("yt_content_ideas")
      .update({
        status: "queued",
        video_job_id: job.id,
      })
      .eq("id", idea.id);

    if (!started.ok) {
      return NextResponse.json(
        { error: started.error, job },
        { status: started.status }
      );
    }

    return NextResponse.json({
      ok: true,
      job,
      dispatch: { ok: true, message: started.message },
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to queue content idea" },
      { status: 500 }
    );
  }
}
