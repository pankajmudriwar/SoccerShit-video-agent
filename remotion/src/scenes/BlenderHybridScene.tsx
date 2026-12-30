import React from "react";
import {
  AbsoluteFill,
  Loop,
  OffthreadVideo,
  staticFile,
  useVideoConfig,
} from "remotion";
import { resolveTheme } from "../theme";
import type { LongformProps, SceneProps } from "../types";

export const BlenderHybridScene: React.FC<{
  scene: SceneProps;
  theme?: LongformProps["themePreset"];
}> = ({ scene, theme }) => {
  const { fps } = useVideoConfig();
  const clip = scene.blenderClip;
  if (!clip) {
    return null;
  }

  const c = resolveTheme(theme, scene);
  const startFrom = Math.max(0, Math.round((clip.startSec ?? 0) * fps));
  // OffthreadVideo does not natively loop; wrap in Remotion <Loop> for seamless 4s clip playback.
  const clipFrames = Math.max(1, Math.round((clip.durationSec || 4) * fps));
  const chapterLabel = (scene.act_title || scene.kicker || "3D Cutaway").trim();
  const captionSafe = clip.captionSafe !== false;

  return (
    <AbsoluteFill
      data-scene="blender-hybrid"
      style={{
        backgroundColor: "#0B1120",
        color: "#F8FAFC",
        fontFamily: c.font,
        overflow: "hidden",
      }}
    >
      {/* Strictly muted so Remotion never double-mixes clip audio with master narration/BGM */}
      <Loop durationInFrames={clipFrames}>
        <OffthreadVideo
          muted
          transparent={false}
          src={staticFile(clip.src)}
          startFrom={startFrom}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
          }}
        />
      </Loop>

      {/* Top gradient scrim for chapter badge & headline legibility */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "linear-gradient(180deg, rgba(11, 17, 32, 0.72) 0%, rgba(11, 17, 32, 0.16) 30%, rgba(11, 17, 32, 0.0) 58%, rgba(11, 17, 32, " +
            (captionSafe ? "0.78" : "0.42") +
            ") 100%)",
        }}
      />

      {/* Top metadata badges: chapter badge + optional simplifiedBadge */}
      <div
        style={{
          position: "absolute",
          top: 56,
          left: 72,
          right: 72,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 16,
          pointerEvents: "none",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            padding: "10px 22px",
            borderRadius: 999,
            backgroundColor: "rgba(15, 23, 42, 0.82)",
            border: `2px solid ${c.accent}`,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: "0.02em",
            color: "#F8FAFC",
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: 999,
              backgroundColor: c.accent,
              display: "inline-block",
            }}
          />
          {chapterLabel}
        </div>

        {clip.simplifiedBadge ? (
          <div
            data-badge="simplified-3d"
            style={{
              display: "inline-flex",
              alignItems: "center",
              padding: "10px 20px",
              borderRadius: 999,
              backgroundColor: "rgba(15, 23, 42, 0.76)",
              border: "1.5px solid rgba(248, 250, 252, 0.34)",
              fontSize: 20,
              fontWeight: 600,
              color: "#E2E8F0",
            }}
          >
            {clip.simplifiedBadge}
          </div>
        ) : null}
      </div>

      {/* Headline band clear of bottom KaraokeCaptions safe zone */}
      {scene.headline ? (
        <div
          style={{
            position: "absolute",
            left: 72,
            right: 72,
            top: 132,
            maxWidth: 1320,
            fontSize: 54,
            fontWeight: 800,
            lineHeight: 1.1,
            color: "#F8FAFC",
            textShadow: "0 4px 20px rgba(0, 0, 0, 0.55)",
            pointerEvents: "none",
          }}
        >
          {scene.headline}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
