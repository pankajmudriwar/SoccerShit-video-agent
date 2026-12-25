import { NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

export const dynamic = "force-dynamic";

function isMissingTableError(err: { code?: string; message?: string } | null): boolean {
  if (!err) return false;
  const code = err.code ?? "";
  const msg = (err.message ?? "").toLowerCase();
  return (
    code === "PGRST205" ||
    code === "42P01" ||
    msg.includes("does not exist") ||
    msg.includes("could not find the table")
  );
}

export async function GET() {
  try {
    const sb = getSupabaseAdmin();

    const [runRes, insightsRes, ideasRes] = await Promise.all([
      sb
        .from("yt_strategy_runs")
        .select("*")
        .order("created_at", { ascending: false })
        .limit(1)
        .maybeSingle(),
      sb
        .from("yt_video_insights")
        .select("*")
        .order("engaged_views", { ascending: false })
        .limit(100),
      sb
        .from("yt_content_ideas")
        .select("*")
        .order("created_at", { ascending: false })
        .order("rank_order", { ascending: true })
        .limit(10),
    ]);

    const schemaErr =
      (isMissingTableError(runRes.error) && runRes.error) ||
      (isMissingTableError(insightsRes.error) && insightsRes.error) ||
      (isMissingTableError(ideasRes.error) && ideasRes.error) ||
      null;

    if (schemaErr) {
      return NextResponse.json({
        strategyRun: null,
        insights: [],
        ideas: [],
        schemaPending: true,
        schemaErrorDetail: schemaErr.message ?? "Strategy tables missing in Supabase",
      });
    }

    if (runRes.error) {
      throw new Error(runRes.error.message);
    }
    if (insightsRes.error) {
      throw new Error(insightsRes.error.message);
    }
    if (ideasRes.error) {
      throw new Error(ideasRes.error.message);
    }

    const strategyRun = runRes.data ?? null;
    const rawIdeas = (ideasRes.data ?? []).filter((idea) => idea.status === "suggested");
    const runMatchedIdeas = strategyRun
      ? rawIdeas.filter((idea) => idea.strategy_run_id === strategyRun.id)
      : rawIdeas;
    const ideas = (runMatchedIdeas.length > 0 ? runMatchedIdeas : rawIdeas).sort(
      (a, b) => a.rank_order - b.rank_order
    );
    console.info(
      `[GET /api/strategy] raw_ideas=${ideasRes.data?.length ?? 0} suggested=${rawIdeas.length} matched_run=${runMatchedIdeas.length} returned=${ideas.length} has_topic_affinity=${Boolean(strategyRun?.channel_metrics?.topic_affinity)}`
    );

    return NextResponse.json({
      strategyRun,
      insights: (insightsRes.data ?? []).filter((video) =>
        !strategyRun?.channel_metrics?.video_ids ||
        strategyRun.channel_metrics.video_ids.includes(video.youtube_video_id)
      ),
      ideas,
      schemaPending: false,
    });
  } catch (err) {
    return NextResponse.json(
      {
        error: err instanceof Error ? err.message : "Failed to load strategy data",
        strategyRun: null,
        insights: [],
        ideas: [],
        schemaPending: false,
      },
      { status: 500 }
    );
  }
}
