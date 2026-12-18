import fs from "node:fs";
import path from "node:path";

/**
 * Divide `[0, durationInFrames - 1]` across `totalChunks` by snapping every interior
 * chunk boundary to the nearest frame strictly outside all `transitionWindows[]`.
 * Guarantees contiguous, non-overlapping ranges where sum(frameCount) === durationInFrames.
 */
export function planTransitionSafeChunks(
  durationInFrames,
  totalChunks,
  transitionWindows = []
) {
  const totalFrames = Number(durationInFrames);
  const nChunks = Math.max(1, Number(totalChunks) || 1);
  if (!Number.isFinite(totalFrames) || totalFrames <= 0) {
    throw new Error(`Invalid durationInFrames: ${durationInFrames}`);
  }
  if (nChunks === 1 || totalFrames <= nChunks) {
    return [
      {
        chunkIndex: 0,
        startFrame: 0,
        endFrame: totalFrames - 1,
        frameCount: totalFrames,
      },
    ];
  }

  const windows = (transitionWindows || [])
    .filter((w) => Array.isArray(w) && w.length >= 2)
    .map(([s, e]) => [Number(s), Number(e)]);

  const isSafeBoundary = (b) => {
    for (const [ts, te] of windows) {
      // Chunk A ends at b-1, Chunk B starts at b: neither frame may sit inside [ts, te]
      if (b > ts && b <= te + 1) {
        return false;
      }
    }
    return true;
  };

  const boundaries = [0];
  for (let k = 1; k < nChunks; k++) {
    const ideal = Math.round((k * totalFrames) / nChunks);
    const minB = boundaries[boundaries.length - 1] + 1;
    const maxB = totalFrames - (nChunks - k);
    let chosen = null;

    for (let radius = 0; radius <= totalFrames; radius++) {
      for (const cand of [ideal - radius, ideal + radius]) {
        if (cand >= minB && cand <= maxB && isSafeBoundary(cand)) {
          chosen = cand;
          break;
        }
      }
      if (chosen !== null) break;
    }

    if (chosen === null) {
      chosen = Math.max(minB, Math.min(maxB, ideal));
    }
    boundaries.push(chosen);
  }
  boundaries.push(totalFrames);

  const chunks = [];
  for (let i = 0; i < nChunks; i++) {
    const startFrame = boundaries[i];
    const endFrame = boundaries[i + 1] - 1;
    chunks.push({
      chunkIndex: i,
      startFrame,
      endFrame,
      frameCount: endFrame - startFrame + 1,
    });
  }
  return chunks;
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("plan-chunks.mjs")) {
  const args = process.argv.slice(2);
  const getArg = (flag, def = undefined) => {
    const idx = args.indexOf(flag);
    return idx >= 0 && idx + 1 < args.length ? args[idx + 1] : def;
  };
  const propsPath = getArg("--props");
  if (propsPath) {
    const totalChunks = Number(getArg("--chunks", "6"));
    const props = JSON.parse(fs.readFileSync(path.resolve(propsPath), "utf-8"));
    const plan = planTransitionSafeChunks(
      props.durationInFrames,
      totalChunks,
      props.transition_windows || []
    );
    process.stdout.write(`${JSON.stringify(plan, null, 2)}\n`);
  }
}
