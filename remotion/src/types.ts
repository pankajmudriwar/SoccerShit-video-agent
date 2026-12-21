import { z } from "zod";

export const PALETTE = {
  paper: "#F7F5F0",
  paperAlt: "#EEF2F7",
  card: "#FFFFFF",
  ink: "#0F172A",
  inkMuted: "#475569",
  border: "rgba(15, 23, 42, 0.14)",
  terracotta: "#D95D39",
  indigo: "#4F46E5",
  emerald: "#059669",
  crimson: "#DC2626",
  amber: "#F59E0B",
  highlighter: "rgba(250, 204, 21, 0.42)",
  scrim: "rgba(15, 23, 42, 0.10)",
} as const;

export const HIGH_CONTRAST_SERIES_COLORS = [
  PALETTE.crimson,
  PALETTE.indigo,
  PALETTE.emerald,
  PALETTE.terracotta,
] as const;

export const MicroBeatSchema = z.object({
  t_sec: z.number(),
  frame: z.number(),
  primitive: z.enum([
    "reveal_element",
    "camera_punch",
    "highlight_sweep",
    "path_pulse",
    "stat_pop",
  ]),
  target_index: z.number().int().min(0),
  intensity: z.enum(["punch", "breathe"]),
  camera: z.object({
    x: z.number(),
    y: z.number(),
    scale: z.number(),
  }),
  sfx: z.string().nullable().optional(),
});

export type MicroBeat = z.infer<typeof MicroBeatSchema>;

export const SceneSchema = z.object({
  scene_index: z.number().int().optional(),
  act_index: z.number().int().optional(),
  act_title: z.string().optional(),
  archetype: z.string(),
  headline: z.string(),
  sublabel: z.string().optional(),
  spoken_text: z.string().optional(),
  startFrame: z.number().int(),
  durationInFrames: z.number().int(),
  transitionOutFrames: z.number().int().default(0),
  start_sec: z.number(),
  end_sec: z.number(),
  is_final_beat: z.boolean().optional(),
  stinger: z
    .object({
      badge: z.string(),
      title: z.string(),
      duration_sec: z.number().optional(),
    })
    .nullable()
    .optional(),
  micro_beats: z.array(MicroBeatSchema),

  // EditorialHookScene
  start_num: z.string().optional(),
  end_num: z.string().optional(),
  unit: z.string().optional(),
  emphasis_text: z.string().optional(),
  badge_text: z.string().optional(),

  // StoryMetaphorScene
  svg_markup: z.string().optional(),
  metaphor_caption: z.string().optional(),

  // MechanismFlowScene
  flow_mode: z.enum(["flow", "bypass"]).optional(),
  nodes: z
    .array(
      z.object({
        label: z.string(),
        sub: z.string().optional(),
        tone: z.enum(["neutral", "danger", "accent", "success"]).optional(),
      })
    )
    .optional(),
  metric_before: z.string().optional(),
  metric_after: z.string().optional(),

  // PressEvidenceScene
  evidence_mode: z.enum(["press_quote", "web_capture"]).optional(),
  publication_name: z.string().optional(),
  quote_text: z.string().optional(),
  highlight_phrase: z.string().optional(),
  source_url: z.string().optional(),
  callout_label: z.string().optional(),
  captured_image_path: z.string().optional(),
  captured_image_uri: z.string().optional(),
  focus_box: z
    .object({
      x_pct: z.number(),
      y_pct: z.number(),
      w_pct: z.number(),
      h_pct: z.number(),
    })
    .nullable()
    .optional(),

  // EconomicsChartScene
  y_unit: z.string().optional(),
  y_max: z.number().optional(),
  x_labels: z.array(z.string()).optional(),
  series: z
    .array(
      z.object({
        label: z.string(),
        color: z.string().optional(),
        points: z.array(z.number()),
        raw_points: z.array(z.number()).optional(),
      })
    )
    .optional(),
  peak_label: z.string().optional(),
  peak_value: z.string().optional(),
  alert_callout: z.string().optional(),

  // ClashScorecardScene
  left_title: z.string().optional(),
  right_title: z.string().optional(),
  rows: z
    .array(
      z.object({
        label: z.string(),
        left_val: z.string(),
        right_val: z.string(),
        winner: z.enum(["left", "right", "tie"]).optional(),
        bar_left_pct: z.number().optional(),
        bar_right_pct: z.number().optional(),
      })
    )
    .optional(),
  verdict_text: z.string().optional(),

  // TimelineEscalationScene
  milestones: z
    .array(
      z.object({
        stage_label: z.string(),
        title: z.string(),
        detail: z.string().optional(),
        is_inflection: z.boolean().optional(),
      })
    )
    .optional(),
});

export type SceneProps = z.infer<typeof SceneSchema>;

export const CaptionGroupSchema = z.object({
  start_sec: z.number(),
  end_sec: z.number(),
  words: z.array(
    z.object({
      w: z.string(),
      start: z.number(),
      end: z.number(),
    })
  ),
});

export const PropsSchema = z.object({
  motion: z.array(z.object({
    component:z.string().regex(/^(hud|product|iso|type|dev|data|documentary)\/[a-z]+$/),
    labels:z.array(z.string().max(14)).length(3),headline:z.string().max(43),
    chapter:z.string(),seed:z.number().int(),camera:z.enum(['orbit','push','drift','snap','crane']),
    transition:z.enum(['iris','shutter','slide','zoom','wipe']),cue:z.number().min(0).max(1),
    start:z.number(),duration:z.number().positive(),code:z.string(),source:z.string(),
    metrics:z.array(z.object({label:z.string(),display:z.string(),value:z.number()})),
    credit:z.string().optional(),purpose:z.string().optional(),asset:z.string().optional()
  })).optional(),
  brand: z.string().optional(),
  illustrations: z.array(z.object({
    start:z.number(), end:z.number(), reveal:z.number(), kind:z.string(), chapter:z.string(),
    top:z.string(), bottom:z.string(), bg:z.string(), fg:z.string(), accent:z.string(), svg:z.string(),
  })).optional(),
  fps: z.number().int().default(24),
  width: z.number().int().default(1920),
  height: z.number().int().default(1080),
  durationInFrames: z.number().int(),
  total_duration_sec: z.number(),
  finale_hold_sec: z.number().optional(),
  title: z.string().optional(),
  hero_tool_name: z.string().optional(),
  hero_domain: z.string().optional(),
  scenes: z.array(SceneSchema),
  act_bounds: z.array(z.array(z.number())).optional(),
  acts_meta: z
    .array(
      z.object({
        act_index: z.number().int(),
        title: z.string(),
        short_stinger_title: z.string().optional(),
        start_sec: z.number(),
        end_sec: z.number(),
      })
    )
    .optional(),
  transition_windows: z.array(z.array(z.number().int())).optional(),
  caption_groups: z.array(CaptionGroupSchema).optional(),
});

export type LongformProps = z.infer<typeof PropsSchema>;

export function sanitizeChartColor(color: string | undefined, idx: number): string {
  const up = (color || "").trim().toUpperCase();
  if (up === "#00FFCC" || !up) {
    return HIGH_CONTRAST_SERIES_COLORS[idx % HIGH_CONTRAST_SERIES_COLORS.length];
  }
  const allowed = new Set<string>(HIGH_CONTRAST_SERIES_COLORS);
  return allowed.has(up) ? up : HIGH_CONTRAST_SERIES_COLORS[idx % HIGH_CONTRAST_SERIES_COLORS.length];
}

export function getActiveMicroBeatIndex(microBeats: MicroBeat[], globalFrame: number): number {
  let active = 0;
  for (let i = 0; i < microBeats.length; i++) {
    if (globalFrame >= microBeats[i].frame) {
      active = i;
    } else {
      break;
    }
  }
  return active;
}

export function isTargetRevealed(microBeats: MicroBeat[], targetIndex: number, globalFrame: number): boolean {
  if (targetIndex === 0) return true;
  for (let i = 0; i < microBeats.length; i++) {
    if (microBeats[i].target_index >= targetIndex && globalFrame >= microBeats[i].frame) {
      return true;
    }
  }
  // Progressive time fallback inside scene so no item stays hidden forever
  if (microBeats.length > targetIndex) {
    return globalFrame >= microBeats[targetIndex].frame;
  }
  const last = microBeats[microBeats.length - 1];
  return last ? globalFrame >= last.frame : true;
}
