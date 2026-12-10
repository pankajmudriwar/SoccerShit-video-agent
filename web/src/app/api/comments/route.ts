import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";
import { dispatchWorkflowFile } from "@/lib/github";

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
    const { data, error } = await sb
      .from("yt_comment_replies")
      .select("*")
      .order("comment_published_at", { ascending: false })
      .limit(100);

    if (isMissingTableError(error)) {
      return NextResponse.json({
        comments: [],
        schemaPending: true,
        schemaErrorDetail: error?.message ?? "yt_comment_replies table missing in Supabase",
      });
    }
    if (error) {
      throw new Error(error.message);
    }

    return NextResponse.json({
      comments: data || [],
      schemaPending: false,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load comments" },
      { status: 500 },
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = (await request.json().catch(() => ({}))) as {
      action?: string;
      id?: string;
      reply_text?: string;
      mode?: string;
    };
    const action = body.action || "";
    const sb = getSupabaseAdmin();

    if (action === "scan_now") {
      const inputs = body.mode ? { mode: body.mode } : undefined;
      const result = await dispatchWorkflowFile("comment-responder.yml", "main", inputs);
      if (!result.ok) {
        return NextResponse.json(
          { ok: false, message: result.message || "Failed to dispatch comment-responder workflow" },
          { status: result.status || 500 },
        );
      }
      return NextResponse.json({
        ok: true,
        message: "Comment scanner & responder dispatched on GitHub Actions.",
      });
    }

    if (!body.id) {
      return NextResponse.json({ error: "Missing comment row id" }, { status: 400 });
    }

    if (action === "edit_reply") {
      const text = (body.reply_text || "").trim().slice(0, 220);
      if (!text) {
        return NextResponse.json({ error: "Reply text cannot be empty" }, { status: 400 });
      }
      const { error } = await sb
        .from("yt_comment_replies")
        .update({ reply_text: text })
        .eq("id", body.id);
      if (error) throw new Error(error.message);
      return NextResponse.json({ ok: true });
    }

    if (action === "send_now") {
      const updates: Record<string, string> = {
        status: "scheduled",
        scheduled_reply_at: new Date().toISOString(),
      };
      if (body.reply_text && body.reply_text.trim()) {
        updates.reply_text = body.reply_text.trim().slice(0, 220);
      }
      const { error } = await sb.from("yt_comment_replies").update(updates).eq("id", body.id);
      if (error) throw new Error(error.message);
      await dispatchWorkflowFile("comment-responder.yml", "main", { mode: "auto" }).catch(() => null);
      return NextResponse.json({ ok: true, message: "Queued for immediate dispatch." });
    }

    if (action === "skip") {
      const { error } = await sb
        .from("yt_comment_replies")
        .update({ status: "skipped_manual", skip_reason: "skipped_in_pwa" })
        .eq("id", body.id);
      if (error) throw new Error(error.message);
      return NextResponse.json({ ok: true });
    }

    return NextResponse.json({ error: "Unsupported action" }, { status: 400 });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Comment action failed" },
      { status: 500 },
    );
  }
}
