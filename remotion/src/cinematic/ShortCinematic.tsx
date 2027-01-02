import React from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { CinematicStage, type CinematicPalette, type CinematicSpec } from "./CinematicStage";

type ShortScene = {
  startFrame: number;
  durationInFrames: number;
  cinematic: CinematicSpec;
};

export type ShortCinematicProps = {
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  title?: string;
  cinematic_palette?: CinematicPalette;
  scenes: ShortScene[];
  caption_groups?: Array<{ start_sec: number; end_sec: number; words: Array<{ w: string }> }>;
};

export const ShortCinematic: React.FC<ShortCinematicProps> = ({ scenes, cinematic_palette, caption_groups }) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: cinematic_palette?.bg || "#071018" }}>
      {scenes.map((scene) => (
        <Sequence key={scene.startFrame} from={scene.startFrame} durationInFrames={scene.durationInFrames}>
          <CinematicStage spec={scene.cinematic} palette={cinematic_palette} durationInFrames={scene.durationInFrames} />
        </Sequence>
      ))}
      <ShortCaptions groups={caption_groups || []} fps={fps} plate={cinematic_palette?.plate || "#0F172A"} ink={cinematic_palette?.ink || "#F8FAFC"} />
    </AbsoluteFill>
  );
};

const ShortCaptions: React.FC<{
  groups: Array<{ start_sec: number; end_sec: number; words: Array<{ w: string }> }>;
  fps: number;
  plate: string;
  ink: string;
}> = ({ groups, fps, plate, ink }) => {
  const frame = useCurrentFrame();
  const t = frame / fps;
  const active = groups.find((group) => t >= group.start_sec && t < group.end_sec);
  if (!active) return null;
  const text = active.words.map((word) => word.w).join(" ");
  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 64,
        bottom: 220,
        background: plate,
        color: ink,
        borderRadius: 18,
        padding: "16px 18px",
        fontFamily: "Liberation Sans, sans-serif",
        fontWeight: 800,
        fontSize: text.length > 42 ? 32 : 40,
        lineHeight: 1.15,
        textAlign: "center",
      }}
    >
      {text}
    </div>
  );
};
