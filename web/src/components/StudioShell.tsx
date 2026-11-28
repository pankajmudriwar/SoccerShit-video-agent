"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Clapperboard, Download, Layers, Settings } from "lucide-react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

declare global {
  interface Navigator {
    install?: () => Promise<void>;
  }
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isLogin = pathname === "/login";

  const [deferredPrompt, setDeferredPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);
  const [canInstall, setCanInstall] = useState(false);
  const [installing, setInstalling] = useState(false);

  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }

    const supportsNativeInstall =
      typeof navigator !== "undefined" && typeof navigator.install === "function";
    if (supportsNativeInstall) {
      setCanInstall(true);
    }

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
      setCanInstall(true);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => window.removeEventListener("beforeinstallprompt", onBeforeInstall);
  }, []);

  const handleInstallClick = async () => {
    if (installing) return;
    setInstalling(true);
    try {
      if (typeof navigator.install === "function") {
        await navigator.install();
        setCanInstall(false);
      } else if (deferredPrompt) {
        const promptEvent = deferredPrompt;
        setDeferredPrompt(null);
        await promptEvent.prompt();
        const { outcome } = await promptEvent.userChoice;
        if (outcome === "accepted") {
          setCanInstall(false);
        }
      }
    } catch {
      // Aborted or unsupported
    } finally {
      setInstalling(false);
    }
  };

  if (isLogin) {
    return <main className="mx-auto min-h-dvh max-w-md px-4 py-8">{children}</main>;
  }

  const navItems = [
    { href: "/", label: "Create", icon: Clapperboard, match: (p: string) => p === "/" },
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
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col pb-24">
      <header className="sticky top-0 z-30 border-b border-black/8 bg-[#EFEFEF]/90 px-4 py-3 backdrop-blur-md">
        <div className="flex items-center justify-between gap-3">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#111111] text-white shadow-sm">
              <span className="text-sm font-black">R</span>
            </span>
            <div>
              <span className="block text-sm font-extrabold tracking-tight text-[#111111]">
                Viral ReelShort Studio
              </span>
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                9:16 Locked Matte Engine
              </span>
            </div>
          </Link>

          {canInstall && (
            <button
              type="button"
              onClick={handleInstallClick}
              aria-disabled={installing}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-[#111111] px-3.5 py-1.5 text-xs font-bold text-white shadow-sm transition active:scale-95"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Install App</span>
            </button>
          )}
        </div>
      </header>

      <main className="flex-1 px-4 pt-5 pb-6">{children}</main>

      <nav
        aria-label="Primary studio navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-black/10 bg-white/95 backdrop-blur-md"
      >
        <div className="mx-auto grid max-w-xl grid-cols-3 px-2 py-1.5">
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
                    ? "bg-[#111111] text-white shadow-sm"
                    : "text-[#6B7280] hover:bg-black/5 hover:text-[#111111]"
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
