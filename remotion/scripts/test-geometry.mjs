// Run from remotion with node scripts/test-geometry.mjs
import { strict as assert } from "node:assert";
import { buildSync } from "esbuild";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { readFileSync, mkdtempSync, rmSync } from "node:fs";
const dir = mkdtempSync(resolve(".schema-"));
try {
  const file = resolve(dir, "check.cjs");
  buildSync({
    stdin: {
      contents:
        "export * from './src/types';export {phase} from './src/scenes/Geometry'",
      resolveDir: process.cwd(),
    },
    packages: "external",
    platform: "node",
    bundle: true,
    outfile: file,
  });
  const { PropsSchema, SceneSchema, phase } = createRequire(import.meta.url)(file);
  if (process.argv.includes("--compiled")) {
    const input = JSON.parse(readFileSync(0, "utf8"));
    const parsed = PropsSchema.parse(input);
    assert.equal(parsed.scenes.length, 16);
    const icon = parsed.scenes.find(s=>s.archetype==="icon_array_analogy");
    assert.equal(icon.iconType,"server");
    assert.equal(icon.idleCount,0);
    assert.equal(icon.afterLabel,"All active");
    for (const bad of [{totalCount:11},{totalCount:41},{idleCount:41},{icon:"node"},{iconType:undefined}])
      assert(!SceneSchema.safeParse({...icon,...bad}).success);
  }
  const base = {
    startFrame: 120,
    durationInFrames: 104,
    start_sec: 5,
    end_sec: 9,
    headline: "Render fixture",
    transitionOutFrames: 8,
    micro_beats: [0, 1, 2].map((i) => ({
      frame: 120 + 32 * i,
      t_sec: 5 + (i * 32) / 24,
      target_index: i,
      primitive: "reveal_element",
      intensity: "punch",
      camera: { x: 0, y: 0, scale: 1 },
    })),
    progression: ["start", "change", "result"],
  };
  const tracks = ["a", "b", "c"].map((label) => ({ label, segments: [1, 2] }));
  const good = [
    ...[
      "editorial_headline_hook",
      "mechanism_flow",
      "economics_chart",
      "clash_scorecard",
      "evidence_press_card",
      "timeline_escalation",
      "story_metaphor_stage",
    ].map((archetype) => ({ archetype })),
    ...["chip", "chef", "server", "node", "user"].map((icon) => ({
      archetype: "icon_array_analogy",
      totalCount: 10,
      idleCount: 2,
      icon,
    })),
    ...["layers", "radar_rings"].map((variant) => ({
      archetype: "isometric_stack",
      items: ["a", "b", "c", "d"],
      variant,
    })),
    { archetype: "parallel_track", tracks, unit: "units" },
    { archetype: "waffle_grid", totalCount: 10, before: 3, after: 7 },
    { archetype: "waffle_grid", totalCount: 10, before: 7, after: 3 },
  ];
  for (const spec of good)
    for (const surface of ["cream", "obsidian"]) {
      const s = SceneSchema.parse({ ...base, ...spec, surface });
      const forward = Array.from({ length: 96 }, (_, f) => phase(s, f).p);
      assert.equal(forward[95], 3);
      assert.deepEqual(
        forward,
        [...forward].sort((a, b) => a - b),
      );
      for (let i = 95; i >= 0; i--) assert.equal(phase(s, i).p, forward[i]);
    }
  for (const spec of [
    { ...good.at(-1), after: 12 },
    { ...good.at(-1), totalCount: 0 },
    { ...good.at(-3), tracks: tracks.slice(1) },
    { ...good.at(-3), tracks: [...tracks, { label: "d", segments: [-1] }] },
    { ...good.at(-4), items: ["a", "b"] },
    { ...good[7], idleCount: 11 },
    { ...good[7], icon: "unknown" },
    { ...good[0], micro_beats: [{ ...base.micro_beats[0], target_index: 2 }] },
  ]) {
    assert(!SceneSchema.safeParse({ ...base, ...spec }).success);
  }
  console.log("34 schema/seek cases and 8 invalid cases passed");
} finally {
  rmSync(dir, { recursive: true, force: true });
}

import {retryable} from "./render-retry.mjs";
for(const name of ["ZodError","Invalid props","Unsupported scene","Invalid enum","AbortError","Missing required property"])
  assert.equal(retryable({name,message:"target closed"},1),false);
assert.equal(retryable(new Error("ECONNRESET"),1),true);
assert.equal(retryable(new Error("ECONNRESET"),2),false);
