export type DispatchEventType =
  | "render_video"
  | "upload_video"
  | "publish_wp_guide"
  | "render_longform"
  | "scout_longform_trends";

export interface DispatchResult {
  ok: boolean;
  status: number;
  message: string;
}

export async function dispatchGitHubWorkflow(
  eventType: DispatchEventType,
  jobId: string,
  renderStyle?: string,
  extraPayload?: Record<string, string>
): Promise<DispatchResult> {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const pat = process.env.GITHUB_PAT;

  if (!owner || !repo || !pat) {
    return {
      ok: false,
      status: 500,
      message: "Missing GITHUB_OWNER, GITHUB_REPO, or GITHUB_PAT server configuration.",
    };
  }

  const endpoint = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/dispatches`;

  const res = await fetch(endpoint, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${pat}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      event_type: eventType,
      client_payload: {
        job_id: jobId,
        ...(renderStyle ? { render_style: renderStyle } : {}),
        ...(extraPayload || {}),
      },
    }),
  });

  if (res.status === 204 || res.ok) {
    return {
      ok: true,
      status: res.status,
      message: `Dispatched ${eventType} to ${owner}/${repo}`,
    };
  }

  const errText = await res.text();
  return {
    ok: false,
    status: res.status,
    message: `GitHub dispatch failed (${res.status}): ${errText.slice(0, 300)}`,
  };
}

export async function dispatchWorkflowFile(
  workflowFile: string,
  ref = "main",
  inputs?: Record<string, string>
): Promise<DispatchResult> {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const pat = process.env.GITHUB_PAT;

  if (!owner || !repo || !pat) {
    return {
      ok: false,
      status: 500,
      message: "Missing GITHUB_OWNER, GITHUB_REPO, or GITHUB_PAT server configuration.",
    };
  }

  const endpoint = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${encodeURIComponent(workflowFile)}/dispatches`;

  const res = await fetch(endpoint, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${pat}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(inputs ? { ref, inputs } : { ref }),
  });

  if (res.status === 204 || res.ok) {
    return {
      ok: true,
      status: res.status,
      message: `Triggered ${workflowFile} on ${owner}/${repo} (${ref})`,
    };
  }

  const errText = await res.text();
  return {
    ok: false,
    status: res.status,
    message: `Workflow dispatch failed (${res.status}): ${errText.slice(0, 300)}`,
  };
}

export interface CancelRunResult {
  cancelled: boolean;
  status: number;
  message: string;
}

export async function cancelWorkflowRun(runId: number): Promise<CancelRunResult> {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const pat = process.env.GITHUB_PAT;

  if (!owner || !repo || !pat) {
    return {
      cancelled: false,
      status: 500,
      message: "Missing GITHUB_OWNER, GITHUB_REPO, or GITHUB_PAT server configuration.",
    };
  }

  const headers = {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${pat}`,
    "X-GitHub-Api-Version": "2022-11-28",
  };

  const base = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/runs/${encodeURIComponent(String(runId))}`;

  const res = await fetch(`${base}/cancel`, { method: "POST", headers });
  if (res.status === 202 || res.ok) {
    return {
      cancelled: true,
      status: res.status,
      message: `Cancelled GitHub Actions run ${runId}.`,
    };
  }

  // Fallback to force-cancel if standard cancel did not return 202
  const forceRes = await fetch(`${base}/force-cancel`, { method: "POST", headers });
  if (forceRes.status === 202 || forceRes.ok) {
    return {
      cancelled: true,
      status: forceRes.status,
      message: `Force-cancelled GitHub Actions run ${runId}.`,
    };
  }

  const errText = await forceRes.text();
  return {
    cancelled: false,
    status: forceRes.status,
    message: `GitHub run ${runId} cancel returned ${forceRes.status}: ${errText.slice(0, 200)}`,
  };
}

export async function findActiveRenderRunId(): Promise<number | null> {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const pat = process.env.GITHUB_PAT;
  if (!owner || !repo || !pat) return null;

  const headers = {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${pat}`,
    "X-GitHub-Api-Version": "2022-11-28",
  };
  const activeIds: number[] = [];

  for (const wf of ["render-job.yml", "render-longform.yml"]) {
    try {
      const endpoint = `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${wf}/runs?per_page=10`;
      const res = await fetch(endpoint, { headers, cache: "no-store" });
      if (!res.ok) continue;
      const data = (await res.json()) as {
        workflow_runs?: Array<{ id: number; status?: string }>;
      };
      for (const r of data.workflow_runs ?? []) {
        if (r.status === "in_progress" || r.status === "queued") {
          activeIds.push(r.id);
        }
      }
    } catch {
      continue;
    }
  }
  return activeIds.length === 1 ? activeIds[0] : null;
}
