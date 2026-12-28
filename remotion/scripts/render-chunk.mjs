import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import { planTransitionSafeChunks } from "./plan-chunks.mjs";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REMOTION_ROOT = path.resolve(__dirname, "..");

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

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const propsPath = path.resolve(args["props"] || "");
  const chunkIndex = Number(args["chunk-index"] ?? 0);
  const totalChunks = Number(args["total-chunks"] ?? 1);
  const outPath = path.resolve(args["out"] || path.join(REMOTION_ROOT, "out", `chunk_${chunkIndex}.mp4`));

  if (!fs.existsSync(propsPath)) {
    throw new Error(`Missing --props file: ${propsPath}`);
  }
  const props = JSON.parse(fs.readFileSync(propsPath, "utf-8"));
  const chunks = planTransitionSafeChunks(
    props.durationInFrames,
    totalChunks,
    props.transition_windows || []
  );
  const chunk = chunks[chunkIndex];
  if (!chunk) {
    throw new Error(`Invalid --chunk-index ${chunkIndex} for totalChunks=${totalChunks}`);
  }

  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const t0 = Date.now();
  const serveUrl = args["serve-url"]
    ? args["serve-url"]
    : await bundle({
        entryPoint: path.join(REMOTION_ROOT, "src", "index.ts"),
        publicDir: path.join(REMOTION_ROOT, "public"),
      });

  let binariesDirectory;
  if (process.platform === "win32" && process.arch === "ia32") {
    const winComp = path.join(REMOTION_ROOT, "node_modules", "@remotion", "compositor-win32-x64-msvc");
    if (fs.existsSync(winComp)) {
      binariesDirectory = winComp;
    }
  }

  const isLinux = process.platform === "linux";
  const chromeOpts = {
    enableMultiProcessOnLinux: true,
    ...(isLinux ? { gl: "angle", disableWebSecurity: false } : {}),
  };

  let composition = null;
  let lastErr = null;
  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      composition = await selectComposition({
        serveUrl,
        id: "InsiderForceLongform",
        inputProps: props,
        browserExecutable: process.env.CHROME_EXECUTABLE_PATH || null,
        chromiumOptions: chromeOpts,
        ...(binariesDirectory ? { binariesDirectory } : {}),
      });

      await renderMedia({
        composition,
        serveUrl,
        codec: "h264",
        crf: 25,
        muted: true,
        inputProps: props,
        browserExecutable: process.env.CHROME_EXECUTABLE_PATH || null,
        frameRange: [chunk.startFrame, chunk.endFrame],
        outputLocation: outPath,
        timeoutInMilliseconds: 90000,
        ...(binariesDirectory ? { binariesDirectory } : {}),
        chromiumOptions: chromeOpts,
      });
      lastErr = null;
      break;
    } catch (err) {
      const reason = String(err?.name)+" "+String(err?.message || err);
      if (/ZodError|invalid props|unsupported scene|required property|invalid enum|invalid composition|abort|cancel/i.test(reason)
        || !/ECONNRESET|EAI_AGAIN|ETIMEDOUT|browser (?:has )?(?:disconnected|crashed)|target closed|socket hang up|EAGAIN/i.test(reason)) throw err;
      lastErr = err;
      if (attempt < 2) {
        console.warn(`[render-chunk] Attempt ${attempt} transient failure on chunk ${chunkIndex}: ${err?.message || err}`);
      }
    }
  }
  if (lastErr) {
    throw lastErr;
  }

  const elapsedSec = ((Date.now() - t0) / 1000).toFixed(2);
  const renderFps = (chunk.frameCount / Math.max(0.1, Number(elapsedSec))).toFixed(2);
  console.log(
    JSON.stringify({
      ok: true,
      chunkIndex,
      startFrame: chunk.startFrame,
      endFrame: chunk.endFrame,
      frameCount: chunk.frameCount,
      elapsedSec: Number(elapsedSec),
      renderFps: Number(renderFps),
      outPath,
    })
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
