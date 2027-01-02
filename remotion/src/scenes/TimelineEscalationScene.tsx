import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { isTargetRevealed, PALETTE, type SceneProps } from "../types";

export const TimelineEscalationScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const milestones = (
    scene.milestones && scene.milestones.length >= 2 ? scene.milestones : []
  ).slice(0, 4);

  if (milestones.length < 2) {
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
          <div style={{ fontSize: 56, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
            {scene.headline}
          </div>
          {scene.sublabel && (
            <div style={{ fontSize: 28, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 18 }}>
              {scene.sublabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  const spineStart = mbs[0]?.frame ?? scene.startFrame;
  const spineProg = spring({
    frame: Math.max(0, globalFrame - spineStart),
    fps,
    config: { damping: 20, stiffness: 120, mass: 0.9 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 100px 168px 100px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 28,
      }}
    >
      <div>
        <div style={{ fontSize: 50, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
          {scene.headline}
        </div>
        {scene.sublabel && (
          <div style={{ fontSize: 24, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 6 }}>
            {scene.sublabel}
          </div>
        )}
      </div>

      {/* Horizontal spine + sequential milestone cards */}
      <div
        style={{
          flex: 1,
          position: "relative",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            position: "relative",
            height: 8,
            backgroundColor: "rgba(15, 23, 42, 0.12)",
            borderRadius: 999,
            marginBottom: 38,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${Math.round(spineProg * 100)}%`,
              height: "100%",
              backgroundColor: PALETTE.indigo,
              borderRadius: 999,
            }}
          />
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: `repeat(${milestones.length}, 1fr)`,
            gap: 24,
          }}
        >
          {milestones.map((ms, idx) => {
            const revealed = isTargetRevealed(mbs, idx, globalFrame);
            const cueFrame = mbs[Math.min(idx, mbs.length - 1)]?.frame ?? scene.startFrame;
            const popSpring = revealed
              ? spring({
                  frame: Math.max(0, globalFrame - cueFrame),
                  fps,
                  config: { damping: 16, stiffness: 180, mass: 0.8 },
                })
              : 0;
            const isInflection = Boolean(ms.is_inflection);

            return (
              <div
                key={`${idx}-${ms.stage_label}`}
                style={{
                  backgroundColor: isInflection ? "#FFF7ED" : PALETTE.card,
                  border: `3px solid ${isInflection ? PALETTE.terracotta : revealed ? PALETTE.indigo : PALETTE.border}`,
                  borderRadius: 24,
                  padding: "30px 26px",
                  boxShadow: "0 10px 24px rgba(15, 23, 42, 0.07)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                  opacity: revealed ? 1 : 0.4,
                  transform: `translate3d(0, ${((1 - popSpring) * 18).toFixed(1)}px, 0) scale(${(0.95 + 0.05 * popSpring).toFixed(3)})`,
                }}
              >
                <div
                  style={{
                    width: "fit-content",
                    backgroundColor: isInflection ? PALETTE.terracotta : PALETTE.ink,
                    color: "#FFFFFF",
                    fontSize: 17,
                    fontWeight: 900,
                    letterSpacing: "0.08em",
                    padding: "6px 14px",
                    borderRadius: 999,
                  }}
                >
                  {ms.stage_label.toUpperCase()}
                </div>
                <div style={{ fontSize: 30, fontWeight: 900, color: PALETTE.ink, lineHeight: 1.18 }}>
                  {ms.title}
                </div>
                {ms.detail && (
                  <div style={{ fontSize: 21, fontWeight: 600, color: PALETTE.inkMuted, lineHeight: 1.35 }}>
                    {ms.detail}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
