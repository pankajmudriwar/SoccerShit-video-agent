export interface AudioPresetOption {
  value: string;
  label: string;
  custom?: boolean;
}

export type VideoCanvasOption = "light_studio" | "dark_studio";

export const DEFAULT_VOICE_PRESET = "fenrir_investigative";
export const DEFAULT_BGM_PRESET = "auto";
export const DEFAULT_VIDEO_CANVAS: VideoCanvasOption = "light_studio";

export const VOICE_STORAGE_KEY = "vrs-last-voice";
export const BGM_STORAGE_KEY = "vrs-last-bgm";

export const VOICE_PRESET_OPTIONS: AudioPresetOption[] = [
  { value: "fenrir_investigative", label: "Fenrir — Sharp Investigative (Default)" },
  { value: "charon_storyteller", label: "Charon — Deep Storyteller" },
  { value: "puck_energetic", label: "Puck — Energetic Builder" },
  { value: "orus_studio", label: "Orus — Crisp Broadcast" },
  { value: "kore_modern", label: "Kore — Clear Modern" },
  { value: "kokoro_local", label: "Kokoro — Local Fallback" },
];

export const DEFAULT_BGM_OPTIONS: AudioPresetOption[] = [
  { value: "auto", label: "Auto (Smart Rotate)" },
  { value: "investigative_pulse", label: "Investigative Pulse (102 BPM)" },
  { value: "minimal_marimba", label: "Minimal Marimba (108 BPM)" },
  { value: "deep_focus_ambient", label: "Deep Focus Ambient (92 BPM)" },
  { value: "momentum_pluck", label: "Momentum Pluck (112 BPM)" },
];

export const VIDEO_CANVAS_OPTIONS: {
  value: VideoCanvasOption;
  label: string;
  sub: string;
}[] = [
  { value: "light_studio", label: "Light Studio (Default)", sub: "Default" },
  { value: "dark_studio", label: "Dark Studio", sub: "Obsidian" },
];

export async function fetchBgmOptions(): Promise<AudioPresetOption[]> {
  try {
    const res = await fetch("/api/bgm");
    if (!res.ok) return DEFAULT_BGM_OPTIONS;
    const data = (await res.json()) as { presets?: AudioPresetOption[] };
    if (Array.isArray(data?.presets) && data.presets.length > 0) {
      return data.presets;
    }
  } catch {
    // Fallback to built-in presets when /api/bgm is unreachable
  }
  return DEFAULT_BGM_OPTIONS;
}
