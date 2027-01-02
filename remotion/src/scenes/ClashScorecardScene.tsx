import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { isTargetRevealed, PALETTE, type SceneProps } from "../types";

export const ClashScorecardScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const leftTitle = (scene.left_title || "").trim();
  const rightTitle = (scene.right_title || "").trim();
  const rows = (scene.rows && scene.rows.length > 0 ? scene.rows : []).slice(0, 4);

  if (rows.length === 0) {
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
          {(scene.verdict_text || scene.sublabel) && (
            <div style={{ fontSize: 28, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 18 }}>
              {scene.verdict_text || scene.sublabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 110px 168px 110px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 22,
      }}
    >
      <div>
        <div style={{ fontSize: 50, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
          {scene.headline}
        </div>
      </div>

      {/* Column headers */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1.1fr 1fr 1fr",
          gap: 22,
          padding: "0 18px",
        }}
      >
        <div style={{ fontSize: 20, fontWeight: 800, color: PALETTE.inkMuted, letterSpacing: "0.08em" }}>
          METRIC
        </div>
        <div style={{ fontSize: 26, fontWeight: 900, color: PALETTE.crimson }}>
          {leftTitle}
        </div>
        <div style={{ fontSize: 26, fontWeight: 900, color: PALETTE.emerald }}>
          {rightTitle}
        </div>
      </div>

      {/* Sequential comparison rows */}
      <div style={{ display: "flex", flexDirection: "column", gap: 16, flex: 1, justifyContent: "center" }}>
        {rows.map((row, rIdx) => {
          const revealed = isTargetRevealed(mbs, rIdx, globalFrame);
          const cueFrame = mbs[Math.min(rIdx, mbs.length - 1)]?.frame ?? scene.startFrame;
          const barSpring = revealed
            ? spring({
                frame: Math.max(0, globalFrame - cueFrame),
                fps,
                config: { damping: 18, stiffness: 160, mass: 0.85 },
              })
            : 0.15;

          const leftPct = Math.max(8, Math.min(100, row.bar_left_pct ?? 60)) * barSpring;
          const rightPct = Math.max(8, Math.min(100, row.bar_right_pct ?? 60)) * barSpring;
          const leftWins = row.winner === "left";
          const rightWins = row.winner === "right";

          return (
            <div
              key={`${rIdx}-${row.label}`}
              style={{
                backgroundColor: PALETTE.card,
                border: `2px solid ${revealed ? PALETTE.border : "rgba(15,23,42,0.06)"}`,
                borderRadius: 22,
                padding: "20px 26px",
                boxShadow: "0 8px 18px rgba(15, 23, 42, 0.05)",
                display: "grid",
                gridTemplateColumns: "1.1fr 1fr 1fr",
                gap: 22,
                alignItems: "center",
                opacity: revealed ? 1 : 0.35,
              }}
            >
              <div style={{ fontSize: 26, fontWeight: 800, color: PALETTE.ink }}>{row.label}</div>

              {/* Left cell */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                  <span style={{ fontSize: 24, fontWeight: 800, color: PALETTE.ink }}>{row.left_val}</span>
                  <svg width="24" height="24" viewBox="0 0 24 24">
                    {leftWins ? (
                      <path d="M5 13l4 4L19 7" fill="none" stroke={PALETTE.emerald} strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
                    ) : (
                      <path d="M6 6l12 12M18 6l-12 12" fill="none" stroke={PALETTE.crimson} strokeWidth="3.2" strokeLinecap="round" />
                    )}
                  </svg>
                </div>
                <div style={{ height: 12, borderRadius: 999, backgroundColor: "#E2E8F0", overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${leftPct.toFixed(1)}%`,
                      height: "100%",
                      borderRadius: 999,
                      backgroundColor: leftWins ? PALETTE.emerald : PALETTE.crimson,
                    }}
                  />
                </div>
              </div>

              {/* Right cell */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                  <span style={{ fontSize: 24, fontWeight: 800, color: PALETTE.ink }}>{row.right_val}</span>
                  <svg width="24" height="24" viewBox="0 0 24 24">
                    {rightWins ? (
                      <path d="M5 13l4 4L19 7" fill="none" stroke={PALETTE.emerald} strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
                    ) : (
                      <path d="M6 6l12 12M18 6l-12 12" fill="none" stroke={PALETTE.crimson} strokeWidth="3.2" strokeLinecap="round" />
                    )}
                  </svg>
                </div>
                <div style={{ height: 12, borderRadius: 999, backgroundColor: "#E2E8F0", overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${rightPct.toFixed(1)}%`,
                      height: "100%",
                      borderRadius: 999,
                      backgroundColor: rightWins ? PALETTE.emerald : PALETTE.indigo,
                    }}
                  />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Unclipped bottom verdict banner */}
      {scene.verdict_text && (
        <div
          style={{
            backgroundColor: PALETTE.ink,
            color: "#FFFFFF",
            borderRadius: 18,
            padding: "16px 28px",
            fontSize: 24,
            fontWeight: 800,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            textAlign: "center",
          }}
        >
          {scene.verdict_text}
        </div>
      )}
    </div>
  );
};
