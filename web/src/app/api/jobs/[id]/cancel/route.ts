import { NextRequest, NextResponse } from "next/server";
import { isAllowedOrigin } from "@/lib/origin";
import { getSupabaseAdmin } from "@/lib/supabase";
import { cancelWorkflowRun, findActiveRenderRunId } from "@/lib/github";

type RouteContext = { params: Promise<{ id: string }> };

const TERMINAL_STATUSES = new Set(["published", "failed", "cancelled"]);

function isMissingCancelColumns(err: { code?: string; message?: string } | null): boolean {
  if (!err) return false;
  const code = err.code ?? "";
  const msg = (err.message ?? "").toLowerCase();
  return code === "PGRST204" || code === "42703" || msg.includes("cancelled_at");
}

export async function POST(request: NextRequest, context: RouteContext) {
  try {
    if (!isAllowedOrigin(request)) {
      return NextResponse.json({ error: "Origin mismatch." }, { status: 403 });
    }
    const { id } = await context.params;
    const sb = getSupabaseAdmin();

    const { data: existing, error: fetchErr } = await sb
      .from("video_jobs")
      .select("*")
      .eq("id", id)
      .maybeSingle();

    if (fetchErr) {
      return NextResponse.json({ error: fetchErr.message }, { status: 500 });
    }
    if (!existing) {
      return NextResponse.json({ error: "Job not found" }, { status: 404 });
    }

    const curStatus = String(existing.status || "").trim().toLowerCase();
    if (TERMINAL_STATUSES.has(curStatus)) {
      return NextResponse.json(
        { error: `Job is already in terminal state '${curStatus}' and cannot be cancelled.`, job: existing },
        { status: 409 }
      );
    }

    const baseUpdate = {
      status: "cancelled",
      error_message: "Halted by user",
      current_step_log: "Render halted by user.",
    };

    let updateRes = await sb
      .from("video_jobs")
      .update({
        ...baseUpdate,
        cancelled_at: new Date().toISOString(),
      })
      .eq("id", id)
      .eq("status", existing.status)
      .select("*")
      .maybeSingle();

    if (updateRes.error && isMissingCancelColumns(updateRes.error)) {
      updateRes = await sb
        .from("video_jobs")
        .update(baseUpdate)
        .eq("id", id)
        .eq("status", existing.status)
        .select("*")
        .maybeSingle();
    }

    if (updateRes.error) {
      return NextResponse.json(
        { error: updateRes.error.message ?? "Failed to cancel job" },
        { status: 500 }
      );
    }
    if (!updateRes.data) {
      return NextResponse.json(
        { error: "Job state changed concurrently; refresh and check its status." },
        { status: 409 }
      );
    }

    let runId: number | null =
      typeof existing.github_run_id === "number" && existing.github_run_id > 0
        ? existing.github_run_id
        : null;

    if (!runId) {
      runId = await findActiveRenderRunId();
    }

    let githubCancelled = false;
    let githubMessage = "No active GitHub Actions run ID recorded.";
    if (runId) {
      const ghRes = await cancelWorkflowRun(runId);
      githubCancelled = ghRes.cancelled;
      githubMessage = ghRes.message;
    }

    return NextResponse.json({
      ok: true,
      job: updateRes.data,
      githubCancelled,
      githubMessage,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to cancel job" },
      { status: 500 }
    );
  }
}
