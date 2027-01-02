import {contrastRatio, readableInk, resolveTheme} from "../theme";
import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { type CaptionGroupSchema } from "../types";
import type { z } from "zod";

type CaptionGroup = z.infer<typeof CaptionGroupSchema>;

const SAFE_INSET = 96;
const MAX_BAR_WIDTH = 1560;

export function captionFontSize(words: string[]): number {
  const chars = words.join(" ").length;
  if (chars > 52) return 24;
  if (chars > 40) return 28;
  return 32;
}

export const KaraokeCaptions: React.FC<{
  captionGroups: CaptionGroup[];
}> = ({ captionGroups }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const theme = resolveTheme();
  const plate = theme.captionBg;
  const ink = readableInk(theme.caption, plate);
  const highlight = contrastRatio(ink, theme.highlight) >= 4.5 ? theme.highlight : "#1E3A8A";

  if (!captionGroups || captionGroups.length === 0) {
    return null;
  }

  let activeGroup: CaptionGroup | null = null;
  for (let i = 0; i < captionGroups.length; i++) {
    const g = captionGroups[i];
    const nextStart = captionGroups[i + 1]?.start_sec;
    // Hold the current line until the next line starts. A lead-in would paint
    // the following scene's caption on this scene's last QA sample.
    const visibleUntil = nextStart ?? g.end_sec + 0.35;
    if (t >= g.start_sec && t < visibleUntil) {
      activeGroup = g;
      break;
    }
  }

  if (!activeGroup || activeGroup.words.length === 0) {
    return null;
  }

  const words = activeGroup.words.slice(0, 6);
  const fontSize = captionFontSize(words.map((word) => word.w));

  return (
    <div
      data-hud="karaoke-captions"
      style={{
        position: "absolute",
        left: SAFE_INSET,
        right: SAFE_INSET,
        bottom: 78,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "center",
          gap: 8,
          backgroundColor: plate,
          color: ink,
          padding: "12px 22px",
          borderRadius: 18,
          border: "2px solid rgba(255, 255, 255, 0.28)",
          maxWidth: MAX_BAR_WIDTH,
          maxHeight: 118,
          overflow: "hidden",
          boxSizing: "border-box",
        }}
      >
        {words.map((wObj, idx) => {
          const isActive = t >= wObj.start - 0.02 && t <= wObj.end + 0.08;
          return (
            <span
              key={`${idx}-${wObj.w}`}
              style={{
                fontSize,
                fontWeight: isActive ? 900 : 700,
                lineHeight: 1.15,
                padding: "2px 8px",
                borderRadius: 10,
                backgroundColor: isActive ? highlight : "transparent",
                color: ink,
                letterSpacing: "-0.01em",
                maxWidth: MAX_BAR_WIDTH - 64,
                overflowWrap: "anywhere",
                wordBreak: "break-word",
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
