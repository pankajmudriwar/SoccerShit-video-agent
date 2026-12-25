import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { resolveTheme, type Theme } from "../theme";
import type { SceneProps } from "../types";
import { phase } from "./Geometry";

type Graphic = {
  objects: string[];
  action: string;
  labels?: string[];
  heading?: string;
  literal?: string;
};

const INK = "#10213B";
const ACCENT = "#3446BA";
const PAPER = "#F7F5F0";
const OK = "#0F7A45";
const BAD = "#B42318";

const clamp = (value: number) => Math.max(0, Math.min(1, value));

function ObjectArt({ name, x, y, size, hot }: { name: string; x: number; y: number; size: number; hot: boolean }) {
  const stroke = hot ? ACCENT : INK;
  const s = size;
  const common = { fill: "#fff", stroke, strokeWidth: 8 };
  let body: React.ReactNode = null;
  if (name === "photo") {
    body = <>
      <rect x={0} y={0} width={s} height={s * 0.78} rx={22} {...common} />
      <rect x={s * 0.1} y={s * 0.1} width={s * 0.8} height={s * 0.46} rx={12} fill="#D7E4F5" />
      <circle cx={s * 0.32} cy={s * 0.28} r={s * 0.07} fill="#E94723" />
      <path d={`M${s * 0.16} ${s * 0.52} L${s * 0.38} ${s * 0.3} L${s * 0.55} ${s * 0.44} L${s * 0.72} ${s * 0.28} L${s * 0.86} ${s * 0.52} Z`} fill="#7AA0C4" />
    </>;
  } else if (name === "album") {
    body = <>
      <rect x={s * 0.08} y={s * 0.08} width={s * 0.78} height={s * 0.7} rx={18} fill="#E7EEF8" stroke={stroke} strokeWidth={8} />
      <rect x={0} y={0} width={s * 0.78} height={s * 0.7} rx={18} {...common} />
      <rect x={s * 0.12} y={s * 0.12} width={s * 0.54} height={s * 0.34} rx={10} fill="#D7E4F5" />
    </>;
  } else if (name === "database") {
    body = <>
      <ellipse cx={s / 2} cy={s * 0.18} rx={s * 0.38} ry={s * 0.14} {...common} />
      <path d={`M${s * 0.12} ${s * 0.18} V${s * 0.68} C${s * 0.12} ${s * 0.82} ${s * 0.88} ${s * 0.82} ${s * 0.88} ${s * 0.68} V${s * 0.18}`} fill="#fff" stroke={stroke} strokeWidth={8} />
      <ellipse cx={s / 2} cy={s * 0.68} rx={s * 0.38} ry={s * 0.14} fill="#F3EFE4" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "folder") {
    body = <>
      <path d={`M${s * 0.08} ${s * 0.28} H${s * 0.4} L${s * 0.5} ${s * 0.16} H${s * 0.92} V${s * 0.78} H${s * 0.08} Z`} fill="#F6D889" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "file") {
    body = <>
      <path d={`M${s * 0.22} ${s * 0.08} H${s * 0.62} L${s * 0.8} ${s * 0.26} V${s * 0.86} H${s * 0.22} Z`} {...common} />
      <path d={`M${s * 0.62} ${s * 0.08} V${s * 0.26} H${s * 0.8}`} fill="none" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "server") {
    body = <>
      <rect x={s * 0.18} y={s * 0.08} width={s * 0.64} height={s * 0.78} rx={16} {...common} />
      {[0.22, 0.42, 0.62].map((yy) => <rect key={yy} x={s * 0.28} y={s * yy} width={s * 0.44} height={s * 0.1} rx={6} fill="#D7E4F5" />)}
    </>;
  } else if (name === "laptop") {
    body = <>
      <rect x={s * 0.12} y={s * 0.1} width={s * 0.76} height={s * 0.52} rx={12} {...common} />
      <rect x={s * 0.04} y={s * 0.64} width={s * 0.92} height={s * 0.12} rx={8} fill="#D7E4F5" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "terminal") {
    body = <>
      <rect x={s * 0.06} y={s * 0.12} width={s * 0.88} height={s * 0.7} rx={16} fill="#101C32" stroke={stroke} strokeWidth={8} />
      <circle cx={s * 0.18} cy={s * 0.24} r={s * 0.035} fill="#E94723" />
      <circle cx={s * 0.28} cy={s * 0.24} r={s * 0.035} fill="#F6D889" />
      <circle cx={s * 0.38} cy={s * 0.24} r={s * 0.035} fill="#7DCEA0" />
    </>;
  } else if (name === "phone") {
    body = <rect x={s * 0.3} y={s * 0.04} width={s * 0.4} height={s * 0.86} rx={28} {...common} />;
  } else if (name === "cloud") {
    body = <path d={`M${s * 0.28} ${s * 0.62} H${s * 0.74} A${s * 0.16} ${s * 0.16} 0 0 0 ${s * 0.7} ${s * 0.34} A${s * 0.22} ${s * 0.22} 0 0 0 ${s * 0.3} ${s * 0.38} A${s * 0.14} ${s * 0.14} 0 0 0 ${s * 0.28} ${s * 0.62} Z`} {...common} />;
  } else if (name === "user") {
    body = <>
      <circle cx={s / 2} cy={s * 0.3} r={s * 0.16} {...common} />
      <path d={`M${s * 0.22} ${s * 0.82} C${s * 0.22} ${s * 0.52} ${s * 0.78} ${s * 0.52} ${s * 0.78} ${s * 0.82}`} {...common} />
    </>;
  } else if (name === "disk") {
    body = <>
      <rect x={s * 0.12} y={s * 0.22} width={s * 0.76} height={s * 0.52} rx={18} {...common} />
      <circle cx={s * 0.5} cy={s * 0.48} r={s * 0.14} fill="#D7E4F5" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "shield") {
    body = <path d={`M${s * 0.5} ${s * 0.08} L${s * 0.84} ${s * 0.22} V${s * 0.5} C${s * 0.84} ${s * 0.72} ${s * 0.5} ${s * 0.88} ${s * 0.5} ${s * 0.88} C${s * 0.5} ${s * 0.88} ${s * 0.16} ${s * 0.72} ${s * 0.16} ${s * 0.5} V${s * 0.22} Z`} fill="#E7F6EC" stroke={stroke} strokeWidth={8} />;
  } else if (name === "lock") {
    body = <>
      <rect x={s * 0.24} y={s * 0.42} width={s * 0.52} height={s * 0.4} rx={12} {...common} />
      <path d={`M${s * 0.34} ${s * 0.42} V${s * 0.3} A${s * 0.16} ${s * 0.16} 0 0 1 ${s * 0.66} ${s * 0.3} V${s * 0.42}`} fill="none" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "key") {
    body = <>
      <circle cx={s * 0.32} cy={s * 0.5} r={s * 0.16} fill="none" stroke={stroke} strokeWidth={8} />
      <path d={`M${s * 0.46} ${s * 0.5} H${s * 0.84} M${s * 0.7} ${s * 0.5} V${s * 0.64} M${s * 0.8} ${s * 0.5} V${s * 0.62}`} fill="none" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "clock") {
    body = <>
      <circle cx={s / 2} cy={s / 2} r={s * 0.36} {...common} />
      <path d={`M${s / 2} ${s / 2} V${s * 0.3} M${s / 2} ${s / 2} H${s * 0.68}`} fill="none" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "gear") {
    body = <>
      <circle cx={s / 2} cy={s / 2} r={s * 0.2} {...common} />
      <circle cx={s / 2} cy={s / 2} r={s * 0.34} fill="none" stroke={stroke} strokeWidth={14} strokeDasharray="18 16" />
    </>;
  } else if (name === "package") {
    body = <>
      <path d={`M${s * 0.16} ${s * 0.34} L${s * 0.5} ${s * 0.16} L${s * 0.84} ${s * 0.34} L${s * 0.5} ${s * 0.52} Z`} fill="#F6D889" stroke={stroke} strokeWidth={8} />
      <path d={`M${s * 0.16} ${s * 0.34} V${s * 0.72} L${s * 0.5} ${s * 0.9} L${s * 0.84} ${s * 0.72} V${s * 0.34}`} fill="#fff" stroke={stroke} strokeWidth={8} />
    </>;
  } else if (name === "magnifier") {
    body = <>
      <circle cx={s * 0.42} cy={s * 0.42} r={s * 0.24} fill="#fff" stroke={stroke} strokeWidth={8} />
      <path d={`M${s * 0.6} ${s * 0.6} L${s * 0.84} ${s * 0.84}`} stroke={stroke} strokeWidth={12} />
    </>;
  } else if (name === "check") {
    body = <>
      <circle cx={s / 2} cy={s / 2} r={s * 0.36} fill="#E7F6EC" stroke={OK} strokeWidth={8} />
      <path d={`M${s * 0.3} ${s * 0.52} L${s * 0.44} ${s * 0.66} L${s * 0.72} ${s * 0.36}`} fill="none" stroke={OK} strokeWidth={10} />
    </>;
  } else if (name === "cross") {
    body = <>
      <circle cx={s / 2} cy={s / 2} r={s * 0.36} fill="#FDECEC" stroke={BAD} strokeWidth={8} />
      <path d={`M${s * 0.34} ${s * 0.34} L${s * 0.66} ${s * 0.66} M${s * 0.66} ${s * 0.34} L${s * 0.34} ${s * 0.66}`} stroke={BAD} strokeWidth={10} />
    </>;
  } else if (name === "warning") {
    body = <>
      <path d={`M${s * 0.5} ${s * 0.1} L${s * 0.9} ${s * 0.82} H${s * 0.1} Z`} fill="#FFF4D6" stroke={stroke} strokeWidth={8} />
      <path d={`M${s * 0.5} ${s * 0.36} V${s * 0.58}`} stroke={stroke} strokeWidth={10} />
      <circle cx={s * 0.5} cy={s * 0.7} r={s * 0.035} fill={stroke} />
    </>;
  } else if (name === "trash") {
    body = <>
      <rect x={s * 0.28} y={s * 0.3} width={s * 0.44} height={s * 0.52} rx={8} {...common} />
      <path d={`M${s * 0.22} ${s * 0.3} H${s * 0.78} M${s * 0.4} ${s * 0.22} H${s * 0.6}`} stroke={stroke} strokeWidth={8} />
    </>;
  } else {
    body = <rect x={s * 0.16} y={s * 0.16} width={s * 0.68} height={s * 0.68} rx={20} {...common} />;
  }
  return <g transform={`translate(${x} ${y})`}>{body}</g>;
}

function layout(count: number) {
  if (count <= 2) return [{ x: 240, y: 200 }, { x: 1140, y: 200 }];
  if (count === 3) return [{ x: 140, y: 220 }, { x: 760, y: 180 }, { x: 1380, y: 220 }];
  return [{ x: 180, y: 130 }, { x: 1140, y: 130 }, { x: 180, y: 470 }, { x: 1140, y: 470 }];
}

export const IllustratedScene: React.FC<{ scene: SceneProps; theme?: Theme }> = ({ scene, theme }) => {
  const frame = useCurrentFrame();
  const { i, t } = phase(scene, frame);
  const colors = resolveTheme(theme, scene);
  const graphic = (scene.visual?.graphic || { objects: ["folder", "database"], action: "neutral" }) as Graphic;
  const objects = graphic.objects.slice(0, 4);
  const labels = (graphic.labels || []).slice(0, 3);
  const beats = Math.max(1, scene.micro_beats.length);
  const progress = clamp((i + t) / beats);
  const spots = layout(objects.length);
  const size = objects.length > 3 ? 230 : objects.length === 3 ? 300 : 360;
  const travel = graphic.action === "copy" || graphic.action === "move" || graphic.action === "rollback";
  const scan = graphic.action === "verify" || graphic.action === "wait";
  const tokenX = spots[0].x + size * 0.2 + (spots[Math.min(1, spots.length - 1)].x - spots[0].x) * progress;
  const scanX = spots[Math.min(1, spots.length - 1)].x + 40 + progress * (size - 80);
  const checked = scan ? progress > 0.62 : false;
  const locked = graphic.action === "protect" || (graphic.action === "wait" && progress < 0.78);

  return (
    <AbsoluteFill style={{ background: colors.background, color: colors.ink, fontFamily: "Arial, sans-serif" }}>
      <svg width="1920" height="1080" viewBox="0 0 1920 1080">
        <rect x="1560" y="36" width="300" height="54" rx="16" fill={INK} />
        <text x="1710" y="72" textAnchor="middle" fill="#fff" fontSize="26" fontWeight="700">FetchUp</text>
        {graphic.heading ? (
          <text x="960" y="120" textAnchor="middle" fill={INK} fontSize="48" fontWeight="800">{graphic.heading}</text>
        ) : null}
        {graphic.action === "connect" || graphic.action === "split" || travel ? (
          <path
            d={`M${spots[0].x + size * 0.7} ${spots[0].y + size * 0.4} H${spots[Math.min(1, spots.length - 1)].x}`}
            stroke={ACCENT}
            strokeWidth="10"
            strokeDasharray={graphic.action === "split" ? "18 16" : undefined}
            fill="none"
          />
        ) : null}
        {objects.map((name, index) => {
          const spot = spots[index];
          const shift = graphic.action === "split" ? (index === 0 ? -70 * progress : 70 * progress) : Math.sin((progress + index) * 6) * 10;
          const rise = (graphic.action === "steps" && index <= i ? -28 : 0) + Math.cos((progress + index) * 5) * 8;
          return (
            <g key={`${name}-${index}`} transform={`translate(${shift} ${rise})`}>
              <ObjectArt name={name} x={spot.x} y={spot.y} size={size} hot={index === Math.min(i, objects.length - 1)} />
              {labels[index] ? (
                <text x={spot.x + size / 2} y={spot.y + size * 0.92 + 42} textAnchor="middle" fill={INK} fontSize="42" fontWeight="800">
                  {labels[index]}
                </text>
              ) : null}
            </g>
          );
        })}
        {travel ? <circle cx={tokenX} cy={spots[0].y + size * 0.42} r="34" fill={ACCENT} /> : null}
        {scan ? <circle cx={scanX} cy={spots[Math.min(1, spots.length - 1)].y + size * 0.45} r="26" fill={ACCENT} /> : null}
        {locked ? <ObjectArt name="lock" x={spots[0].x + size * 0.58} y={spots[0].y + size * 0.38} size={140} hot /> : null}
        {checked ? <ObjectArt name="check" x={1500} y={640} size={170} hot /> : null}
        <rect x="160" y="820" width={Math.max(40, 1600 * progress)} height="14" rx="7" fill={ACCENT} />
        {graphic.literal ? (
          <g>
            <rect x="360" y="700" width="1200" height="120" rx="18" fill="#101C32" />
            <text x="400" y="774" fill="#D7F5C8" fontSize="40" fontFamily="monospace">{graphic.literal}</text>
          </g>
        ) : null}
      </svg>
    </AbsoluteFill>
  );
};
