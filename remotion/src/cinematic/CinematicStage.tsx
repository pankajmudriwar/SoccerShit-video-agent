import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";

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
  const t = interpolate(frame, [0, Math.max(1, duration - 1)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const orbit = camera === "orbit" ? t * Math.PI * 1.15 : t * 0.42;
  const radius = camera === "push" || camera === "dolly_reveal" ? 5.1 - t * 1.8 : 4.6;
  const height = camera === "crane" ? 1.1 + t * 2.4 : 1.5 + Math.sin(t * Math.PI) * 0.55;
  const drift = camera === "drift" ? Math.sin(t * Math.PI * 2) * 1.15 : 0;
  threeCam.position.set(Math.sin(orbit) * radius + drift, height, Math.cos(orbit) * radius);
  threeCam.lookAt(0, 0.4, 0);
  return null;
};

const Lights: React.FC<{ lighting: string; palette: CinematicPalette }> = ({ lighting, palette }) => {
  const frame = useCurrentFrame();
  const pulse = 0.85 + Math.sin(frame / 8) * 0.15;
  return (
    <>
      <ambientLight intensity={lighting === "overhead_soft" ? 0.85 : 0.48} />
      <directionalLight position={[4, 6, 3]} intensity={2.1 * pulse} color={palette.key} castShadow />
      <pointLight position={[-3, 2, 2]} intensity={lighting === "rim_cyan" ? 2.2 : 1.2} color={palette.accent} />
      {lighting === "split_contrast" ? <spotLight position={[0, 5, -2]} intensity={1.1} angle={0.5} color="#ffffff" /> : null}
    </>
  );
};

const Box: React.FC<{ position: [number, number, number]; scale?: [number, number, number]; color: string; metal?: number }> = ({
  position,
  scale = [1, 1, 1],
  color,
  metal = 0.45,
}) => (
  <mesh position={position} scale={scale} castShadow>
    <boxGeometry args={[1, 1, 1]} />
    <meshStandardMaterial color={color} metalness={metal} roughness={0.28} />
  </mesh>
);

const SceneObjects: React.FC<{ spec: CinematicSpec; palette: CinematicPalette }> = ({ spec, palette }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = frame / Math.max(1, durationInFrames);
  const rise = interpolate(frame, [0, 18], [0.2, 1], { extrapolateRight: "clamp" });
  if (spec.scene_type === "exploded_device") {
    const spread = interpolate(frame, [0, Math.max(12, durationInFrames * 0.7)], [0.15, 1.15], { extrapolateRight: "clamp" });
    return (
      <group>
        <Box position={[0, 0.2, 0]} scale={[2.2, 0.18, 1.3]} color={palette.metal} />
        <Box position={[0, 0.2 + spread, 0]} scale={[1.6, 0.12, 0.9]} color={palette.key} metal={0.2} />
        <Box position={[0, 0.2 + spread * 1.8, 0]} scale={[0.7, 0.16, 0.7]} color={palette.accent} />
      </group>
    );
  }
  if (spec.scene_type === "server_topology") {
    return (
      <group>
        {[-1.6, 0, 1.6].map((x, i) => (
          <Box key={x} position={[x, 0.7 * rise, 0]} scale={[0.7, 1.5, 0.7]} color={i === 1 ? palette.accent : palette.metal} />
        ))}
        <mesh position={[0, 0.15, 0]} rotation={[Math.PI / 2, 0, t * 0.4]}>
          <torusGeometry args={[2.1, 0.04, 8, 48]} />
          <meshStandardMaterial color={palette.key} emissive={palette.key} emissiveIntensity={0.4} />
        </mesh>
      </group>
    );
  }
  if (spec.scene_type === "data_towers") {
    return (
      <group>
        {[0.6, 1.2, 1.8, 1.1].map((h, i) => (
          <Box
            key={i}
            position={[-1.8 + i * 1.2, (h * rise) / 2, 0]}
            scale={[0.7, h * rise, 0.7]}
            color={i === 2 ? palette.accent : palette.key}
          />
        ))}
      </group>
    );
  }
  if (spec.scene_type === "timeline_corridor") {
    return (
      <group>
        {[-2.4, -0.8, 0.8, 2.4].map((z, i) => (
          <Box key={z} position={[Math.sin(t * 2 + i) * 0.2, 0.5, z - t * 1.4]} scale={[1.4, 1, 0.18]} color={i % 2 ? palette.key : palette.metal} />
        ))}
      </group>
    );
  }
  if (spec.scene_type === "globe") {
    return (
      <mesh rotation={[0.3, t * Math.PI * 1.4, 0]}>
        <sphereGeometry args={[1.45, 32, 32]} />
        <meshStandardMaterial color={palette.key} metalness={0.35} roughness={0.4} wireframe={false} />
      </mesh>
    );
  }
  if (spec.scene_type === "concept_metaphor") {
    return (
      <group rotation={[0, t * 0.8, 0]}>
        <mesh>
          <icosahedronGeometry args={[1.15, 0]} />
          <meshStandardMaterial color={palette.accent} metalness={0.5} roughness={0.22} />
        </mesh>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1.8, 0.05, 10, 60]} />
          <meshStandardMaterial color={palette.key} />
        </mesh>
      </group>
    );
  }
  return (
    <group rotation={[0.15, t * 0.9, 0]}>
      <Box position={[0, 0.45, 0]} scale={[3.2 * rise, 0.42, 1.9]} color={palette.metal} metal={0.7} />
      <Box position={[0, 0.95, 0]} scale={[2.1, 0.12, 1.2]} color={palette.key} metal={0.15} />
      <mesh position={[0.7, 0.95, 0.2]}>
        <sphereGeometry args={[0.18, 16, 16]} />
        <meshStandardMaterial color={palette.accent} emissive={palette.accent} emissiveIntensity={0.5} />
      </mesh>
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
  return (
    <AbsoluteFill style={{ background: colors.bg }}>
      <ThreeCanvas width={width} height={height} style={{ width, height }}>
        <color attach="background" args={[colors.bg]} />
        <fog attach="fog" args={[colors.fog, spec.depth_of_field ? 6 : 12, spec.depth_of_field ? 14 : 22]} />
        <CameraRig camera={spec.camera} duration={durationInFrames} />
        <Lights lighting={spec.lighting} palette={colors} />
        <SceneObjects spec={spec} palette={colors} />
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.2, 0]} receiveShadow>
          <circleGeometry args={[8, 48]} />
          <meshStandardMaterial color={colors.metal} metalness={0.35} roughness={0.55} />
        </mesh>
      </ThreeCanvas>
      {spec.depth_of_field ? (
        <AbsoluteFill
          style={{
            pointerEvents: "none",
            boxShadow: "inset 0 0 220px rgba(0,0,0,0.62)",
          }}
        />
      ) : null}
      {labelsVisible ? (
      <div
        style={{
          position: "absolute",
          left: 48,
          right: 48,
          top: height > width ? 168 : 118,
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
            right: 48,
            top: height > width ? 280 : 72,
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
