export type AnimationStyle = "mixed" | "motion_graphics" | "3d_cinematic";

export const DEFAULT_ANIMATION_STYLE: AnimationStyle = "mixed";

export const ANIMATION_STYLE_OPTIONS: Array<{
  value: AnimationStyle;
  label: string;
  description: string;
}> = [
  {
    value: "mixed",
    label: "Mixed",
    description: "Current default. Diagrams, evidence, and motion graphics.",
  },
  {
    value: "motion_graphics",
    label: "Motion graphics",
    description: "2D graphics pipeline only.",
  },
  {
    value: "3d_cinematic",
    label: "3D cinematic",
    description: "Lit 3D scenes for nearly every beat, with camera moves and short labels.",
  },
];

export function normalizeAnimationStyle(value: unknown): AnimationStyle {
  const style = String(value || "").trim();
  if (style === "motion_graphics" || style === "3d_cinematic" || style === "mixed") {
    return style;
  }
  return DEFAULT_ANIMATION_STYLE;
}
