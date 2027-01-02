import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { getActiveMicroBeatIndex, PALETTE, type SceneProps } from "../types";

export const EditorialHookScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const parseNumStrict = (raw: string | undefined): number | null => {
    const cleaned = String(raw || "").replace(/[^0-9.\-]/g, "");
    if (!cleaned) return null;
    const parsed = Number.parseFloat(cleaned);
    return Number.isFinite(parsed) ? parsed : null;
  };

  const parsedStart = parseNumStrict(scene.start_num);
  const parsedEnd = parseNumStrict(scene.end_num);
  const hasOdometer = parsedStart !== null && parsedEnd !== null && parsedEnd !== 0;
  const startNum = parsedStart ?? 0;
  const endNum = parsedEnd ?? 0;
  const unit = (scene.unit || "").trim();
  const emphasis = (scene.emphasis_text || "").trim();
  const badgeText = (scene.badge_text || "INVESTIGATION").trim();

  // Strictly full contrast at frame = 0 (ZERO white fade-in, ZERO logo intro)
  const odometerStart = mbs[0]?.frame ?? scene.startFrame;
  const odoProg = spring({
    frame: Math.max(0, globalFrame - odometerStart),
    fps,
    config: { damping: 18, stiffness: 120, mass: 0.9 },
  });
  const currentNum = Math.round(interpolate(odoProg, [0, 1], [startNum, endNum]));

  // Contradiction/slash beat (clamped <= int(2.85*fps) in Beat 2)
  const slashBeat = mbs.find((m, idx) => idx >= 1) ?? mbs[0];
  const slashTriggered = slashBeat ? globalFrame >= slashBeat.frame : false;
  const slashProg = slashTriggered
    ? spring({
        frame: Math.max(0, globalFrame - (slashBeat?.frame ?? 0)),
        fps,
        config: { damping: 15, stiffness: 200, mass: 0.7 },
      })
    : 0;

  const badgeBeat = mbs[mbs.length - 1];
  const badgeScale =
    badgeBeat && globalFrame >= badgeBeat.frame
      ? spring({
          frame: Math.max(0, globalFrame - badgeBeat.frame),
          fps,
          config: { damping: 14, stiffness: 220, mass: 0.7 },
        })
      : 1;

  const activeStep = getActiveMicroBeatIndex(mbs, globalFrame);
  const beatFrame = mbs[Math.max(0, activeStep)]?.frame ?? scene.startFrame;
  const beatProg = spring({
    frame: Math.max(0, globalFrame - beatFrame),
    fps,
    config: { damping: 16, stiffness: 140, mass: 0.85 },
  });
  const drift = Math.sin(localFrame / Math.max(8, fps * 0.55)) * 10;
  const underline = interpolate(localFrame, [0, Math.max(12, fps)], [0.18, 1], {
    extrapolateRight: "clamp",
  });
  const accentShift = interpolate(beatProg, [0, 1], [0, 18]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "102px 110px 172px 110px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
        gap: 34,
        opacity: 1,
        transform: `translateY(${drift.toFixed(2)}px) scale(${(1 + beatProg * 0.012).toFixed(4)})`,
      }}
    >
      {/* Top stamp badge */}
      <div
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 14,
          backgroundColor: PALETTE.ink,
          color: "#FFFFFF",
          fontSize: 22,
          fontWeight: 900,
          letterSpacing: "0.08em",
          padding: "12px 26px",
          borderRadius: 999,
          transform: `scale(${interpolate(badgeScale, [0, 1], [0.92, 1.04]).toFixed(3)}) translateX(${accentShift.toFixed(2)}px)`,
          boxShadow: "0 8px 18px rgba(15, 23, 42, 0.14)",
        }}
      >
        <span
          style={{
            width: 12,
            height: 12,
            borderRadius: 999,
            backgroundColor: PALETTE.terracotta,
          }}
        />
        {badgeText.toUpperCase()}
      </div>

      {/* Main editorial card */}
      <div
        style={{
          width: "100%",
          maxWidth: 1520,
          backgroundColor: PALETTE.card,
          border: `2px solid ${PALETTE.border}`,
          borderRadius: 32,
          padding: "56px 68px",
          boxShadow: "0 14px 32px rgba(15, 23, 42, 0.08)",
          display: "grid",
          gridTemplateColumns: "1.1fr 0.9fr",
          gap: 52,
          alignItems: "center",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div
            style={{
              fontSize: 64,
              fontWeight: 900,
              lineHeight: 1.08,
              letterSpacing: "-0.03em",
              color: PALETTE.ink,
            }}
          >
            {scene.headline}
          </div>
          <div
            style={{
              width: `${Math.round(underline * 100)}%`,
              maxWidth: 520,
              height: 8,
              borderRadius: 999,
              backgroundColor: PALETTE.terracotta,
            }}
          />

          {emphasis && (
            <div
              style={{
                position: "relative",
                display: "inline-flex",
                alignItems: "center",
                width: "fit-content",
                padding: "10px 24px",
                marginTop: 4,
              }}
            >
              <span
                style={{
                  fontSize: 40,
                  fontWeight: 900,
                  color: slashTriggered ? PALETTE.crimson : PALETTE.inkMuted,
                  letterSpacing: "-0.02em",
                }}
              >
                {emphasis}
              </span>
              {/* Animated SVG crimson slash + circle when Beat 2 fires */}
              <svg
                viewBox="0 0 420 92"
                style={{
                  position: "absolute",
                  inset: -8,
                  width: "calc(100% + 16px)",
                  height: "calc(100% + 16px)",
                  pointerEvents: "none",
                  overflow: "visible",
                }}
              >
                <ellipse
                  cx="210"
                  cy="46"
                  rx="200"
                  ry="38"
                  fill="none"
                  stroke={PALETTE.crimson}
                  strokeWidth="5"
                  strokeDasharray="1200"
                  strokeDashoffset={1200 * (1 - slashProg)}
                  opacity={slashTriggered ? 0.92 : 0}
                />
                <line
                  x1="22"
                  y1="72"
                  x2="398"
                  y2="20"
                  stroke={PALETTE.crimson}
                  strokeWidth="7"
                  strokeLinecap="round"
                  strokeDasharray="420"
                  strokeDashoffset={420 * (1 - slashProg)}
                  opacity={slashTriggered ? 1 : 0}
                />
              </svg>
            </div>
          )}

          {scene.sublabel && (
            <div
              style={{
                fontSize: 26,
                fontWeight: 600,
                color: PALETTE.inkMuted,
                lineHeight: 1.35,
              }}
            >
              {scene.sublabel}
            </div>
          )}
        </div>

        {/* Kinetic accent panel keeps the opening moving when no grounded metric exists. */}
        {!hasOdometer && (
          <div
            style={{
              backgroundColor: PALETTE.paper,
              border: `2px solid ${PALETTE.border}`,
              borderRadius: 26,
              padding: "46px 40px",
              minHeight: 280,
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              gap: 18,
            }}
          >
            {[0, 1, 2].map((idx) => {
              const rowProg = spring({
                frame: Math.max(0, localFrame - idx * 6),
                fps,
                config: { damping: 18, stiffness: 130, mass: 0.8 },
              });
              return (
                <div
                  key={idx}
                  style={{
                    height: 18,
                    width: `${Math.round(42 + rowProg * (38 - idx * 8))}%`,
                    borderRadius: 999,
                    backgroundColor: idx === activeStep % 3 ? PALETTE.indigo : PALETTE.border,
                    transform: `translateX(${(rowProg * 16).toFixed(2)}px)`,
                  }}
                />
              );
            })}
          </div>
        )}

        {/* Numeric spring odometer card (only when grounded numbers exist) */}
        {hasOdometer && (
          <div
            style={{
              backgroundColor: PALETTE.paper,
              border: `2px solid ${activeStep >= 1 ? PALETTE.indigo : PALETTE.border}`,
              borderRadius: 26,
              padding: "46px 40px",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 12,
            }}
          >
            <div
              style={{
                fontSize: 18,
                fontWeight: 800,
                letterSpacing: "0.1em",
                color: PALETTE.indigo,
              }}
            >
              MEASURED DELTA
            </div>
            <div
              style={{
                fontSize: 122,
                fontWeight: 900,
                lineHeight: 0.96,
                letterSpacing: "-0.04em",
                color: PALETTE.ink,
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {currentNum}
            </div>
            {unit && (
              <div
                style={{
                  fontSize: 30,
                  fontWeight: 800,
                  color: PALETTE.terracotta,
                }}
              >
                {unit}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
