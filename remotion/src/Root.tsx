import React from "react";
import { Composition } from "remotion";
import { InsiderForceLongform } from "./InsiderForceLongform";
import { compositionMetadata, PropsSchema, type LongformProps } from "./types";
import { ShortCinematic, type ShortCinematicProps } from "./cinematic/ShortCinematic";

const SHORT_DEFAULT: ShortCinematicProps = {
  fps: 30,
  width: 1080,
  height: 1920,
  durationInFrames: 90,
  title: "Hook",
  scenes: [
    {
      startFrame: 0,
      durationInFrames: 90,
      cinematic: {
        scene_type: "hardware_reveal",
        camera: "push",
        lighting: "studio_key",
        palette_id: "obsidian_cyan",
        labels: ["Xbox", "Sync"],
        metric: "6",
        objects: ["Xbox"],
        seed: 1,
      },
    },
  ],
};

const DEFAULT_PROPS: LongformProps = {
  fps: 24,
  width: 1920,
  height: 1080,
  durationInFrames: 144,
  total_duration_sec: 6.0,
  finale_hold_sec: 0.65,
  title: "InsiderForce Preview",
  scenes: [
    {
      scene_index: 0,
      act_index: 1,
      archetype: "editorial_headline_hook",
      headline: "Why Cloud Wrappers Lose 85% Margin",
      sublabel: "Accessibility trees vs pixel streaming",
      startFrame: 0,
      durationInFrames: 80,
      transitionOutFrames: 8,
      start_sec: 0,
      end_sec: 3.0,
      start_num: "200",
      end_num: "0",
      unit: "$/mo",
      emphasis_text: "Cloud Wrappers",
      badge_text: "26X FASTER",
      micro_beats: [
        {
          t_sec: 0,
          frame: 0,
          primitive: "reveal_element",
          target_index: 0,
          intensity: "punch",
          camera: { x: 0, y: 0, scale: 1 },
          sfx: "soft_thud",
        },
        {
          t_sec: 1.833,
          frame: 44,
          primitive: "highlight_sweep",
          target_index: 1,
          intensity: "punch",
          camera: { x: -110, y: -18, scale: 1.13 },
          sfx: "soft_thud",
        },
      ],
    },
    {
      scene_index: 1,
      act_index: 2,
      archetype: "mechanism_flow",
      headline: "Inside Native UI Trees",
      sublabel: "Direct OS tree lookup skips pixels",
      startFrame: 72,
      durationInFrames: 72,
      transitionOutFrames: 0,
      start_sec: 3.0,
      end_sec: 6.0,
      is_final_beat: true,
      flow_mode: "bypass",
      nodes: [
        { label: "User Action", sub: "Trigger", tone: "neutral" },
        { label: "Vision OCR", sub: "2000ms Tax", tone: "danger" },
        { label: "OS UI Tree", sub: "14ms Direct", tone: "success" },
      ],
      micro_beats: [
        {
          t_sec: 3.125,
          frame: 75,
          primitive: "path_pulse",
          target_index: 0,
          intensity: "punch",
          camera: { x: 80, y: 14, scale: 1.09 },
          sfx: "wood_tick",
        },
        {
          t_sec: 4.8,
          frame: 115,
          primitive: "stat_pop",
          target_index: 1,
          intensity: "breathe",
          camera: { x: 0, y: -10, scale: 1.06 },
          sfx: "alert_chime",
        },
      ],
    },
  ],
  act_bounds: [[0, 3.0], [3.0, 6.0]],
  transition_windows: [[72, 79]],
  caption_groups: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
    <Composition
      id="InsiderForceLongform"
      component={InsiderForceLongform}
      schema={PropsSchema}
      defaultProps={DEFAULT_PROPS}
      fps={DEFAULT_PROPS.fps}
      width={DEFAULT_PROPS.width}
      height={DEFAULT_PROPS.height}
      durationInFrames={DEFAULT_PROPS.durationInFrames}
      calculateMetadata={({ props }) => compositionMetadata(props)}
    />
    <Composition
      id="FetchUpShortCinematic"
      component={ShortCinematic}
      defaultProps={SHORT_DEFAULT}
      fps={30}
      width={1080}
      height={1920}
      durationInFrames={90}
      calculateMetadata={({ props }) => ({
        fps: props.fps || 30,
        width: props.width || 1080,
        height: props.height || 1920,
        durationInFrames: props.durationInFrames || 90,
      })}
    />
    </>
  );
};
