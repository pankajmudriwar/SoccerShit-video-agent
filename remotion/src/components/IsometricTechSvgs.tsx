import React, { useId } from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface TechDiagramPalette {
  background: string;
  ink: string;
  accent: string;
  muted: string;
  border: string;
  success?: string;
  error?: string;
  font?: string;
  mono?: string;
}

export interface TechDiagramItem {
  label: string;
  detail?: string;
}

const DEFAULT_PALETTE: TechDiagramPalette = {
  background: "#F7F5F0",
  ink: "#10213B",
  accent: "#3446BA",
  muted: "#43546A",
  border: "#A7BACD",
  success: "#006143",
  error: "#AA173B",
  font: "Inter, Arial, sans-serif",
  mono: "ui-monospace, SFMono-Regular, Menlo, monospace",
};

const clamp01 = (v: number): number => Math.min(1, Math.max(0, v));

const clipLabel = (text: string, maxChars: number): string => {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= maxChars) return clean;
  const words = clean.split(" ");
  let fitted = "";
  for (const word of words) {
    const next = fitted ? `${fitted} ${word}` : word;
    if (fitted && next.length > maxChars) break;
    fitted = next;
    if (fitted.length > maxChars) break;
  }
  return fitted || clean;
};

const useSafeId = (prefix: string): string => {
  const raw = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  return `${prefix}_${raw}`;
};

const isDarkHex = (hex: string): boolean => {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return false;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 110;
};

const surfaceTokens = (palette: TechDiagramPalette) => {
  const dark = isDarkHex(palette.background);
  return {
    dark,
    cardFill: dark ? "#122136" : "#FFFFFF",
    cardFillAlt: dark ? "#0D1829" : "#F1F5F9",
    shadowFill: dark ? "rgba(0, 0, 0, 0.42)" : "rgba(15, 23, 42, 0.12)",
    trackFill: dark ? "rgba(148, 163, 184, 0.18)" : "rgba(15, 23, 42, 0.10)",
    gridStroke: dark ? "rgba(148, 163, 184, 0.12)" : "rgba(15, 23, 42, 0.08)",
    topFace: dark ? "#1E3A5F" : "#FFFFFF",
    leftFace: dark ? "#12243B" : "#DCE6F2",
    rightFace: dark ? "#0E1A2D" : "#C6D4E6",
    termBg: dark ? "#08121E" : "#0F172A",
    termChrome: dark ? "#112035" : "#1E293B",
    termInk: "#F8FAFC",
    termMuted: "#94A3B8",
    termOk: "#4ADE80",
    font: palette.font ?? DEFAULT_PALETTE.font,
    mono: palette.mono ?? DEFAULT_PALETTE.mono,
  };
};

export interface IsometricMemoryStackProps {
  title?: string;
  layers: ReadonlyArray<TechDiagramItem>;
  palette?: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

/**
 * Animated isometric VRAM / memory stack diagram with deterministic spring lift and fill bars.
 */
export const IsometricMemoryStack: React.FC<IsometricMemoryStackProps> = ({
  title,
  layers,
  palette = DEFAULT_PALETTE,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const uid = useSafeId("mem");
  const tk = surfaceTokens(palette);
  const safeLayers = layers.slice(0, 4);
  const count = safeLayers.length;
  const progress = clamp01(frame / Math.max(1, durationInFrames - 1));
  const pulse = 0.5 + 0.5 * Math.sin(progress * Math.PI * 3);

  const spacing = count >= 4 ? 54 : count === 3 ? 66 : 82;
  const baseY = count >= 4 ? 258 : count === 3 ? 252 : 236;
  const halfW = 148;
  const halfH = 44;
  const thickness = 24;

  return (
    <svg
      viewBox="0 0 640 330"
      width={width}
      height={height}
      style={{ display: "block", overflow: "visible" }}
      role="img"
      aria-label={title ?? "Memory stack diagram"}
    >
      <defs>
        <linearGradient id={`${uid}_accent`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.95" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0.45" />
        </linearGradient>
        <radialGradient id={`${uid}_halo`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.24" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Soft grounding shadow & ambient halo (pure radial gradient, zero blend modes) */}
      <ellipse cx="215" cy={baseY + 34} rx="188" ry="48" fill={`url(#${uid}_halo)`} />
      <ellipse cx="215" cy={baseY + 32} rx="146" ry="30" fill={tk.shadowFill} />

      {/* Subtle architectural vertical guide rails */}
      <line x1="67" y1="54" x2="67" y2={baseY + 8} stroke={tk.gridStroke} strokeWidth="2" strokeDasharray="6 6" />
      <line x1="363" y1="54" x2="363" y2={baseY + 8} stroke={tk.gridStroke} strokeWidth="2" strokeDasharray="6 6" />

      {safeLayers.map((layer, idx) => {
        const delay = idx * 6;
        const enter = spring({
          frame: Math.max(0, frame - delay),
          fps,
          config: { damping: 18, stiffness: 135, mass: 0.9 },
        });
        const yCenter = baseY - idx * spacing + (1 - enter) * 32;
        const isTop = idx === count - 1;
        const activePulse = isTop ? 0.65 + 0.35 * pulse : 0.9;
        const fillPct = clamp01(0.35 + ((idx + 1) / Math.max(1, count)) * 0.55) * clamp01(enter * 1.1);
        const topPoly = `${215 - halfW},${yCenter} 215,${yCenter - halfH} ${215 + halfW},${yCenter} 215,${yCenter + halfH}`;
        const leftPoly = `${215 - halfW},${yCenter} 215,${yCenter + halfH} 215,${yCenter + halfH + thickness} ${215 - halfW},${yCenter + thickness}`;
        const rightPoly = `${215 + halfW},${yCenter} 215,${yCenter + halfH} 215,${yCenter + halfH + thickness} ${215 + halfW},${yCenter + thickness}`;
        const calloutX = 408;

        return (
          <g key={`${idx}-${layer.label}`} opacity={clamp01(enter * 1.35)}>
            {/* Cast plate drop shadow */}
            <polygon
              points={topPoly}
              transform="translate(0 16)"
              fill={tk.shadowFill}
              opacity={0.45}
            />
            {/* Extruded left & right faces */}
            <polygon
              points={leftPoly}
              fill={isTop ? palette.accent : tk.leftFace}
              opacity={isTop ? 0.72 : 1}
              stroke={isTop ? palette.accent : palette.border}
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
            <polygon
              points={rightPoly}
              fill={isTop ? palette.accent : tk.rightFace}
              opacity={isTop ? 0.48 : 1}
              stroke={isTop ? palette.accent : palette.border}
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
            {/* Top isometric face */}
            <polygon
              points={topPoly}
              fill={isTop ? tk.topFace : tk.cardFill}
              stroke={isTop ? palette.accent : palette.border}
              strokeWidth={isTop ? 2.8 : 2}
              strokeLinejoin="round"
            />
            {/* Animated inner allocation band */}
            <line
              x1={215 - halfW * 0.56}
              y1={yCenter + 2}
              x2={215 - halfW * 0.56 + halfW * 1.12 * fillPct}
              y2={yCenter + 2}
              stroke={isTop ? `url(#${uid}_accent)` : palette.accent}
              strokeWidth="6"
              strokeLinecap="round"
              opacity={activePulse}
            />
            {/* Layer index chip */}
            <circle cx={215 - halfW * 0.72} cy={yCenter} r="10" fill={isTop ? palette.accent : tk.trackFill} />
            <text
              x={215 - halfW * 0.72}
              y={yCenter + 4}
              textAnchor="middle"
              fontFamily={tk.mono}
              fontSize="11"
              fontWeight="800"
              fill={isTop ? (tk.dark ? "#08121E" : "#FFFFFF") : palette.ink}
            >
              {idx + 1}
            </text>

            {/* Right-side callout connector & label */}
            <line
              x1={215 + halfW + 4}
              y1={yCenter}
              x2={calloutX - 10}
              y2={yCenter}
              stroke={isTop ? palette.accent : palette.border}
              strokeWidth="2"
              strokeDasharray={`${Math.round(44 * clamp01(enter))} 48`}
            />
            <circle
              cx={calloutX - 10}
              cy={yCenter}
              r="4.5"
              fill={isTop ? palette.accent : palette.muted}
            />
            <text
              x={calloutX}
              y={yCenter - (layer.detail ? 4 : -5)}
              fontFamily={tk.font}
              fontSize="17"
              fontWeight="800"
              fill={isTop ? palette.accent : palette.ink}
            >
              {clipLabel(layer.label, 18)}
            </text>
            {layer.detail ? (
              <text
                x={calloutX}
                y={yCenter + 16}
                fontFamily={tk.mono}
                fontSize="13"
                fontWeight="600"
                fill={palette.muted}
              >
                {clipLabel(layer.detail, 22)}
              </text>
            ) : null}
          </g>
        );
      })}
    </svg>
  );
};

export interface DataPacketPipesProps {
  title?: string;
  nodes: ReadonlyArray<TechDiagramItem>;
  palette?: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

/**
 * Flowing API/data packet pipes across isometric stage stations.
 */
export const DataPacketPipes: React.FC<DataPacketPipesProps> = ({
  title,
  nodes,
  palette = DEFAULT_PALETTE,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const uid = useSafeId("pipe");
  const tk = surfaceTokens(palette);
  const safeNodes = nodes.slice(0, 4);
  const n = Math.max(2, safeNodes.length);
  const startX = 96;
  const endX = 664;
  const stepX = (endX - startX) / Math.max(1, n - 1);
  const railY = 126;
  const travel = (frame * 0.022) % 1;
  const altTravel = (travel + 0.5) % 1;
  const flowProg = clamp01(frame / Math.max(1, durationInFrames * 0.45));

  return (
    <svg
      viewBox="0 0 760 220"
      width={width}
      height={height}
      style={{ display: "block", overflow: "visible" }}
      role="img"
      aria-label={title ?? "Data packet flow diagram"}
    >
      <defs>
        <linearGradient id={`${uid}_pipe`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.25" />
          <stop offset="50%" stopColor={palette.accent} stopOpacity="0.95" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0.35" />
        </linearGradient>
        <radialGradient id={`${uid}_orb`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.85" />
          <stop offset="55%" stopColor={palette.accent} stopOpacity="0.25" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Outer casing rail */}
      <rect
        x={startX}
        y={railY - 14}
        width={endX - startX}
        height={28}
        rx={14}
        fill={tk.shadowFill}
        transform="translate(0 7)"
      />
      <rect
        x={startX}
        y={railY - 14}
        width={endX - startX}
        height={28}
        rx={14}
        fill={tk.cardFillAlt}
        stroke={palette.border}
        strokeWidth="2"
      />
      {/* Active fluid progress conduit */}
      <rect
        x={startX + 4}
        y={railY - 7}
        width={Math.max(16, (endX - startX - 8) * flowProg)}
        height={14}
        rx={7}
        fill={`url(#${uid}_pipe)`}
      />
      {/* Directional dashed stream */}
      <line
        x1={startX + 18}
        y1={railY}
        x2={endX - 18}
        y2={railY}
        stroke={tk.dark ? "#F8FAFC" : "#FFFFFF"}
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray="10 18"
        strokeDashoffset={-frame * 2.4}
        opacity={0.78}
      />

      {/* Two deterministic travelling packets */}
      {[travel, altTravel].map((u, i) => {
        const px = startX + 12 + (endX - startX - 24) * u;
        return (
          <g key={i}>
            <circle cx={px} cy={railY} r="22" fill={`url(#${uid}_orb)`} />
            <rect
              x={px - 10}
              y={railY - 7}
              width="20"
              height="14"
              rx="4"
              fill={palette.accent}
              stroke={tk.cardFill}
              strokeWidth="2"
            />
          </g>
        );
      })}

      {/* Isometric station pods */}
      {safeNodes.map((node, i) => {
        const cx = startX + i * stepX;
        const enter = spring({
          frame: Math.max(0, frame - i * 5),
          fps,
          config: { damping: 18, stiffness: 150, mass: 0.8 },
        });
        const isLit = travel >= i / Math.max(1, n - 1) - 0.1;
        const lift = (1 - enter) * 20;

        return (
          <g
            key={`${i}-${node.label}`}
            transform={`translate(${cx}, ${railY - lift})`}
            opacity={clamp01(enter * 1.4)}
          >
            {/* Isometric diamond shadow */}
            <polygon points="-28,18 0,34 28,18 0,2" fill={tk.shadowFill} />
            {/* Isometric diamond pedestal */}
            <polygon points="-28,0 0,16 0,30 -28,14" fill={tk.leftFace} stroke={isLit ? palette.accent : palette.border} strokeWidth="1.5" />
            <polygon points="28,0 0,16 0,30 28,14" fill={tk.rightFace} stroke={isLit ? palette.accent : palette.border} strokeWidth="1.5" />
            <polygon
              points="-28,0 0,-16 28,0 0,16"
              fill={isLit ? palette.accent : tk.cardFill}
              stroke={isLit ? palette.accent : palette.border}
              strokeWidth="2.5"
            />
            <text
              x="0"
              y="5"
              textAnchor="middle"
              fontFamily={tk.mono}
              fontSize="13"
              fontWeight="800"
              fill={isLit ? (tk.dark ? "#08121E" : "#FFFFFF") : palette.ink}
            >
              {String(i + 1).padStart(2, "0")}
            </text>
            {/* Label above station */}
            <text
              x="0"
              y="-36"
              textAnchor="middle"
              fontFamily={tk.font}
              fontSize="16"
              fontWeight="800"
              fill={isLit ? palette.accent : palette.ink}
            >
              {clipLabel(node.label, 16)}
            </text>
            {node.detail ? (
              <text
                x="0"
                y="62"
                textAnchor="middle"
                fontFamily={tk.mono}
                fontSize="12"
                fontWeight="600"
                fill={palette.muted}
              >
                {clipLabel(node.detail, 20)}
              </text>
            ) : null}
          </g>
        );
      })}
    </svg>
  );
};

export interface LatencyTimelineSvgProps {
  title?: string;
  rows: ReadonlyArray<TechDiagramItem>;
  palette?: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

/**
 * Animated request/response latency timeline lanes with sweeping playhead marker.
 */
export const LatencyTimelineSvg: React.FC<LatencyTimelineSvgProps> = ({
  title,
  rows,
  palette = DEFAULT_PALETTE,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const tk = surfaceTokens(palette);
  const safeRows = rows.slice(0, 4);
  const laneX = 180;
  const laneW = 430;
  const rowGap = safeRows.length >= 4 ? 42 : 52;
  const topY = 48;
  const sweep = clamp01(
    interpolate(frame, [0, Math.max(20, durationInFrames * 0.78)], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );

  return (
    <svg
      viewBox="0 0 760 220"
      width={width}
      height={height}
      style={{ display: "block", overflow: "visible" }}
      role="img"
      aria-label={title ?? "Latency timeline"}
    >
      {/* Vertical ruler ticks */}
      {[0, 0.25, 0.5, 0.75, 1].map((mark, i) => {
        const x = laneX + laneW * mark;
        return (
          <g key={i}>
            <line x1={x} y1={24} x2={x} y2={198} stroke={tk.gridStroke} strokeWidth="2" />
            <text
              x={x}
              y={16}
              textAnchor={i === 0 ? "start" : i === 4 ? "end" : "middle"}
              fontFamily={tk.mono}
              fontSize="11"
              fontWeight="700"
              fill={palette.muted}
            >
              {`T+${Math.round(mark * 100)}%`}
            </text>
          </g>
        );
      })}

      {/* Request / response bars */}
      {safeRows.map((row, idx) => {
        const enter = spring({
          frame: Math.max(0, frame - idx * 6),
          fps,
          config: { damping: 20, stiffness: 130, mass: 0.85 },
        });
        const y = topY + idx * rowGap;
        const reqStart = idx * 0.14;
        const reqLen = 0.24 + (idx % 2) * 0.08;
        const resStart = reqStart + reqLen + 0.04;
        const resLen = Math.max(0.14, Math.min(0.32, 0.94 - resStart));
        const reqWidth = laneW * reqLen * clamp01(enter);
        const resWidth = laneW * resLen * clamp01((enter - 0.15) * 1.2);
        const isLast = idx === safeRows.length - 1;

        return (
          <g key={`${idx}-${row.label}`} opacity={clamp01(enter * 1.3)}>
            <text
              x={laneX - 16}
              y={y + 18}
              textAnchor="end"
              fontFamily={tk.font}
              fontSize="15"
              fontWeight="800"
              fill={isLast ? palette.accent : palette.ink}
            >
              {clipLabel(row.label, 16)}
            </text>
            {/* Lane track */}
            <rect x={laneX} y={y + 2} width={laneW} height={22} rx={11} fill={tk.trackFill} />
            {/* Request bar */}
            <rect
              x={laneX + laneW * reqStart}
              y={y + 5}
              width={Math.max(0, reqWidth)}
              height={16}
              rx={8}
              fill={palette.accent}
            />
            {/* Response bar */}
            <rect
              x={laneX + laneW * resStart}
              y={y + 5}
              width={Math.max(0, resWidth)}
              height={16}
              rx={8}
              fill={palette.success ?? palette.ink}
              opacity={isLast ? 1 : 0.72}
            />
            {row.detail ? (
              <text
                x={laneX + laneW + 14}
                y={y + 17}
                textAnchor="start"
                fontFamily={tk.mono}
                fontSize="12"
                fontWeight="700"
                fill={palette.muted}
              >
                {clipLabel(row.detail, 17)}
              </text>
            ) : null}
          </g>
        );
      })}

      {/* Animated playhead */}
      <line
        x1={laneX + laneW * sweep}
        y1={22}
        x2={laneX + laneW * sweep}
        y2={200}
        stroke={palette.accent}
        strokeWidth="2.5"
      />
      <polygon
        points={`${laneX + laneW * sweep - 6},22 ${laneX + laneW * sweep + 6},22 ${laneX + laneW * sweep},32`}
        fill={palette.accent}
      />
    </svg>
  );
};

export interface ArchitectureNodesSvgProps {
  title?: string;
  nodes: ReadonlyArray<TechDiagramItem>;
  palette?: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

/**
 * Glowing isometric architecture node graph using pure radial SVG halos (zero blend modes).
 */
export const ArchitectureNodesSvg: React.FC<ArchitectureNodesSvgProps> = ({
  title,
  nodes,
  palette = DEFAULT_PALETTE,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const uid = useSafeId("arch");
  const tk = surfaceTokens(palette);
  const safeNodes = nodes.slice(0, 4);
  const progress = clamp01(frame / Math.max(1, durationInFrames - 1));
  const pulse = 0.5 + 0.5 * Math.sin(progress * Math.PI * 4);

  const hub = { x: 320, y: 158 };
  const positions =
    safeNodes.length <= 2
      ? [
          { x: 138, y: 158 },
          { x: 502, y: 158 },
        ]
      : safeNodes.length === 3
        ? [
            { x: 132, y: 112 },
            { x: 508, y: 112 },
            { x: 320, y: 274 },
          ]
        : [
            { x: 132, y: 92 },
            { x: 508, y: 92 },
            { x: 132, y: 238 },
            { x: 508, y: 238 },
          ];

  return (
    <svg
      viewBox="0 0 640 330"
      width={width}
      height={height}
      style={{ display: "block", overflow: "visible" }}
      role="img"
      aria-label={title ?? "Architecture nodes diagram"}
    >
      <defs>
        <radialGradient id={`${uid}_glow`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.42" />
          <stop offset="60%" stopColor={palette.accent} stopOpacity="0.12" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Subtle perspective grid floor */}
      {[0, 1, 2, 3, 4].map((i) => (
        <line
          key={`g-${i}`}
          x1={48 + i * 136}
          y1="26"
          x2={48 + i * 136}
          y2="306"
          stroke={tk.gridStroke}
          strokeWidth="1.5"
        />
      ))}

      {/* Links + travelling signal dots */}
      {safeNodes.map((node, i) => {
        const pt = positions[i] ?? hub;
        const enter = spring({
          frame: Math.max(0, frame - i * 5),
          fps,
          config: { damping: 18, stiffness: 130, mass: 0.9 },
        });
        const dotT = (frame * 0.02 + i * 0.27) % 1;
        const dx = hub.x + (pt.x - hub.x) * dotT;
        const dy = hub.y + (pt.y - hub.y) * dotT;
        return (
          <g key={`link-${i}-${node.label}`} opacity={clamp01(enter * 1.2)}>
            <line
              x1={hub.x}
              y1={hub.y}
              x2={pt.x}
              y2={pt.y}
              stroke={palette.border}
              strokeWidth="4"
              strokeLinecap="round"
            />
            <line
              x1={hub.x}
              y1={hub.y}
              x2={hub.x + (pt.x - hub.x) * clamp01(enter)}
              y2={hub.y + (pt.y - hub.y) * clamp01(enter)}
              stroke={palette.accent}
              strokeWidth="3"
              strokeDasharray="8 8"
              strokeDashoffset={-frame * 1.6}
            />
            <circle cx={dx} cy={dy} r="6" fill={palette.accent} stroke={tk.cardFill} strokeWidth="2" />
          </g>
        );
      })}

      {/* Center glowing core node */}
      <g transform={`translate(${hub.x}, ${hub.y})`}>
        <circle r={66 + 10 * pulse} fill={`url(#${uid}_glow)`} />
        <polygon points="-42,18 0,39 42,18 0,-3" fill={tk.shadowFill} />
        <polygon points="-42,0 0,21 0,37 -42,16" fill={tk.leftFace} stroke={palette.accent} strokeWidth="1.5" />
        <polygon points="42,0 0,21 0,37 42,16" fill={tk.rightFace} stroke={palette.accent} strokeWidth="1.5" />
        <polygon points="-42,0 0,-21 42,0 0,21" fill={palette.accent} />
        <text
          y="4"
          textAnchor="middle"
          fontFamily={tk.mono}
          fontSize="11"
          fontWeight="800"
          fill={tk.dark ? "#08121E" : "#FFFFFF"}
        >
          {clipLabel(title ?? "CORE", 10)}
        </text>
      </g>

      {/* Outer isometric node cards */}
      {safeNodes.map((node, i) => {
        const pt = positions[i] ?? hub;
        const enter = spring({
          frame: Math.max(0, frame - i * 6),
          fps,
          config: { damping: 17, stiffness: 145, mass: 0.85 },
        });
        const cardW = 196;
        const cardH = 66;
        return (
          <g
            key={`node-${i}-${node.label}`}
            transform={`translate(${pt.x - cardW / 2}, ${pt.y - cardH / 2 + (1 - enter) * 18})`}
            opacity={clamp01(enter * 1.4)}
          >
            <rect
              x="0"
              y="7"
              width={cardW}
              height={cardH}
              rx="14"
              fill={tk.shadowFill}
            />
            <rect
              x="0"
              y="0"
              width={cardW}
              height={cardH}
              rx="14"
              fill={tk.cardFill}
              stroke={i === Math.floor(progress * safeNodes.length) ? palette.accent : palette.border}
              strokeWidth={i === Math.floor(progress * safeNodes.length) ? 2.5 : 1.8}
            />
            <rect x="0" y="0" width="8" height={cardH} rx="4" fill={palette.accent} opacity={0.85} />
            <text
              x="22"
              y={node.detail ? 27 : 39}
              fontFamily={tk.font}
              fontSize="15"
              fontWeight="800"
              fill={palette.ink}
            >
              {clipLabel(node.label, 18)}
            </text>
            {node.detail ? (
              <text
                x="22"
                y="49"
                fontFamily={tk.mono}
                fontSize="12"
                fontWeight="600"
                fill={palette.muted}
              >
                {clipLabel(node.detail, 22)}
              </text>
            ) : null}
          </g>
        );
      })}
    </svg>
  );
};

export interface TerminalLine {
  prompt?: string;
  text: string;
  output?: string;
}

export interface AnimatedTerminalWindowProps {
  title?: string;
  lines: ReadonlyArray<TerminalLine>;
  palette?: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

/**
 * Elevated terminal window with deterministic typing reveal and blinking block cursor.
 */
export const AnimatedTerminalWindow: React.FC<AnimatedTerminalWindowProps> = ({
  title = "session",
  lines,
  palette = DEFAULT_PALETTE,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const tk = surfaceTokens(palette);
  const safeLines = lines.slice(0, 4);
  const enter = spring({
    frame: Math.max(0, frame),
    fps,
    config: { damping: 20, stiffness: 150, mass: 0.85 },
  });
  const totalSpan = Math.max(24, durationInFrames * 0.72);
  const lineSpan = totalSpan / Math.max(1, safeLines.length);
  const cursorVisible = Math.floor(frame / 10) % 2 === 0;
  const barPct = clamp01(frame / Math.max(1, durationInFrames - 1));

  return (
    <svg
      viewBox="0 0 640 360"
      width={width}
      height={height}
      style={{ display: "block", overflow: "visible" }}
      role="img"
      aria-label={title}
    >
      <g transform={`translate(0, ${(1 - enter) * 18})`} opacity={clamp01(enter * 1.4)}>
        {/* Offset elevated shadow */}
        <rect x="14" y="22" width="612" height="324" rx="20" fill={tk.shadowFill} />
        {/* Window body */}
        <rect
          x="10"
          y="10"
          width="612"
          height="324"
          rx="20"
          fill={tk.termBg}
          stroke={palette.border}
          strokeWidth="2"
        />
        {/* Header chrome */}
        <path d="M10 30 Q10 10 30 10 H602 Q622 10 622 30 V58 H10 Z" fill={tk.termChrome} />
        <circle cx="42" cy="34" r="7" fill="#F87171" />
        <circle cx="66" cy="34" r="7" fill="#FBBF24" />
        <circle cx="90" cy="34" r="7" fill="#4ADE80" />
        <text
          x="596"
          y="39"
          textAnchor="end"
          fontFamily={tk.mono}
          fontSize="14"
          fontWeight="700"
          fill={tk.termMuted}
        >
          {clipLabel(title, 28)}
        </text>

        {/* Grounded typed command lines */}
        {safeLines.map((line, i) => {
          const lineProg = clamp01((frame - i * lineSpan * 0.72) / Math.max(8, lineSpan * 0.65));
          const typedCount = Math.ceil(line.text.length * lineProg);
          const visibleText = line.text.slice(0, typedCount);
          const showOut = Boolean(line.output && lineProg > 0.78);
          const y = 104 + i * 58;
          const isTypingLine =
            lineProg > 0 && (lineProg < 1 || i === safeLines.length - 1);
          const cursorX = 56 + visibleText.length * 10.6;

          return (
            <g key={`${i}-${line.text}`}>
              <text
                x="34"
                y={y}
                fontFamily={tk.mono}
                fontSize="18"
                fontWeight="700"
                fill={palette.accent}
              >
                {line.prompt ?? "$"}
              </text>
              <text
                x="56"
                y={y}
                fontFamily={tk.mono}
                fontSize="18"
                fontWeight="600"
                fill={tk.termInk}
              >
                {clipLabel(visibleText, 44)}
              </text>
              {isTypingLine && cursorVisible ? (
                <rect
                  x={Math.min(590, cursorX)}
                  y={y - 16}
                  width="10"
                  height="20"
                  rx="2"
                  fill={tk.termOk}
                />
              ) : null}
              {showOut && line.output ? (
                <text
                  x="56"
                  y={y + 24}
                  fontFamily={tk.mono}
                  fontSize="14"
                  fontWeight="600"
                  fill={tk.termOk}
                  opacity={clamp01((lineProg - 0.78) * 5)}
                >
                  {clipLabel(line.output, 48)}
                </text>
              ) : null}
            </g>
          );
        })}

        {/* Bottom execution progress track */}
        <rect x="34" y="308" width="564" height="6" rx="3" fill="rgba(148, 163, 184, 0.22)" />
        <rect
          x="34"
          y="308"
          width={Math.max(12, 564 * barPct)}
          height="6"
          rx="3"
          fill={palette.accent}
        />
      </g>
    </svg>
  );
};

export interface IsometricTechDiagramProps {
  kind: string;
  headline: string;
  rows: ReadonlyArray<TechDiagramItem>;
  palette: TechDiagramPalette;
  width?: number | string;
  height?: number | string;
  durationInFrames?: number;
}

const MEMORY_KEYWORDS = /\b(vram|ram|memory|kv|cache|layer|stack|weights|tensor|buffer|gpu)\b/i;

/**
 * Selects and renders the most relevant deterministic isometric SVG diagram for a scene.
 */
export const IsometricTechDiagram: React.FC<IsometricTechDiagramProps> = ({
  kind,
  headline,
  rows,
  palette,
  width = "100%",
  height = "100%",
  durationInFrames = 120,
}) => {
  const joinedText = `${headline} ${rows.map((r) => `${r.label} ${r.detail ?? ""}`).join(" ")}`;

  if (kind === "terminal" || kind === "code") {
    const termLines: TerminalLine[] = rows.slice(0, 4).map((r) => ({
      prompt: kind === "code" ? ">" : "$",
      text: r.detail ?? r.label,
      output: r.detail ? r.label : undefined,
    }));
    return (
      <AnimatedTerminalWindow
        title={headline}
        lines={termLines}
        palette={palette}
        width={width}
        height={height}
        durationInFrames={durationInFrames}
      />
    );
  }

  const explicitNonMemoryKind = [
    "comparison",
    "evidence",
    "history",
    "code",
    "terminal",
    "process",
  ].includes(kind);
  if (!explicitNonMemoryKind && MEMORY_KEYWORDS.test(joinedText) && rows.length >= 2) {
    return (
      <IsometricMemoryStack
        title={headline}
        layers={rows}
        palette={palette}
        width={width}
        height={height}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (kind === "history" || kind === "metric") {
    return (
      <LatencyTimelineSvg
        title={headline}
        rows={rows}
        palette={palette}
        width={width}
        height={height}
        durationInFrames={durationInFrames}
      />
    );
  }

  if (kind === "architecture" || kind === "process") {
    return (
      <DataPacketPipes
        title={headline}
        nodes={rows}
        palette={palette}
        width={width}
        height={height}
        durationInFrames={durationInFrames}
      />
    );
  }

  return (
    <ArchitectureNodesSvg
      title={headline}
      nodes={rows}
      palette={palette}
      width={width}
      height={height}
      durationInFrames={durationInFrames}
    />
  );
};
