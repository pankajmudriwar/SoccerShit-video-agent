import { NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

export async function GET() {
  try {
    const sb = getSupabaseAdmin();
    const { data, error } = await sb
      .from("youtube_credentials")
      .select("id, channel_id, channel_title, token_expiry, updated_at")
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
      });
    }

    return NextResponse.json({
      connected: true,
      channelId: data.channel_id,
      channelTitle: data.channel_title,
      tokenExpiry: data.token_expiry,
      updatedAt: data.updated_at,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to inspect YouTube status" },
      { status: 500 }
    );
  }
}
