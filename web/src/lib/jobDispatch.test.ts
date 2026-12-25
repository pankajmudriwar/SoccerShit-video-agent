import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { DispatchEventType, DispatchResult } from "./github";
import {
  canStartRender,
  CLAIMED_PROGRESS,
  isUndispatchedQueuedJob,
  startRenderJob,
  UNDISPATCHED_PROGRESS_MAX,
  type JobDispatchStore,
  type RenderJobRow,
} from "./jobDispatch";

type MemoryJob = RenderJobRow & Record<string, unknown>;

function createMemoryStore(initial: MemoryJob[]): JobDispatchStore & { jobs: Map<string, MemoryJob> } {
  const jobs = new Map(initial.map((job) => [job.id, { ...job }]));
  let chain = Promise.resolve();

  const withLock = async <T>(fn: () => T | Promise<T>): Promise<T> => {
    const run = chain.then(fn, fn);
    chain = run.then(
      () => undefined,
      () => undefined
    );
    return run;
  };

  return {
    jobs,
    async getJob(jobId) {
      const job = jobs.get(jobId);
      return job ? { ...job } : null;
    },
    async claimRenderStart(jobId, patch) {
      return withLock(() => {
        const job = jobs.get(jobId);
        if (!job || !canStartRender(job)) return null;
        const next = { ...job, ...patch } as MemoryJob;
        jobs.set(jobId, next);
        return { ...next };
      });
    },
    async updateJob(jobId, patch) {
      await withLock(() => {
        const job = jobs.get(jobId);
        if (!job) return;
        jobs.set(jobId, { ...job, ...patch } as MemoryJob);
      });
    },
  };
}

function queuedJob(overrides: Partial<MemoryJob> = {}): MemoryJob {
  return {
    id: "job-1",
    status: "queued",
    progress_percent: UNDISPATCHED_PROGRESS_MAX,
    current_step_log: "Queued cleanly. Waiting for Cloud Worker trigger...",
    video_storage_path: null,
    storyboard_json: { meta: { format_mode: "short_9x16" } },
    render_style: "swiss_studio",
    ...overrides,
  };
}

function okDispatch(calls: Array<{ eventType: DispatchEventType; jobId: string }>) {
  return async (eventType: DispatchEventType, jobId: string): Promise<DispatchResult> => {
    calls.push({ eventType, jobId });
    return { ok: true, status: 204, message: `Dispatched ${eventType}` };
  };
}

describe("job start eligibility", () => {
  it("treats a newly created queued job as waiting to start", () => {
    assert.equal(isUndispatchedQueuedJob(queuedJob()), true);
    assert.equal(canStartRender(queuedJob()), true);
  });

  it("blocks a queued job that has already been claimed", () => {
    const claimed = queuedJob({
      progress_percent: CLAIMED_PROGRESS,
      current_step_log: "Dispatched GitHub Actions render worker...",
    });
    assert.equal(isUndispatchedQueuedJob(claimed), false);
    assert.equal(canStartRender(claimed), false);
  });

  it("allows retry after halt or failure, and regenerate after review", () => {
    assert.equal(canStartRender(queuedJob({ status: "cancelled", progress_percent: 12 })), true);
    assert.equal(canStartRender(queuedJob({ status: "failed", progress_percent: 5 })), true);
    assert.equal(canStartRender(queuedJob({ status: "awaiting_review", progress_percent: 100 })), true);
    assert.equal(canStartRender(queuedJob({ status: "published", progress_percent: 100 })), true);
  });

  it("blocks in-flight worker states, including audio and syncing", () => {
    for (const status of ["scripting", "audio", "syncing", "directing", "rendering", "qa_check", "strategizing", "uploading"]) {
      assert.equal(canStartRender(queuedJob({ status, progress_percent: 40 })), false, status);
    }
  });
});

describe("startRenderJob", () => {
  it("starts a newly created Short and claims it before dispatch", async () => {
    const store = createMemoryStore([queuedJob()]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];

    const result = await startRenderJob(store, okDispatch(calls), "job-1", {
      renderStyle: "swiss_studio",
    });

    assert.equal(result.ok, true);
    if (result.ok) assert.equal(result.eventType, "render_video");
    assert.equal(calls.length, 1);
    assert.equal(store.jobs.get("job-1")?.progress_percent, CLAIMED_PROGRESS);
    assert.equal(store.jobs.get("job-1")?.status, "queued");
  });

  it("starts a newly created long-form job with render_longform", async () => {
    const store = createMemoryStore([
      queuedJob({
        storyboard_json: { meta: { format_mode: "long_16x9" } },
        current_step_log: "Queued 16:9 Long-Form render. Dispatching worker...",
      }),
    ]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];

    const result = await startRenderJob(store, okDispatch(calls), "job-1");

    assert.equal(result.ok, true);
    if (result.ok) assert.equal(result.eventType, "render_longform");
    assert.deepEqual(calls, [{ eventType: "render_longform", jobId: "job-1" }]);
  });

  it("rejects a second trigger after the job has started", async () => {
    const store = createMemoryStore([queuedJob()]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];
    const dispatch = okDispatch(calls);

    const first = await startRenderJob(store, dispatch, "job-1");
    const second = await startRenderJob(store, dispatch, "job-1");

    assert.equal(first.ok, true);
    assert.equal(second.ok, false);
    if (!second.ok) {
      assert.equal(second.status, 409);
      assert.match(second.error, /already active/);
    }
    assert.equal(calls.length, 1);
  });

  it("lets only one of two near-simultaneous triggers dispatch a worker", async () => {
    const store = createMemoryStore([queuedJob()]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];
    const dispatch = okDispatch(calls);

    const [a, b] = await Promise.all([
      startRenderJob(store, dispatch, "job-1"),
      startRenderJob(store, dispatch, "job-1"),
    ]);

    const successes = [a, b].filter((result) => result.ok);
    const conflicts = [a, b].filter((result) => !result.ok);
    assert.equal(successes.length, 1);
    assert.equal(conflicts.length, 1);
    if (!conflicts[0].ok) assert.equal(conflicts[0].status, 409);
    assert.equal(calls.length, 1);
    assert.equal(store.jobs.get("job-1")?.progress_percent, CLAIMED_PROGRESS);
  });

  it("marks the job failed and retryable when worker dispatch fails", async () => {
    const store = createMemoryStore([queuedJob()]);
    const result = await startRenderJob(
      store,
      async () => ({ ok: false, status: 500, message: "GitHub dispatch failed (500): boom" }),
      "job-1"
    );

    assert.equal(result.ok, false);
    if (!result.ok) {
      assert.equal(result.status, 502);
      assert.match(result.error, /GitHub dispatch failed/);
    }
    const job = store.jobs.get("job-1");
    assert.equal(job?.status, "failed");
    assert.equal(job?.error_message, "GitHub dispatch failed (500): boom");
    assert.equal(job?.current_step_log, "Failed to trigger Cloud Worker.");
    assert.equal(canStartRender(job!), true);
  });

  it("retries a failed job after a dispatch error", async () => {
    const store = createMemoryStore([
      queuedJob({
        status: "failed",
        progress_percent: CLAIMED_PROGRESS,
        error_message: "GitHub dispatch failed (500): boom",
        current_step_log: "Failed to trigger Cloud Worker.",
      }),
    ]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];

    const result = await startRenderJob(store, okDispatch(calls), "job-1");

    assert.equal(result.ok, true);
    assert.equal(calls.length, 1);
    assert.equal(store.jobs.get("job-1")?.status, "queued");
    assert.equal(store.jobs.get("job-1")?.error_message, null);
  });

  it("regenerates a job that is awaiting review", async () => {
    const store = createMemoryStore([
      queuedJob({
        status: "awaiting_review",
        progress_percent: 100,
        current_step_log: "Ready for review.",
      }),
    ]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];

    const result = await startRenderJob(store, okDispatch(calls), "job-1");

    assert.equal(result.ok, true);
    assert.equal(calls.length, 1);
    assert.equal(store.jobs.get("job-1")?.status, "queued");
  });

  it("retries a halted job", async () => {
    const store = createMemoryStore([
      queuedJob({
        status: "cancelled",
        progress_percent: 12,
        error_message: "Halted by user",
        current_step_log: "Render halted by user.",
      }),
    ]);
    const calls: Array<{ eventType: DispatchEventType; jobId: string }> = [];

    const result = await startRenderJob(store, okDispatch(calls), "job-1");

    assert.equal(result.ok, true);
    assert.equal(calls.length, 1);
    assert.equal(store.jobs.get("job-1")?.status, "queued");
  });

  it("returns 404 when the job does not exist", async () => {
    const store = createMemoryStore([]);
    const result = await startRenderJob(store, okDispatch([]), "missing");
    assert.equal(result.ok, false);
    if (!result.ok) {
      assert.equal(result.status, 404);
    }
  });
});
