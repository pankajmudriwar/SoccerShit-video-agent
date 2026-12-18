import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { getActiveMicroBeatIndex, type MicroBeat } from "../types";

interface CameraRigProps {
  sceneStartFrame: number;
  microBeats: MicroBeat[];
  children: React.ReactNode;
}

/**
 * Visual Stage Layer CameraRig:
 * Applies deterministic spring camera transforms strictly to the graphics stage layer.
 * Captions & ActStinger live OUTSIDE this component so camera moves never clip HUD overlays.
 */
export const CameraRig: React.FC<CameraRigProps> = ({
  sceneStartFrame,
  microBeats,
  children,
}) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = sceneStartFrame + localFrame;

  const activeIdx = getActiveMicroBeatIndex(microBeats, globalFrame);
  const cur = microBeats[activeIdx] ?? {
    frame: sceneStartFrame,
    intensity: "punch" as const,
    camera: { x: 0, y: 0, scale: 1 },
  };
  const prev =
    activeIdx > 0
      ? microBeats[activeIdx - 1]
      : { camera: { x: 0, y: 0, scale: 1 } };

  const elapsed = Math.max(0, globalFrame - cur.frame);

  let x = cur.camera.x;
  let y = cur.camera.y;
  let scale = cur.camera.scale;

  if (cur.intensity === "breathe") {
    // Restrained slow focal push (+0.06 scale over ~1.8s)
    const breatheSpring = spring({
      frame: elapsed,
      fps,
      config: { damping: 26, stiffness: 90, mass: 1.0 },
    });
    const baseScale = Math.min(1.06, Math.max(1.0, prev.camera.scale));
    const targetScale = baseScale + 0.06;
    scale = interpolate(breatheSpring, [0, 1], [baseScale, targetScale]);
    x = interpolate(breatheSpring, [0, 1], [prev.camera.x * 0.4, cur.camera.x * 0.4]);
    y = interpolate(breatheSpring, [0, 1], [prev.camera.y * 0.4, cur.camera.y * 0.4]);
  } else if (globalFrame > 0 || activeIdx > 0) {
    // Crisp spring punch
    const punchSpring = spring({
      frame: elapsed,
      fps,
      config: { damping: 16, stiffness: 180, mass: 0.8 },
    });
    x = interpolate(punchSpring, [0, 1], [prev.camera.x * 0.45, cur.camera.x * 0.45]);
    y = interpolate(punchSpring, [0, 1], [prev.camera.y * 0.45, cur.camera.y * 0.45]);
    scale = interpolate(punchSpring, [0, 1], [
      Math.max(0.98, Math.min(1.12, prev.camera.scale)),
      Math.max(1.0, Math.min(1.14, cur.camera.scale)),
    ]);
  } else {
    // Frame 0 opening hook: crisp neutral lock
    x = 0;
    y = 0;
    scale = 1.0;
  }

  return (
    <AbsoluteFill
      style={{
        transform: `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, 0) scale(${scale.toFixed(4)})`,
        transformOrigin: "50% 48%",
      }}
    >
      {children}
    </AbsoluteFill>
  );
};
