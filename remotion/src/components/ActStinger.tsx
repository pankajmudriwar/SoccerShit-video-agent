import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { PALETTE, type SceneProps } from "../types";

export const ActStinger: React.FC<{
  scenes: SceneProps[];
  durationInFrames: number;
  actsMeta?: Array<{ act_index: number; title: string; short_stinger_title?: string; start_sec: number; end_sec: number }>;
}> = ({ scenes, durationInFrames, actsMeta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const tSec = frame / fps;

  const pct = Math.min(100, Math.max(0, (frame / Math.max(1, durationInFrames - 1)) * 100));

  // Find current scene
  let curScene = scenes[0];
  for (let i = 0; i < scenes.length; i++) {
    if (frame >= scenes[i].startFrame) {
      curScene = scenes[i];
    }
  }

  const orderedActs = [...(actsMeta || [])].sort((a, b) => a.start_sec - b.start_sec);
  let actNumber = 0;
  let actTitle = "";
  let actStart = 0;
  for (let i = 0; i < orderedActs.length; i++) {
    if (tSec + 0.001 >= orderedActs[i].start_sec) {
      actNumber = i + 1;
      actTitle = orderedActs[i].short_stinger_title || orderedActs[i].title;
      actStart = orderedActs[i].start_sec;
    }
  }
  const hasActs = orderedActs.length > 0;
  const stinger = hasActs
    ? actNumber >= 2
      ? { badge: `ACT ${String(actNumber).padStart(2, "0")}`, title: actTitle || curScene?.stinger?.title || "" }
      : null
    : curScene?.stinger;
  const localSec = hasActs
    ? tSec - actStart
    : curScene
      ? tSec - curScene.start_sec
      : 99;
  const showStinger = hasActs
    ? Boolean(stinger && actNumber >= 2 && localSec >= 0 && localSec <= 1.25)
    : Boolean(stinger && curScene && (curScene.act_index ?? 1) >= 2 && localSec >= 0 && localSec <= 1.25);

  const slideProg = showStinger
    ? spring({
        frame: Math.max(0, frame - Math.round((hasActs ? actStart : curScene?.start_sec ?? 0) * fps)),
        fps,
        config: { damping: 20, stiffness: 190, mass: 0.8 },
      })
    : 0;
  const fadeOut = showStinger ? interpolate(localSec, [0.95, 1.25], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 0;

  const isFinal = Boolean(curScene?.is_final_beat);

  return (
    <div
      data-hud="act-stinger"
      style={{
        position: "absolute",
        inset: 0,
        pointerEvents: "none",
      }}
    >
      {/* Thin top progress bar */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: 6,
          backgroundColor: "rgba(15, 23, 42, 0.08)",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${pct.toFixed(2)}%`,
            backgroundColor: PALETTE.indigo,
          }}
        />
      </div>

      {/* 1.2s corner ribbon on Acts 2-6 (ZERO static title slides) */}
      {showStinger && stinger && (
        <div
          style={{
            position: "absolute",
            top: 78,
            left: 64,
            display: "inline-flex",
            alignItems: "center",
            gap: 14,
            backgroundColor: PALETTE.card,
            border: `2px solid ${PALETTE.border}`,
            borderRadius: 999,
            padding: "10px 22px 10px 12px",
            opacity: fadeOut,
            transform: `translate3d(${interpolate(slideProg, [0, 1], [-36, 0]).toFixed(1)}px, 0, 0)`,
          }}
        >
          <span
            style={{
              backgroundColor: PALETTE.ink,
              color: "#FFFFFF",
              fontSize: 18,
              fontWeight: 900,
              letterSpacing: "0.08em",
              padding: "6px 14px",
              borderRadius: 999,
            }}
          >
            {stinger.badge}
          </span>
          <span
            style={{
              color: PALETTE.ink,
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: "-0.01em",
            }}
          >
            {stinger.title}
          </span>
        </div>
      )}

      {/* Finale hold attribution pill */}
      {isFinal && (
        <div
          style={{
            position: "absolute",
            top: 78,
            right: 64,
            backgroundColor: PALETTE.ink,
            color: "#FFFFFF",
            fontSize: 20,
            fontWeight: 800,
            padding: "10px 22px",
            borderRadius: 999,
            letterSpacing: "0.02em",
          }}
        >
          FetchUp • Technology
        </div>
      )}
    </div>
  );
};
