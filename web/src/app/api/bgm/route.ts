import { NextResponse } from "next/server";
import fs from "node:fs";
import path from "node:path";
import { DEFAULT_BGM_OPTIONS, type AudioPresetOption } from "@/lib/audioOptions";

export type BgmOption = AudioPresetOption;

const BUILTIN_FILENAMES = new Set([
  "investigative_pulse.wav",
  "minimal_marimba.wav",
  "deep_focus_ambient.wav",
  "momentum_pluck.wav",
  "minimal_tech_pulse_104bpm.wav",
  "obsidian_lofi_96bpm.wav",
  "studio_focus_112bpm.wav",
]);

const AUDIO_EXTS = new Set([".mp3", ".wav", ".m4a", ".ogg"]);

export async function GET() {
  const custom: BgmOption[] = [];
  try {
    const bgmDir = path.resolve(process.cwd(), "..", "assets", "bgm");
    if (fs.existsSync(bgmDir)) {
      for (const entry of fs.readdirSync(bgmDir).sort()) {
        const ext = path.extname(entry).toLowerCase();
        if (AUDIO_EXTS.has(ext) && !BUILTIN_FILENAMES.has(entry.toLowerCase())) {
          custom.push({
            value: entry,
            label: `Custom: ${entry}`,
            custom: true,
          });
        }
      }
    }
  } catch {
    // Ignore filesystem errors on serverless deployments
  }
  return NextResponse.json({ presets: [...DEFAULT_BGM_OPTIONS, ...custom] });
}
