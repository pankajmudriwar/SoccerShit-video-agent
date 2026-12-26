import type { VideoJob } from "@/lib/types";

export const STALE_JOB_MAX_AGE_MS = 45 * 60 * 1000;
export const STALE_JOB_MESSAGE =
  "Render timed out or terminated unexpectedly — check GitHub Actions run and retry";

export const ACTIVE_NON_TERMINAL_STATUSES = new Set<string>([
  "queued",
  "processing",
  "scripting",
  "audio",
  "syncing",
  "directing",
  "rendering",
  "qa_check",
  "strategizing",
  "uploading",
]);

interface SupabaseLike {
  from: (table: string) => {
    update: (values: Record<string, unknown>) => {
      eq: (col: string, val: unknown) => {
        eq: (col2: string, val2: unknown) => {
          select: (cols: string) => {
            maybeSingle: () => PromiseLike<{ data: VideoJob | null; error: { message?: string } | null }>;
          };
        };
      };
    };
  };
}

export interface ReaperOptions {
  nowMs?: number;
  maxAgeMs?: number;
  isRunActive?: (job: VideoJob) => Promise<boolean | null>;
}

export function isJobStale(
  job: Pick<VideoJob, "status" | "updated_at" | "created_at">,
  nowMs: number = Date.now(),
  maxAgeMs: number = STALE_JOB_MAX_AGE_MS
): boolean {
  const status = String(job.status || "").trim().toLowerCase();
  if (!ACTIVE_NON_TERMINAL_STATUSES.has(status)) {
    return false;
  }
  const stamp = job.updated_at || job.created_at;
  if (!stamp) return false;
  const parsed = Date.parse(stamp);
  if (!Number.isFinite(parsed)) return false;
  return nowMs - parsed > maxAgeMs;
}

export function buildGitHubRunUrl(runId: number | null | undefined): string {
  if (typeof runId !== "number" || !Number.isFinite(runId) || runId <= 0) {
    return "";
  }
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  if (!owner || !repo) return "";
  return `https://github.com/${owner}/${repo}/actions/runs/${runId}`;
}

export async function checkGitHubRunActive(
  job: Pick<VideoJob, "github_run_id">,
  fetchImpl: typeof fetch = fetch
): Promise<boolean | null> {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const pat = process.env.GITHUB_PAT;
  if (!owner || !repo || !pat) {
    return null;
  }

  const headers = {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${pat}`,
    "X-GitHub-Api-Version": "2022-11-28",
  };

  try {
    if (typeof job.github_run_id === "number" && job.github_run_id > 0) {
      const endpoint = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/runs/${encodeURIComponent(String(job.github_run_id))}`;
      const res = await fetchImpl(endpoint, { headers, cache: "no-store" });
      if (res.status === 404) return false;
      if (!res.ok) return null;
      const run = (await res.json()) as { status?: string };
      return run.status === "in_progress" || run.status === "queued";
    }

    // No github_run_id recorded: inspect both render workflows and fail-safe if any active run exists.
    for (const wf of ["render-job.yml", "render-longform.yml"]) {
      const endpoint = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${wf}/runs?per_page=10`;
      const res = await fetchImpl(endpoint, { headers, cache: "no-store" });
      if (!res.ok) return null;
      const data = (await res.json()) as { workflow_runs?: Array<{ status?: string }> };
      if ((data.workflow_runs || []).some((r) => r.status === "in_progress" || r.status === "queued")) {
        return true;
      }
    }
    return false;
  } catch {
    return null;
  }
}

export async function reapStaleJob(
  sb: SupabaseLike,
  job: VideoJob,
  opts: ReaperOptions = {}
): Promise<VideoJob> {
  const nowMs = opts.nowMs ?? Date.now();
  const maxAgeMs = opts.maxAgeMs ?? STALE_JOB_MAX_AGE_MS;
  if (!isJobStale(job, nowMs, maxAgeMs)) {
    return job;
  }

  const checker = opts.isRunActive ?? ((j: VideoJob) => checkGitHubRunActive(j));
  const active = await checker(job);
  // Fail safe: if a run is actively running/queued OR GitHub status cannot be verified, leave the row untouched.
  if (active === true || active === null) {
    return job;
  }

  const runUrl = buildGitHubRunUrl(job.github_run_id);
  const message = runUrl ? `${STALE_JOB_MESSAGE} | Run: ${runUrl}` : STALE_JOB_MESSAGE;

  try {
    const { data, error } = await sb
      .from("video_jobs")
      .update({
        status: "failed",
        error_message: message,
        current_step_log: message,
      })
      .eq("id", job.id)
      .eq("status", job.status)
      .select("*")
      .maybeSingle();

    if (!error && data) {
      return data;
    }
  } catch {
    // Non-fatal on read; return original row if DB update fails.
  }

  return job;
}

export async function reapStaleJobs(
  sb: SupabaseLike,
  jobs: VideoJob[],
  opts: ReaperOptions = {}
): Promise<VideoJob[]> {
  if (jobs.length === 0) return jobs;
  const nowMs = opts.nowMs ?? Date.now();
  const maxAgeMs = opts.maxAgeMs ?? STALE_JOB_MAX_AGE_MS;
  const hasStale = jobs.some((j) => isJobStale(j, nowMs, maxAgeMs));
  if (!hasStale) return jobs;

  return Promise.all(jobs.map((job) => reapStaleJob(sb, job, { ...opts, nowMs, maxAgeMs })));
}
