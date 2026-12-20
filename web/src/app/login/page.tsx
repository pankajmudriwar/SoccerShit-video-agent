"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, Lock } from "lucide-react";

export default function LoginPage() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [pin, setPin] = useState("");
  const [showPin, setShowPin] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      const data = (await res.json()) as { error?: string };
      if (!res.ok) {
        setError(data.error || "Invalid studio passcode.");
        setSubmitting(false);
        inputRef.current?.focus();
        return;
      }
      const next = new URLSearchParams(window.location.search).get("next") || "";
      router.replace(/^\/editorial(?:\?id=(?:[0-9]+|reports))?$/.test(next) ? next : "/");
      router.refresh();
    } catch {
      setError("Network error while verifying passcode.");
      setSubmitting(false);
      inputRef.current?.focus();
    }
  };

  return (
    <div className="flex min-h-[82dvh] flex-col justify-center">
      <section className="studio-card p-6 sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#111111] text-white shadow-md">
            <Lock className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 id="login-heading" className="text-xl font-black tracking-tight text-[#111111]">
              Studio Unlock
            </h1>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#6B7280]">
              Viral ReelShort Studio
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5" aria-labelledby="login-heading">
          <div>
            <label
              htmlFor="studio-pin"
              className="mb-1.5 block text-sm font-bold text-[#111111]"
            >
              Access Passcode <span aria-hidden="true">*</span>
            </label>
            <p id="pin-hint" className="mb-2 text-xs text-[#6B7280]">
              Enter your alphanumeric PIN or passphrase configured in <code>APP_ACCESS_PIN</code>.
            </p>
            <div className="relative flex items-center gap-2">
              <input
                ref={inputRef}
                id="studio-pin"
                name="pin"
                type={showPin ? "text" : "password"}
                autoComplete="current-password"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                enterKeyHint="done"
                required
                aria-invalid={error ? "true" : undefined}
                aria-describedby="pin-hint"
                value={pin}
                onChange={(e) => {
                  setPin(e.target.value);
                  if (error) setError(null);
                }}
                placeholder="Enter studio passcode"
                className="studio-input pr-12 font-mono"
              />
              <button
                type="button"
                aria-pressed={showPin}
                aria-label={showPin ? "Hide passcode" : "Show passcode"}
                onClick={() => setShowPin((v) => !v)}
                className="absolute right-2 flex h-10 w-10 items-center justify-center rounded-xl text-[#6B7280] hover:bg-black/5 hover:text-[#111111]"
              >
                {showPin ? (
                  <EyeOff className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <Eye className="h-5 w-5" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          <div role="status" aria-live="polite" className="min-h-[20px]">
            {error && (
              <p className="rounded-xl border border-red-200 bg-[#FEE2E2] px-3 py-2 text-sm font-semibold text-[#991B1B]">
                <span role="img" aria-label="Error">
                  ⚠️
                </span>{" "}
                {error}
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex min-h-[52px] w-full items-center justify-center rounded-full bg-[#111111] px-6 py-3 text-base font-extrabold text-white shadow-lg transition active:scale-[0.98] disabled:opacity-60"
          >
            {submitting ? "Unlocking..." : "Unlock Studio"}
          </button>
        </form>
      </section>
    </div>
  );
}
