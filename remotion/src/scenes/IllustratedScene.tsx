import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { resolveTheme, type Theme } from "../theme";
import type { SceneProps } from "../types";
import { phase } from "./Geometry";

type Graphic = {
  objects?: string[];
  action?: string;
  template?: string;
  roles?: Record<string, { object: string; label?: string }>;
  labels?: string[];
  heading?: string;
  literal?: string;
  variant?: string;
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
  } else if (name === "logs") {
    body = <>
      <rect x={s * 0.16} y={s * 0.1} width={s * 0.68} height={s * 0.78} rx={12} {...common} />
      {[0.28, 0.44, 0.6].map((yy) => <rect key={yy} x={s * 0.28} y={s * yy} width={s * 0.44} height={s * 0.06} rx={4} fill="#D7E4F5" />)}
    </>;
  } else {
    body = <rect x={s * 0.16} y={s * 0.16} width={s * 0.68} height={s * 0.68} rx={20} {...common} />;
  }
  return <g transform={`translate(${x} ${y})`}>{body}</g>;
}

type Role = { object: string; label?: string };

function Label({ x, y, text }: { x: number; y: number; text?: string }) {
  if (!text) return null;
  return <text x={x} y={y} textAnchor="middle" fill={INK} fontSize="44" fontWeight="800">{text}</text>;
}

function Stage() {
  return <>
    <rect x="0" y="0" width="1920" height="1080" fill={PAPER} />
    <rect x="80" y="120" width="1760" height="760" rx="36" fill="#EFEAE0" />
    <rect x="80" y="820" width="1760" height="18" fill="#D9D1C3" />
    <rect x="1560" y="36" width="300" height="54" rx="16" fill={INK} />
    <text x="1710" y="72" textAnchor="middle" fill="#fff" fontSize="26" fontWeight="700">FetchUp</text>
  </>;
}

export const IllustratedScene: React.FC<{ scene: SceneProps; theme?: Theme }> = ({ scene, theme }) => {
  const frame = useCurrentFrame();
  const { i, t } = phase(scene, frame);
  const colors = resolveTheme(theme, scene);
  const graphic = (scene.visual?.graphic || { template: "neutral", roles: {} }) as Graphic & { template?: string; roles?: Record<string, Role>; variant?: string };
  const roles = graphic.roles || {};
  const beats = Math.max(1, scene.micro_beats.length);
  const p = clamp((i + t) / beats);
  const template = graphic.template || "neutral";
  const nudge = graphic.variant ? 36 : 0;
  const role = (name: string, fallback: string) => roles[name]?.object || fallback;
  const label = (name: string) => roles[name]?.label || "";

  return (
    <AbsoluteFill style={{ background: colors.background, color: colors.ink, fontFamily: "Arial, sans-serif" }}>
      <svg width="1920" height="1080" viewBox="0 0 1920 1080">
        <Stage />
        <g transform={`translate(${nudge} 0)`}>
        {template === "keep_and_add" && <>
          <ObjectArt name="database" x={220} y={220} size={460} hot={false} />
          <Label x={450} y={740} text={label("old") || "Old database"} />
          <g transform={`translate(0 ${180 * (1 - p)})`} opacity={0.35 + 0.65 * p}>
            <ObjectArt name="database" x={1040} y={220} size={460} hot />
            <Label x={1270} y={740} text={label("new") || "PostgreSQL 19"} />
          </g>
          {p > 0.55 && <path d="M1180 280 C 980 120, 620 120, 520 280" fill="none" stroke={ACCENT} strokeWidth="14" strokeDasharray={`${420 * Math.min(1, (p - 0.55) / 0.45)} 420`} />}
        </>}
        {template === "split" && <>
          <g transform={`translate(${-280 * p} 0)`}>
            <ObjectArt name="photo" x={620} y={240} size={420} hot={false} />
            <Label x={830} y={740} text={label("left") || "Photos"} />
          </g>
          <g transform={`translate(${280 * p} 0)`}>
            <ObjectArt name="album" x={860} y={240} size={420} hot />
            <Label x={1070} y={740} text={label("right") || "Albums"} />
          </g>
          {p > 0.35 && <rect x="940" y="180" width="16" height="560" rx="8" fill={ACCENT} opacity={Math.min(1, (p - 0.35) / 0.3)} />}
        </>}
        {template === "contain" && <>
          <path d="M180 430 H360 L410 360 H700 V760 H180 Z" fill="#F6D889" stroke={INK} strokeWidth="8" />
          <clipPath id="folder-mouth"><rect x="190" y="430" width="500" height="320" /></clipPath>
          <g transform={`translate(0 ${-40 + 280 * Math.min(1, p / 0.5)})`}>
            <ObjectArt name="photo" x={300} y={160} size={250} hot />
          </g>
          <path d="M180 470 H700 V760 H180 Z" fill="#F3C96A" stroke={INK} strokeWidth="8" />
          <Label x={440} y={820} text={label("folder") || "Folder"} />
          <ellipse cx="1370" cy="300" rx="190" ry="70" fill="#fff" stroke={ACCENT} strokeWidth="8" />
          <path d="M1180 300 V620 C1180 690 1560 690 1560 620 V300" fill="#fff" stroke={ACCENT} strokeWidth="8" />
          <ellipse cx="1370" cy="620" rx="190" ry="70" fill="#F3EFE4" stroke={ACCENT} strokeWidth="8" />
          <Label x={1370} y={800} text={label("database") || "Database"} />
          <clipPath id="db-mouth"><rect x="1190" y="310" width="360" height="300" /></clipPath>
          {p > 0.45 && <g clipPath="url(#db-mouth)" transform={`translate(0 ${-220 + 300 * Math.min(1, (p - 0.45) / 0.45)})`}>
            <ObjectArt name="album" x={1220} y={250} size={140} hot />
            <ObjectArt name="user" x={1340} y={270} size={120} hot={false} />
            <ObjectArt name="gear" x={1450} y={280} size={110} hot={false} />
          </g>}
        </>}
        {template === "backup" && <>
          <ObjectArt name="folder" x={120} y={160} size={400} hot={false} />
          <Label x={320} y={600} text={label("folder") || "Folder"} />
          <ObjectArt name="database" x={120} y={500} size={280} hot={false} />
          <Label x={260} y={820} text={label("database") || "Database"} />
          <rect x="1120" y="200" width="560" height="500" rx="28" fill="#fff" stroke={ACCENT} strokeWidth="8" />
          <rect x="1180" y="260" width="440" height="70" rx="12" fill="#D7E4F5" />
          <circle cx="1400" cy="500" r="70" fill="#D7E4F5" stroke={ACCENT} strokeWidth="8" />
          <Label x={1400} y={800} text={label("drive") || "Backup"} />
          <Label x={320} y={150} text={label("folder") || "Folder"} />
          <g transform={`translate(${740 * p} ${20 * p})`}><ObjectArt name="folder" x={500} y={180} size={150} hot /></g>
          <g transform={`translate(${760 * p} ${-20 * p})`}><ObjectArt name="database" x={480} y={520} size={140} hot={false} /></g>
          {p > 0.7 && <ObjectArt name="check" x={1500} y={220} size={140} hot />}
          {p > 0.85 && <ObjectArt name="check" x={1500} y={400} size={140} hot />}
        </>}
        {template === "build_beside" && <>
          <ObjectArt name="folder" x={180} y={230} size={520} hot={false} />
          <Label x={440} y={820} text={label("old") || "Old folder"} />
          <g opacity={0.25 + 0.75 * p} transform={`translate(${40 * (1 - p)} 0)`}>
            <ObjectArt name="folder" x={1080} y={230} size={520} hot />
            <Label x={1340} y={820} text={label("new") || "New folder"} />
            {p > 0.45 && <ObjectArt name="file" x={1220} y={360} size={180} hot />}
          </g>
        </>}
        {template === "protect" && <>
          <ObjectArt name="folder" x={620} y={200} size={620} hot={false} />
          <Label x={930} y={860} text={label("subject") || "Old folder"} />
          <ObjectArt name="lock" x={980} y={430} size={180} hot />
          <g transform={`translate(${p < 0.55 ? 420 * (p / 0.55) : 420 * (1 - (p - 0.55) / 0.45)} 0)`}>
            <ObjectArt name="trash" x={40} y={280} size={340} hot={false} />
          </g>
          <ObjectArt name="shield" x={1180} y={250} size={280} hot />
        </>}
        {template === "inspect" && <>
          <ObjectArt name="laptop" x={360} y={160} size={980} hot={false} />
          <Label x={850} y={860} text={label("screen") || "Library"} />
          {p > 0.2 && [0, 1, 2, 3].map((n) => <ObjectArt key={n} name="photo" x={560 + (n % 2) * 220} y={250 + Math.floor(n / 2) * 160} size={180} hot={false} />)}
          <g transform={`translate(${280 * p} ${40 * Math.sin(p * 6)})`}>
            <ObjectArt name="magnifier" x={700} y={280} size={220} hot />
          </g>
          {p > 0.75 && <ObjectArt name="check" x={1280} y={220} size={160} hot />}
        </>}
        {template === "rollback" && <>
          <ObjectArt name="laptop" x={120} y={180} size={620} hot={false} />
          <ObjectArt name="folder" x={1180} y={140} size={360} hot={p < 0.5} />
          <Label x={1360} y={530} text={label("new") || "New folder"} />
          <ObjectArt name="folder" x={1180} y={560} size={280} hot={p >= 0.5} />
          <Label x={1320} y={860} text={label("old") || "Old folder"} />
          <path d={`M740 340 H${1120 - 280 * Math.min(1, p / 0.5)}`} stroke={p < 0.5 ? BAD : "#D9D1C3"} strokeWidth="16" />
          <g transform={`translate(0 ${12 * Math.sin(p * 12)})`}>
            {p < 0.55 && <ObjectArt name="warning" x={300} y={250} size={220} hot />}
          </g>
          {p > 0.5 && <path d="M740 500 C 900 620, 1040 680, 1180 680" fill="none" stroke={ACCENT} strokeWidth="16" strokeDasharray={`${900 * Math.min(1, (p - 0.5) / 0.5)} 900`} />}
        </>}
        {template === "gated" && <>
          <ObjectArt name="folder" x={120} y={220} size={520} hot={false} />
          <Label x={380} y={820} text={label("subject") || "Old folder"} />
          {p < 0.82 && <ObjectArt name="lock" x={420} y={420} size={180} hot />}
          <ObjectArt name="database" x={860} y={180} size={400} hot={p > 0.25} />
          <Label x={1060} y={640} text={label("gate_a") || "Database"} />
          <g opacity={Math.min(1, p / 0.35)} transform={`translate(0 ${30 * (1 - Math.min(1, p / 0.35))})`}>
            <ObjectArt name="check" x={1180} y={180} size={140} hot />
          </g>
          <ObjectArt name="disk" x={860} y={470} size={400} hot={p > 0.55} />
          <Label x={1060} y={900} text={label("gate_b") || "Backup"} />
          {p > 0.7 && <ObjectArt name="check" x={1180} y={500} size={140} hot />}
        </>}
        {template === "optional" && <>
          <rect x="180" y="200" width="700" height="560" rx="32" fill="#fff" stroke={INK} strokeWidth="8" />
          <rect x="1040" y="200" width="700" height="560" rx="32" fill="#fff" stroke={INK} strokeWidth="8" />
          <ObjectArt name="gear" x={340} y={280} size={360} hot={false} />
          <ObjectArt name="clock" x={1200} y={280} size={360} hot={false} />
          <Label x={530} y={700} text="Now" />
          <Label x={1390} y={700} text="Later" />
          <path d={`M960 180 V${180 + 520 * p}`} stroke={ACCENT} strokeWidth="10" />
        </>}
        {(template === "neutral" || template === "connect" || template === "compare" || template === "steps" || template === "search_logs" || template === "terminal" || template === "block" || template === "replace") && <>
          <ObjectArt name={role("left", role("from", role("pod", role("screen", role("request", role("paid", "laptop"))))))} x={180} y={220} size={520} hot={false} />
          <Label x={440} y={820} text={label("left") || label("from") || label("pod") || label("screen") || label("request") || label("paid")} />
          <ObjectArt name={role("right", role("to", role("store", role("stash", role("service", role("free", "server"))))))} x={1120} y={220} size={520} hot />
          <Label x={1380} y={820} text={label("right") || label("to") || label("store") || label("stash") || label("service") || label("free")} />
          {template === "connect" && <path d={`M700 460 H${700 + 420 * p}`} stroke={ACCENT} strokeWidth="16" />}
          {template === "search_logs" && <g transform={`translate(${360 * p} ${30 * Math.sin(p * 8)})`}><ObjectArt name="logs" x={620} y={300} size={240} hot /></g>}
          {template === "search_logs" && p > 0.55 && <ObjectArt name="magnifier" x={980} y={250} size={200} hot />}
          {template === "terminal" && <g transform={`translate(${40 * Math.sin(p * 10)} ${20 * p})`}><ObjectArt name="file" x={820} y={280} size={220} hot /></g>}
          {template === "block" && <g transform={`translate(${220 * p} ${16 * Math.sin(p * 10)})`}><ObjectArt name="key" x={620} y={320} size={200} hot /></g>}
          {template === "block" && <g transform={`translate(0 ${-40 * Math.min(1, p)})`} opacity={0.35 + 0.65 * p}><ObjectArt name="shield" x={860} y={280} size={240} hot /></g>}
          {template === "compare" && <g transform={`translate(${40 * p} ${20 * Math.sin(p * 8)})`}><ObjectArt name="key" x={820} y={300} size={200} hot /></g>}
          {template === "connect" && <g transform={`translate(${300 * p} 0)`}><ObjectArt name="key" x={700} y={300} size={180} hot /></g>}
          {template === "replace" && <g transform={`translate(${-80 * p} 0)`} opacity={1 - 0.5 * p}><ObjectArt name="package" x={180} y={220} size={520} hot={false} /></g>}
          {template === "terminal" && graphic.literal ? <text x="960" y="780" textAnchor="middle" fill={INK} fontSize="40" fontFamily="monospace">{graphic.literal}</text> : null}
        </>}
        </g>
      </svg>
    </AbsoluteFill>
  );
};
