import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME, verifySignedToken } from "@/lib/auth";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { isAllowedOrigin } from "@/lib/origin";
import { ACTIVE_NON_TERMINAL_STATUSES } from "@/lib/staleJobReaper";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };

const UUID_RE = /^[a-f0-9-]{36}$/i;
const VALID_STAGES = new Set(["prepare", "render", "render-chunk", "qa", "upload"]);

export async function POST(request: NextRequest, context: RouteContext) {
  if (!isAllowedOrigin(request)) {
    return NextResponse.json({ error: "Origin mismatch." }, { status: 403 });
  }
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  const session = await verifySignedToken(token);
  if (!session) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const { id } = await context.params;
  if (!UUID_RE.test(id)) {
    return NextResponse.json({ error: "Invalid job ID." }, { status: 400 });
  }

  try {
    const body = (await request.json().catch(() => ({}))) as {
      stage?: unknown;
      chunkIndex?: unknown;
      resumeRunId?: unknown;
    };
    const stage = typeof body.stage === "string" ? body.stage.trim().toLowerCase() : "";
    if (!VALID_STAGES.has(stage)) {
      return NextResponse.json(
        { error: "Invalid stage. Use prepare, render, render-chunk, qa, or upload." },
        { status: 400 }
      );
    }

    let chunkIndex: number | undefined;
    if (stage === "render-chunk") {
      const parsed = Number(body.chunkIndex);
      if (!Number.isInteger(parsed) || parsed < 0 || parsed > 64) {
        return NextResponse.json(
          { error: "chunkIndex must be a non-negative integer for render-chunk." },
          { status: 400 }
        );
      }
      chunkIndex = parsed;
    }

    const resumeRunId =
      typeof body.resumeRunId === "string" && /^\d+$/.test(body.resumeRunId.trim())
        ? body.resumeRunId.trim()
        : "";

    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, status, video_storage_path, yt_video_id, storyboard_json, render_style, github_run_id")
      .eq("id", id)
      .maybeSingle();

    if (fetchErr) {
      return NextResponse.json({ error: fetchErr.message }, { status: 500 });
    }
    if (!job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }

    const curStatus = String(job.status || "").trim().toLowerCase();
    if (ACTIVE_NON_TERMINAL_STATUSES.has(curStatus)) {
      return NextResponse.json(
        { error: `Job is currently active (${curStatus}). Halt it before retrying a stage.` },
        { status: 409 }
      );
    }

    if (stage === "upload") {
      if (job.yt_video_id) {
        return NextResponse.json(
          { error: "This job is already uploaded to YouTube." },
          { status: 409 }
        );
      }
      if (!job.video_storage_path) {
        return NextResponse.json(
          { error: "Cannot retry upload before a rendered video exists." },
          { status: 400 }
        );
      }
    }

    const sbJson =
      job.storyboard_json && typeof job.storyboard_json === "object"
        ? (job.storyboard_json as Record<string, unknown>)
        : {};
    const meta =
      sbJson.meta && typeof sbJson.meta === "object"
        ? (sbJson.meta as Record<string, unknown>)
        : {};
    const isLongform = meta.format_mode === "long_16x9";

    const nextStatus = stage === "upload" ? "uploading" : "queued";
    const nextProgress = stage === "upload" ? 91 : 5;
    const stepLog =
      stage === "render-chunk"
        ? `Retrying long-form chunk ${chunkIndex}...`
        : `Retrying stage '${stage}'...`;

    const { error: updateErr } = await sb
      .from("video_jobs")
      .update({
        status: nextStatus,
        progress_percent: nextProgress,
        current_step_log: stepLog,
        error_message: null,
      })
      .eq("id", id);

    if (updateErr) {
      return NextResponse.json({ error: updateErr.message }, { status: 500 });
    }

    let dispatch;
    if (stage === "upload") {
      dispatch = await dispatchGitHubWorkflow("upload_video", id, job.render_style || "auto");
    } else if (isLongform) {
      const extraPayload: Record<string, string> = { from_stage: stage };
      if (chunkIndex !== undefined) extraPayload.chunk_index = String(chunkIndex);
      if (resumeRunId) extraPayload.resume_run_id = resumeRunId;
      else if (typeof job.github_run_id === "number" && job.github_run_id > 0) {
        extraPayload.resume_run_id = String(job.github_run_id);
      }
      dispatch = await dispatchGitHubWorkflow(
        "render_longform",
        id,
        job.render_style || "auto",
        extraPayload
      );
    } else {
      dispatch = await dispatchGitHubWorkflow("render_video", id, job.render_style || "auto");
    }

    if (!dispatch.ok) {
      await sb
        .from("video_jobs")
        .update({
          status: "failed",
          error_message: dispatch.message,
          current_step_log: `Failed to dispatch retry for stage '${stage}'.`,
        })
        .eq("id", id);
      return NextResponse.json({ error: dispatch.message }, { status: 502 });
    }

    return NextResponse.json({
      ok: true,
      stage,
      chunkIndex: chunkIndex ?? null,
      message: dispatch.message,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to retry stage." },
      { status: 500 }
    );
  }
}
