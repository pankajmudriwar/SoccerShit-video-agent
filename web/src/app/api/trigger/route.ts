import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow, type DispatchEventType } from "@/lib/github";
import { startRenderJob } from "@/lib/jobDispatch";
import { createSupabaseJobStore } from "@/lib/jobDispatchStore";
import { ACTIVE_NON_TERMINAL_STATUSES } from "@/lib/staleJobReaper";
import { getSupabaseAdmin } from "@/lib/supabase";

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json()) as {
      jobId?: string;
      eventType?: DispatchEventType;
      renderStyle?: string;
      bgmPreset?: string;
      videoCanvas?: string;
      voicePreset?: string;
    };
    const jobId = body?.jobId?.trim();
    const renderStyle = body?.renderStyle?.trim();
    const bgmPreset = body?.bgmPreset?.trim();
    const voicePreset = body?.voicePreset?.trim();
    const videoCanvas = body?.videoCanvas === "dark_studio" ? "dark_studio" : body?.videoCanvas === "light_studio" ? "light_studio" : undefined;
    const eventType: DispatchEventType =
      body?.eventType === "upload_video"
        ? "upload_video"
        : body?.eventType === "render_longform"
          ? "render_longform"
          : "render_video";

    if (!jobId) {
      return NextResponse.json({ error: "jobId is required." }, { status: 400 });
    }

    const sb = getSupabaseAdmin();

    if (eventType === "upload_video") {
      const { data: job, error: fetchErr } = await sb
        .from("video_jobs")
        .select("id, status, yt_video_id, video_storage_path, storyboard_json")
        .eq("id", jobId)
        .single();

      if (fetchErr || !job) {
        return NextResponse.json({ error: "Job not found." }, { status: 404 });
      }

      const curStatus = String(job.status || "").trim().toLowerCase();
      if (ACTIVE_NON_TERMINAL_STATUSES.has(curStatus)) {
        return NextResponse.json(
          { error: `Job is already active in state '${curStatus}'.` },
          { status: 409 }
        );
      }

      if (job.yt_video_id) {
        return NextResponse.json(
          { error: "This job has already been uploaded to YouTube." },
          { status: 409 }
        );
      }

      if (!job.video_storage_path) {
        return NextResponse.json(
          { error: "Cannot upload before a video has been rendered." },
          { status: 400 }
        );
      }

      const { error: updateErr } = await sb.from("video_jobs").update({
        status: "uploading",
        progress_percent: 91,
        current_step_log: "Dispatched YouTube upload workflow...",
        error_message: null,
      }).eq("id", jobId);

      if (updateErr) {
        return NextResponse.json({ error: updateErr.message }, { status: 500 });
      }

      const dispatch = await dispatchGitHubWorkflow("upload_video", jobId, renderStyle);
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
    }

    const started = await startRenderJob(createSupabaseJobStore(sb), dispatchGitHubWorkflow, jobId, {
      renderStyle,
      bgmPreset,
      videoCanvas,
      voicePreset,
    });

    if (!started.ok) {
      return NextResponse.json({ error: started.error }, { status: started.status });
    }

    return NextResponse.json({
      ok: true,
      eventType: started.eventType,
      jobId: started.jobId,
      message: started.message,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to trigger workflow" },
      { status: 500 }
    );
  }
}
