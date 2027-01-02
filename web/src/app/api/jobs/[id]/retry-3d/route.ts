import { NextRequest, NextResponse } from "next/server";
import {
  SAFE_SHOT_ID_RE,
  extractBlenderMeta,
  isBlender3DEnabled,
} from "@/lib/blender3d";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { resolveRenderEventType } from "@/lib/jobDispatch";
import { isAllowedOrigin } from "@/lib/origin";
import { ACTIVE_NON_TERMINAL_STATUSES } from "@/lib/staleJobReaper";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: RouteContext) {
  try {
    if (!isAllowedOrigin(request)) {
      return NextResponse.json({ error: "Origin mismatch." }, { status: 403 });
    }
    if (!isBlender3DEnabled()) {
      return NextResponse.json(
        { error: "Blender 3D engine is currently disabled (BLENDER3D_ENABLED !== \"true\")." },
        { status: 403 }
      );
    }

    const { id } = await context.params;
    const rawBody = (await request.json().catch(() => ({}))) as { shot_id?: unknown };
    const requestedShotId =
      typeof rawBody?.shot_id === "string" ? rawBody.shot_id.trim() : "";

    if (requestedShotId && !SAFE_SHOT_ID_RE.test(requestedShotId)) {
      return NextResponse.json(
        { error: "Invalid shot_id format." },
        { status: 400 }
      );
    }

    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("*")
      .eq("id", id)
      .maybeSingle();

    if (fetchErr) {
      return NextResponse.json({ error: fetchErr.message }, { status: 500 });
    }
    if (!job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }

    if (ACTIVE_NON_TERMINAL_STATUSES.has(String(job.status || "").trim().toLowerCase())) {
      return NextResponse.json(
        { error: `Job is currently active (${job.status}). Wait or halt before retrying a 3D scene.` },
        { status: 409 }
      );
    }

    const existingStoryboard =
      job.storyboard_json && typeof job.storyboard_json === "object"
        ? (job.storyboard_json as Record<string, unknown>)
        : {};
    const existingMeta =
      existingStoryboard.meta && typeof existingStoryboard.meta === "object"
        ? (existingStoryboard.meta as Record<string, unknown>)
        : {};

    const extracted = extractBlenderMeta(existingStoryboard);
    const fallbackShot = extracted.shots.find(
      (shot) => shot.status === "failed" || shot.fallback_used
    );
    const targetShotId = requestedShotId || fallbackShot?.shot_id || "";

    if (!targetShotId) {
      return NextResponse.json(
        { error: "No failed 3D scene found to retry. Specify a valid shot_id." },
        { status: 400 }
      );
    }

    const nextStoryboard: Record<string, unknown> = {
      ...existingStoryboard,
      meta: {
        ...existingMeta,
        // Preserve existing blender3d_shots (including cached shots) verbatim.
        retry_3d_shot_id: targetShotId,
        retry_3d_requested_at: new Date().toISOString(),
      },
    };

    const { data: updated, error: updateErr } = await sb
      .from("video_jobs")
      .update({
        status: "queued",
        progress_percent: 5,
        error_message: null,
        storyboard_json: nextStoryboard,
        current_step_log: `Dispatched retry for 3D scene "${targetShotId}" (preserving cached shots)...`,
      })
      .eq("id", id)
      .select("*")
      .single();

    if (updateErr || !updated) {
      return NextResponse.json(
        { error: updateErr?.message || "Failed to queue 3D scene retry." },
        { status: 500 }
      );
    }

    const eventType = resolveRenderEventType(nextStoryboard);
    const dispatch = await dispatchGitHubWorkflow(
      eventType,
      id,
      String(job.render_style || "auto"),
      eventType === "render_longform" ? { from_stage: "prepare" } : undefined
    );
    if (!dispatch.ok) {
      const { data: reverted } = await sb
        .from("video_jobs")
        .update({
          status: "failed",
          error_message: dispatch.message,
          current_step_log: `Failed to dispatch 3D retry for "${targetShotId}".`,
        })
        .eq("id", id)
        .select("*")
        .maybeSingle();
      return NextResponse.json(
        { error: dispatch.message, job: reverted || updated },
        { status: 502 }
      );
    }

    return NextResponse.json({
      ok: true,
      retry_3d_shot_id: targetShotId,
      eventType,
      job: updated,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to retry 3D scene." },
      { status: 500 }
    );
  }
}
