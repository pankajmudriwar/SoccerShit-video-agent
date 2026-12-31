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
    const sortedIdeas = (runMatchedIdeas.length > 0 ? runMatchedIdeas : rawIdeas).sort(
      (a, b) => a.rank_order - b.rank_order
    );

    const rawBrief =
      strategyRun?.raw_brief && typeof strategyRun.raw_brief === "object"
        ? (strategyRun.raw_brief as Record<string, unknown>)
        : {};
    const rawBriefIdeas = Array.isArray(rawBrief.ideas)
      ? (rawBrief.ideas as Record<string, unknown>[])
      : [];
    const briefMetaByTitle = new Map<string, Record<string, unknown>>();
    for (const item of rawBriefIdeas) {
      if (!item || typeof item !== "object") continue;
      const t = typeof item.topic_title === "string" ? item.topic_title.trim().toLowerCase() : "";
      if (t) briefMetaByTitle.set(t, item);
    }

    const ideas = sortedIdeas.map((idea) => {
      const key = typeof idea.topic_title === "string" ? idea.topic_title.trim().toLowerCase() : "";
      const meta = key ? briefMetaByTitle.get(key) : undefined;
      const sourceUrls = Array.isArray(idea.source_urls) ? idea.source_urls : [];
      const fallbackUrl =
        sourceUrls.length > 0 && typeof sourceUrls[0] === "string" ? sourceUrls[0] : null;
      const rawProofUrl = meta?.proof_source_url;
      const rawFreshness = meta?.freshness_date;
      const rawProofScore = meta?.proof_score;
      const rawPillar = meta?.pillar;
      const rawRepo = meta?.repo_name;
      const rawPreview = meta?.implementation_preview;
      const rawHook = meta?.hook;
      const rawWhyWatch = meta?.why_watch;
      const rawTakeaway = meta?.key_takeaway;
      return {
        ...idea,
        proof_source_url:
          typeof rawProofUrl === "string" && rawProofUrl ? rawProofUrl : fallbackUrl,
        freshness_date:
          typeof rawFreshness === "string" && rawFreshness ? rawFreshness : null,
        proof_score:
          typeof rawProofScore === "number" && Number.isFinite(rawProofScore)
            ? rawProofScore
            : null,
        pillar: typeof rawPillar === "string" && rawPillar ? rawPillar : null,
        repo_name: typeof rawRepo === "string" && rawRepo ? rawRepo : null,
        implementation_preview:
          typeof rawPreview === "string" && rawPreview ? rawPreview : null,
        hook: typeof rawHook === "string" && rawHook ? rawHook : null,
        why_watch: typeof rawWhyWatch === "string" && rawWhyWatch ? rawWhyWatch : null,
        key_takeaway:
          typeof rawTakeaway === "string" && rawTakeaway ? rawTakeaway : null,
      };
    });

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
