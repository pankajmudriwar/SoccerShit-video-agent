import { NextRequest, NextResponse } from "next/server";
import { isAllowedOrigin } from "@/lib/origin";
import { reapStaleJob } from "@/lib/staleJobReaper";
import { getSupabaseAdmin } from "@/lib/supabase";
import type { VideoJob } from "@/lib/types";

type RouteContext = { params: Promise<{ id: string }> };

export async function GET(_request: NextRequest, context: RouteContext) {
  try {
    const { id } = await context.params;
    const sb = getSupabaseAdmin();
    const { data, error } = await sb.from("video_jobs").select("*").eq("id", id).single();

    if (error || !data) {
      return NextResponse.json({ error: error?.message || "Job not found" }, { status: 404 });
    }
    const job = await reapStaleJob(sb, data as VideoJob);
    return NextResponse.json({ job });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to fetch job" },
      { status: 500 }
    );
  }
}

export async function PATCH(request: NextRequest, context: RouteContext) {
  try {
    if (!isAllowedOrigin(request)) {
      return NextResponse.json({ error: "Origin mismatch." }, { status: 403 });
    }
    const { id } = await context.params;
    const sb = getSupabaseAdmin();
    const { data: existing, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, status")
      .eq("id", id)
      .maybeSingle();

    if (fetchErr) {
      return NextResponse.json({ error: fetchErr.message }, { status: 500 });
    }
    if (!existing) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }
    const curStatus = String(existing.status || "").trim().toLowerCase();
    if (curStatus === "uploading" || curStatus === "published") {
      return NextResponse.json(
        { error: `Metadata cannot be edited while job is '${curStatus}'.` },
        { status: 409 }
      );
    }

    const body = (await request.json()) as Record<string, unknown>;

    const updates: Record<string, unknown> = {};
    if (typeof body.yt_title === "string") updates.yt_title = body.yt_title.trim().slice(0, 100);
    if (typeof body.yt_description === "string") updates.yt_description = body.yt_description.trim();
    if (Array.isArray(body.yt_tags)) {
      updates.yt_tags = body.yt_tags
        .map((t) => String(t).trim().replace(/^#/, ""))
        .filter(Boolean);
    }
    if (typeof body.yt_pinned_comment === "string") updates.yt_pinned_comment = body.yt_pinned_comment.trim();
    if (typeof body.yt_category_id === "string") updates.yt_category_id = body.yt_category_id.trim();
    if (
      body.publish_mode === "review_before_upload" ||
      body.publish_mode === "auto_unlisted" ||
      body.publish_mode === "auto_public"
    ) {
      updates.publish_mode = body.publish_mode;
    }

    if (Object.keys(updates).length === 0) {
      return NextResponse.json({ error: "No editable fields provided." }, { status: 400 });
    }

    const { data, error } = await sb
      .from("video_jobs")
      .update(updates)
      .eq("id", id)
      .select("*")
      .single();

    if (error || !data) {
      return NextResponse.json({ error: error?.message || "Failed to update job" }, { status: 500 });
    }

    return NextResponse.json({ job: data });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to save edits" },
      { status: 500 }
    );
  }
}
