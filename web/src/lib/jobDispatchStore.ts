import type { SupabaseClient } from "@supabase/supabase-js";
import {
  STARTABLE_RENDER_STATUSES,
  UNDISPATCHED_PROGRESS_MAX,
  type JobDispatchStore,
  type RenderJobRow,
} from "@/lib/jobDispatch";

const JOB_SELECT =
  "id, status, progress_percent, current_step_log, video_storage_path, storyboard_json, render_style";

export function createSupabaseJobStore(sb: SupabaseClient): JobDispatchStore {
  return {
    async getJob(jobId: string): Promise<RenderJobRow | null> {
      const { data, error } = await sb
        .from("video_jobs")
        .select(JOB_SELECT)
        .eq("id", jobId)
        .maybeSingle();
      if (error) {
        throw new Error(error.message);
      }
      return (data as RenderJobRow | null) ?? null;
    },

    async claimRenderStart(
      jobId: string,
      patch: Record<string, unknown>
    ): Promise<RenderJobRow | null> {
      const queuedClaim = await sb
        .from("video_jobs")
        .update(patch)
        .eq("id", jobId)
        .eq("status", "queued")
        .lte("progress_percent", UNDISPATCHED_PROGRESS_MAX)
        .select(JOB_SELECT)
        .maybeSingle();
      if (queuedClaim.error) {
        throw new Error(queuedClaim.error.message);
      }
      if (queuedClaim.data) {
        return queuedClaim.data as RenderJobRow;
      }

      const retryClaim = await sb
        .from("video_jobs")
        .update(patch)
        .eq("id", jobId)
        .in("status", [...STARTABLE_RENDER_STATUSES])
        .select(JOB_SELECT)
        .maybeSingle();
      if (retryClaim.error) {
        throw new Error(retryClaim.error.message);
      }
      return (retryClaim.data as RenderJobRow | null) ?? null;
    },

    async updateJob(jobId: string, patch: Record<string, unknown>): Promise<void> {
      const { error } = await sb.from("video_jobs").update(patch).eq("id", jobId);
      if (error) {
        throw new Error(error.message);
      }
    },
  };
}
