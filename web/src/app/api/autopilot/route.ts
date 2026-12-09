import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

export const dynamic = "force-dynamic";

interface AutopilotSettings {
  mode: "off" | "draft_only" | "auto_publish";
  interval_hours: 2 | 4 | 6 | 8;
  min_qa_score: number;
}

const DEFAULT_SETTINGS: AutopilotSettings = {
  mode: "off",
  interval_hours: 4,
  min_qa_score: 88,
};

export async function GET() {
  try {
    const sb = getSupabaseAdmin();
    const { data: runRow } = await sb
      .from("yt_strategy_runs")
      .select("id, raw_brief, channel_metrics")
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle();

    const rawBrief = (runRow?.raw_brief as Record<string, unknown> | null) || {};
    const saved = (rawBrief.autopilot_settings as Partial<AutopilotSettings> | undefined) || {};
    const settings: AutopilotSettings = {
      mode:
        saved.mode === "draft_only" || saved.mode === "auto_publish" || saved.mode === "off"
          ? saved.mode
          : DEFAULT_SETTINGS.mode,
      interval_hours:
        saved.interval_hours === 2 || saved.interval_hours === 4 || saved.interval_hours === 6 || saved.interval_hours === 8
          ? saved.interval_hours
          : DEFAULT_SETTINGS.interval_hours,
      min_qa_score: typeof saved.min_qa_score === "number" ? saved.min_qa_score : DEFAULT_SETTINGS.min_qa_score,
    };

    const goal =
      (rawBrief.monetization_goal as Record<string, unknown> | undefined) ||
      ((runRow?.channel_metrics as Record<string, unknown> | undefined)?.monetization_goal as Record<string, unknown> | undefined) ||
      null;

    return NextResponse.json({ settings, monetizationGoal: goal });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load autopilot settings" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json().catch(() => ({}))) as {
      mode?: string;
      interval_hours?: number;
      min_qa_score?: number;
      runNow?: boolean;
    };

    const sb = getSupabaseAdmin();
    const { data: runRow } = await sb
      .from("yt_strategy_runs")
      .select("id, raw_brief")
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle();

    const prevBrief = (runRow?.raw_brief as Record<string, unknown> | null) || {};
    const prevSettings = (prevBrief.autopilot_settings as Partial<AutopilotSettings> | undefined) || {};

    const nextSettings: AutopilotSettings = {
      mode:
        body.mode === "off" || body.mode === "draft_only" || body.mode === "auto_publish"
          ? body.mode
          : (prevSettings.mode || "off"),
      interval_hours:
        body.interval_hours === 2 || body.interval_hours === 4 || body.interval_hours === 6 || body.interval_hours === 8
          ? body.interval_hours
          : (prevSettings.interval_hours || 4),
      min_qa_score:
        typeof body.min_qa_score === "number"
          ? Math.max(70, Math.min(99, Math.round(body.min_qa_score)))
          : (prevSettings.min_qa_score || 88),
    };

    if (runRow?.id) {
      await sb
        .from("yt_strategy_runs")
        .update({ raw_brief: { ...prevBrief, autopilot_settings: nextSettings } })
        .eq("id", runRow.id);
    }

    let dispatched = false;
    if (body.runNow) {
      const ghToken = process.env.GITHUB_PAT;
      const owner = process.env.GITHUB_OWNER || "pankajmudriwar";
      const repo = process.env.GITHUB_REPO || "SoccerShit-video-agent";
      if (!ghToken) {
        return NextResponse.json(
          { error: "GITHUB_PAT is not configured for workflow dispatch." },
          { status: 500 }
        );
      }
      const ghRes = await fetch(
        `https://api.github.com/repos/${owner}/${repo}/actions/workflows/autopilot-publisher.yml/dispatches`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${ghToken}`,
            Accept: "application/vnd.github+json",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ ref: "main" }),
        }
      );
      if (!ghRes.ok) {
        const txt = await ghRes.text();
        throw new Error(`Autopilot dispatch failed (${ghRes.status}): ${txt.slice(0, 200)}`);
      }
      dispatched = true;
    }

    return NextResponse.json({
      ok: true,
      settings: nextSettings,
      dispatched,
      message: dispatched
        ? "Autopilot settings saved & cycle dispatched."
        : "Autopilot settings saved.",
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to update autopilot" },
      { status: 500 }
    );
  }
}
