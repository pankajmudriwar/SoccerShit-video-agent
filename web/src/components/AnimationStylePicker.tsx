"use client";

import { ANIMATION_STYLE_OPTIONS, type AnimationStyle } from "@/lib/animationStyle";

export function AnimationStylePicker({
  value,
  onChange,
  name = "animation_style",
}: {
  value: AnimationStyle;
  onChange: (value: AnimationStyle) => void;
  name?: string;
}) {
  const selected = ANIMATION_STYLE_OPTIONS.find((option) => option.value === value) ?? ANIMATION_STYLE_OPTIONS[0];

  return (
    <fieldset className="rounded-2xl border-2 border-[#111111] bg-white p-3 sm:p-4">
      <legend className="px-1 text-base font-black tracking-tight text-[#111111]">
        Animation: {selected.label}
      </legend>
      <p className="mb-3 text-xs font-medium text-[#4B5563]">
        {selected.description} This choice applies to Shorts and long-form. Mixed stays the default.
      </p>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Animation style">
        {ANIMATION_STYLE_OPTIONS.map((option) => {
          const active = value === option.value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={active}
              name={name}
              onClick={() => onChange(option.value)}
              className={`flex min-h-[76px] flex-col items-start justify-center rounded-2xl border px-3 py-2 text-left transition ${
                active
                  ? "border-[#111111] bg-[#111111] text-white"
                  : "border-black/10 bg-[#FAFAFA] text-[#4B5563]"
              }`}
            >
              <span className="text-sm font-extrabold">{option.label}</span>
              <span className={`mt-0.5 text-[11px] font-semibold ${active ? "text-white/80" : "text-[#6B7280]"}`}>
                {option.description}
              </span>
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}
