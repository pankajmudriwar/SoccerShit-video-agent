import React from "react";
import { MechanismFlowScene } from "./MechanismFlowScene";
import type { SceneProps } from "../types";

/**
 * Fallback/bridge component for `story_metaphor_stage` beats so all 7 director archetypes
 * render cleanly using native Remotion Light Studio geometry (zero static HTML injection).
 */
export const StoryMetaphorScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const bridged: SceneProps = {
    ...scene,
    sublabel: scene.metaphor_caption || scene.sublabel,
    nodes:
      scene.nodes && scene.nodes.length >= 2
        ? scene.nodes
        : [
            { label: "Legacy Friction", sub: "Hidden Tax", tone: "danger" },
            { label: scene.headline.split(/\s+/).slice(0, 3).join(" "), sub: scene.metaphor_caption || "Mechanism", tone: "accent" },
            { label: "Direct Outcome", sub: "Structural Shift", tone: "success" },
          ],
  };
  return <MechanismFlowScene scene={bridged} />;
};
