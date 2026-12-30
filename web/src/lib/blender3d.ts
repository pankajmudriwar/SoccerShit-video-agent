import type {
  BlenderQuality,
  BlenderShotStatus,
  BlenderStyle,
  FormatMode,
  RenderMode,
} from "./types";

export const VALID_RENDER_MODES = new Set<RenderMode>([
  "motion_graphics",
  "hybrid",
  "full_3d",
]);

export const VALID_BLENDER_STYLES = new Set<BlenderStyle>([
  "warm_explainer",
  "industrial_workshop",
  "dark_tech_studio",
  "clean_lab",
]);

export const VALID_BLENDER_QUALITIES = new Set<BlenderQuality>([
  "preview",
  "standard",
  "cinematic",
]);

export const DEFAULT_RENDER_MODE: RenderMode = "motion_graphics";
export const DEFAULT_BLENDER_STYLE: BlenderStyle = "warm_explainer";
export const DEFAULT_BLENDER_QUALITY: BlenderQuality = "standard";
export const DEFAULT_BLENDER_MAX_3D_SEC = 25;
export const MIN_BLENDER_MAX_3D_SEC = 5;
export const MAX_BLENDER_MAX_3D_SEC = 60;

export const BLENDER_FPS = 24;
export const SAFE_SHOT_ID_RE = /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/;

export interface RenderModeOption {
  value: RenderMode;
  label: string;
  description: string;
}

export interface BlenderStyleOption {
  value: BlenderStyle;
  label: string;
  description: string;
}

export interface BlenderQualityOption {
  value: BlenderQuality;
  label: string;
  description: string;
}

export const RENDER_MODE_OPTIONS: RenderModeOption[] = [
  {
    value: "motion_graphics",
    label: "Motion Graphics (Default)",
    description: "Fast 2D studio diagrams and kinetic captions.",
  },
  {
    value: "hybrid",
    label: "Hybrid 3D + Motion",
    description: "Targeted Blender 3D cutaways blended into motion graphics.",
  },
  {
    value: "full_3d",
    label: "Full 3D Blender",
    description: "End-to-end Blender 3D render (9:16 Shorts only).",
  },
];

export const BLENDER_STYLE_OPTIONS: BlenderStyleOption[] = [
  {
    value: "warm_explainer",
    label: "Warm Explainer",
    description: "Cream studio backdrop, copper & slate accents.",
  },
  {
    value: "industrial_workshop",
    label: "Industrial Workshop",
    description: "Brushed steel, concrete surface, practical rim light.",
  },
  {
    value: "dark_tech_studio",
    label: "Dark Tech Studio",
    description: "Obsidian stage with crisp cyan & coral key lights.",
  },
  {
    value: "clean_lab",
    label: "Clean Lab",
    description: "Neutral cyclorama, soft diffused lighting, cutaway glass.",
  },
];

export const BLENDER_QUALITY_OPTIONS: BlenderQualityOption[] = [
  {
    value: "preview",
    label: "Preview",
    description: "Fast Cycles draft at reduced resolution (step 2).",
  },
  {
    value: "standard",
    label: "Standard",
    description: "Workbench 8x AA at full resolution (recommended for CPU).",
  },
  {
    value: "cinematic",
    label: "Cinematic",
    description: "Cycles CPU ray tracing (16 samples — slower on CI runners).",
  },
];

export interface BlenderJobConfig {
  render_mode: RenderMode;
  blender_style: BlenderStyle;
  blender_quality: BlenderQuality;
  blender_max_3d_sec: number;
}

export interface BlenderResolveInput {
  render_mode?: unknown;
  blender_style?: unknown;
  blender_quality?: unknown;
  blender_max_3d_sec?: unknown;
  format_mode?: FormatMode;
}

export type BlenderResolveResult =
  | { ok: true; config: BlenderJobConfig }
  | { ok: false; status: 400; error: string };

export interface BlenderResourceEstimateInput {
  formatMode: FormatMode;
  renderMode: RenderMode;
  quality: BlenderQuality;
  durationMin?: number;
  max3dSec?: number;
}

export interface BlenderResourceEstimate {
  estimatedFrames: number;
  runnerMinutes: number;
  warning: string | null;
  blocked: boolean;
}

export interface ExtractedBlenderMeta {
  renderMode: RenderMode;
  blenderStyle: BlenderStyle;
  blenderQuality: BlenderQuality;
  max3dSec: number;
  shots: BlenderShotStatus[];
  warnings: string[];
  retryShotId: string | null;
  retryRequestedAt: string | null;
  hasBlender3DData: boolean;
}

export function isBlender3DEnabled(envValue?: string): boolean {
  const val = envValue ?? (typeof process !== "undefined" ? process.env.BLENDER3D_ENABLED : undefined);
  return val === "true";
}

export function isBlender3DClientEnabled(envValue?: string): boolean {
  const val =
    envValue ??
    (typeof process !== "undefined" ? process.env.NEXT_PUBLIC_BLENDER3D_ENABLED : undefined);
  return val === "true";
}

export function clampBlenderMax3dSec(raw: unknown): number {
  if (raw === null || raw === undefined || raw === "") {
    return DEFAULT_BLENDER_MAX_3D_SEC;
  }
  const num = typeof raw === "number" ? raw : Number(raw);
  if (!Number.isFinite(num)) {
    return DEFAULT_BLENDER_MAX_3D_SEC;
  }
  return Math.min(MAX_BLENDER_MAX_3D_SEC, Math.max(MIN_BLENDER_MAX_3D_SEC, Math.round(num)));
}

export function parseRenderMode(raw: unknown): RenderMode {
  const val = typeof raw === "string" ? raw.trim() : "";
  return VALID_RENDER_MODES.has(val as RenderMode) ? (val as RenderMode) : DEFAULT_RENDER_MODE;
}

export function parseBlenderStyle(raw: unknown): BlenderStyle {
  const val = typeof raw === "string" ? raw.trim() : "";
  return VALID_BLENDER_STYLES.has(val as BlenderStyle)
    ? (val as BlenderStyle)
    : DEFAULT_BLENDER_STYLE;
}

export function parseBlenderQuality(raw: unknown): BlenderQuality {
  const val = typeof raw === "string" ? raw.trim() : "";
  return VALID_BLENDER_QUALITIES.has(val as BlenderQuality)
    ? (val as BlenderQuality)
    : DEFAULT_BLENDER_QUALITY;
}

export function resolveBlenderJobConfig(
  input: BlenderResolveInput,
  options: { enabled?: boolean } = {}
): BlenderResolveResult {
  const enabled = options.enabled ?? isBlender3DEnabled();
  const formatMode: FormatMode = input.format_mode === "long_16x9" ? "long_16x9" : "short_9x16";

  const requestedMode = parseRenderMode(input.render_mode);
  const blender_style = parseBlenderStyle(input.blender_style);
  const blender_quality = parseBlenderQuality(input.blender_quality);
  const blender_max_3d_sec = clampBlenderMax3dSec(input.blender_max_3d_sec);

  if (!enabled) {
    return {
      ok: true,
      config: {
        render_mode: "motion_graphics",
        blender_style,
        blender_quality,
        blender_max_3d_sec,
      },
    };
  }

  if (requestedMode === "full_3d" && formatMode === "long_16x9") {
    return {
      ok: false,
      status: 400,
      error:
        'Full 3D Blender mode is not supported for 16:9 long-form videos. Please use "hybrid" (Hybrid 3D + Motion) instead.',
    };
  }

  return {
    ok: true,
    config: {
      render_mode: requestedMode,
      blender_style,
      blender_quality,
      blender_max_3d_sec,
    },
  };
}

export function estimateBlenderResources(
  input: BlenderResourceEstimateInput
): BlenderResourceEstimate {
  const { formatMode, renderMode, quality, durationMin, max3dSec } = input;

  if (renderMode === "motion_graphics") {
    return {
      estimatedFrames: 0,
      runnerMinutes: 0,
      warning: null,
      blocked: false,
    };
  }

  if (renderMode === "full_3d" && formatMode === "long_16x9") {
    return {
      estimatedFrames: 0,
      runnerMinutes: 0,
      warning:
        'Full 3D Blender is disabled for 16:9 long-form videos. Switch to "hybrid" for targeted 3D cutaways.',
      blocked: true,
    };
  }

  const seconds3d =
    renderMode === "hybrid"
      ? clampBlenderMax3dSec(max3dSec)
      : Math.min(75, Math.max(45, Math.round((durationMin && durationMin > 0 ? durationMin : 55 / 60) * 60)));

  const renderStep = quality === "preview" ? 2 : 1;
  const estimatedFrames = Math.ceil((seconds3d * BLENDER_FPS) / renderStep);

  // Per-frame seconds tuned for 4 vCPU GitHub Actions runners (no GPU).
  const secPerFrame =
    quality === "preview" ? 1.5 : quality === "cinematic" ? 4.5 : 0.35;
  const formatFactor = formatMode === "long_16x9" ? 1.1 : 1.0;
  const bootOverheadMin = 0.5;
  const rawMinutes = (estimatedFrames * secPerFrame * formatFactor) / 60 + bootOverheadMin;
  const runnerMinutes = Math.max(0.5, Math.round(rawMinutes * 10) / 10);

  let warning: string | null = null;
  if (quality === "cinematic") {
    warning =
      "Cinematic uses Cycles CPU ray tracing (16 samples) and runs substantially slower on CPU-only runners.";
  } else if (renderMode === "full_3d" && runnerMinutes >= 15) {
    warning =
      "Full 3D render may approach CI runner limits. Consider Standard quality or Hybrid mode.";
  }

  return {
    estimatedFrames,
    runnerMinutes,
    warning,
    blocked: false,
  };
}

export function isSafeMediaUrl(url: string | null | undefined): boolean {
  if (!url || typeof url !== "string") return false;
  const trimmed = url.trim();
  if (trimmed.startsWith("/")) return !trimmed.startsWith("//");
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {
    return false;
  }
}

export function extractBlenderMeta(
  storyboardJson: Record<string, unknown> | null | undefined
): ExtractedBlenderMeta {
  const meta =
    storyboardJson &&
    typeof storyboardJson === "object" &&
    storyboardJson.meta &&
    typeof storyboardJson.meta === "object"
      ? (storyboardJson.meta as Record<string, unknown>)
      : {};

  const renderMode = parseRenderMode(meta.render_mode);
  const blenderStyle = parseBlenderStyle(meta.blender_style);
  const blenderQuality = parseBlenderQuality(meta.blender_quality);
  const max3dSec = clampBlenderMax3dSec(meta.blender_max_3d_sec);

  const rawShots = Array.isArray(meta.blender3d_shots) ? meta.blender3d_shots : [];
  const shots: BlenderShotStatus[] = rawShots
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === "object"))
    .map((item) => ({
      shot_id: typeof item.shot_id === "string" ? item.shot_id : "unknown_shot",
      status: typeof item.status === "string" ? item.status : "unknown",
      fallback_used: Boolean(item.fallback_used),
      error: typeof item.error === "string" ? item.error : null,
      contact_thumb_url:
        typeof item.contact_thumb_url === "string" ? item.contact_thumb_url : null,
      spec_hash: typeof item.spec_hash === "string" ? item.spec_hash : null,
      duration_sec:
        typeof item.duration_sec === "number" && Number.isFinite(item.duration_sec)
          ? item.duration_sec
          : null,
    }));

  const rawWarnings = Array.isArray(meta.blender3d_warnings) ? meta.blender3d_warnings : [];
  const warnings = rawWarnings
    .filter((w): w is string => typeof w === "string" && w.trim().length > 0)
    .map((w) => w.trim());

  const retryShotId =
    typeof meta.retry_3d_shot_id === "string" && meta.retry_3d_shot_id.trim()
      ? meta.retry_3d_shot_id.trim()
      : null;

  const retryRequestedAt =
    typeof meta.retry_3d_requested_at === "string" && meta.retry_3d_requested_at.trim()
      ? meta.retry_3d_requested_at.trim()
      : null;

  return {
    renderMode,
    blenderStyle,
    blenderQuality,
    max3dSec,
    shots,
    warnings,
    retryShotId,
    retryRequestedAt,
    hasBlender3DData: renderMode !== "motion_graphics" || shots.length > 0 || warnings.length > 0,
  };
}
