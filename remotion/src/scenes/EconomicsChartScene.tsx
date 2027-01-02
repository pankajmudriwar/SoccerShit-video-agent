import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { PALETTE, sanitizeChartColor, type SceneProps } from "../types";

export const EconomicsChartScene: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const localFrame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const globalFrame = scene.startFrame + localFrame;
  const mbs = scene.micro_beats;

  const yUnit = scene.y_unit || "";
  const rawSeries = (scene.series ?? []).filter(
    (s) => (s.raw_points && s.raw_points.length >= 2) || (s.points && s.points.length >= 2),
  );
  const xLabels = scene.x_labels && scene.x_labels.length > 0 ? scene.x_labels : [];

  if (rawSeries.length === 0) {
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
          {(scene.alert_callout || scene.sublabel) && (
            <div style={{ fontSize: 28, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 18 }}>
              {scene.alert_callout || scene.sublabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  // Auto-scale from raw_points -> y_max = max(points) * 1.25 filling 75-85% height
  const allVals = rawSeries.flatMap((s) => (s.raw_points && s.raw_points.length ? s.raw_points : s.points));
  const peakRaw = Math.max(1, ...allVals);
  const yMax = scene.y_max && scene.y_max > peakRaw ? scene.y_max : peakRaw * 1.25;

  const drawStart = mbs[0]?.frame ?? scene.startFrame;
  const prog = spring({
    frame: Math.max(0, globalFrame - drawStart),
    fps,
    config: { damping: 22, stiffness: 110, mass: 1.0 },
  });

  const plotL = 110;
  const plotR = 1160;
  const plotT = 42;
  const plotB = 372;
  const plotW = plotR - plotL;
  const plotH = plotB - plotT;

  const peakLabel = (scene.peak_label || "PEAK STAT").toUpperCase();
  const peakValue = scene.peak_value || `${Math.round(peakRaw)}${yUnit}`;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "98px 100px 168px 100px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 20,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 28 }}>
        <div>
          <div style={{ fontSize: 48, fontWeight: 900, letterSpacing: "-0.03em", color: PALETTE.ink }}>
            {scene.headline}
          </div>
          {scene.sublabel && (
            <div style={{ fontSize: 22, fontWeight: 600, color: PALETTE.inkMuted, marginTop: 4 }}>
              {scene.sublabel}
            </div>
          )}
        </div>

        {/* Real Peak Stat callout card (never bogus SCORE 86%) */}
        <div
          style={{
            backgroundColor: PALETTE.card,
            border: `2px solid ${PALETTE.indigo}`,
            borderRadius: 20,
            padding: "14px 26px",
            boxShadow: "0 8px 18px rgba(15, 23, 42, 0.08)",
            textAlign: "right",
          }}
        >
          <div style={{ fontSize: 15, fontWeight: 800, letterSpacing: "0.09em", color: PALETTE.indigo }}>
            {peakLabel}
          </div>
          <div style={{ fontSize: 38, fontWeight: 900, color: PALETTE.ink, fontVariantNumeric: "tabular-nums" }}>
            {peakValue}
          </div>
        </div>
      </div>

      {/* Chart card */}
      <div
        style={{
          flex: 1,
          backgroundColor: PALETTE.card,
          border: `2px solid ${PALETTE.border}`,
          borderRadius: 28,
          padding: "24px 32px",
          boxShadow: "0 12px 26px rgba(15, 23, 42, 0.06)",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        {/* Legend */}
        <div style={{ display: "flex", gap: 24, alignItems: "center" }}>
          {rawSeries.map((ser, sIdx) => (
            <div key={ser.label} style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span
                style={{
                  width: 16,
                  height: 16,
                  borderRadius: 999,
                  backgroundColor: sanitizeChartColor(ser.color, sIdx),
                }}
              />
              <span style={{ fontSize: 20, fontWeight: 800, color: PALETTE.ink }}>{ser.label}</span>
            </div>
          ))}
          {scene.alert_callout && (
            <span
              style={{
                marginLeft: "auto",
                backgroundColor: "#FFF7ED",
                color: PALETTE.terracotta,
                padding: "6px 14px",
                borderRadius: 999,
                fontSize: 18,
                fontWeight: 800,
              }}
            >
              {scene.alert_callout}
            </span>
          )}
        </div>

        <svg viewBox="0 0 1240 420" style={{ width: "100%", height: "100%" }}>
          {/* Grid lines & Y-axis ticks */}
          {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
            const y = plotB - frac * plotH;
            const tickVal = Math.round(yMax * frac);
            return (
              <g key={frac}>
                <line x1={plotL} y1={y} x2={plotR} y2={y} stroke="rgba(15, 23, 42, 0.10)" strokeWidth="1.5" />
                <text x={plotL - 16} y={y + 6} textAnchor="end" fontSize="18" fontWeight="700" fill={PALETTE.inkMuted}>
                  {tickVal}{yUnit}
                </text>
              </g>
            );
          })}

          {/* Axes */}
          <line x1={plotL} y1={plotT} x2={plotL} y2={plotB} stroke={PALETTE.ink} strokeWidth="3" />
          <line x1={plotL} y1={plotB} x2={plotR} y2={plotB} stroke={PALETTE.ink} strokeWidth="3" />

          {/* X labels */}
          {xLabels.map((lbl, idx) => {
            const x = plotL + (idx / Math.max(1, xLabels.length - 1)) * plotW;
            return (
              <text key={`${idx}-${lbl}`} x={x} y={plotB + 32} textAnchor="middle" fontSize="20" fontWeight="800" fill={PALETTE.ink}>
                {lbl}
              </text>
            );
          })}

          {/* Series curves */}
          {rawSeries.map((ser, sIdx) => {
            const vals = ser.raw_points && ser.raw_points.length ? ser.raw_points : ser.points;
            const col = sanitizeChartColor(ser.color, sIdx);
            const coords = vals.map((v, idx) => ({
              x: plotL + (idx / Math.max(1, vals.length - 1)) * plotW,
              y: plotB - (Math.max(0, v) / Math.max(1e-6, yMax)) * plotH,
              v,
            }));
            const d = coords.map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");
            const areaD = `${d} L ${coords[coords.length - 1].x.toFixed(1)} ${plotB} L ${coords[0].x.toFixed(1)} ${plotB} Z`;
            const approxLen = 1400;
            const lead = coords[coords.length - 1];

            return (
              <g key={`${sIdx}-${ser.label}`}>
                <path d={areaD} fill={col} opacity={0.12 * prog} />
                <path
                  d={d}
                  fill="none"
                  stroke={col}
                  strokeWidth="6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeDasharray={approxLen}
                  strokeDashoffset={approxLen * (1 - prog)}
                />
                <circle cx={lead.x} cy={lead.y} r="10" fill={col} stroke="#FFFFFF" strokeWidth="3.5" opacity={prog} />
                <g transform={`translate(${Math.min(plotR - 110, lead.x - 36)}, ${Math.max(plotT + 6, lead.y - 44)})`} opacity={prog}>
                  <rect width="108" height="34" rx="10" fill={col} />
                  <text x="54" y="23" textAnchor="middle" fill="#FFFFFF" fontSize="18" fontWeight="800">
                    {Math.round(lead.v)}{yUnit}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};
