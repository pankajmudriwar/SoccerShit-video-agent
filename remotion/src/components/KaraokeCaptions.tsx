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
        bottom: 36,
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
          padding: "14px 26px",
          borderRadius: 18,
          border: "2px solid rgba(255, 255, 255, 0.14)",
          maxWidth: 1440,
        }}
      >
        {(() => {
          const words = activeGroup.words;
          let active = words.findIndex((word) => t >= word.start - 0.02 && t <= word.end + 0.08);
          if (active < 0) active = words.findIndex((word) => word.start > t);
          if (active < 0) active = Math.max(0, words.length - 1);
          const start = Math.max(0, Math.min(active - 2, Math.max(0, words.length - 6)));
          return words.slice(start, start + 6);
        })().map((wObj, idx) => {
          const isActive = t >= wObj.start - 0.02 && t <= wObj.end + 0.08;
          return (
            <span
              key={`${idx}-${wObj.w}`}
              style={{
                fontSize: 32,
                fontWeight: isActive ? 900 : 700,
                lineHeight: 1.18,
                padding: "4px 12px",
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
