import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { DEFAULT_ANIMATION_STYLE, normalizeAnimationStyle } from "./animationStyle";

const read = (relative: string) => readFileSync(new URL(relative, import.meta.url), "utf8");

describe("animation style", () => {
  it("defaults unknown values to mixed", () => {
    assert.equal(DEFAULT_ANIMATION_STYLE, "mixed");
    assert.equal(normalizeAnimationStyle(undefined), "mixed");
    assert.equal(normalizeAnimationStyle("3d_cinematic"), "3d_cinematic");
    assert.equal(normalizeAnimationStyle("motion_graphics"), "motion_graphics");
  });

  it("shows the picker at the top of the create and strategy forms", () => {
    const home = read("../app/page.tsx");
    const strategy = read("../app/strategy/page.tsx");
    const picker = read("../components/AnimationStylePicker.tsx");
    assert.match(picker, /Animation: \{selected\.label\}/);
    assert.match(picker, /3D cinematic|option\.label/);
    assert.ok(home.indexOf("<AnimationStylePicker") < home.indexOf("Source Material Type"));
    assert.ok(strategy.indexOf("<AnimationStylePicker") < strategy.indexOf("formatTab === \"long_16x9\""));
    assert.match(strategy, /animation_style: animationStyle/);
    assert.equal(strategy.split("animation_style: animationStyle").length - 1, 2);
  });

  it("persists the strategy animation style instead of forcing mixed", () => {
    const queueIdea = read("../app/api/strategy/queue-idea/route.ts");
    const longform = read("../app/api/strategy/longform/route.ts");
    assert.match(queueIdea, /normalizeAnimationStyle\(body\.animation_style\)/);
    assert.match(longform, /normalizeAnimationStyle\(body\.animation_style\)/);
    assert.doesNotMatch(queueIdea, /animation_style: "mixed"/);
    assert.doesNotMatch(longform, /animation_style: "mixed"/);
  });
});
