import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { DEFAULT_ANIMATION_STYLE, normalizeAnimationStyle } from "./animationStyle";

describe("animation style", () => {
  it("defaults unknown values to mixed", () => {
    assert.equal(DEFAULT_ANIMATION_STYLE, "mixed");
    assert.equal(normalizeAnimationStyle(undefined), "mixed");
    assert.equal(normalizeAnimationStyle("3d_cinematic"), "3d_cinematic");
    assert.equal(normalizeAnimationStyle("motion_graphics"), "motion_graphics");
  });
});
