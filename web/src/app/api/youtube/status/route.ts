import { NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

export async function GET() {
  try {
    const sb = getSupabaseAdmin();
    const { data, error } = await sb
      .from("youtube_credentials")
      .select("*")
      .eq("id", 1)
      .maybeSingle();

    if (error) {
      return NextResponse.json({ error: error.message }, { status: 500 });
    }

    if (!data) {
      return NextResponse.json({
        connected: false,
        channelId: null,
        channelTitle: null,
        tokenExpiry: null,
        updatedAt: null,
        analyticsGranted: false,
        grantedScopes: null,
      });
    }

    let grantedScopes = (data as Record<string, unknown>).granted_scopes as string | null | undefined;
    if (!grantedScopes && data.access_token) {
      try {
        const tiRes = await fetch(
          `https://oauth2.googleapis.com/tokeninfo?access_token=${encodeURIComponent(data.access_token)}`,
          { signal: AbortSignal.timeout(2500) }
        );
        if (tiRes.ok) {
          const tiJson = (await tiRes.json()) as { scope?: string };
          if (tiJson.scope) grantedScopes = tiJson.scope;
        }
      } catch {
        // Non-fatal fallback
      }
    }

    const analyticsGranted = Boolean(
      grantedScopes &&
        grantedScopes.includes("yt-analytics.readonly") &&
        grantedScopes.includes("youtube.readonly")
    );

    return NextResponse.json({
      connected: true,
      channelId: data.channel_id,
      channelTitle: data.channel_title,
      tokenExpiry: data.token_expiry,
      updatedAt: data.updated_at,
      analyticsGranted,
      grantedScopes: grantedScopes || null,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to inspect YouTube status" },
      { status: 500 }
    );
  }
}
