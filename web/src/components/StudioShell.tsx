"use client";

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Clapperboard, Download, Layers, MessageSquare, Settings, Share, TrendingUp } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

declare global {
  interface Navigator {
    install?: () => Promise<void>;
  }
}

/** Detect if running in standalone (already installed) mode */
function isStandalone(): boolean {
  if (typeof window === "undefined") return false;
  if (window.matchMedia("(display-mode: standalone)").matches) return true;
  if ((window.navigator as unknown as Record<string, unknown>).standalone === true) return true;
  return false;
}

/** Detect iOS Safari */
function isIOS(): boolean {
  if (typeof navigator === "undefined") return false;
  return /iPad|iPhone|iPod/.test(navigator.userAgent) && !(window as unknown as Record<string, unknown>).MSStream;
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isLogin = pathname === "/login";

  const [deferredPrompt, setDeferredPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);
  const [showInstall, setShowInstall] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [showIOSGuide, setShowIOSGuide] = useState(false);

  useEffect(() => {
    // Register service worker
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }

    // Already installed — hide the button
    if (isStandalone()) {
      setShowInstall(false);
      return;
    }

    // Native install API (future Chrome spec)
    if (typeof navigator.install === "function") {
      setShowInstall(true);
    }

    // Standard PWA install prompt (Android Chrome, Edge, etc.)
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
      setShowInstall(true);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);

    // For iOS Safari, always show the install button with manual instructions
    if (isIOS()) {
      setShowInstall(true);
    }

    // Also show on any browser after a short delay so users can find it
    const timer = setTimeout(() => {
      if (!isStandalone()) setShowInstall(true);
    }, 2000);

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      clearTimeout(timer);
    };
  }, []);

  const handleInstallClick = useCallback(async () => {
    if (installing) return;
    setInstalling(true);
    try {
      // 1. Native install API
      if (typeof navigator.install === "function") {
        await navigator.install();
        setShowInstall(false);
        return;
      }

      // 2. Standard beforeinstallprompt (Android Chrome)
      if (deferredPrompt) {
        const promptEvent = deferredPrompt;
        setDeferredPrompt(null);
        await promptEvent.prompt();
        const { outcome } = await promptEvent.userChoice;
        if (outcome === "accepted") {
          setShowInstall(false);
        }
        return;
      }

      // 3. iOS Safari — show manual instructions
      if (isIOS()) {
        setShowIOSGuide(true);
        return;
      }

      // 4. Fallback for other browsers — guide user to browser menu
      setShowIOSGuide(true);
    } catch {
      // Aborted or unsupported
    } finally {
      setInstalling(false);
    }
  }, [installing, deferredPrompt]);

  if (isLogin) {
    return <main className="mx-auto min-h-dvh max-w-md px-4 py-8">{children}</main>;
  }

  const navItems = [
    { href: "/", label: "Create", icon: Clapperboard, match: (p: string) => p === "/" },
    {
      href: "/strategy",
      label: "Strategy",
      icon: TrendingUp,
      match: (p: string) => p.startsWith("/strategy"),
    },
    {
      href: "/comments",
      label: "Comments",
      icon: MessageSquare,
      match: (p: string) => p.startsWith("/comments"),
    },
    {
      href: "/jobs",
      label: "Queue",
      icon: Layers,
      match: (p: string) => p.startsWith("/jobs"),
    },
    {
      href: "/settings",
      label: "Settings",
      icon: Settings,
      match: (p: string) => p.startsWith("/settings"),
    },
  ];

  return (
    <div className={`mx-auto flex min-h-dvh flex-col pb-24 ${pathname === "/editorial" ? "max-w-7xl" : "max-w-xl"}`}>
      <header className="sticky top-0 z-30 border-b border-black/8 bg-[#EFEFEF]/90 px-4 py-3 backdrop-blur-md dark:border-[#1F2937] dark:bg-[#0B0F19]/90">
        <div className="flex items-center justify-between gap-2">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#111111] text-white shadow-sm dark:bg-[#6366F1]">
              <span className="text-sm font-black">R</span>
            </span>
            <div>
              <span className="block text-sm font-extrabold tracking-tight text-[#111111] dark:text-[#F8FAFC]">
                Viral ReelShort Studio
              </span>
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#6B7280] dark:text-[#94A3B8]">
                9:16 Locked Matte Engine
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-2">
            <ThemeToggle />
            {showInstall && (
              <button
                type="button"
                onClick={handleInstallClick}
                aria-disabled={installing}
                className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-[#111111] px-3.5 py-1.5 text-xs font-bold text-white shadow-sm transition active:scale-95 dark:bg-[#6366F1]"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{installing ? "Installing…" : "Install App"}</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {/* iOS / fallback install guide overlay */}
      {showIOSGuide && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 backdrop-blur-sm">
          <div className="mx-4 mb-8 w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <h2 className="mb-3 text-base font-black text-[#111111]">
              Install Viral ReelShort Studio
            </h2>
            {isIOS() ? (
              <div className="space-y-3 text-sm font-semibold text-[#4B5563]">
                <p>
                  <span className="font-bold text-[#111]">1.</span> Tap the{" "}
                  <Share className="inline h-4 w-4 -mt-0.5" aria-hidden="true" />{" "}
                  <strong>Share</strong> button in Safari&apos;s toolbar.
                </p>
                <p>
                  <span className="font-bold text-[#111]">2.</span> Scroll down and tap{" "}
                  <strong>&quot;Add to Home Screen&quot;</strong>.
                </p>
                <p>
                  <span className="font-bold text-[#111]">3.</span> Tap{" "}
                  <strong>&quot;Add&quot;</strong> — the app icon will appear on your home screen.
                </p>
              </div>
            ) : (
              <div className="space-y-3 text-sm font-semibold text-[#4B5563]">
                <p>
                  <span className="font-bold text-[#111]">1.</span> Tap the{" "}
                  <strong>⋮ menu</strong> (three dots) in your browser.
                </p>
                <p>
                  <span className="font-bold text-[#111]">2.</span> Tap{" "}
                  <strong>&quot;Install app&quot;</strong> or{" "}
                  <strong>&quot;Add to Home Screen&quot;</strong>.
                </p>
                <p>
                  <span className="font-bold text-[#111]">3.</span> Confirm — the app will
                  install and open like a native app.
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={() => setShowIOSGuide(false)}
              className="mt-5 w-full rounded-full bg-[#111111] py-3 text-sm font-bold text-white"
            >
              Got It
            </button>
          </div>
        </div>
      )}

      <main className="flex-1 px-4 pt-5 pb-6">{children}</main>

      <nav
        aria-label="Primary studio navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-black/10 bg-white/95 backdrop-blur-md dark:border-[#1F2937] dark:bg-[#111827]/95"
      >
        <div className="mx-auto grid max-w-xl grid-cols-5 px-2 py-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = item.match(pathname);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-[52px] flex-col items-center justify-center gap-1 rounded-2xl px-2 py-1.5 text-xs font-bold transition ${
                  active
                    ? "bg-[#111111] text-white shadow-sm dark:bg-[#6366F1]"
                    : "text-[#6B7280] hover:bg-black/5 hover:text-[#111111] dark:text-[#94A3B8] dark:hover:bg-white/5 dark:hover:text-[#F8FAFC]"
                }`}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
