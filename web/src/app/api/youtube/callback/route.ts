import { NextRequest, NextResponse } from "next/server";
import { verifySignedToken } from "@/lib/auth";
import { getSupabaseAdmin } from "@/lib/supabase";

interface OAuthStatePayload extends Record<string, unknown> {
  purpose: string;
  redirectUri: string;
}

export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;
  const code = searchParams.get("code");
  const stateParam = searchParams.get("state");
  const oauthError = searchParams.get("error");

  const baseFallback =
    process.env.NEXT_PUBLIC_APP_URL?.replace(/\/+$/, "") || request.nextUrl.origin;

  if (oauthError) {
    return NextResponse.redirect(`${baseFallback}/settings?yt_error=${encodeURIComponent(oauthError)}`);
  }

  if (!code || !stateParam) {
    return NextResponse.redirect(`${baseFallback}/settings?yt_error=missing_code_or_state`);
  }

  const stateData = await verifySignedToken<OAuthStatePayload>(stateParam);
  if (!stateData || stateData.purpose !== "youtube_oauth" || !stateData.redirectUri) {
    return NextResponse.redirect(`${baseFallback}/settings?yt_error=invalid_oauth_state`);
  }

  const clientId = process.env.YOUTUBE_CLIENT_ID;
  const clientSecret = process.env.YOUTUBE_CLIENT_SECRET;
  if (!clientId || !clientSecret) {
    return NextResponse.redirect(`${baseFallback}/settings?yt_error=missing_oauth_env`);
  }

  try {
    const tokenRes = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        code,
        client_id: clientId,
        client_secret: clientSecret,
        redirect_uri: stateData.redirectUri,
        grant_type: "authorization_code",
      }),
    });

    const tokenJson = (await tokenRes.json()) as {
      access_token?: string;
      refresh_token?: string;
      expires_in?: number;
      scope?: string;
      error?: string;
      error_description?: string;
    };

    if (!tokenRes.ok || !tokenJson.access_token) {
      const msg = tokenJson.error_description || tokenJson.error || "token_exchange_failed";
      return NextResponse.redirect(`${baseFallback}/settings?yt_error=${encodeURIComponent(msg)}`);
    }

    const sb = getSupabaseAdmin();
    // Preserve existing refresh_token if Google omits it on repeat authorization
    let refreshToken = tokenJson.refresh_token;
    if (!refreshToken) {
      const existing = await sb
        .from("youtube_credentials")
        .select("refresh_token")
        .eq("id", 1)
        .maybeSingle();
      refreshToken = existing.data?.refresh_token;
    }
    if (!refreshToken) {
      return NextResponse.redirect(`${baseFallback}/settings?yt_error=missing_refresh_token`);
    }

    // Fetch channel profile details
    let channelId: string | null = null;
    let channelTitle: string | null = null;
    const chRes = await fetch(
      "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
      { headers: { Authorization: `Bearer ${tokenJson.access_token}` } }
    );
    if (chRes.ok) {
      const chJson = (await chRes.json()) as {
        items?: Array<{ id?: string; snippet?: { title?: string } }>;
      };
      const first = chJson.items?.[0];
      channelId = first?.id || null;
      channelTitle = first?.snippet?.title || null;
    }

    const expiryIso = new Date(
      Date.now() + (tokenJson.expires_in || 3600) * 1000
    ).toISOString();

    const baseCreds = {
      id: 1,
      channel_id: channelId,
      channel_title: channelTitle || "Connected YouTube Channel",
      refresh_token: refreshToken,
      access_token: tokenJson.access_token,
      token_expiry: expiryIso,
    };

    let { error: upsertErr } = await sb
      .from("youtube_credentials")
      .upsert(
        {
          ...baseCreds,
          granted_scopes: tokenJson.scope || "",
        },
        { onConflict: "id" }
      );

    if (
      upsertErr &&
      (upsertErr.message?.includes("granted_scopes") ||
        upsertErr.message?.includes("PGRST204") ||
        upsertErr.code === "42703")
    ) {
      const retryRes = await sb
        .from("youtube_credentials")
        .upsert(baseCreds, { onConflict: "id" });
      upsertErr = retryRes.error;
    }

    if (upsertErr) {
      return NextResponse.redirect(
        `${baseFallback}/settings?yt_error=${encodeURIComponent(upsertErr.message)}`
      );
    }

    return NextResponse.redirect(`${baseFallback}/settings?connected=1`);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "oauth_unexpected_error";
    return NextResponse.redirect(`${baseFallback}/settings?yt_error=${encodeURIComponent(msg)}`);
  }
}
