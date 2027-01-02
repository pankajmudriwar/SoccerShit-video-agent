import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function arg(name, fallback = "") {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] : fallback;
}

const props = JSON.parse(fs.readFileSync(path.resolve(arg("--props")), "utf8"));
const outPath = path.resolve(arg("--out"));
fs.mkdirSync(path.dirname(outPath), { recursive: true });

const serveUrl = await bundle({
  entryPoint: path.join(root, "src", "index.ts"),
  publicDir: path.join(root, "public"),
});
const composition = await selectComposition({
  serveUrl,
  id: "FetchUpShortCinematic",
  inputProps: props,
  chromiumOptions: { enableMultiProcessOnLinux: true, gl: "swangle" },
});
await renderMedia({
  composition,
  serveUrl,
  codec: "h264",
  outputLocation: outPath,
  inputProps: props,
  muted: true,
  chromiumOptions: { enableMultiProcessOnLinux: true, gl: "swangle" },
  concurrency: 1,
  timeoutInMilliseconds: 180000,
});
console.log(JSON.stringify({ ok: true, outPath }));
