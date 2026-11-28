"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Link2, LogOut, Youtube } from "lucide-react";
import type { YouTubeStatus } from "@/lib/types";

function SettingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const connectedParam = searchParams.get("connected");
  const ytError = searchParams.get("yt_error");

  const [status, setStatus] = useState<YouTubeStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    fetch("/api/youtube/status", { cache: "no-store" })
      .then((r) => r.json())
      .then((d: YouTubeStatus) => setStatus(d))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const handleLogout = async () => {
    setSigningOut(true);
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
    router.refresh();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-black tracking-tight text-[#111111]">
          Studio Settings
        </h1>
        <p className="text-xs font-semibold text-[#6B7280]">
          YouTube OAuth2 Channel Connection &amp; Access Security
        </p>
      </div>

      {connectedParam === "1" && (
        <div
          role="status"
          className="rounded-2xl border border-emerald-300 bg-emerald-50 p-4 text-sm font-bold text-[#047857]"
        >
          ✓ YouTube Channel connected and refresh token encrypted in Supabase.
        </div>
      )}

      {ytError && (
        <div
          role="status"
          className="rounded-2xl border border-red-300 bg-[#FEE2E2] p-4 text-sm font-bold text-[#991B1B]"
        >
          ⚠️ OAuth Error: {ytError}
        </div>
      )}

      <section className="studio-card space-y-4 p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FEE2E2] text-[#991B1B]">
            <Youtube className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-black text-[#111111]">
              YouTube Data API v3
            </h2>
            <p className="text-xs text-[#6B7280]">
              Scopes: <code>youtube.upload</code> + <code>youtube.force-ssl</code>
            </p>
          </div>
        </div>

        {loading ? (
          <p className="text-sm font-medium text-[#6B7280]">Checking channel status...</p>
        ) : status?.connected ? (
          <div className="space-y-1.5 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
            <div className="flex items-center gap-2 text-sm font-extrabold text-[#047857]">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              <span>Connected: {status.channelTitle}</span>
            </div>
            {status.channelId && (
              <p className="font-mono text-xs text-[#4B5563]">
                Channel ID: {status.channelId}
              </p>
            )}
            {status.updatedAt && (
              <p className="text-xs text-[#6B7280]">
                Last synced: {new Date(status.updatedAt).toLocaleString()}
              </p>
            )}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-black/20 bg-[#FAFAFA] p-4 text-sm font-medium text-[#4B5563]">
            No YouTube channel connected yet. Tap below to authorize uploads cleanly.
          </div>
        )}

        <a
          href="/api/youtube/auth"
          className="flex min-h-[52px] w-full items-center justify-center gap-2 rounded-full bg-[#111111] px-6 py-3 text-sm font-extrabold text-white shadow-lg transition active:scale-[0.98]"
        >
          <Link2 className="h-4 w-4" aria-hidden="true" />
          <span>
            {status?.connected ? "Reconnect YouTube Channel" : "Connect YouTube Channel"}
          </span>
        </a>
      </section>

      <section className="studio-card p-5">
        <button
          type="button"
          disabled={signingOut}
          onClick={handleLogout}
          className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-full border border-black/15 bg-white px-5 py-2.5 text-sm font-extrabold text-[#991B1B] active:scale-95"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          <span>{signingOut ? "Locking..." : "Lock Studio (Sign Out)"}</span>
        </button>
      </section>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <Suspense
      fallback={
        <div className="studio-card p-6 text-center text-sm text-[#6B7280]">
          Loading settings...
        </div>
      }
    >
      <SettingsContent />
    </Suspense>
  );
}
