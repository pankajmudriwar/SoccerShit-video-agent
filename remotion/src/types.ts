import {presets} from "./theme";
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

const count = z.number().int().nonnegative();
const name = z.string().trim().min(1).max(24);
const iconKind = z.enum(["chef", "user", "node", "server", "chip"]);
const geometry = {
  waffle_grid: z
    .object({ totalCount: count.min(1).max(100), before: count, after: count })
    .refine(
      (x) =>
        x.before !== x.after && Math.max(x.before, x.after) <= x.totalCount,
    ),
  icon_array_analogy: z
    .object({
      totalCount: count.max(40),
      idleCount: count,
      iconType: iconKind.optional(),
      icon: iconKind.optional(),
      headline: z.string().trim().min(1).max(60),
    })
    .refine(x => !!(x.iconType ?? x.icon) && (!x.iconType || !x.icon || x.icon === x.iconType),
      {path:["iconType"],message:"Expected one consistent icon type"})
    .refine(x => x.totalCount >= (x.iconType ? 12 : 2),
      {path:["totalCount"],message:"Expected 12–40 icons (legacy minimum 2)"})
    .refine(x => x.idleCount <= x.totalCount, {path:["idleCount"],message:"Exceeds totalCount"}),
  parallel_track: z.object({
    tracks: z
      .array(
        z.object({
          label: name,
          segments: z.array(z.number().finite().positive()).min(1).max(8),
        }),
      )
      .min(3)
      .max(4),
    unit: name,
  }),
  isometric_stack: z.object({
    variant: z.enum(["layers", "radar_rings"]),
    items: z.array(name).min(3).max(4),
  }),
};
export const SceneSchema = z
  .object({
    visual:z.object({
      kind:z.enum(["architecture","process","metric","comparison","code","terminal","history","evidence","takeaway","cta"]),
      concept:z.string().min(3).max(46), objective:z.string().min(8),
      layout:z.enum(["full","split","native"]), basis:z.enum(["source","illustration","hypothesis"]),
      narration:z.string().min(1),component:z.string(),quote:z.string(),
      rows:z.array(z.object({label:z.string().min(1).max(24),detail:z.string().min(1).max(42)})).min(2).max(4)
    }).optional(),
    contrastInvert:z.boolean().optional(),
    blenderClip: z
      .object({
        src: z.string(),
        startSec: z.number().nonnegative().optional(),
        durationSec: z.number().positive(),
        captionSafe: z.boolean().optional(),
        simplifiedBadge: z.string().optional(),
      })
      .optional(),
    cta:z.enum(['review','try']).optional(),
    entries:z.array(z.object({label:z.string().trim().min(1).max(38),value:z.number().finite().positive().optional(),year:z.number().int().min(1000).max(9999).optional(),forecast:z.boolean().optional()})).optional(),
    surface: z.enum(["cream", "obsidian"]).optional(),
    transition: z.enum(["diagonal_wipe", "circle_reveal", "slide_left", "slide_up", "zoom_through", "shutter", "iris", "wipe_right", "morph"]).optional(),
    scene_signature: z.string().optional(),
    repair: count.max(2).optional(),
    readingHoldFrames: count.optional(),
    focusWords: z.array(z.string()).optional(),
    purpose: z.string().optional(),
    progression: z.array(z.string()).optional(),
    totalCount: count.optional(),
    idleCount: count.optional(),
    before: count.optional(),
    after: count.optional(),
    tracks: z
      .array(
        z.object({
          label: name,
          segments: z.array(z.number().finite().positive()).min(1).max(8),
        }),
      )
      .optional(),
    variant: z.enum(["layers", "radar_rings"]).optional(),
    items: z.array(name).optional(),
    icon: iconKind.optional(),
    iconType: iconKind.optional(),
    kicker: name.optional(),
    beforeLabel: name.optional(),
    afterLabel: name.optional(),

    cinematic: z
      .object({
        scene_type: z.string(),
        camera: z.string(),
        lighting: z.string(),
        palette_id: z.string(),
        labels: z.array(z.string().max(42)).max(3),
        metric: z.string().max(8),
        objects: z.array(z.string()).optional(),
        depth_of_field: z.boolean().optional(),
        seed: z.number().int(),
        entities: z
          .array(z.object({ kind: z.string(), role: z.string().optional() }))
          .min(1)
          .max(4)
          .optional(),
        action: z.string().optional(),
        primary: z.string().optional(),
        template_id: z.string().optional(),
        narration: z.string().optional(),
        start_sec: z.number().optional(),
        end_sec: z.number().optional(),
        cue: z.number().min(0).max(1).optional(),
      })
      .optional(),
    scene_index: z.number().int().optional(),
    act_index: z.number().int().optional(),
    act_title: z.string().optional(),
    archetype: z.enum(["editorial_headline_hook","mechanism_flow","clash_scorecard","economics_chart","timeline_escalation","evidence_press_card","story_metaphor_stage","waffle_grid","icon_array_analogy","parallel_track","isometric_stack","radial_map","ranked_pillars","live_code_tdd","scrubbing_timeline_ruler","animated_cta_card"]),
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
        }),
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
        }),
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
        }),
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
        }),
      )
      .optional(),
  })
  .superRefine((s, c) => {
 const k=s.archetype,a=s.entries??[];
 if(['radial_map','ranked_pillars','live_code_tdd','scrubbing_timeline_ruler','animated_cta_card'].includes(k)){
 const invalid=s.micro_beats.length<3||s.micro_beats.length>4||s.micro_beats.some((b,i)=>b.target_index!==i||b.frame<s.startFrame||b.frame>=s.startFrame+s.durationInFrames-s.transitionOutFrames||(i>0&&b.frame<=s.micro_beats[i-1].frame))||
 (k!=='animated_cta_card'&&(a.length<(k==='ranked_pillars'?2:3)||a.length>(k==='radial_map'?11:4)))||
 (k==='radial_map'&&a.some(e=>e.label.length>12))||
 (k==='ranked_pillars'&&a.some((e,i)=>!e.value||e.label.length>12||i>0&&e.value>a[i-1].value!))||
 (k==='scrubbing_timeline_ruler'&&a.some((e,i)=>!e.year||e.label.length>32||i>0&&(e.year<a[i-1].year!||a[i-1].forecast&&!e.forecast)));
 if(invalid)c.addIssue({code:'custom',message:'Invalid toolkit data or beat sequence'});
 }

    if (Object.hasOwn(geometry, s.archetype)) {
      const check = geometry[s.archetype as keyof typeof geometry].safeParse(s);
      if (!check.success) {
        for (const issue of check.error.issues)
          c.addIssue({code:"custom",path:issue.path,message:s.archetype+": "+issue.message});
      }
      if (s.micro_beats.length < 3)
        c.addIssue({
          code: "custom",
          message: "Invalid geometry or missing targets",
        });
    }
    if (
      s.progression &&
      s.micro_beats.some(
        (b, i) =>
          b.target_index !== i ||
          b.frame < s.startFrame ||
          b.frame >=
            s.startFrame + s.durationInFrames - s.transitionOutFrames ||
          (i > 0 && b.frame <= s.micro_beats[i - 1].frame),
      )
    )
      c.addIssue({ code: "custom", message: "Invalid beat order" });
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
    }),
  ),
});

export const PropsSchema = z.object({
 themePreset:z.enum(presets).optional(),
  motion: z
    .array(
      z.object({
        component: z
          .string()
          .regex(/^(hud|product|iso|type|dev|data|documentary)\/[a-z]+$/),
        labels: z.array(z.string().max(14)).length(3),
        headline: z.string().max(43),
        chapter: z.string(),
        seed: z.number().int(),
        camera: z.enum(["orbit", "push", "drift", "snap", "crane"]),
        transition: z.enum(["iris", "shutter", "slide", "zoom", "wipe", "cut", "none", "morph"]),
        cue: z.number().min(0).max(1),
        start: z.number(),
        duration: z.number().positive(),
        code: z.string(),
        source: z.string(),
        metrics: z.array(
          z.object({
            label: z.string(),
            display: z.string(),
            value: z.number(),
          }),
        ),
        credit: z.string().optional(),
        purpose: z.string().optional(),
        asset: z.string().optional(),
      }),
    )
    .optional(),
  brand: z.string().optional(),
  animation_style: z.enum(["mixed", "motion_graphics", "3d_cinematic"]).optional(),
  cinematic_palette: z
    .object({
      id: z.string(),
      bg: z.string(),
      fog: z.string(),
      key: z.string(),
      accent: z.string(),
      metal: z.string(),
      ink: z.string(),
      plate: z.string(),
    })
    .optional(),
  cinematic_fingerprint: z.record(z.any()).optional(),
  full_canvas_ratio: z.number().min(0).max(1).optional(),
  illustrations: z
    .array(
      z.object({
        start: z.number(),
        end: z.number(),
        reveal: z.number(),
        kind: z.string(),
        chapter: z.string(),
        top: z.string(),
        bottom: z.string(),
        bg: z.string(),
        fg: z.string(),
        accent: z.string(),
        svg: z.string(),
      }),
    )
    .optional(),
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
      }),
    )
    .optional(),
  transition_windows: z.array(z.array(z.number().int())).optional(),
  caption_groups: z.array(CaptionGroupSchema).optional(),
});

export type LongformProps = z.infer<typeof PropsSchema>;

export function sanitizeChartColor(
  color: string | undefined,
  idx: number,
): string {
  const up = (color || "").trim().toUpperCase();
  if (up === "#00FFCC" || !up) {
    return HIGH_CONTRAST_SERIES_COLORS[
      idx % HIGH_CONTRAST_SERIES_COLORS.length
    ];
  }
  const allowed = new Set<string>(HIGH_CONTRAST_SERIES_COLORS);
  return allowed.has(up)
    ? up
    : HIGH_CONTRAST_SERIES_COLORS[idx % HIGH_CONTRAST_SERIES_COLORS.length];
}

export function getActiveMicroBeatIndex(
  microBeats: MicroBeat[],
  globalFrame: number,
): number {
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

export function isTargetRevealed(
  microBeats: MicroBeat[],
  targetIndex: number,
  globalFrame: number,
): boolean {
  if (targetIndex === 0) return true;
  for (let i = 0; i < microBeats.length; i++) {
    if (
      microBeats[i].target_index >= targetIndex &&
      globalFrame >= microBeats[i].frame
    ) {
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

export function compositionMetadata(props:LongformProps) {
  PropsSchema.parse(props);
  for(const key of ['fps','width','height','durationInFrames'] as const){
    if(props[key]!==undefined && (!Number.isInteger(props[key]) || props[key]<=0))
      throw new Error("Invalid composition configuration: "+key);
  }
  return {fps:props.fps??24,width:props.width??1920,height:props.height??1080,durationInFrames:props.durationInFrames};
}
