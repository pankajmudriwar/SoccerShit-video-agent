import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow, type DispatchEventType } from "@/lib/github";
import { getSupabaseAdmin } from "@/lib/supabase";

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as {
      jobId?: string;
      eventType?: DispatchEventType;
      renderStyle?: string;
    };
    const jobId = body?.jobId?.trim();
    const renderStyle = body?.renderStyle?.trim();
    const eventType: DispatchEventType =
      body?.eventType === "upload_video" ? "upload_video" : "render_video";

    if (!jobId) {
      return NextResponse.json({ error: "jobId is required." }, { status: 400 });
    }

    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, status, video_storage_path")
      .eq("id", jobId)
      .single();

    if (fetchErr || !job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }

    if (eventType === "upload_video" && !job.video_storage_path) {
      return NextResponse.json(
        { error: "Cannot upload before a video has been rendered." },
        { status: 400 }
      );
    }

    const activeRenderStates = new Set([
      "queued",
      "scripting",
      "tts",
      "aligning",
      "directing",
      "qa_check",
      "rendering",
      "uploading",
    ]);
    const curStatus = String(job.status || "").toLowerCase();
    if (eventType === "render_video" && activeRenderStates.has(curStatus)) {
      return NextResponse.json(
        { error: `Job is already active in state '${curStatus}'. Halt it first before re-triggering.` },
        { status: 409 }
      );
    }

    const preUpdate =
      eventType === "upload_video"
        ? {
            status: "uploading",
            progress_percent: 91,
            current_step_log: "Dispatched YouTube upload workflow...",
            error_message: null,
          }
        : {
            status: "queued",
            progress_percent: 5,
            current_step_log: "Dispatched GitHub Actions render worker...",
            error_message: null,
          };

    await sb.from("video_jobs").update(preUpdate).eq("id", jobId);

    const dispatch = await dispatchGitHubWorkflow(eventType, jobId, renderStyle);
    if (!dispatch.ok) {
      await sb
        .from("video_jobs")
        .update({
          status: "failed",
          error_message: dispatch.message,
          current_step_log: "Failed to trigger Cloud Worker.",
        })
        .eq("id", jobId);
      return NextResponse.json({ error: dispatch.message }, { status: 502 });
    }

    return NextResponse.json({ ok: true, eventType, jobId, message: dispatch.message });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to trigger workflow" },
      { status: 500 }
    );
  }
}
