import {resolveTheme,type Theme} from "../theme";
import React from "react";
import { useCurrentFrame } from "remotion";
import { SceneProps } from "../types";

const clamp = (x: number) => Math.max(0, Math.min(1, x));
export function phase(s: SceneProps, f: number) {
  const beats = s.micro_beats;
  const i = Math.max(
    0,
    beats.filter((b) => b.frame <= f + s.startFrame).length - 1,
  );
  const end =
    beats[i + 1]?.frame ??
    s.startFrame +
      s.durationInFrames -
      s.transitionOutFrames -
      (s.readingHoldFrames ?? 0);
  const u = clamp(
    (s.startFrame + f - beats[i].frame) / Math.max(1, end - beats[i].frame - 1),
  );
  const t = beats[i].intensity === "breathe" ? u : u * u * (3 - 2 * u);
  return { i, t, p: beats.length > 3 && i >= 2 ? 2 + (i - 2 + t) / 2 : i + t };
}
const glyphs = {
  chef: "M-15 8C-34 4 -26 -21 -12 -15C-8 -30 10 -30 13 -15C30 -21 33 6 15 8V21H-15ZM-15 12H15",
  user: "M-10 -10a10 10 0 1 0 20 0a10 10 0 1 0 -20 0M-20 20Q-19 -9 18 7L21 20Z",
  node: "M0 -14L-16 14H16ZM-6 -14a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M-22 14h12v9h-12ZM10 14h12v9H10Z",
  server: "M-20 -19h40v15h-40ZM-20 4h40v15h-40ZM-13 -12h6M-13 12h6",
  chip: "M-17 -17h34v34h-34ZM-7 -7h14v14h-14ZM0 -25v8M0 17v8M-25 0h8M17 0h8",
};
type Drawing = {
  s: SceneProps;
  p: number;
  a: string;
  ink: string;
  dim: string;
};
export const WaffleGridScene = ({ s, p, a, ink, dim }: Drawing) => {
  const n = s.totalCount!,
    cols = Math.ceil(Math.sqrt(n)),
    size = 570 / cols;
  const value = s.before! + (s.after! - s.before!) * clamp((p - 0.55) / 1.95);
  return (
    <>
      {Array.from({ length: n }, (_, i) => (
        <g
          key={i}
          transform={`translate(${980 + (i % cols) * size},${170 + Math.floor(i / cols) * size})`}
          opacity={clamp(0.3 + 2 * p - i / n)}
        >
          <rect
            width={size * 0.88}
            height={size * 0.88}
            rx={size * 0.12}
            fill={dim}
          />
          <rect
            width={size * 0.88}
            height={size * 0.88}
            rx={size * 0.12}
            opacity={clamp(value - i)}
            fill={a}
          />
        </g>
      ))}
      <text x="980" y="830" fill={ink} fontSize={62 + 8 * clamp(p - 2)}>
        {Math.round(value)} / {n}
      </text>
    </>
  );
};
export const IconArrayAnalogyScene = ({ s, p, a, ink, dim }: Drawing) => {
  const n = s.totalCount!,
    active = n - s.idleCount!,
    cols = n > 30 ? 8 : 6,
    label = p < 1.5 ? s.beforeLabel : s.afterLabel;
  return (
    <>
      {Array.from({ length: n }, (_, i) => {
        const idle = i >= active,
          move = clamp(p * 1.4 - 0.6 - i / n);
        return (
          <path
            d={glyphs[(s.iconType ?? s.icon)!]}
            key={i}
            transform={`translate(${940 + (i % cols) * (cols === 8 ? 108 : 138)},${205 + Math.floor(i / cols) * 121 + (idle ? 42 : -20) * move}) scale(${1.55 + 0.3 * clamp(p - i / n)})`}
            fill="none"
            stroke={idle && move > 0.5 ? dim : a}
            strokeWidth="3"
          />
        );
      })}
      {label && <text x="940" y="104" fill={ink} fontSize="36">{label}</text>}
      <text x="950" y="837" fill={ink} fontSize="55" opacity={clamp(p - 2)}>
        {active} active · {s.idleCount} idle
      </text>
    </>
  );
};
export const ParallelTrackScene = ({ s, p, a, ink, dim }: Drawing) => {
  const sum = (l: number[]) => l.reduce((v, k) => v + k, 0);
  const max = Math.max(...s.tracks!.map((t) => sum(t.segments)));
  return (
    <>
      {s.tracks!.map(({ label, segments }, i) => (
        <g key={i} transform={`translate(920,${225 + i * 155})`}>
          <text fill={ink} fontSize="36">
            {label}
          </text>
          {segments.map((v, j) => {
            const start = sum(segments.slice(0, j));
            return (
              <rect
                key={j}
                x={(start / max) * 820}
                y="26"
                height="57"
                width={
                  (Math.min(v, Math.max(0, (max * p) / 3 - start)) / max) * 820
                }
                fill={j % 2 ? ink : a}
                stroke={dim}
              />
            );
          })}
        </g>
      ))}
      <text x="920" y="845" fontSize="32" fill={ink}>
        Illustrative timeline · {s.unit}
      </text>
    </>
  );
};
export const IsometricStackScene = ({ s, p, a, ink, dim }: Drawing) => (
  <>
    {s.items!.map((label, i) => {
      // With four items the third beat reveals the final pair sequentially.
      const t = clamp(
        i < 2 ? p - i : (p - 2) * (s.items!.length - 2) - (i - 2),
      );
      const layer = s.variant === "layers";
      return (
        <g
          key={i}
          opacity={i === 0 ? 0.35 + 0.65 * t : t}
          transform={`translate(0,${(1 - t) * 40})`}
        >
          {layer ? (
            <path
              transform={`translate(1050,${675 - i * 138})`}
              d="M-222 0L0 -100L222 0L0 100Z"
              fill={dim}
              stroke={a}
              strokeWidth="6"
            />
          ) : (
            <circle
              cx="1060"
              cy="480"
              r={60 + i * 72}
              stroke={a}
              strokeWidth="8"
              pathLength="1"
              strokeDasharray={`${t} 1`}
              fill="none"
            />
          )}
          <text
            x="1360"
            y={layer ? 687 - i * 138 : 275 + i * 135}
            fontSize={Math.min(38, 665 / label.length)}
            fill={ink}
          >
            {label}
          </text>
        </g>
      );
    })}
  </>
);
const components = {
  waffle_grid: WaffleGridScene,
  icon_array_analogy: IconArrayAnalogyScene,
  parallel_track: ParallelTrackScene,
  isometric_stack: IsometricStackScene,
};
export const geometric = (s: SceneProps) =>
  Object.hasOwn(components, s.archetype);
export const Geometry = ({ scene: s,theme }: { scene: SceneProps;theme?:Theme }) => {
  const { p } = phase(s, useCurrentFrame()),
    dark = s.surface === "obsidian";
  const ink = dark ? "#F8FAFC" : "#10213B",
    a = theme?resolveTheme(theme,s).accent:dark ? "#62ECD0" : "#3446BA",
    dim = dark ? "#455372" : "#BAC8DE";
  const Draw = components[s.archetype as keyof typeof components];
  return (
    <svg
      viewBox="0 0 1920 1080"
      width="100%"
      height="100%"
      style={{
        position: "absolute",
        inset: 0,
        fontFamily: "Arial,sans-serif",
        fontWeight: 700,
      }}
    >
      <text x="110" y="147" fontSize="40" fill={a}>
        {s.kicker ?? "FetchUp"}
      </text>
      <foreignObject x="110" y="310" width="650" height="530">
        <div
          style={{
            color: ink,
            fontSize: s.headline.length > 34 ? 62 : 82,
            lineHeight: 1.1,
            overflowWrap: "anywhere",
          }}
        >
          {s.headline}
        </div>
      </foreignObject>
      <Draw {...{ s, p, a, ink, dim }} />
    </svg>
  );
};
