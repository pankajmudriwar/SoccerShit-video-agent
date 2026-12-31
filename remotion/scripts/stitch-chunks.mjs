import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { planTransitionSafeChunks } from "./plan-chunks.mjs";

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith("--") && i + 1 < argv.length) {
      out[k.slice(2)] = argv[i + 1];
      i++;
    }
  }
  return out;
}

function ffprobeFrameCount(mp4Path) {
  const raw = execFileSync(
    "ffprobe",
    [
      "-v", "error",
      "-select_streams", "v:0",
      "-count_frames",
      "-show_entries", "stream=nb_read_frames,nb_frames",
      "-of", "json",
      mp4Path,
    ],
    { encoding: "utf-8" }
  );
  const parsed = JSON.parse(raw);
  const st = parsed?.streams?.[0] || {};
  return Number(st.nb_read_frames || st.nb_frames || 0);
}

function verifySeamFrameNotBlank(mp4Path, frameIdx, width, height) {
  const rgbBytes = execFileSync(
    "ffmpeg",
    [
      "-v", "error",
      "-i", mp4Path,
      "-vf", `select=eq(n\\,${frameIdx}),scale=160:90`,
      "-frames:v", "1",
      "-f", "rawvideo",
      "-pix_fmt", "rgb24",
      "pipe:1",
    ],
    { maxBuffer: 5 * 1024 * 1024 }
  );
  if (!rgbBytes || rgbBytes.length < 160 * 90 * 3) {
    throw new Error(`Missing seam frame ${frameIdx} in ${mp4Path}`);
  }
  let sum = 0;
  let sumSq = 0;
  const n = 160 * 90;
  for (let i = 0; i < n; i++) {
    const r = rgbBytes[i * 3];
    const g = rgbBytes[i * 3 + 1];
    const b = rgbBytes[i * 3 + 2];
    const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    sum += luma;
    sumSq += luma * luma;
  }
  const mean = sum / n;
  const variance = Math.max(0, sumSq / n - mean * mean);
  const stddev = Math.sqrt(variance);
  if (mean < 8 || stddev < 4.5) {
    throw new Error(
      `Seam continuity check failed at frame ${frameIdx}: mean=${mean.toFixed(2)}, stddev=${stddev.toFixed(2)}`
    );
  }
  return { frameIdx, mean: Number(mean.toFixed(2)), stddev: Number(stddev.toFixed(2)) };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const propsPath = path.resolve(args["props"] || "");
  const outPath = path.resolve(args["out"] || "final_16x9.mp4");
  const audioPath = args["audio"] ? path.resolve(args["audio"]) : null;
  const chunksDir = args["chunks-dir"] ? path.resolve(args["chunks-dir"]) : null;

  const props = JSON.parse(fs.readFileSync(propsPath, "utf-8"));
  let chunkPaths = [];
  if (args["chunks"]) {
    chunkPaths = args["chunks"].split(",").map((p) => path.resolve(p.trim()));
  } else if (chunksDir && fs.existsSync(chunksDir)) {
    chunkPaths = fs
      .readdirSync(chunksDir)
      .filter((f) => /^chunk_\d+\.mp4$/i.test(f))
      .sort((a, b) => Number(a.match(/\d+/)[0]) - Number(b.match(/\d+/)[0]))
      .map((f) => path.join(chunksDir, f));
  }
  if (chunkPaths.length === 0) {
    throw new Error("No chunk_*.mp4 files supplied to stitch-chunks.mjs");
  }

  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const silentOut = audioPath ? outPath.replace(/\.mp4$/i, "_silent.mp4") : outPath;

  if (chunkPaths.length === 1) {
    fs.copyFileSync(chunkPaths[0], silentOut);
  } else {
    const concatListPath = path.join(path.dirname(outPath), "chunks_concat.txt");
    fs.writeFileSync(
      concatListPath,
      chunkPaths.map((p) => `file '${p.replace(/\\/g, "/").replace(/'/g, "'\\''")}'`).join("\n"),
      "utf-8"
    );
    execFileSync(
      "ffmpeg",
      ["-y", "-f", "concat", "-safe", "0", "-i", concatListPath, "-c", "copy", silentOut],
      { stdio: "pipe" }
    );
  }

  const stitchedFrames = ffprobeFrameCount(silentOut);
  if (stitchedFrames !== Number(props.durationInFrames)) {
    throw new Error(
      `Stitched frame count ${stitchedFrames} != props.durationInFrames ${props.durationInFrames}`
    );
  }

  // Verify every interior chunk seam (boundary_frame - 1 vs boundary_frame) is non-blank
  const seamChecks = [];
  if (chunkPaths.length > 1) {
    const plan = planTransitionSafeChunks(
      props.durationInFrames,
      chunkPaths.length,
      props.transition_windows || []
    );
    for (let i = 1; i < plan.length; i++) {
      const bFrame = plan[i].startFrame;
      seamChecks.push(verifySeamFrameNotBlank(silentOut, bFrame - 1, props.width, props.height));
      seamChecks.push(verifySeamFrameNotBlank(silentOut, bFrame, props.width, props.height));
    }
  }

  if (audioPath && fs.existsSync(audioPath)) {
    execFileSync(
      "ffmpeg",
      [
        "-y",
        "-i", silentOut,
        "-i", audioPath,
        "-c:v", "copy",
        "-af", "apad,alimiter=limit=0.707:attack=5:release=50:level=0",
        "-c:a", "aac",
        "-b:a", "128k",
        "-t", String(props.durationInFrames / props.fps),
        "-movflags", "+faststart",
        outPath,
      ],
      { stdio: "pipe" }
    );
    if (silentOut !== outPath && fs.existsSync(silentOut)) {
      fs.unlinkSync(silentOut);
    }
  }

  console.log(
    JSON.stringify({
      ok: true,
      outPath,
      stitchedFrames,
      chunks: chunkPaths.length,
      seamChecks,
    })
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
