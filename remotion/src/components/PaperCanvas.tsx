import React from "react";
import { AbsoluteFill } from "remotion";
import { PALETTE } from "../types";

export const PaperCanvas: React.FC<{
  children?: React.ReactNode;
  surface?: string; background?:string;
}> = ({ children, surface,background }) => {
  const dark = surface === "obsidian";
  return (
    <AbsoluteFill
      style={{
        backgroundColor: PALETTE.paper,
        color: PALETTE.ink,
        fontFamily:
          '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        overflow: "hidden",
      }}
    >
      <svg
        width="1920"
        height="1080"
        viewBox="0 0 1920 1080"
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
        }}
      >
        <defs>
          <linearGradient
            id={dark ? "inkWash" : "paperWash"}
            x1="0"
            y1="0"
            x2="1"
            y2="1"
          >
            <stop
              offset="0%"
              stopColor={surface === "obsidian" ? "#0B1120" : PALETTE.paper}
            />
            <stop
              offset="100%"
              stopColor={surface === "obsidian" ? "#15243A" : PALETTE.paperAlt}
            />
          </linearGradient>
          <pattern
            id="editorialDotGrid"
            width="24"
            height="24"
            patternUnits="userSpaceOnUse"
          >
            <circle cx="12" cy="12" r="1.4" fill="rgba(15, 23, 42, 0.11)" />
          </pattern>
        </defs>
        <rect
          width="1920"
          height="1080"
          fill={background??(dark ? "url(#inkWash)" : "url(#paperWash)")}
        />
        <rect width="1920" height="1080" fill="url(#editorialDotGrid)" />
      </svg>
      {children}
    </AbsoluteFill>
  );
};
