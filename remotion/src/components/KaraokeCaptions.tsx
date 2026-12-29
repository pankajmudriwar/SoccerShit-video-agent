import {resolveTheme} from "../theme";
import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { PALETTE, type CaptionGroupSchema } from "../types";
import type { z } from "zod";

type CaptionGroup = z.infer<typeof CaptionGroupSchema>;

export const KaraokeCaptions: React.FC<{
  captionGroups: CaptionGroup[];
}> = ({ captionGroups }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  if (!captionGroups || captionGroups.length === 0) {
    return null;
  }

  let activeGroup: CaptionGroup | null = null;
  for (let i = 0; i < captionGroups.length; i++) {
    const g = captionGroups[i];
    if (t >= g.start_sec - 0.04 && t <= g.end_sec + 0.14) {
      activeGroup = g;
      break;
    }
  }

  if (!activeGroup || activeGroup.words.length === 0) {
    return null;
  }

  return (
    <div
      data-hud="karaoke-captions"
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 56,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        paddingLeft: 80,
        paddingRight: 80,
      }}
    >
      <div
        style={{
          display: "inline-flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "center",
          gap: 10,
          backgroundColor: resolveTheme().captionBg,
          color: "#F8FAFC",
          padding: "10px 22px",
          borderRadius: 18,
          border: "2px solid rgba(255, 255, 255, 0.14)",
          maxWidth: 1440,
          maxHeight: 132,
          overflow: "hidden",
        }}
      >
        {activeGroup.words.slice(0, 6).map((wObj, idx) => {
          const isActive = t >= wObj.start - 0.02 && t <= wObj.end + 0.08;
          return (
            <span
              key={`${idx}-${wObj.w}`}
              style={{
                fontSize: 32,
                fontWeight: isActive ? 900 : 700,
                lineHeight: 1.12,
                padding: "2px 10px",
                borderRadius: 10,
                backgroundColor: isActive ? resolveTheme().highlight : "transparent",
                color: resolveTheme().caption,
                letterSpacing: "-0.01em",
              }}
            >
              {wObj.w}
            </span>
          );
        })}
      </div>
    </div>
  );
};
