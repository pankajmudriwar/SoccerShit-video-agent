import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { getActiveMicroBeatIndex, type MicroBeat } from "../types";

export type CameraTransitionMode = "dolly" | "whip" | "zoom" | "orbit" | "none";

export interface CameraRig25DProps {
  sceneStartFrame: number;
  durationInFrames: number;
  microBeats?: MicroBeat[];
  sceneIndex?: number;
  transitionMode?: CameraTransitionMode;
  perspective?: number;
  maxRotateDeg?: number;
  driftPx?: number;
  dollyScale?: number;
  /** Pin transform origin to top-center and prevent upward shift so y=0 bars never clip. */
  preserveTopEdge?: boolean;
  children: React.ReactNode;
}

const clamp = (value: number, min: number, max: number): number =>
  Math.min(max, Math.max(min, value));

/**
 * Pure CSS 2.5D camera rig for software-Chromium Remotion renders.
 * Uses perspective + preserve-3d + translate3d + subtle rotateX/rotateY only.
 * Never nest backdropFilter or mixBlendMode inside children of this rig.
 */
export const CameraRig25D: React.FC<CameraRig25DProps> = ({
  sceneStartFrame,
  durationInFrames,
  microBeats = [],
  sceneIndex = 0,
  transitionMode = "dolly",
  perspective = 1400,
  maxRotateDeg = 2.2,
  driftPx = 14,
  dollyScale = 0.036,
  preserveTopEdge = false,
  children,
}) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = sceneStartFrame + localFrame;
  const safeDuration = Math.max(1, durationInFrames - 1);
  const progress = clamp(localFrame / safeDuration, 0, 1);
  const dir = sceneIndex % 2 === 0 ? 1 : -1;
  const origin = preserveTopEdge ? "50% 0%" : "50% 46%";

  // Lock frame 0 of the opening scene to neutral for crisp first-frame completeness.
  if (transitionMode === "none" || (sceneIndex === 0 && localFrame === 0)) {
    return (
      <AbsoluteFill
        data-camera-rig="25d"
        style={{
          perspective: `${perspective}px`,
          perspectiveOrigin: origin,
          overflow: "hidden",
        }}
      >
        <AbsoluteFill
          style={{
            transformStyle: "preserve-3d",
            transformOrigin: origin,
            transform: "translate3d(0px, 0px, 0px) rotateX(0deg) rotateY(0deg) scale(1)",
          }}
        >
          {children}
        </AbsoluteFill>
      </AbsoluteFill>
    );
  }

  const enterSpring = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: { damping: 21, stiffness: 155, mass: 0.85 },
  });
  const enterRemain = 1 - clamp(enterSpring, 0, 1.04);

  const dollySpring = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: { damping: 30, stiffness: 46, mass: 1.2 },
  });
  const dollyBlend = clamp(0.55 * dollySpring + 0.45 * progress, 0, 1);

  // Subtle lateral drift + breathing yaw/pitch driven purely by deterministic frame progress.
  const driftPhase = sceneIndex * 1.15;
  const driftX = Math.sin(progress * Math.PI * 1.35 + driftPhase) * driftPx * dir;
  const driftY = Math.cos(progress * Math.PI + driftPhase * 0.5) * (driftPx * 0.42);
  const driftRotY =
    Math.sin(progress * Math.PI * 1.2 + driftPhase) * Math.min(1.4, maxRotateDeg * 0.58) * dir;
  const driftRotX =
    Math.cos(progress * Math.PI + driftPhase * 0.6) * Math.min(1.0, maxRotateDeg * 0.4);

  // Optional gentle micro-beat parallax nudge.
  let beatZ = 0;
  let beatRotY = 0;
  let beatRotX = 0;
  if (microBeats.length > 0) {
    const activeIdx = getActiveMicroBeatIndex(microBeats, globalFrame);
    const activeBeat = microBeats[activeIdx];
    const beatElapsed = Math.max(0, globalFrame - (activeBeat?.frame ?? sceneStartFrame));
    const beatSpring = spring({
      frame: beatElapsed,
      fps,
      config: {
        damping: activeBeat?.intensity === "breathe" ? 26 : 17,
        stiffness: activeBeat?.intensity === "breathe" ? 80 : 165,
        mass: 0.9,
      },
    });
    const beatSide = activeIdx % 2 === 0 ? 1 : -1;
    const strength = activeBeat?.intensity === "breathe" ? 0.45 : 0.9;
    beatZ = interpolate(beatSpring, [0, 1], [0, 14 * strength]);
    beatRotY = interpolate(beatSpring, [0, 1], [beatSide * 0.75 * strength, 0]);
    beatRotX = interpolate(beatSpring, [0, 1], [0.55 * strength, 0]);
  }

  let x = driftX;
  let y = driftY;
  let z = dollyBlend * 24 + beatZ;
  let rotX = driftRotX + beatRotX;
  let rotY = driftRotY + beatRotY;
  let scale = 1 + dollyBlend * dollyScale;

  if (transitionMode === "whip") {
    x += dir * 92 * enterRemain;
    rotY += -dir * Math.min(3.4, maxRotateDeg * 1.45) * enterRemain;
    scale *= 1 - 0.025 * Math.max(0, enterRemain);
  } else if (transitionMode === "zoom") {
    z += -82 * enterRemain;
    rotX += Math.min(2.6, maxRotateDeg * 1.1) * enterRemain;
    scale *= 1 - 0.032 * Math.max(0, enterRemain);
  } else if (transitionMode === "orbit") {
    rotY = dir * maxRotateDeg * (1 - 2 * progress) * 0.9 + beatRotY;
    x = dir * driftPx * 1.15 * Math.sin(progress * Math.PI);
    z += 18 * Math.sin(progress * Math.PI);
  } else {
    // "dolly": restrained editorial push-in with subtle settle tilt.
    rotX += Math.min(1.4, maxRotateDeg * 0.65) * enterRemain;
    y += 14 * enterRemain;
  }

  // Clamp all angles and keep top-edge progress bars fully inside viewport when requested.
  rotX = clamp(rotX, -3.6, 3.6);
  rotY = clamp(rotY, -3.6, 3.6);
  x = clamp(x, -110, 110);
  if (preserveTopEdge) {
    y = Math.max(0, y);
    rotX = clamp(rotX, -1.2, 1.8);
    scale = clamp(scale, 0.98, 1.03);
  } else {
    scale = clamp(scale, 0.96, 1.08);
  }

  return (
    <AbsoluteFill
      data-camera-rig="25d"
      style={{
        perspective: `${perspective}px`,
        perspectiveOrigin: origin,
        overflow: "hidden",
      }}
    >
      <AbsoluteFill
        style={{
          transformStyle: "preserve-3d",
          transformOrigin: origin,
          transform: `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, ${z.toFixed(2)}px) rotateX(${rotX.toFixed(3)}deg) rotateY(${rotY.toFixed(3)}deg) scale(${scale.toFixed(4)})`,
        }}
      >
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export interface Plane25DProps {
  depth?: number;
  translateX?: number;
  translateY?: number;
  rotateX?: number;
  rotateY?: number;
  scale?: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}

/**
 * Elevates a child card or graphic layer along the Z axis inside CameraRig25D.
 */
export const Plane25D: React.FC<Plane25DProps> = ({
  depth = 0,
  translateX = 0,
  translateY = 0,
  rotateX = 0,
  rotateY = 0,
  scale = 1,
  style,
  children,
}) => {
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        pointerEvents: "none",
        ...style,
        transform: `translate3d(${translateX.toFixed(2)}px, ${translateY.toFixed(2)}px, ${depth.toFixed(2)}px) rotateX(${rotateX.toFixed(2)}deg) rotateY(${rotateY.toFixed(2)}deg) scale(${scale.toFixed(4)})`,
      }}
    >
      {children}
    </div>
  );
};
