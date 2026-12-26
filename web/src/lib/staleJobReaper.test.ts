import assert from "node:assert/strict";
import test from "node:test";
import {
  STALE_JOB_MAX_AGE_MS,
  STALE_JOB_MESSAGE,
  checkGitHubRunActive,
  isJobStale,
  reapStaleJob,
  reapStaleJobs,
} from "./staleJobReaper";
import type { VideoJob } from "./types";

function makeJob(overrides: Partial<VideoJob> = {}): VideoJob {
  return {
    id: "c8feb1ec-7387-492a-a0c0-8480cdb6c386",
    created_at: "2026-12-26T02:03:49Z",
    updated_at: "2026-12-26T02:18:20Z",
    source_type: "text",
    raw_text: "test",
    source_file_path: null,
    instructions: null,
    watermark_text: "",
    publish_mode: "review_before_upload",
    status: "rendering",
    progress_percent: 45,
    current_step_log: "Compiled 12 micro-beat scenes (6 matrix chunks)...",
    error_message: null,
    generated_script: null,
    storyboard_json: null,
    video_storage_path: null,
    video_public_url: null,
    thumbnail_public_url: null,
    yt_title: null,
    yt_description: null,
    yt_tags: null,
    yt_pinned_comment: null,
    yt_category_id: "28",
    yt_video_id: null,
    yt_url: null,
    github_run_id: 51881357049,
    ...overrides,
  };
}

function makeFakeSupabase() {
  const updates: Array<{ id: string; status: string; values: Record<string, unknown> }> = [];
  return {
    updates,
    client: {
      from: (table: string) => {
        assert.equal(table, "video_jobs");
        return {
          update: (values: Record<string, unknown>) => ({
            eq: (_c1: string, id: unknown) => ({
              eq: (_c2: string, status: unknown) => ({
                select: (_cols: string) => ({
                  maybeSingle: async () => {
                    updates.push({ id: String(id), status: String(status), values });
                    return {
                      data: makeJob({
                        id: String(id),
                        status: "failed",
                        error_message: String(values.error_message || ""),
                        current_step_log: String(values.current_step_log || ""),
                      }),
                      error: null,
                    };
                  },
                }),
              }),
            }),
          }),
        };
      },
    },
  };
}

test("isJobStale checks active statuses and 45-minute threshold", () => {
  const now = Date.parse("2026-12-26T04:00:00Z");
  assert.equal(isJobStale(makeJob({ updated_at: "2026-12-26T03:30:00Z" }), now), false);
  assert.equal(isJobStale(makeJob({ updated_at: "2026-12-26T03:00:00Z" }), now), true);
  assert.equal(isJobStale(makeJob({ status: "queued", updated_at: "2026-12-26T02:00:00Z" }), now), true);
  assert.equal(
    isJobStale(makeJob({ status: "processing" as VideoJob["status"], updated_at: "2026-12-26T02:00:00Z" }), now),
    true
  );
  assert.equal(isJobStale(makeJob({ status: "awaiting_review", updated_at: "2026-12-26T01:00:00Z" }), now), false);
  assert.equal(isJobStale(makeJob({ status: "published", updated_at: "2026-12-26T01:00:00Z" }), now), false);
  assert.equal(isJobStale(makeJob({ status: "failed", updated_at: "2026-12-26T01:00:00Z" }), now), false);
  assert.equal(isJobStale(makeJob({ status: "cancelled", updated_at: "2026-12-26T01:00:00Z" }), now), false);
  assert.equal(STALE_JOB_MAX_AGE_MS, 45 * 60 * 1000);
});

test("reapStaleJob marks orphaned 45% job failed when GitHub run is inactive", async () => {
  const sb = makeFakeSupabase();
  const job = makeJob();
  const now = Date.parse("2026-12-26T04:00:00Z");
  const updated = await reapStaleJob(sb.client, job, {
    nowMs: now,
    isRunActive: async () => false,
  });

  assert.equal(updated.status, "failed");
  assert.ok(updated.error_message?.includes(STALE_JOB_MESSAGE));
  assert.equal(sb.updates.length, 1);
  assert.equal(sb.updates[0].id, job.id);
  assert.equal(sb.updates[0].status, "rendering");
});

test("reapStaleJob leaves job untouched when GitHub run is active or unknown", async () => {
  const sb = makeFakeSupabase();
  const job = makeJob();
  const now = Date.parse("2026-12-26T04:00:00Z");

  const activeResult = await reapStaleJob(sb.client, job, {
    nowMs: now,
    isRunActive: async () => true,
  });
  assert.equal(activeResult.status, "rendering");

  const unknownResult = await reapStaleJob(sb.client, job, {
    nowMs: now,
    isRunActive: async () => null,
  });
  assert.equal(unknownResult.status, "rendering");
  assert.equal(sb.updates.length, 0);
});

test("reapStaleJobs reaps only orphaned rows in a mixed list", async () => {
  const sb = makeFakeSupabase();
  const now = Date.parse("2026-12-26T04:00:00Z");
  const jobs = [
    makeJob({ id: "stale-1", updated_at: "2026-12-26T02:18:20Z" }),
    makeJob({ id: "fresh-2", updated_at: "2026-12-26T03:50:00Z" }),
    makeJob({ id: "done-3", status: "awaiting_review", updated_at: "2026-12-26T01:00:00Z" }),
  ];

  const out = await reapStaleJobs(sb.client, jobs, {
    nowMs: now,
    isRunActive: async () => false,
  });
  assert.equal(out[0].status, "failed");
  assert.equal(out[1].status, "rendering");
  assert.equal(out[2].status, "awaiting_review");
  assert.equal(sb.updates.length, 1);
  assert.equal(sb.updates[0].id, "stale-1");
});

test("checkGitHubRunActive distinguishes completed, active, and API failure", async () => {
  const prevOwner = process.env.GITHUB_OWNER;
  const prevRepo = process.env.GITHUB_REPO;
  const prevPat = process.env.GITHUB_PAT;
  process.env.GITHUB_OWNER = "pankajmudriwar";
  process.env.GITHUB_REPO = "SoccerShit-video-agent";
  process.env.GITHUB_PAT = "dummy-test-token";

  try {
    const completed = await checkGitHubRunActive(
      { github_run_id: 51881357049 },
      async () => new Response(JSON.stringify({ status: "completed", conclusion: "failure" }), { status: 200 })
    );
    assert.equal(completed, false);

    const running = await checkGitHubRunActive(
      { github_run_id: 51881357049 },
      async () => new Response(JSON.stringify({ status: "in_progress" }), { status: 200 })
    );
    assert.equal(running, true);

    const apiDown = await checkGitHubRunActive(
      { github_run_id: 51881357049 },
      async () => new Response("rate limit", { status: 503 })
    );
    assert.equal(apiDown, null);
  } finally {
    if (prevOwner === undefined) delete process.env.GITHUB_OWNER;
    else process.env.GITHUB_OWNER = prevOwner;
    if (prevRepo === undefined) delete process.env.GITHUB_REPO;
    else process.env.GITHUB_REPO = prevRepo;
    if (prevPat === undefined) delete process.env.GITHUB_PAT;
    else process.env.GITHUB_PAT = prevPat;
  }
});
