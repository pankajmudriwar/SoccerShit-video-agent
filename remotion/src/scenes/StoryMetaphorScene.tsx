import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { MechanismFlowScene } from "./MechanismFlowScene";
import { PALETTE, type SceneProps } from "../types";

const sanitizeSvgMarkup = (raw: string): string => {
  const s = (raw || "").trim();
  if (!s.includes("<svg")) return "";
  return s
    .replace(/<script[\s\S]*?<\/script>/gi, "")
    .replace(/<foreignObject[\s\S]*?<\/foreignObject>/gi, "")
    .replace(/<image\b[^>]*\/?>/gi, "")
    .replace(/\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "")
    .replace(/\s+(?:xlink:)?href\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "")
    .replace(/javascript:/gi, "");
};

/**
 * Renders sanitized director `svg_markup` inside a framed Light Studio canvas,
 * falling back to `MechanismFlowScene` ONLY when >= 2 real nodes exist, or a
 * clean grounded headline card (zero fake placeholder labels).
 */
export const StoryMetaphorScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sanitizedSvg = sanitizeSvgMarkup(scene.svg_markup || "");
  const enter = spring({
    frame: Math.max(0, localFrame),
    fps,
    config: { damping: 20, stiffness: 130, mass: 0.9 },
  });

  if (sanitizedSvg) {
    const caption = (scene.metaphor_caption || scene.sublabel || "").trim();
    const safeSpan = Math.max(1, scene.durationInFrames - scene.transitionOutFrames);
    const driftY = Math.sin((localFrame / safeSpan) * Math.PI * 2) * 4;
    return (
      <div
        style={{
          width: "100%",
          height: "100%",
          padding: "98px 104px 168px 104px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 22,
        }}
      >
        <div>
          <div style={{ fontSize: 52, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
            {scene.headline}
          </div>
          {caption && (
            <div style={{ fontSize: 25, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 8 }}>
              {caption}
            </div>
          )}
        </div>
        <div
          style={{
            flex: 1,
            backgroundColor: PALETTE.card,
            border: `2px solid ${PALETTE.border}`,
            borderRadius: 30,
            padding: 32,
            boxShadow: "0 12px 28px rgba(15, 23, 42, 0.07)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            opacity: Math.min(1, enter * 1.25),
            transform: `translate3d(0, ${((1 - enter) * 18 + driftY).toFixed(2)}px, 0)`,
          }}
          dangerouslySetInnerHTML={{ __html: sanitizedSvg }}
        />
      </div>
    );
  }

  if (scene.nodes && scene.nodes.length >= 2) {
    return (
      <MechanismFlowScene
        scene={{
          ...scene,
          sublabel: scene.metaphor_caption || scene.sublabel,
        }}
      />
    );
  }

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 110px 172px 110px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: 24,
      }}
    >
      <div
        style={{
          backgroundColor: PALETTE.card,
          border: `2px solid ${PALETTE.border}`,
          borderRadius: 28,
          padding: "56px 64px",
          boxShadow: "0 12px 28px rgba(15, 23, 42, 0.07)",
        }}
      >
        <div style={{ fontSize: 58, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
          {scene.headline}
        </div>
        {(scene.metaphor_caption || scene.sublabel) && (
          <div style={{ fontSize: 28, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 18 }}>
            {scene.metaphor_caption || scene.sublabel}
          </div>
        )}
      </div>
    </div>
  );
};
