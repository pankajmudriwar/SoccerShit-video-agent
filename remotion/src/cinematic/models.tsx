import React from "react";
import type { CinematicPalette } from "./CinematicStage";

type Vec3 = [number, number, number];

const Mat: React.FC<{ color: string; metal?: number; glow?: number; opacity?: number }> = ({
  color,
  metal = 0.35,
  glow = 0,
  opacity = 1,
}) => (
  <meshStandardMaterial
    color={color}
    metalness={metal}
    roughness={0.32}
    emissive={glow ? color : "#000000"}
    emissiveIntensity={glow}
    transparent={opacity < 1}
    opacity={opacity}
  />
);

export const ConsoleModel: React.FC<{ palette: CinematicPalette; lit?: boolean }> = ({ palette, lit = true }) => (
  <group>
    <mesh position={[0, 0.28, 0]} castShadow>
      <boxGeometry args={[2.4, 0.42, 1.45]} />
      <Mat color="#475569" metal={0.45} />
    </mesh>
    <mesh position={[0, 0.52, 0.1]}>
      <boxGeometry args={[2.05, 0.08, 1.05]} />
      <Mat color={palette.metal} metal={0.4} />
    </mesh>
    <mesh position={[-0.55, 0.5, 0.62]}>
      <boxGeometry args={[0.7, 0.04, 0.08]} />
      <Mat color="#0B1220" />
    </mesh>
    <mesh position={[0.85, 0.5, 0.55]}>
      <sphereGeometry args={[0.07, 12, 12]} />
      <Mat color={lit ? "#34D399" : "#64748B"} glow={lit ? 0.8 : 0} />
    </mesh>
    {[-0.7, -0.35, 0, 0.35].map((x) => (
      <mesh key={x} position={[x, 0.28, -0.74]}>
        <boxGeometry args={[0.18, 0.08, 0.04]} />
        <Mat color="#0F172A" />
      </mesh>
    ))}
  </group>
);

export const ControllerModel: React.FC<{ palette: CinematicPalette }> = ({ palette }) => (
  <group>
    <mesh position={[0, 0.22, 0]} castShadow>
      <boxGeometry args={[1.35, 0.28, 0.7]} />
      <Mat color="#111827" metal={0.25} />
    </mesh>
    <mesh position={[-0.72, 0.16, 0.18]} rotation={[0.4, 0, 0.3]}>
      <boxGeometry args={[0.38, 0.22, 0.7]} />
      <Mat color="#111827" />
    </mesh>
    <mesh position={[0.72, 0.16, 0.18]} rotation={[0.4, 0, -0.3]}>
      <boxGeometry args={[0.38, 0.22, 0.7]} />
      <Mat color="#111827" />
    </mesh>
    <mesh position={[-0.28, 0.4, 0.05]}>
      <cylinderGeometry args={[0.12, 0.12, 0.1, 16]} />
      <Mat color={palette.key} />
    </mesh>
    <mesh position={[0.32, 0.4, 0.05]}>
      <cylinderGeometry args={[0.12, 0.12, 0.1, 16]} />
      <Mat color={palette.accent} />
    </mesh>
  </group>
);

export const ServerRackModel: React.FC<{ palette: CinematicPalette; alert?: boolean; tilt?: number }> = ({
  palette,
  alert = false,
  tilt = 0,
}) => (
  <group rotation={[tilt, 0, 0]}>
    <mesh position={[0, 1.15, 0]} castShadow>
      <boxGeometry args={[1.15, 2.3, 0.85]} />
      <Mat color="#64748B" metal={0.45} />
    </mesh>
    {[0.35, 0.75, 1.15, 1.55, 1.95].map((y, i) => (
      <group key={y}>
        <mesh position={[0, y, 0.44]}>
          <boxGeometry args={[0.98, 0.28, 0.04]} />
          <Mat color={i === 2 && alert ? palette.accent : "#1E293B"} />
        </mesh>
        <mesh position={[0.38, y, 0.48]}>
          <sphereGeometry args={[0.035, 8, 8]} />
          <Mat color={alert ? "#F87171" : "#34D399"} glow={0.7} />
        </mesh>
      </group>
    ))}
  </group>
);

export const CloudModel: React.FC<{ palette: CinematicPalette }> = ({ palette }) => (
  <group>
    <mesh position={[0, 0.7, 0]}>
      <sphereGeometry args={[0.55, 18, 18]} />
      <Mat color={palette.key} metal={0.1} />
    </mesh>
    <mesh position={[-0.48, 0.55, 0.05]}>
      <sphereGeometry args={[0.38, 16, 16]} />
      <Mat color="#E2E8F0" metal={0.05} />
    </mesh>
    <mesh position={[0.5, 0.58, -0.04]}>
      <sphereGeometry args={[0.4, 16, 16]} />
      <Mat color="#F8FAFC" metal={0.05} />
    </mesh>
    <mesh position={[0.05, 0.42, 0.2]}>
      <sphereGeometry args={[0.34, 16, 16]} />
      <Mat color={palette.key} metal={0.08} />
    </mesh>
  </group>
);

export const DatabaseModel: React.FC<{ palette: CinematicPalette }> = ({ palette }) => (
  <group>
    <mesh position={[0, 0.7, 0]} castShadow>
      <cylinderGeometry args={[0.62, 0.62, 1.4, 28]} />
      <Mat color={palette.metal} metal={0.45} />
    </mesh>
    {[0.2, 0.7, 1.2].map((y) => (
      <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.63, 0.035, 8, 28]} />
        <Mat color={palette.key} glow={0.25} />
      </mesh>
    ))}
  </group>
);

export const PacketModel: React.FC<{ palette: CinematicPalette; bad?: boolean; position?: Vec3 }> = ({
  palette,
  bad = false,
  position = [0, 0.35, 0],
}) => (
  <group position={position}>
    <mesh castShadow>
      <boxGeometry args={[0.32, 0.32, 0.32]} />
      <Mat color={bad ? "#EF4444" : palette.accent} glow={0.45} metal={0.2} />
    </mesh>
    <mesh position={[-0.28, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
      <coneGeometry args={[0.08, 0.18, 8]} />
      <Mat color={bad ? "#FCA5A5" : palette.key} glow={0.3} />
    </mesh>
  </group>
);

export const QueueModel: React.FC<{ palette: CinematicPalette; progress: number }> = ({ palette, progress }) => (
  <group>
    <mesh position={[0, 0.12, 0]}>
      <boxGeometry args={[3.2, 0.12, 0.7]} />
      <Mat color="#334155" metal={0.4} />
    </mesh>
    {[-1.1, -0.35, 0.4, 1.15].map((x, i) => (
      <PacketModel
        key={x}
        palette={palette}
        position={[x + progress * 0.35, 0.38, 0]}
        bad={i === 3}
      />
    ))}
  </group>
);

export const LockModel: React.FC<{ palette: CinematicPalette; closed: number }> = ({ palette, closed }) => (
  <group>
    <mesh position={[0, 0.38, 0]} castShadow>
      <boxGeometry args={[0.7, 0.55, 0.28]} />
      <Mat color={palette.accent} metal={0.5} />
    </mesh>
    <mesh position={[0, 0.78, 0]} rotation={[0, 0, closed * 0.0]}>
      <torusGeometry args={[0.24, 0.055, 10, 20, Math.PI]} />
      <Mat color="#E2E8F0" metal={0.7} />
    </mesh>
    <mesh position={[0, 0.38, 0.16]}>
      <cylinderGeometry args={[0.06, 0.06, 0.08, 12]} />
      <Mat color="#0F172A" />
    </mesh>
  </group>
);

export const ValidatorGateModel: React.FC<{ palette: CinematicPalette; open: number }> = ({ palette, open }) => (
  <group>
    <mesh position={[-0.7, 0.9, 0]}>
      <boxGeometry args={[0.16, 1.8, 0.16]} />
      <Mat color={palette.metal} metal={0.5} />
    </mesh>
    <mesh position={[0.7, 0.9, 0]}>
      <boxGeometry args={[0.16, 1.8, 0.16]} />
      <Mat color={palette.metal} metal={0.5} />
    </mesh>
    <mesh position={[0, 1.75, 0]}>
      <boxGeometry args={[1.56, 0.16, 0.16]} />
      <Mat color={palette.key} glow={0.3} />
    </mesh>
    <mesh position={[0, 0.95, 0]} scale={[1, 1, 0.2 + open * 0.1]}>
      <boxGeometry args={[1.15, 1.35, 0.08]} />
      <Mat color={palette.key} opacity={0.28 + (1 - open) * 0.35} glow={0.2} />
    </mesh>
  </group>
);

export const ClockModel: React.FC<{ palette: CinematicPalette; hours: number }> = ({ palette, hours }) => {
  const hourAngle = ((hours % 12) / 12) * Math.PI * 2;
  const minuteAngle = ((hours * 60) % 60) / 60 * Math.PI * 2;
  return (
    <group>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 1.05, 0]}>
        <cylinderGeometry args={[0.85, 0.85, 0.12, 32]} />
        <Mat color="#F8FAFC" metal={0.15} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 1.05, 0.02]}>
        <torusGeometry args={[0.85, 0.05, 8, 32]} />
        <Mat color={palette.key} />
      </mesh>
      <mesh position={[Math.sin(hourAngle) * 0.28, 1.05 + Math.cos(hourAngle) * 0.28, 0.1]} rotation={[0, 0, -hourAngle]}>
        <boxGeometry args={[0.06, 0.42, 0.04]} />
        <Mat color="#0F172A" />
      </mesh>
      <mesh position={[Math.sin(minuteAngle) * 0.38, 1.05 + Math.cos(minuteAngle) * 0.38, 0.12]} rotation={[0, 0, -minuteAngle]}>
        <boxGeometry args={[0.04, 0.58, 0.03]} />
        <Mat color={palette.accent} />
      </mesh>
      <mesh position={[0, 0.28, 0]}>
        <boxGeometry args={[0.12, 0.56, 0.12]} />
        <Mat color={palette.metal} />
      </mesh>
    </group>
  );
};

export const GlobeModel: React.FC<{ palette: CinematicPalette; spin: number; outage: boolean }> = ({
  palette,
  spin,
  outage,
}) => (
  <group rotation={[0.25, spin, 0]} position={[0, 1.05, 0]}>
    <mesh>
      <sphereGeometry args={[0.95, 28, 28]} />
      <Mat color="#0E7490" metal={0.2} />
    </mesh>
    <mesh rotation={[Math.PI / 2, 0, 0]}>
      <torusGeometry args={[0.96, 0.015, 8, 40]} />
      <Mat color={palette.key} glow={0.2} />
    </mesh>
    <mesh rotation={[0, 0, Math.PI / 2]}>
      <torusGeometry args={[0.96, 0.012, 8, 40]} />
      <Mat color="#E2E8F0" />
    </mesh>
    {outage
      ? (
        [
          [0.4, 0.35, 0.7],
          [-0.55, 0.1, 0.65],
          [0.1, -0.45, 0.75],
        ] as Vec3[]
      ).map((pos) => (
        <mesh key={pos.join(",")} position={pos}>
          <sphereGeometry args={[0.12, 10, 10]} />
          <Mat color="#EF4444" glow={0.8} />
        </mesh>
      ))
      : null}
  </group>
);

export const AvatarModel: React.FC<{ palette: CinematicPalette }> = ({ palette }) => (
  <group>
    <mesh position={[0, 1.15, 0]}>
      <sphereGeometry args={[0.22, 16, 16]} />
      <Mat color="#F1C7A8" metal={0.05} />
    </mesh>
    <mesh position={[0, 0.62, 0]} castShadow>
      <boxGeometry args={[0.48, 0.7, 0.28]} />
      <Mat color={palette.key} metal={0.15} />
    </mesh>
    <mesh position={[-0.16, 0.18, 0]}>
      <boxGeometry args={[0.14, 0.36, 0.16]} />
      <Mat color="#1E293B" />
    </mesh>
    <mesh position={[0.16, 0.18, 0]}>
      <boxGeometry args={[0.14, 0.36, 0.16]} />
      <Mat color="#1E293B" />
    </mesh>
  </group>
);

export const CableModel: React.FC<{ palette: CinematicPalette; length?: number }> = ({ palette, length = 2.2 }) => (
  <mesh rotation={[0, 0, Math.PI / 2]} position={[0, 0.35, 0]}>
    <cylinderGeometry args={[0.045, 0.045, length, 10]} />
    <Mat color={palette.accent} metal={0.3} glow={0.15} />
  </mesh>
);

export const TerminalModel: React.FC<{ palette: CinematicPalette }> = ({ palette }) => (
  <group>
    <mesh position={[0, 0.85, 0]} castShadow>
      <boxGeometry args={[1.8, 1.15, 0.12]} />
      <Mat color="#0B1220" metal={0.3} />
    </mesh>
    <mesh position={[0, 0.85, 0.07]}>
      <boxGeometry args={[1.62, 0.98, 0.02]} />
      <Mat color="#052E16" glow={0.15} />
    </mesh>
    {[0.28, 0.08, -0.12, -0.32].map((y, i) => (
      <mesh key={y} position={[-0.15, 0.85 + y, 0.09]}>
        <boxGeometry args={[1.1 - i * 0.12, 0.05, 0.01]} />
        <Mat color={i === 0 ? palette.accent : "#86EFAC"} glow={0.4} />
      </mesh>
    ))}
    <mesh position={[0, 0.18, 0]}>
      <boxGeometry args={[0.5, 0.28, 0.18]} />
      <Mat color={palette.metal} />
    </mesh>
  </group>
);

export const EntityModel: React.FC<{
  kind: string;
  palette: CinematicPalette;
  progress: number;
  alert?: boolean;
}> = ({ kind, palette, progress, alert }) => {
  switch (kind) {
    case "console":
      return <ConsoleModel palette={palette} lit={progress > 0.15} />;
    case "controller":
      return <ControllerModel palette={palette} />;
    case "server_rack":
      return <ServerRackModel palette={palette} alert={alert} />;
    case "cloud":
      return <CloudModel palette={palette} />;
    case "database":
      return <DatabaseModel palette={palette} />;
    case "packet":
      return <PacketModel palette={palette} bad={alert} />;
    case "queue":
      return <QueueModel palette={palette} progress={progress} />;
    case "lock":
      return <LockModel palette={palette} closed={progress} />;
    case "validator_gate":
      return <ValidatorGateModel palette={palette} open={1 - progress} />;
    case "clock":
      return <ClockModel palette={palette} hours={progress * 6} />;
    case "globe":
      return <GlobeModel palette={palette} spin={progress * Math.PI} outage={alert || progress > 0.45} />;
    case "avatar":
      return <AvatarModel palette={palette} />;
    case "cable":
      return <CableModel palette={palette} />;
    case "terminal":
      return <TerminalModel palette={palette} />;
    default:
      return <ConsoleModel palette={palette} />;
  }
};
