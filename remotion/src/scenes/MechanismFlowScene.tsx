import React, { useEffect, useRef, useState } from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { getActiveMicroBeatIndex, PALETTE, type SceneProps } from "../types";

const fitWords = (text: string, maxChars: number): string => {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= maxChars) return clean;
  const words = clean.split(" ");
  let fitted = "";
  for (const word of words) {
    const next = fitted ? `${fitted} ${word}` : word;
    if (fitted && next.length > maxChars) break;
    fitted = next;
  }
  return fitted || clean;
};

export const MechanismFlowScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const nodes = (scene.nodes && scene.nodes.length >= 2 ? scene.nodes : []).slice(0, 4);

  if (nodes.length < 2) {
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
          {scene.sublabel && (
            <div style={{ fontSize: 28, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 18 }}>
              {scene.sublabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  const isBypass = scene.flow_mode === "bypass" && nodes.length >= 3;

  // Compute node X coordinates cleanly across 1420x420 viewBox
  const startX = 190;
  const endX = 1230;
  const spacing = (endX - startX) / Math.max(1, nodes.length - 1);
  const pts = nodes.map((_, i) => ({
    x: startX + i * spacing,
    y: isBypass && i === 1 ? 300 : 210,
  }));

  const bypassPathD =
    isBypass && pts.length >= 3
      ? `M ${pts[0].x} ${pts[0].y} C ${(pts[0].x + pts[pts.length - 1].x) * 0.35} 55, ${(pts[0].x + pts[pts.length - 1].x) * 0.65} 55, ${pts[pts.length - 1].x} ${pts[pts.length - 1].y}`
      : "";

  const mainPathD = pts.reduce((acc, pt, i) => {
    if (i === 0) return `M ${pt.x} ${pt.y}`;
    const prev = pts[i - 1];
    const cx = (prev.x + pt.x) / 2;
    return `${acc} C ${cx} ${prev.y - 45}, ${cx} ${pt.y + 45}, ${pt.x} ${pt.y}`;
  }, "");

  const activePathD = isBypass ? bypassPathD : mainPathD;
  const pathRef = useRef<SVGPathElement | null>(null);
  const [pathLen, setPathLen] = useState(900);

  useEffect(() => {
    if (pathRef.current) {
      try {
        const len = pathRef.current.getTotalLength();
        if (Number.isFinite(len) && len > 20) {
          setPathLen(len);
        }
      } catch {
        // fallback 900
      }
    }
  }, [activePathD]);

  const drawStart = mbs[0]?.frame ?? scene.startFrame;
  const drawProg = spring({
    frame: Math.max(0, globalFrame - drawStart),
    fps,
    config: { damping: 20, stiffness: 110, mass: 1 },
  });

  // Continuously traveling orb along path via getPointAtLength
  const orbDist = (((localFrame * 14) % Math.max(100, pathLen)) + pathLen) % Math.max(100, pathLen);
  let orbPos = { x: pts[0].x, y: pts[0].y };
  if (pathRef.current) {
    try {
      const p = pathRef.current.getPointAtLength(orbDist);
      orbPos = { x: p.x, y: p.y };
    } catch {
      const frac = orbDist / Math.max(1, pathLen);
      orbPos = {
        x: interpolate(frac, [0, 1], [pts[0].x, pts[pts.length - 1].x]),
        y: pts[0].y,
      };
    }
  }

  const activeStep = getActiveMicroBeatIndex(mbs, globalFrame);

  const toneColor = (tone?: string) => {
    if (tone === "danger") return PALETTE.crimson;
    if (tone === "success") return PALETTE.emerald;
    if (tone === "accent") return PALETTE.indigo;
    return PALETTE.ink;
  };

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 100px 168px 100px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 24,
      }}
    >
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 32 }}>
        <div>
          <div style={{ fontSize: 52, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
            {scene.headline}
          </div>
          {scene.sublabel && (
            <div style={{ fontSize: 24, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 6 }}>
              {scene.sublabel}
            </div>
          )}
        </div>

        {(scene.metric_before || scene.metric_after) && (
          <div style={{ display: "flex", gap: 16 }}>
            {scene.metric_before && (
              <div
                style={{
                  backgroundColor: "#FEF2F2",
                  border: `2px solid ${PALETTE.crimson}`,
                  color: PALETTE.crimson,
                  padding: "10px 20px",
                  borderRadius: 16,
                  fontSize: 22,
                  fontWeight: 800,
                }}
              >
                {scene.metric_before}
              </div>
            )}
            {scene.metric_after && (
              <div
                style={{
                  backgroundColor: "#ECFDF5",
                  border: `2px solid ${PALETTE.emerald}`,
                  color: PALETTE.emerald,
                  padding: "10px 20px",
                  borderRadius: 16,
                  fontSize: 22,
                  fontWeight: 800,
                }}
              >
                {scene.metric_after}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Flow diagram canvas */}
      <div
        style={{
          flex: 1,
          backgroundColor: PALETTE.card,
          border: `2px solid ${PALETTE.border}`,
          borderRadius: 30,
          padding: 28,
          boxShadow: "0 12px 28px rgba(15, 23, 42, 0.07)",
          position: "relative",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <svg viewBox="0 0 1420 420" style={{ width: "100%", height: "100%" }}>
          {/* Base muted connector wire visible at frame 0 (zero floating disconnected wires) */}
          <path
            d={activePathD}
            fill="none"
            stroke="rgba(15, 23, 42, 0.14)"
            strokeWidth="7"
            strokeLinecap="round"
          />

          {/* Sequentially animated active wire */}
          <path
            ref={pathRef}
            d={activePathD}
            fill="none"
            stroke={isBypass ? PALETTE.emerald : PALETTE.indigo}
            strokeWidth="7"
            strokeLinecap="round"
            strokeDasharray={pathLen}
            strokeDashoffset={pathLen * (1 - drawProg)}
          />

          {/* Traveling data/money orb */}
          <circle
            cx={orbPos.x}
            cy={orbPos.y}
            r="12"
            fill={PALETTE.terracotta}
            stroke="#FFFFFF"
            strokeWidth="4"
          />

          {/* All nodes visible from frame 0 in muted state; highlight sequentially */}
          {nodes.map((node, i) => {
            const pt = pts[i];
            const isHighlighted = activeStep >= i || i === 0;
            const c = toneColor(node.tone);
            const struckOut = isBypass && i === 1 && activeStep >= 1;
            const cardW = 260;
            const cardH = 128;

            return (
              <g
                key={`${i}-${node.label}`}
                transform={`translate(${pt.x - cardW / 2}, ${pt.y - cardH / 2})`}
                opacity={struckOut ? 0.55 : isHighlighted ? 1 : 0.65}
              >
                <rect
                  x="0"
                  y="0"
                  width={cardW}
                  height={cardH}
                  rx="20"
                  fill="#FFFFFF"
                  stroke={isHighlighted ? c : "rgba(15, 23, 42, 0.22)"}
                  strokeWidth={isHighlighted ? "4" : "2"}
                />
                <circle cx="32" cy="34" r="14" fill={c} />
                <text
                  x="32"
                  y="40"
                  textAnchor="middle"
                  fill="#FFFFFF"
                  fontSize="16"
                  fontWeight="800"
                >
                  {i + 1}
                </text>
                <text
                  x="58"
                  y="41"
                  fill={PALETTE.ink}
                  fontSize="21"
                  fontWeight="800"
                >
                  {fitWords(node.label, 18)}
                </text>
                {node.sub && (
                  <text
                    x="22"
                    y="88"
                    fill={PALETTE.inkMuted}
                    fontSize="19"
                    fontWeight="600"
                  >
                    {fitWords(node.sub, 24)}
                  </text>
                )}
                {struckOut && (
                  <line
                    x1="14"
                    y1={cardH - 18}
                    x2={cardW - 14}
                    y2="18"
                    stroke={PALETTE.crimson}
                    strokeWidth="6"
                    strokeLinecap="round"
                  />
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};
