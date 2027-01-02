import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import { EntityModel, PacketModel, QueueModel, ServerRackModel } from "./models";

export type CinematicEntity = {
  kind: string;
  role?: string;
};

export type CinematicSpec = {
  scene_type: string;
  camera: string;
  lighting: string;
  palette_id: string;
  labels: string[];
  metric: string;
  objects?: string[];
  depth_of_field?: boolean;
  seed: number;
  entities?: CinematicEntity[];
  action?: string;
  primary?: string;
  template_id?: string;
  narration?: string;
  start_sec?: number;
  end_sec?: number;
  cue?: number;
};

export type CinematicPalette = {
  id: string;
  bg: string;
  fog: string;
  key: string;
  accent: string;
  metal: string;
  ink: string;
  plate: string;
};

const FALLBACK: CinematicPalette = {
  id: "obsidian_cyan",
  bg: "#071018",
  fog: "#0B1C28",
  key: "#7DD3FC",
  accent: "#F59E0B",
  metal: "#94A3B8",
  ink: "#F8FAFC",
  plate: "#0F172A",
};

const CameraRig: React.FC<{ camera: string; duration: number }> = ({ camera, duration }) => {
  const frame = useCurrentFrame();
  const { camera: threeCam } = useThree();
  const { width, height } = useVideoConfig();
  const portrait = height > width;
  const t = interpolate(frame, [0, Math.max(1, duration - 1)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const orbit = camera === "orbit" ? t * Math.PI * 0.45 : t * 0.18;
  const base = portrait ? 7.1 : 6.8;
  const radius = camera === "push" || camera === "dolly_reveal" ? base - t * 1.1 : base - 0.3;
  const camHeight = camera === "crane" ? 1.8 + t * 1.2 : 2.15 + Math.sin(t * Math.PI) * 0.18;
  const drift = camera === "drift" ? Math.sin(t * Math.PI * 2) * 0.28 : 0;
  threeCam.position.set(Math.sin(orbit) * radius + drift, camHeight, Math.cos(orbit) * radius);
  threeCam.lookAt(0, 0.9, 0);
  return null;
};

const Lights: React.FC<{ lighting: string; palette: CinematicPalette }> = ({ lighting, palette }) => {
  const frame = useCurrentFrame();
  const pulse = 0.9 + Math.sin(frame / 10) * 0.08;
  return (
    <>
      <ambientLight intensity={lighting === "overhead_soft" ? 0.9 : 0.55} />
      <directionalLight position={[4, 7, 3]} intensity={1.8 * pulse} color={palette.key} />
      <pointLight position={[-3, 3, 2]} intensity={lighting === "rim_cyan" ? 1.8 : 1.1} color={palette.accent} />
      {lighting === "split_contrast" ? <spotLight position={[0, 6, -2]} intensity={0.9} angle={0.5} color="#ffffff" /> : null}
    </>
  );
};

const actionProgress = (frame: number, duration: number, cue: number) => {
  const start = Math.max(0, Math.min(0.85, cue)) * Math.max(1, duration - 1);
  return interpolate(frame, [start, Math.min(duration - 1, start + Math.max(12, duration * 0.45))], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
};

const GroundedScene: React.FC<{ spec: CinematicSpec; palette: CinematicPalette }> = ({ spec, palette }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const portrait = height > width;
  const cue = typeof spec.cue === "number" ? spec.cue : 0.35;
  const progress = actionProgress(frame, durationInFrames, cue);
  const entities = (spec.entities || []).slice(0, 4);
  const action = spec.action || "reveal";
  const rise = interpolate(frame, [0, 14], [0.15, 1], { extrapolateRight: "clamp" });
  const spread = portrait ? 1.2 : 2.05;

  if (action === "cascade") {
    const slots = portrait ? [-1.55, -0.52, 0.52, 1.55] : [-2.1, -0.7, 0.7, 2.1];
    return (
      <group scale={portrait ? 0.86 : 1}>
        {slots.map((x, i) => {
          const local = Math.max(0, Math.min(1, (progress - i * 0.18) / 0.28));
          return (
            <group key={x} position={[x, 0, local * 0.15]} rotation={[0, 0, local * 0.42]}>
              <ServerRackModel palette={palette} alert={local > 0.4} />
            </group>
          );
        })}
      </group>
    );
  }

  if (action === "flood" || action === "sync") {
    return (
      <group>
        <group position={[-spread, 0, 0]} scale={rise}>
          <EntityModel kind="console" palette={palette} progress={progress} />
        </group>
        <group position={[spread, 0, 0]}>
          <EntityModel kind="server_rack" palette={palette} progress={progress} alert={action === "flood" && progress > 0.7} />
        </group>
        {(action === "flood" ? [0, 1, 2, 3, 4] : [0, 1, 2]).map((i) => {
          const travel = Math.max(0, Math.min(1, progress * 1.3 - i * 0.12));
          return (
            <PacketModel
              key={i}
              palette={palette}
              bad={action === "flood" && i === 4}
              position={[-1.4 + travel * 3.1, 0.7 + (i % 2) * 0.25, (i - 2) * 0.28]}
            />
          );
        })}
      </group>
    );
  }

  if (action === "reject") {
    const stopped = progress > 0.55;
    return (
      <group>
        <group position={[0.2, 0, 0]}>
          <EntityModel kind="validator_gate" palette={palette} progress={progress} />
        </group>
        <PacketModel palette={palette} bad position={[-(portrait ? 1.25 : 1.8) + Math.min(progress, 0.55) * 2.2, 0.7, 0]} />
        {stopped ? <PacketModel palette={palette} bad position={[-0.35, 0.7, 0.55]} /> : null}
        <group position={[portrait ? 1.45 : 2.2, 0, 0]}>
          <EntityModel kind="database" palette={palette} progress={progress} />
        </group>
      </group>
    );
  }

  if (action === "lock") {
    return (
      <group>
        <group position={[-1.3, 0, 0]}>
          <EntityModel kind="server_rack" palette={palette} progress={progress} alert={progress > 0.5} />
        </group>
        <group position={[1.1, 0.2, 0.4]} scale={0.7 + progress * 0.5}>
          <EntityModel kind="lock" palette={palette} progress={progress} />
        </group>
        <PacketModel palette={palette} position={[-0.1, 0.8, 0.8]} />
      </group>
    );
  }

  if (action === "queue") {
    return (
      <group>
        <group position={[0, 0, 0]}>
          <QueueModel palette={palette} progress={progress} />
        </group>
        <group position={[portrait ? 1.45 : 2.15, 0, 0]}>
          <EntityModel kind="server_rack" palette={palette} progress={progress} alert={progress > 0.7} />
        </group>
      </group>
    );
  }

  if (action === "spin") {
    return (
      <group>
        <group position={[0, 0, 0]}>
          <EntityModel kind="clock" palette={palette} progress={progress} />
        </group>
        <group position={[-spread, 0, 0.2]} scale={0.85}>
          <EntityModel kind="console" palette={palette} progress={1} />
        </group>
        <group position={[spread, 0.2, 0]}>
          <EntityModel kind="cloud" palette={palette} progress={progress} />
        </group>
      </group>
    );
  }

  const span = Math.max(1, entities.length - 1);
  return (
    <group>
      {entities.map((entity, index) => {
        const x = entities.length === 1 ? 0 : -(portrait ? 1.5 : 2.4) + (index * (portrait ? 3.0 : 4.8)) / span;
        const alert = action === "outage" || action === "lock";
        return (
          <group key={`${entity.kind}-${index}`} position={[x, 0, 0]} scale={rise}>
            <EntityModel kind={entity.kind} palette={palette} progress={progress} alert={alert} />
          </group>
        );
      })}
      {action === "connect" ? (
        <mesh position={[0, 0.45, 0]} rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.04, 0.04, 4.2, 8]} />
          <meshStandardMaterial color={palette.accent} emissive={palette.accent} emissiveIntensity={0.25} />
        </mesh>
      ) : null}
    </group>
  );
};

export const CinematicStage: React.FC<{
  spec: CinematicSpec;
  palette?: CinematicPalette;
  durationInFrames: number;
  transitionOutFrames?: number;
}> = ({ spec, palette, durationInFrames, transitionOutFrames = 0 }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const colors = palette || FALLBACK;
  const labels = (spec.labels || []).slice(0, 2);
  const labelsVisible = frame < Math.max(1, durationInFrames - Math.max(0, transitionOutFrames));
  const grounded = Array.isArray(spec.entities) && spec.entities.length > 0;
  return (
    <AbsoluteFill style={{ background: colors.bg }}>
      <ThreeCanvas width={width} height={height} style={{ width, height }}>
        <color attach="background" args={[colors.bg]} />
        <fog attach="fog" args={[colors.fog, 12, 26]} />
        <CameraRig camera={spec.camera} duration={durationInFrames} />
        <Lights lighting={spec.lighting} palette={colors} />
        {grounded ? <GroundedScene spec={spec} palette={colors} /> : <GroundedScene spec={{ ...spec, entities: [{ kind: "console" }, { kind: "server_rack" }], action: "sync" }} palette={colors} />}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]} receiveShadow>
          <planeGeometry args={[28, 28]} />
          <meshStandardMaterial color="#1E293B" metalness={0.2} roughness={0.7} />
        </mesh>
      </ThreeCanvas>
      {labelsVisible ? (
        <div
          style={{
            position: "absolute",
            left: 48,
            right: 48,
            top: height > width ? 188 : 148,
            display: "flex",
            flexDirection: "column",
            alignItems: "flex-start",
            gap: 12,
            maxWidth: spec.metric ? "62%" : "78%",
          }}
        >
          {labels.map((label) => (
            <div
              key={label}
              style={{
                background: colors.plate,
                color: colors.ink,
                border: `2px solid ${colors.key}`,
                borderRadius: 14,
                padding: "10px 14px",
                fontFamily: "Liberation Sans, sans-serif",
                fontWeight: 800,
                fontSize: height > width ? 36 : 28,
                lineHeight: 1.1,
                whiteSpace: "nowrap",
                maxWidth: "100%",
              }}
            >
              {label}
            </div>
          ))}
        </div>
      ) : null}
      {labelsVisible && spec.metric ? (
        <div
          style={{
            position: "absolute",
            right: height > width ? 72 : 56,
            top: height > width ? 300 : 148,
            background: colors.plate,
            color: colors.ink,
            borderRadius: 16,
            padding: "12px 16px",
            fontFamily: "Liberation Sans, sans-serif",
            fontWeight: 900,
            fontSize: height > width ? 64 : 52,
          }}
        >
          {spec.metric}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
