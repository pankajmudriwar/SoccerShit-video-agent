export type DispatchEventType = "render_video" | "upload_video";

export interface DispatchResult {
  ok: boolean;
  status: number;
  message: string;
}

export async function dispatchGitHubWorkflow(
  eventType: DispatchEventType,
  jobId: string,
  renderStyle?: string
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
  ref = "main"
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
    body: JSON.stringify({ ref }),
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
