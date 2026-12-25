import type { DispatchEventType, DispatchResult } from "@/lib/github";

/** Progress written when a job row is first inserted and is still waiting to start. */
export const UNDISPATCHED_PROGRESS_MAX = 2;

/** Progress written when this process has claimed the job and is dispatching a worker. */
export const CLAIMED_PROGRESS = 5;

export const STARTABLE_RENDER_STATUSES = [
  "failed",
  "cancelled",
  "awaiting_review",
  "published",
] as const;

export type RenderJobRow = {
  id: string;
  status: string | null;
  progress_percent: number | null;
  current_step_log: string | null;
  video_storage_path: string | null;
  storyboard_json: unknown;
  render_style?: string | null;
};

export type RenderStartOptions = {
  renderStyle?: string;
  bgmPreset?: string;
  videoCanvas?: string;
  voicePreset?: string;
};

export type RenderStartResult =
  | { ok: true; eventType: DispatchEventType; jobId: string; message: string }
  | { ok: false; status: number; error: string };

export type JobDispatchStore = {
  getJob(jobId: string): Promise<RenderJobRow | null>;
  claimRenderStart(
    jobId: string,
    patch: Record<string, unknown>
  ): Promise<RenderJobRow | null>;
  updateJob(jobId: string, patch: Record<string, unknown>): Promise<void>;
};

export type WorkflowDispatcher = (
  eventType: DispatchEventType,
  jobId: string,
  renderStyle?: string
) => Promise<DispatchResult>;

export function normalizeStatus(status: string | null | undefined): string {
  return String(status || "").trim().toLowerCase();
}

export function isUndispatchedQueuedJob(job: {
  status?: string | null;
  progress_percent?: number | null;
}): boolean {
  const status = normalizeStatus(job.status);
  const progress = typeof job.progress_percent === "number" ? job.progress_percent : 0;
  return status === "queued" && progress <= UNDISPATCHED_PROGRESS_MAX;
}

export function canStartRender(job: {
  status?: string | null;
  progress_percent?: number | null;
}): boolean {
  const status = normalizeStatus(job.status);
  if ((STARTABLE_RENDER_STATUSES as readonly string[]).includes(status)) {
    return true;
  }
  return isUndispatchedQueuedJob(job);
}

export function resolveRenderEventType(storyboardJson: unknown): DispatchEventType {
  const prevSb =
    storyboardJson && typeof storyboardJson === "object"
      ? (storyboardJson as Record<string, unknown>)
      : {};
  const prevMeta =
    prevSb.meta && typeof prevSb.meta === "object"
      ? (prevSb.meta as Record<string, unknown>)
      : {};
  return prevMeta.format_mode === "long_16x9" ? "render_longform" : "render_video";
}

export function buildRenderClaimPatch(
  job: RenderJobRow,
  options: RenderStartOptions
): { patch: Record<string, unknown>; renderStyle?: string; eventType: DispatchEventType } {
  let renderStyle = options.renderStyle?.trim() || job.render_style?.trim() || undefined;
  const videoCanvas =
    options.videoCanvas === "dark_studio"
      ? "dark_studio"
      : options.videoCanvas === "light_studio"
        ? "light_studio"
        : undefined;
  if (videoCanvas === "dark_studio" && (!renderStyle || renderStyle === "auto")) {
    renderStyle = "cinematic_flux";
  }

  const prevSb =
    job.storyboard_json && typeof job.storyboard_json === "object"
      ? (job.storyboard_json as Record<string, unknown>)
      : {};
  const prevMeta =
    prevSb.meta && typeof prevSb.meta === "object"
      ? (prevSb.meta as Record<string, unknown>)
      : {};
  const bgmPreset = options.bgmPreset?.trim();
  const voicePreset = options.voicePreset?.trim();
  const nextSb =
    bgmPreset || videoCanvas || voicePreset
      ? {
          ...prevSb,
          meta: {
            ...prevMeta,
            ...(bgmPreset ? { bgm_preset: bgmPreset } : {}),
            ...(videoCanvas ? { video_canvas: videoCanvas } : {}),
            ...(voicePreset ? { voice_preset: voicePreset } : {}),
          },
        }
      : undefined;

  const eventType = resolveRenderEventType(nextSb ?? job.storyboard_json);
  const patch: Record<string, unknown> = {
    status: "queued",
    progress_percent: CLAIMED_PROGRESS,
    current_step_log: "Dispatched GitHub Actions render worker...",
    error_message: null,
    ...(nextSb ? { storyboard_json: nextSb } : {}),
    ...(renderStyle ? { render_style: renderStyle } : {}),
  };

  return { patch, renderStyle, eventType };
}

export async function startRenderJob(
  store: JobDispatchStore,
  dispatch: WorkflowDispatcher,
  jobId: string,
  options: RenderStartOptions = {}
): Promise<RenderStartResult> {
  const job = await store.getJob(jobId);
  if (!job) {
    return { ok: false, status: 404, error: "Job not found." };
  }

  if (!canStartRender(job)) {
    const curStatus = normalizeStatus(job.status) || "unknown";
    return {
      ok: false,
      status: 409,
      error: `Job is already active in state '${curStatus}'. Halt it first before re-triggering.`,
    };
  }

  const { patch, renderStyle, eventType } = buildRenderClaimPatch(job, options);
  const claimed = await store.claimRenderStart(jobId, patch);
  if (!claimed) {
    const latest = (await store.getJob(jobId)) || job;
    const curStatus = normalizeStatus(latest.status) || "unknown";
    return {
      ok: false,
      status: 409,
      error: `Job is already active in state '${curStatus}'. Halt it first before re-triggering.`,
    };
  }

  let dispatchResult: DispatchResult;
  try {
    dispatchResult = await dispatch(eventType, jobId, renderStyle);
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to trigger Cloud Worker.";
    await store.updateJob(jobId, {
      status: "failed",
      error_message: message,
      current_step_log: "Failed to trigger Cloud Worker.",
    });
    return { ok: false, status: 502, error: message };
  }

  if (!dispatchResult.ok) {
    await store.updateJob(jobId, {
      status: "failed",
      error_message: dispatchResult.message,
      current_step_log: "Failed to trigger Cloud Worker.",
    });
    return { ok: false, status: 502, error: dispatchResult.message };
  }

  return {
    ok: true,
    eventType,
    jobId,
    message: dispatchResult.message,
  };
}
