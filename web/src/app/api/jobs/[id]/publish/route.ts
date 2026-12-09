import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const body = (await request.json().catch(() => ({}))) as {
      scheduledPublishAt?: string | null;
      yt_title?: string;
      yt_description?: string;
      yt_tags?: string[];
      yt_pinned_comment?: string;
    };

    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, video_storage_path, storyboard_json, render_style")
      .eq("id", id)
      .single();

    if (fetchErr || !job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }
    if (!job.video_storage_path) {
      return NextResponse.json(
        { error: "Cannot schedule or publish before a video has been rendered." },
        { status: 400 }
      );
    }

    const sbJson = ((job.storyboard_json as Record<string, unknown> | null) || {});
    const prevMeta = ((sbJson.meta as Record<string, unknown> | undefined) || {});
    const nextMeta: Record<string, unknown> = { ...prevMeta };
    const sched = typeof body.scheduledPublishAt === "string" ? body.scheduledPublishAt.trim() : "";
    if (sched) {
      nextMeta.scheduled_publish_at = sched;
    } else {
      delete nextMeta.scheduled_publish_at;
    }

    const updates: Record<string, unknown> = {
      storyboard_json: { ...sbJson, meta: nextMeta },
      status: "uploading",
      progress_percent: 91,
      current_step_log: sched
        ? `Dispatched scheduled YouTube upload (${sched})...`
        : "Dispatched YouTube upload workflow...",
      error_message: null,
    };

    if (typeof body.yt_title === "string") updates.yt_title = body.yt_title.trim().slice(0, 100);
    if (typeof body.yt_description === "string") updates.yt_description = body.yt_description.trim();
    if (Array.isArray(body.yt_tags)) {
      updates.yt_tags = body.yt_tags.map((t) => String(t).trim().replace(/^#/, "")).filter(Boolean);
    }
    if (typeof body.yt_pinned_comment === "string") updates.yt_pinned_comment = body.yt_pinned_comment.trim();

    await sb.from("video_jobs").update(updates).eq("id", id);

    await dispatchGitHubWorkflow("upload_video", id, job.render_style || "auto");

    return NextResponse.json({
      ok: true,
      scheduledPublishAt: sched || null,
      message: sched ? "Scheduled peak-time YouTube upload dispatched." : "YouTube upload dispatched.",
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to dispatch publish." },
      { status: 500 }
    );
  }
}
