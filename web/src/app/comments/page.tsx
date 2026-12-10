"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Edit3,
  Globe,
  Loader2,
  MessageSquare,
  RefreshCw,
  Send,
  SkipForward,
} from "lucide-react";

interface CommentRow {
  id: string;
  comment_id: string;
  video_id: string;
  author_name: string | null;
  original_text: string;
  detected_language: string | null;
  english_translation: string | null;
  comment_published_at: string;
  scheduled_reply_at: string;
  reply_text: string | null;
  reply_english_gloss: string | null;
  status: "scheduled" | "draft" | "replied" | "skipped_spam" | "skipped_manual" | "failed";
  skip_reason: string | null;
  replied_at: string | null;
}

type TabFilter = "pending" | "replied" | "skipped";

function formatCountdown(targetIso: string): string {
  const diffMs = new Date(targetIso).getTime() - Date.now();
  if (diffMs <= 0) return "Due on next tick";
  const mins = Math.ceil(diffMs / 60000);
  if (mins < 60) return `Scheduled to reply in ${mins} min`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return `Scheduled to reply in ${hrs}h ${rem}m`;
}

export default function CommentsInboxPage() {
  const [comments, setComments] = useState<CommentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [schemaPending, setSchemaPending] = useState(false);
  const [tab, setTab] = useState<TabFilter>("pending");
  const [mode, setMode] = useState<"auto" | "draft_only">("auto");
  const [scanning, setScanning] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftEdit, setDraftEdit] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadComments = useCallback(async () => {
    try {
      const res = await fetch("/api/comments", { cache: "no-store" });
      const data = await res.json();
      if (data.schemaPending) {
        setSchemaPending(true);
        setComments([]);
      } else {
        setSchemaPending(false);
        setComments(data.comments || []);
      }
    } catch {
      setBanner("Could not fetch comment queue.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadComments();
  }, [loadComments]);

  const filtered = useMemo(() => {
    return comments.filter((c) => {
      if (tab === "pending") return c.status === "scheduled" || c.status === "draft";
      if (tab === "replied") return c.status === "replied";
      return c.status === "skipped_spam" || c.status === "skipped_manual" || c.status === "failed";
    });
  }, [comments, tab]);

  const counts = useMemo(() => {
    let pending = 0;
    let replied = 0;
    let skipped = 0;
    for (const c of comments) {
      if (c.status === "scheduled" || c.status === "draft") pending++;
      else if (c.status === "replied") replied++;
      else skipped++;
    }
    return { pending, replied, skipped };
  }, [comments]);

  async function handleScanNow() {
    setScanning(true);
    setBanner(null);
    try {
      const res = await fetch("/api/comments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "scan_now", mode }),
      });
      const data = await res.json();
      setBanner(data.message || (data.ok ? "Scan dispatched." : "Failed to dispatch scan."));
    } finally {
      setScanning(false);
    }
  }

  async function handleRowAction(id: string, action: "edit_reply" | "send_now" | "skip", replyText?: string) {
    setBusyId(id);
    try {
      const res = await fetch("/api/comments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, id, reply_text: replyText }),
      });
      const data = await res.json();
      if (data.message) setBanner(data.message);
      setEditingId(null);
      await loadComments();
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-black/10 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="flex items-center gap-2 text-lg font-black text-[#111111]">
              <MessageSquare className="h-5 w-5 text-[#2563EB]" />
              <span>Multilingual Comment Inbox</span>
            </h1>
            <p className="mt-0.5 text-xs font-medium text-[#6B7280]">
              Human-delayed replies in any language with English translations &amp; spam filtering.
            </p>
          </div>
          <button
            onClick={handleScanNow}
            disabled={scanning}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#111111] px-3.5 py-2 text-xs font-bold text-white transition hover:bg-black/85 disabled:opacity-50"
          >
            {scanning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            <span>Scan &amp; Process Comments Now</span>
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-black/5 pt-3">
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#6B7280]">
            Scan Mode
          </span>
          <div className="inline-flex rounded-xl bg-[#F3F4F6] p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setMode("auto")}
              className={`rounded-lg px-3 py-1 transition ${
                mode === "auto" ? "bg-white text-[#111111] shadow-sm" : "text-[#6B7280]"
              }`}
            >
              Auto-Reply Delayed
            </button>
            <button
              type="button"
              onClick={() => setMode("draft_only")}
              className={`rounded-lg px-3 py-1 transition ${
                mode === "draft_only" ? "bg-white text-[#111111] shadow-sm" : "text-[#6B7280]"
              }`}
            >
              Draft Review
            </button>
          </div>
        </div>

        {banner && (
          <div className="mt-3 rounded-xl bg-[#EFF6FF] px-3 py-2 text-xs font-semibold text-[#1D4ED8]">
            {banner}
          </div>
        )}
      </section>

      {schemaPending ? (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs font-medium text-amber-900">
          Run <code className="font-bold">supabase/migrations/007_comment_auto_reply.sql</code> in Supabase SQL Editor to enable the Comment Inbox.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-2 rounded-2xl bg-black/5 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setTab("pending")}
              className={`rounded-xl py-2 transition ${
                tab === "pending" ? "bg-white text-[#111111] shadow-sm" : "text-[#6B7280]"
              }`}
            >
              Scheduled / Draft ({counts.pending})
            </button>
            <button
              type="button"
              onClick={() => setTab("replied")}
              className={`rounded-xl py-2 transition ${
                tab === "replied" ? "bg-white text-[#111111] shadow-sm" : "text-[#6B7280]"
              }`}
            >
              Replied ({counts.replied})
            </button>
            <button
              type="button"
              onClick={() => setTab("skipped")}
              className={`rounded-xl py-2 transition ${
                tab === "skipped" ? "bg-white text-[#111111] shadow-sm" : "text-[#6B7280]"
              }`}
            >
              Skipped ({counts.skipped})
            </button>
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-12 text-xs font-semibold text-[#6B7280]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading comments...
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-2xl border border-black/10 bg-white p-8 text-center text-xs font-medium text-[#6B7280]">
              No comments in this tab yet. Tap &ldquo;Scan &amp; Process Comments Now&rdquo; to poll YouTube.
            </div>
          ) : (
            <div className="space-y-3">
              {filtered.map((c) => {
                const isEditing = editingId === c.id;
                const isBusy = busyId === c.id;
                return (
                  <article key={c.id} className="rounded-2xl border border-black/10 bg-white p-4 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-extrabold text-[#111111]">
                          {c.author_name || "Viewer"}
                        </span>
                        {c.detected_language && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-[11px] font-bold text-[#1D4ED8]">
                            <Globe className="h-3 w-3" />
                            <span>{c.detected_language}</span>
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] font-semibold text-[#6B7280]">
                        {c.status === "scheduled" ? (
                          <span className="inline-flex items-center gap-1 text-[#B45309]">
                            <Clock className="h-3 w-3" />
                            {formatCountdown(c.scheduled_reply_at)}
                          </span>
                        ) : c.status === "replied" ? (
                          <span className="inline-flex items-center gap-1 text-[#047857]">
                            <CheckCircle2 className="h-3 w-3" /> Replied
                          </span>
                        ) : (
                          c.status
                        )}
                      </span>
                    </div>

                    <p className="mt-2 text-sm font-semibold text-[#111111]">{c.original_text}</p>
                    {c.english_translation && (
                      <p className="mt-1 rounded-lg bg-[#F9FAFB] px-2.5 py-1.5 text-xs text-[#4B5563]">
                        <span className="font-bold text-[#111111]">EN:</span> {c.english_translation}
                      </p>
                    )}

                    {(c.reply_text || isEditing) && (
                      <div className="mt-3 rounded-xl border border-black/10 bg-[#F8FAFC] p-3">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-[#2563EB]">
                          {c.status === "replied" ? "Sent Reply" : "Proposed Reply"}
                        </div>
                        {isEditing ? (
                          <div className="mt-2 space-y-2">
                            <textarea
                              value={draftEdit}
                              onChange={(e) => setDraftEdit(e.target.value)}
                              maxLength={220}
                              rows={2}
                              className="w-full rounded-lg border border-black/15 bg-white p-2 text-xs font-medium text-[#111111] outline-none focus:border-[#2563EB]"
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => handleRowAction(c.id, "edit_reply", draftEdit)}
                                className="rounded-lg bg-[#111111] px-3 py-1.5 text-xs font-bold text-white"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingId(null)}
                                className="rounded-lg bg-black/5 px-3 py-1.5 text-xs font-bold text-[#4B5563]"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <>
                            <p className="mt-1 text-xs font-bold text-[#111111]">{c.reply_text}</p>
                            {c.reply_english_gloss && (
                              <p className="mt-1 text-[11px] text-[#6B7280]">
                                Meaning: {c.reply_english_gloss}
                              </p>
                            )}
                          </>
                        )}
                      </div>
                    )}

                    {(c.status === "scheduled" || c.status === "draft") && !isEditing && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => {
                            setEditingId(c.id);
                            setDraftEdit(c.reply_text || "");
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-black/10 bg-white px-2.5 py-1.5 text-xs font-bold text-[#111111]"
                        >
                          <Edit3 className="h-3 w-3" /> Edit Reply
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleRowAction(c.id, "send_now")}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1.5 text-xs font-bold text-white"
                        >
                          <Send className="h-3 w-3" /> Send Now
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleRowAction(c.id, "skip")}
                          className="inline-flex items-center gap-1 rounded-lg bg-black/5 px-2.5 py-1.5 text-xs font-bold text-[#4B5563]"
                        >
                          <SkipForward className="h-3 w-3" /> Skip
                        </button>
                      </div>
                    )}

                    {c.skip_reason && (
                      <p className="mt-2 text-[11px] font-medium text-[#6B7280]">
                        Reason: {c.skip_reason}
                      </p>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
