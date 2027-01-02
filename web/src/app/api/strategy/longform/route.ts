import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { startRenderJob } from "@/lib/jobDispatch";
import { createSupabaseJobStore } from "@/lib/jobDispatchStore";
import type { LongformPitch } from "@/lib/types";
import { normalizeAnimationStyle } from "@/lib/animationStyle";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const sb = getSupabaseAdmin();
    const { data: runRow } = await sb
      .from("yt_strategy_runs")
      .select("id, created_at, raw_brief")
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle();

    const brief = (runRow?.raw_brief as Record<string, unknown> | null) || {};
    const scout = (brief.longform_scout as Record<string, unknown> | undefined) || null;
    return NextResponse.json({
      scoutedAt: scout?.scouted_at ?? null,
      modelUsed: scout?.model_used ?? null,
      signalsCount: scout?.signals_count ?? null,
      pitches: Array.isArray(scout?.pitches) ? (scout?.pitches as LongformPitch[]) : [],
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load long-form pitches" },
      { status: 500 }
    );
  }
}

export async function POST(req: NextRequest) {
  try {
    const body = (await req.json()) as {
      action?: "scout" | "queue";
      topicHint?: string;
      pitch?: LongformPitch;
      voice_preset?: string;
      bgm_preset?: string;
      video_canvas?: string;
      animation_style?: unknown;
    };

    if (body.action === "scout") {
      const dispatch = await dispatchGitHubWorkflow("scout_longform_trends", "scout", undefined, {
        ...(body.topicHint?.trim() ? { topic_hint: body.topicHint.trim() } : {}),
      });
      if (!dispatch.ok) {
        return NextResponse.json({ error: dispatch.message }, { status: dispatch.status || 500 });
      }
      return NextResponse.json({ ok: true, dispatch });
    }

    const pitch = body.pitch;
    if (!pitch || !pitch.title) {
      return NextResponse.json({ error: "pitch object is required" }, { status: 400 });
    }

    const voicePreset = body.voice_preset?.trim() || "fenrir_investigative";
    const bgmPreset = body.bgm_preset?.trim() || "auto";
    const videoCanvas = body.video_canvas === "dark_studio" ? "dark_studio" : "light_studio";

    const minutes = Math.min(7, Math.max(5, pitch.target_duration_min || 6));
    const rawText = [
      `Long-Form Title: ${pitch.title}`,
      `Format: ${pitch.format_type} (${minutes} min)`,
      `Paradox Hook: ${pitch.paradox_hook || pitch.hook_paradox || ""}`,
      `Open Loop Payoff: ${pitch.open_loop_question || pitch.open_loop_payoff || ""}`,
      `Chapter Outline:\n${(pitch.act_outline || pitch.chapter_outline || []).map((c, i) => `${i + 1}. ${c}`).join("\n")}`,
      Array.isArray(pitch.source_urls) && pitch.source_urls.length > 0
        ? `Reference URLs: ${pitch.source_urls.join(", ")}`
        : "",
    ]
      .filter(Boolean)
      .join("\n\n");

    const sb = getSupabaseAdmin();
    const { data: job, error: insertErr } = await sb
      .from("video_jobs")
      .insert({
        source_type: "text",
        raw_text: rawText,
        instructions: `Generate a ${minutes}-minute 16:9 widescreen deep-dive video following the chapter outline.`,
        watermark_text: "",
        publish_mode: "review_before_upload",
        render_style: "swiss_studio",
        status: "queued",
        progress_percent: 2,
        current_step_log: "Queued 16:9 Long-Form render. Dispatching worker...",
        storyboard_json: {
          meta: {
            format_mode: "long_16x9",
            animation_style: normalizeAnimationStyle(body.animation_style),
            voice_preset: voicePreset,
            bgm_preset: bgmPreset,
            video_canvas: videoCanvas,
            target_duration_min: minutes,
            longform_pitch: { ...pitch, target_duration_min: minutes },
          },
        },
      })
      .select("*")
      .single();

    if (insertErr || !job) {
      return NextResponse.json(
        { error: insertErr?.message ?? "Failed to create long-form video job" },
        { status: 500 }
      );
    }

    const started = await startRenderJob(
      createSupabaseJobStore(sb),
      dispatchGitHubWorkflow,
      job.id,
      { renderStyle: "swiss_studio" }
    );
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
      { error: err instanceof Error ? err.message : "Long-form strategy action failed" },
      { status: 500 }
    );
  }
}
