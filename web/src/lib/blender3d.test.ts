import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_BLENDER_MAX_3D_SEC,
  DEFAULT_BLENDER_QUALITY,
  DEFAULT_BLENDER_STYLE,
  DEFAULT_RENDER_MODE,
  MAX_BLENDER_MAX_3D_SEC,
  MIN_BLENDER_MAX_3D_SEC,
  clampBlenderMax3dSec,
  estimateBlenderResources,
  extractBlenderMeta,
  isSafeMediaUrl,
  resolveBlenderJobConfig,
} from "./blender3d";

describe("blender3d defaults and clamping", () => {
  it("uses legacy defaults when fields are omitted or invalid", () => {
    const res = resolveBlenderJobConfig(
      {
        render_mode: "bogus_mode",
        blender_style: "neon_cyber",
        blender_quality: "ultra_8k",
        blender_max_3d_sec: "not-a-number",
        format_mode: "short_9x16",
      },
      { enabled: true }
    );
    assert.equal(res.ok, true);
    if (res.ok) {
      assert.equal(res.config.render_mode, DEFAULT_RENDER_MODE);
      assert.equal(res.config.blender_style, DEFAULT_BLENDER_STYLE);
      assert.equal(res.config.blender_quality, DEFAULT_BLENDER_QUALITY);
      assert.equal(res.config.blender_max_3d_sec, DEFAULT_BLENDER_MAX_3D_SEC);
    }
  });

  it("clamps blender_max_3d_sec to 5..60", () => {
    assert.equal(clampBlenderMax3dSec(undefined), DEFAULT_BLENDER_MAX_3D_SEC);
    assert.equal(clampBlenderMax3dSec(null), DEFAULT_BLENDER_MAX_3D_SEC);
    assert.equal(clampBlenderMax3dSec(""), DEFAULT_BLENDER_MAX_3D_SEC);
    assert.equal(clampBlenderMax3dSec(2), MIN_BLENDER_MAX_3D_SEC);
    assert.equal(clampBlenderMax3dSec(999), MAX_BLENDER_MAX_3D_SEC);
    assert.equal(clampBlenderMax3dSec("18.6"), 19);
  });
});

describe("resolveBlenderJobConfig feature flag & format guards", () => {
  it("silently forces motion_graphics when BLENDER3D_ENABLED is off", () => {
    for (const format_mode of ["short_9x16", "long_16x9"] as const) {
      for (const render_mode of ["hybrid", "full_3d"] as const) {
        const res = resolveBlenderJobConfig(
          {
            render_mode,
            blender_style: "dark_tech_studio",
            blender_quality: "cinematic",
            blender_max_3d_sec: 30,
            format_mode,
          },
          { enabled: false }
        );
        assert.equal(res.ok, true);
        if (res.ok) {
          assert.equal(res.config.render_mode, "motion_graphics");
          assert.equal(res.config.blender_style, "dark_tech_studio");
          assert.equal(res.config.blender_quality, "cinematic");
          assert.equal(res.config.blender_max_3d_sec, 30);
        }
      }
    }
  });

  it("rejects full_3d on long_16x9 when enabled and guides user to hybrid", () => {
    const res = resolveBlenderJobConfig(
      {
        render_mode: "full_3d",
        format_mode: "long_16x9",
        blender_style: "clean_lab",
        blender_quality: "standard",
      },
      { enabled: true }
    );
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.status, 400);
      assert.match(res.error, /hybrid/i);
    }
  });

  it("allows hybrid on long_16x9 and full_3d on short_9x16 when enabled", () => {
    const longHybrid = resolveBlenderJobConfig(
      { render_mode: "hybrid", format_mode: "long_16x9", blender_max_3d_sec: 40 },
      { enabled: true }
    );
    assert.equal(longHybrid.ok, true);
    if (longHybrid.ok) {
      assert.equal(longHybrid.config.render_mode, "hybrid");
      assert.equal(longHybrid.config.blender_max_3d_sec, 40);
    }

    const shortFull = resolveBlenderJobConfig(
      { render_mode: "full_3d", format_mode: "short_9x16", blender_style: "industrial_workshop" },
      { enabled: true }
    );
    assert.equal(shortFull.ok, true);
    if (shortFull.ok) {
      assert.equal(shortFull.config.render_mode, "full_3d");
      assert.equal(shortFull.config.blender_style, "industrial_workshop");
    }
  });
});

describe("estimateBlenderResources", () => {
  it("returns zero cost for motion_graphics", () => {
    const est = estimateBlenderResources({
      formatMode: "short_9x16",
      renderMode: "motion_graphics",
      quality: "standard",
    });
    assert.equal(est.estimatedFrames, 0);
    assert.equal(est.runnerMinutes, 0);
    assert.equal(est.warning, null);
    assert.equal(est.blocked, false);
  });

  it("blocks full_3d on long_16x9 with hybrid guidance", () => {
    const est = estimateBlenderResources({
      formatMode: "long_16x9",
      renderMode: "full_3d",
      quality: "standard",
      durationMin: 6,
    });
    assert.equal(est.blocked, true);
    assert.equal(est.estimatedFrames, 0);
    assert.match(est.warning || "", /hybrid/i);
  });

  it("warns on cinematic Cycles CPU quality and halves preview frames", () => {
    const preview = estimateBlenderResources({
      formatMode: "long_16x9",
      renderMode: "hybrid",
      quality: "preview",
      max3dSec: 25,
    });
    const cinematic = estimateBlenderResources({
      formatMode: "long_16x9",
      renderMode: "hybrid",
      quality: "cinematic",
      max3dSec: 25,
    });
    assert.equal(preview.blocked, false);
    assert.equal(cinematic.blocked, false);
    assert.equal(preview.estimatedFrames, Math.ceil((25 * 24) / 2));
    assert.equal(cinematic.estimatedFrames, 25 * 24);
    assert.ok(cinematic.runnerMinutes > preview.runnerMinutes);
    assert.match(cinematic.warning || "", /Cycles CPU/i);
  });
});

describe("extractBlenderMeta & URL guard", () => {
  it("returns safe defaults for legacy jobs without storyboard meta", () => {
    const meta = extractBlenderMeta(null);
    assert.equal(meta.renderMode, "motion_graphics");
    assert.equal(meta.blenderStyle, "warm_explainer");
    assert.equal(meta.blenderQuality, "standard");
    assert.equal(meta.max3dSec, 25);
    assert.deepEqual(meta.shots, []);
    assert.deepEqual(meta.warnings, []);
    assert.equal(meta.hasBlender3DData, false);
  });

  it("extracts hybrid shots, warnings, and retry state", () => {
    const meta = extractBlenderMeta({
      meta: {
        render_mode: "hybrid",
        blender_style: "clean_lab",
        blender_quality: "standard",
        blender_max_3d_sec: 20,
        blender3d_warnings: ["Shot cutaway_2 fell back to 2D diagram."],
        retry_3d_shot_id: "cutaway_2",
        blender3d_shots: [
          {
            shot_id: "cutaway_1",
            status: "cached",
            fallback_used: false,
            contact_thumb_url: "https://example.com/thumb.png",
            spec_hash: "abc123def456",
            duration_sec: 8,
          },
          {
            shot_id: "cutaway_2",
            status: "failed",
            fallback_used: true,
            error: "Blender timed out",
          },
        ],
      },
    });
    assert.equal(meta.hasBlender3DData, true);
    assert.equal(meta.shots.length, 2);
    assert.equal(meta.shots[0].status, "cached");
    assert.equal(meta.shots[1].fallback_used, true);
    assert.equal(meta.warnings.length, 1);
    assert.equal(meta.retryShotId, "cutaway_2");
  });

  it("validates media URLs safely", () => {
    assert.equal(isSafeMediaUrl("https://example.com/a.jpg"), true);
    assert.equal(isSafeMediaUrl("/thumbs/a.jpg"), true);
    assert.equal(isSafeMediaUrl("//evil.com/a.jpg"), false);
    assert.equal(isSafeMediaUrl("javascript:alert(1)"), false);
  });
});
