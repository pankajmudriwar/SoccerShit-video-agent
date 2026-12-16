"use client";

import React, { useEffect, useState } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

export type ThemeMode = "light" | "dark" | "system";

const STORAGE_KEY = "vrs-theme";

function applyTheme(mode: ThemeMode) {
  if (typeof window === "undefined") return;
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const isDark = mode === "dark" || (mode === "system" && prefersDark);
  document.documentElement.classList.toggle("dark", isDark);
}

export function ThemeToggle() {
  const [mode, setMode] = useState<ThemeMode>("system");

  useEffect(() => {
    const saved = (localStorage.getItem(STORAGE_KEY) as ThemeMode | null) || "system";
    const valid: ThemeMode =
      saved === "light" || saved === "dark" || saved === "system" ? saved : "system";
    setMode(valid);
    applyTheme(valid);

    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onSysChange = () => {
      const cur = (localStorage.getItem(STORAGE_KEY) as ThemeMode | null) || "system";
      if (cur === "system") applyTheme("system");
    };
    mq.addEventListener("change", onSysChange);
    return () => mq.removeEventListener("change", onSysChange);
  }, []);

  const cycleMode = () => {
    const order: ThemeMode[] = ["light", "dark", "system"];
    const next = order[(order.indexOf(mode) + 1) % order.length];
    setMode(next);
    localStorage.setItem(STORAGE_KEY, next);
    applyTheme(next);
  };

  const label = mode === "light" ? "Light" : mode === "dark" ? "Dark" : "System";

  return (
    <button
      type="button"
      onClick={cycleMode}
      title={`Theme: ${label} (click to switch)`}
      aria-label={`Switch theme (current: ${label})`}
      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-black/10 bg-white/80 px-3 py-1.5 text-xs font-bold text-[#111111] shadow-sm transition hover:bg-white active:scale-95 dark:border-[#1F2937] dark:bg-[#111827] dark:text-[#F8FAFC] dark:hover:bg-[#1F2937]"
    >
      {mode === "light" && <Sun className="h-3.5 w-3.5 text-[#C2410C]" aria-hidden="true" />}
      {mode === "dark" && <Moon className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />}
      {mode === "system" && <Monitor className="h-3.5 w-3.5 text-[#6B7280] dark:text-[#94A3B8]" aria-hidden="true" />}
      <span>{label}</span>
    </button>
  );
}
