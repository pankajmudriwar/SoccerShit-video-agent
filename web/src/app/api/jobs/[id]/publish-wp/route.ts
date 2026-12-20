import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const body = (await request.json().catch(() => ({}))) as {
      approved?: boolean;
      wpStatus?: "draft" | "publish";
    };
    if (body.approved !== true || !["draft", "publish"].includes(body.wpStatus ?? "")) {
      return NextResponse.json({ error: "Explicit FetchUp approval required." }, { status: 400 });
    }
    const wpStatus = body.wpStatus === "publish" ? "publish" : "draft";

    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, render_style")
      .eq("id", id)
      .single();

    if (fetchErr || !job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }

    await sb
      .from("video_jobs")
      .update({
        current_step_log: `Dispatched FetchUp WordPress guide (${wpStatus})...`,
      })
      .eq("id", id);

    const dispatch = await dispatchGitHubWorkflow(
      "publish_wp_guide",
      id,
      job.render_style || "auto",
      { wp_status: wpStatus }
    );

    if (!dispatch.ok) {
      return NextResponse.json({ error: dispatch.message }, { status: dispatch.status || 500 });
    }

    return NextResponse.json({
      ok: true,
      wpStatus,
      message: `FetchUp guide dispatch started (${wpStatus}).`,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to dispatch WordPress publish." },
      { status: 500 }
    );
  }
}
