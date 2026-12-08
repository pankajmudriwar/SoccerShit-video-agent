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
        .limit(25),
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
    let ideas = ideasRes.data ?? [];
    if (strategyRun && ideas.length > 0) {
      const latestRunIdeas = ideas.filter(
        (idea: { strategy_run_id?: string }) => idea.strategy_run_id === strategyRun.id
      );
      if (latestRunIdeas.length > 0) {
        ideas = latestRunIdeas.sort(
          (a: { rank_order?: number }, b: { rank_order?: number }) =>
            (a.rank_order ?? 99) - (b.rank_order ?? 99)
        );
      }
    }

    return NextResponse.json({
      strategyRun,
      insights: insightsRes.data ?? [],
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
