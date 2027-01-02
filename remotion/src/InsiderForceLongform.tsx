import { Pro, library } from "./scenes/Pro";
import { resolveTheme, checkTextContrast, contrastRatio, readableInk } from "./theme";
import { IllustratedStory } from "./IllustratedStory";
import React from "react";
import { paint } from "./fetchup.js";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  TransitionSeries,
  springTiming,
  linearTiming,
  type TransitionPresentationComponentProps,
} from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import type { LongformProps, SceneProps } from "./types";
import { PaperCanvas } from "./components/PaperCanvas";
import { CameraRig } from "./components/CameraRig";
import {
  CameraRig25D,
  Plane25D,
  type CameraTransitionMode,
} from "./components/CameraRig25D";
import { IsometricTechDiagram } from "./components/IsometricTechSvgs";
import { KaraokeCaptions } from "./components/KaraokeCaptions";
import { ActStinger } from "./components/ActStinger";
import { EditorialHookScene } from "./scenes/EditorialHookScene";
import { MechanismFlowScene } from "./scenes/MechanismFlowScene";
import { ClashScorecardScene } from "./scenes/ClashScorecardScene";
import { PressEvidenceScene } from "./scenes/PressEvidenceScene";
import { EconomicsChartScene } from "./scenes/EconomicsChartScene";
import { TimelineEscalationScene } from "./scenes/TimelineEscalationScene";
import { StoryMetaphorScene } from "./scenes/StoryMetaphorScene";
import { BlenderHybridScene } from "./scenes/BlenderHybridScene";
import { CinematicStage } from "./cinematic/CinematicStage";
import { Geometry, geometric, phase } from "./scenes/Geometry";

const ZERO_COUNTDOWN_RE = /\b0(?:\.0+)?\s*(?:%|percent|verified)\b/i;

const isCountdownToZeroHook = (scene: SceneProps): boolean => {
  const rawEnd = String(scene.end_num ?? "").replace(/[^0-9.\-]/g, "");
  const parsedEnd = Number.parseFloat(rawEnd);
  const badge = String(scene.badge_text ?? "");
  const emph = String(scene.emphasis_text ?? "");
  if (ZERO_COUNTDOWN_RE.test(badge) || ZERO_COUNTDOWN_RE.test(emph)) {
    return true;
  }
  if (!rawEnd || !Number.isFinite(parsedEnd) || parsedEnd === 0) {
    return true;
  }
  return false;
};

const GroundedHeadlineHook: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  const badgeRaw = String(scene.badge_text ?? "").trim();
  const badge = ZERO_COUNTDOWN_RE.test(badgeRaw) ? "" : badgeRaw;
  const emphRaw = String(scene.emphasis_text ?? "").trim();
  const emphasis = ZERO_COUNTDOWN_RE.test(emphRaw) ? "" : emphRaw;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: "108px 110px 180px 110px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "flex-start",
        gap: 28,
        opacity: 1,
      }}
    >
      {badge && (
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            backgroundColor: "#0F172A",
            color: "#FFFFFF",
            fontSize: 22,
            fontWeight: 800,
            letterSpacing: "0.06em",
            padding: "10px 24px",
            borderRadius: 999,
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: 999,
              backgroundColor: "#D95D39",
            }}
          />
          {badge.toUpperCase()}
        </div>
      )}
      <div
        style={{
          maxWidth: 1480,
          backgroundColor: "#FFFFFF",
          border: "2px solid rgba(15, 23, 42, 0.14)",
          borderRadius: 28,
          padding: "52px 64px",
          boxShadow: "0 16px 36px rgba(15, 23, 42, 0.08)",
          display: "flex",
          flexDirection: "column",
          gap: 20,
        }}
      >
        <div
          style={{
            fontSize: scene.headline.length > 34 ? 62 : 76,
            fontWeight: 900,
            lineHeight: 1.08,
            letterSpacing: "-0.025em",
            color: "#0F172A",
            overflowWrap: "break-word",
          }}
        >
          {scene.headline}
        </div>
        {emphasis && (
          <div
            style={{
              fontSize: 34,
              fontWeight: 800,
              color: "#D95D39",
              lineHeight: 1.25,
            }}
          >
            {emphasis}
          </div>
        )}
        {scene.sublabel && (
          <div
            style={{
              fontSize: 28,
              fontWeight: 600,
              color: "#475569",
              lineHeight: 1.35,
            }}
          >
            {scene.sublabel}
          </div>
        )}
      </div>
    </div>
  );
};

const SceneRouter: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  switch (scene.archetype) {
    case "editorial_headline_hook":
      return isCountdownToZeroHook(scene) ? (
        <GroundedHeadlineHook scene={scene} />
      ) : (
        <EditorialHookScene scene={scene} />
      );
    case "mechanism_flow":
      return <MechanismFlowScene scene={scene} />;
    case "clash_scorecard":
      return <ClashScorecardScene scene={scene} />;
    case "evidence_press_card":
      return <PressEvidenceScene scene={scene} />;
    case "economics_chart":
      return <EconomicsChartScene scene={scene} />;
    case "timeline_escalation":
      return <TimelineEscalationScene scene={scene} />;
    case "story_metaphor_stage":
      return <StoryMetaphorScene scene={scene} />;
    default:
      return <MechanismFlowScene scene={scene} />;
  }
};

export const hasValidatedNativePayload = (scene: SceneProps): boolean => {
  switch (scene.archetype) {
    case "mechanism_flow":
      return Array.isArray(scene.nodes) && scene.nodes.length >= 2;
    case "clash_scorecard":
      return Array.isArray(scene.rows) && scene.rows.length >= 2;
    case "evidence_press_card":
      return (
        (scene.evidence_mode === "web_capture" &&
          Boolean(scene.captured_image_path || scene.captured_image_uri)) ||
        (Boolean(scene.quote_text && scene.quote_text.trim()) &&
          Boolean(
            (scene.publication_name && scene.publication_name.trim()) ||
              (scene.source_url && scene.source_url.trim()),
          ))
      );
    case "economics_chart":
      return (
        Array.isArray(scene.series) &&
        scene.series.length >= 1 &&
        scene.series.some(
          (ser) =>
            (ser.raw_points && ser.raw_points.length >= 2) ||
            (ser.points && ser.points.length >= 2),
        )
      );
    case "timeline_escalation":
      return Array.isArray(scene.milestones) && scene.milestones.length >= 2;
    case "story_metaphor_stage":
      return Boolean(
        scene.svg_markup &&
          scene.svg_markup.includes("<svg") &&
          !/preview\s+only|legacy\s+friction/i.test(scene.svg_markup),
      );
    case "editorial_headline_hook":
      return Boolean(
        scene.headline &&
          scene.headline.trim() &&
          !/preview\s+only/i.test(scene.headline),
      );
    default:
      return false;
  }
};

export const computeFullCanvasRatio = (
  scenes: SceneProps[],
  motion?: LongformProps["motion"],
): number => {
  if (!scenes.length) return 0;
  const fullCount = scenes.filter((scene, idx) => {
    if (scene.blenderClip) return true;
    if (Object.hasOwn(library, scene.archetype)) return true;
    if (geometric(scene)) return true;
    if (scene.visual && scene.visual.layout !== "native") return true;
    if (hasValidatedNativePayload(scene)) return true;
    if (scene.visual?.layout === "full") return true;
    if (motion?.[idx] && !scene.surface) return true;
    return false;
  }).length;
  return fullCount / scenes.length;
};

type TransitionShape =
  | "circle_reveal"
  | "diagonal_wipe"
  | "slide_left"
  | "slide_up"
  | "zoom_through"
  | "shutter"
  | "iris"
  | "wipe_right"
  | "morph";

const TRANSITION_CYCLE: TransitionShape[] = [
  "slide_left",
  "wipe_right",
  "circle_reveal",
  "diagonal_wipe",
  "zoom_through",
  "shutter",
  "slide_up",
  "iris",
];

type Shape = { shape: TransitionShape };
const CinematicCrossfade = ({
  children,
  presentationDirection,
  presentationProgress: t,
}: TransitionPresentationComponentProps<Record<string, never>>) => {
  const opacity = presentationDirection === "entering" ? t : 1 - t;
  return <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>;
};

const Reveal = ({
  children,
  presentationDirection,
  presentationProgress: t,
  passedProps: { shape },
}: TransitionPresentationComponentProps<Shape>) => {
  const entering = presentationDirection === "entering";
  if (!entering) {
    const exitScale = shape === "zoom_through" ? 1 + 0.08 * t : 1;
    const exitOpacity = shape === "morph" ? Math.max(0, 1 - t) : 1;
    return (
      <AbsoluteFill
        style={{
          transform: exitScale !== 1 ? `scale(${exitScale.toFixed(3)})` : undefined,
          opacity: exitOpacity,
        }}
      >
        {children}
      </AbsoluteFill>
    );
  }

  let clipPath: string | undefined;
  let transform: string | undefined;
  let opacity = 1;
  switch (shape) {
    case "circle_reveal":
      clipPath = `circle(${(105 * t).toFixed(2)}% at 50% 50%)`;
      break;
    case "iris":
      clipPath = `circle(${(100 * t).toFixed(2)}% at 50% 48%)`;
      transform = `scale(${(1.04 - 0.04 * t).toFixed(3)})`;
      break;
    case "diagonal_wipe":
      clipPath = `polygon(0 0,${(120 * t).toFixed(2)}% 0,${(120 * t - 20).toFixed(2)}% 100%,0 100%)`;
      break;
    case "wipe_right":
      clipPath = `inset(0 ${((1 - t) * 100).toFixed(2)}% 0 0)`;
      break;
    case "shutter": {
      const half = ((1 - t) * 50).toFixed(2);
      clipPath = `inset(${half}% 0 ${half}% 0)`;
      break;
    }
    case "slide_left":
      transform = `translate3d(${((1 - t) * 100).toFixed(2)}%, 0, 0)`;
      break;
    case "slide_up":
      transform = `translate3d(0, ${((1 - t) * 100).toFixed(2)}%, 0)`;
      break;
    case "zoom_through":
      transform = `scale(${(0.92 + 0.08 * t).toFixed(3)})`;
      opacity = Math.min(1, t * 1.4);
      break;
    case "morph":
      transform = `scale(${(0.96 + 0.04 * t).toFixed(3)})`;
      opacity = t;
      break;
    default:
      clipPath = `circle(${(100 * t).toFixed(2)}% at 50% 50%)`;
      break;
  }
  return (
    <AbsoluteFill style={{ clipPath, transform, opacity }}>
      {children}
    </AbsoluteFill>
  );
};

const pickCameraMode = (scene: SceneProps, idx: number): CameraTransitionMode => {
  if (idx === 0) return "dolly";
  const kind = scene.visual?.kind;
  if (kind === "terminal" || kind === "code") return "zoom";
  if (kind === "architecture" || kind === "process") {
    return idx % 2 === 0 ? "dolly" : "orbit";
  }
  if (kind === "metric" || kind === "comparison" || kind === "history") {
    return "whip";
  }
  const cycle: CameraTransitionMode[] = ["dolly", "whip", "zoom", "orbit"];
  return cycle[idx % cycle.length];
};

const Shot = ({
  s,
  shot,
  theme,
  sceneIndex,
  brand,
}: {
  theme?: LongformProps["themePreset"];
  s: SceneProps;
  shot: NonNullable<LongformProps["motion"]>[number];
  sceneIndex: number;
  brand?: string;
}) => {
  const brandLabel = (brand || "FetchUp").trim() || "FetchUp";
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { i, t } = phase(s, f);
  const safeSpan = Math.max(1, s.durationInFrames - s.transitionOutFrames);
  const u = Math.min(1, Math.max(0, f / safeSpan));
  const headEnter = spring({
    frame: Math.max(0, f),
    fps,
    config: { damping: 19, stiffness: 170, mass: 0.85 },
  });
  const dividerDraw = Math.min(1, Math.max(0, headEnter));

  if (s.visual) {
    const v = s.visual;
    const c = resolveTheme(theme, s);
    checkTextContrast(c);
    const wide = v.layout === "full";
    const dark = c.surface === "obsidian";
    const horizontal =
      wide &&
      ["architecture", "process", "history", "metric", "comparison"].includes(
        v.kind,
      );
    const code = ["terminal", "code"].includes(v.kind);
    const rowCount = Math.max(1, v.rows.length);
    const width = horizontal ? 1700 / rowCount : wide ? 960 : 984;
    const heading = wide
      ? Math.min(76, 2600 / Math.max(1, v.concept.length))
      : Math.min(60, 1450 / Math.max(1, v.concept.length));
    const cardBg = dark ? "#102036" : "#FFFFFF";
    const cardInk = readableInk(c.ink, cardBg);
    const cardAccent = contrastRatio(c.accent, cardBg) >= 4.5 ? c.accent : readableInk(c.accent, cardBg);
    const titleText =
      /^[a-z0-9]+(?:_[a-z0-9]+)+$/.test(String(v.concept || "").trim())
        ? s.headline
        : v.concept;
    const titleSize = Math.min(
      heading,
      wide ? 68 : 52,
      Math.max(28, (wide ? 1680 : 640) / Math.max(8, String(titleText || "").length) * 1.55),
    );
    const cardShadow = dark
      ? "0 18px 34px -16px rgba(0, 0, 0, 0.65), 0 4px 10px -2px rgba(0, 0, 0, 0.35)"
      : "0 18px 34px -16px rgba(15, 23, 42, 0.22), 0 4px 10px -2px rgba(15, 23, 42, 0.08)";
    const panelShadow = dark
      ? "0 22px 40px -18px rgba(0, 0, 0, 0.72), 0 6px 14px -4px rgba(0, 0, 0, 0.42)"
      : "0 22px 40px -18px rgba(15, 23, 42, 0.18), 0 6px 14px -4px rgba(15, 23, 42, 0.07)";
    const headY = interpolate(headEnter, [0, 1], [20, 0]);
    const headOpacity = Math.min(1, Math.max(0, headEnter * 1.35));
    const diagramBox = horizontal
      ? { left: 110, top: 632, width: 1700, height: 212 }
      : wide
        ? { left: 1110, top: 300, width: 700, height: 492 }
        : { left: 110, top: 472, width: 660, height: 332 };
    const diagramEnter = spring({
      frame: Math.max(0, f - 4),
      fps,
      config: { damping: 20, stiffness: 135, mass: 0.9 },
    });

    return (
      <AbsoluteFill
        style={{ background: c.background, color: c.ink, fontFamily: c.font }}
      >
        <CameraRig25D
          sceneStartFrame={s.startFrame}
          durationInFrames={s.durationInFrames}
          microBeats={s.micro_beats}
          sceneIndex={sceneIndex}
          transitionMode={pickCameraMode(s, sceneIndex)}
          maxRotateDeg={1.8}
          driftPx={10}
          dollyScale={0.024}
          preserveTopEdge
        >
          {/* Editorial eyebrow + micro-motion accent bar */}
          <Plane25D depth={14}>
            <div
              style={{
                position: "absolute",
                left: 110,
                top: 84,
                display: "inline-flex",
                alignItems: "center",
                gap: 14,
                fontSize: 26,
                fontWeight: 700,
                letterSpacing: "0.04em",
                color: c.accent,
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  width: 34,
                  height: 6,
                  borderRadius: 999,
                  background: c.accent,
                  transform: `scaleX(${dividerDraw.toFixed(3)})`,
                  transformOrigin: "left center",
                }}
              />
              <span>
                {brandLabel}　/　{v.kind.toUpperCase()}　/　{v.basis.toUpperCase()}
              </span>
            </div>
            {/* Section divider rule */}
            <div
              style={{
                position: "absolute",
                left: 110,
                top: 132,
                width: wide ? 1700 : 660,
                height: 2,
                background: c.border,
                transform: `scaleX(${dividerDraw.toFixed(3)})`,
                transformOrigin: "left center",
                opacity: 0.65,
              }}
            />
          </Plane25D>

          {/* Kinetic headline reveal */}
          <Plane25D depth={22}>
            <div
              style={{
                position: "absolute",
                left: 110,
                top: wide ? 156 : 172,
                width: wide ? 1700 : 660,
                fontWeight: 800,
                fontSize: titleSize,
                lineHeight: 1.08,
                letterSpacing: "-0.02em",
                overflowWrap: "break-word",
                overflow: "hidden",
                display: "-webkit-box",
                WebkitLineClamp: 2,
                WebkitBoxOrient: "vertical",
                maxHeight: titleSize * 2.3,
                color: readableInk(c.ink, c.background),
                opacity: headOpacity,
                transform: `translate3d(0px, ${headY.toFixed(2)}px, 0px)`,
              }}
            >
              {titleText}
            </div>
          </Plane25D>

          {/* Layered 2.5D row cards strictly clear of bottom KaraokeCaptions safe zone */}
          {v.rows.map(({ label, detail }, j) => {
            const beatCount = Math.max(1, s.micro_beats.length);
            const reveal = Math.min(
              1,
              Math.max(
                0.08,
                ((i + t) / beatCount) * rowCount - j,
              ),
            );
            const activeRow = Math.min(
              rowCount - 1,
              Math.floor(((i + Math.min(0.999, t)) * rowCount) / beatCount),
            );
            const beatFill = j === activeRow ? Math.max(0.08, t) : reveal;
            const x = horizontal ? 110 + width * j : wide ? 110 : 826;
            const y = horizontal
              ? 318
              : wide
                ? 300 + j * 126
                : 186 + j * 156;
            const cardH = horizontal ? 274 : wide ? 114 : 138;
            const cardW = horizontal ? width - 48 : width;
            const size = Math.min(
              horizontal ? 40 : wide ? 34 : 38,
              Math.max(
                horizontal ? 22 : 20,
                ((cardW - 48) * 1.58) / Math.max(12, detail.length),
              ),
            );
            const floatY = Math.sin(u * Math.PI + j * 0.9) * 3;
            const enterLift = (1 - reveal) * 28 + floatY;

            return (
              <Plane25D key={j} depth={8 + j * 4}>
                <div
                  style={{
                    position: "absolute",
                    left: x,
                    top: y,
                    width: cardW,
                    height: cardH,
                    background: cardBg,
                    border: `1.5px solid ${c.border}`,
                    borderRadius: 20,
                    padding: horizontal ? "22px 24px" : "14px 22px",
                    boxSizing: "border-box",
                    boxShadow: cardShadow,
                    opacity: Math.min(1, Math.max(0.92, reveal * 4.5)),
                    transform: `translate3d(0px, ${enterLift.toFixed(2)}px, 0px)`,
                  }}
                >
                  <div
                    style={{
                      position: "absolute",
                      top: 0,
                      left: 18,
                      right: 18,
                      height: 5,
                      borderRadius: "0 0 6px 6px",
                      background: c.accent,
                      transform: `scaleX(${beatFill.toFixed(3)})`,
                      transformOrigin: "left center",
                    }}
                  />
                  <div
                    style={{
                      position: "absolute",
                      left: 18,
                      right: 18,
                      bottom: 10,
                      height: 8,
                      borderRadius: 999,
                      background: c.border,
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${Math.round(beatFill * 100)}%`,
                        height: "100%",
                        background: cardAccent,
                      }}
                    />
                  </div>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      fontSize: Math.min(
                        horizontal ? 28 : 25,
                        ((cardW - 72) * 1.45) / Math.max(1, label.length),
                      ),
                      color: cardAccent,
                      fontWeight: 700,
                      letterSpacing: "0.02em",
                      paddingTop: horizontal ? 8 : 2,
                    }}
                  >
                    <span
                      style={{
                        display: "inline-block",
                        width: 8,
                        height: 8,
                        borderRadius: 999,
                        background: c.accent,
                      }}
                    />
                    <span
                      style={{
                        overflow: "hidden",
                        display: "-webkit-box",
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: "vertical",
                        whiteSpace: "normal",
                        overflowWrap: "break-word",
                        maxWidth: cardW - 72,
                      }}
                    >
                      {label}
                    </span>
                  </div>
                  <div
                    style={{
                      marginTop: horizontal ? 22 : 6,
                      fontFamily: code ? c.mono : c.font,
                      fontSize:
                        v.kind === "metric"
                          ? Math.min(
                              70,
                              ((cardW - 50) * 1.45) / Math.max(1, detail.length),
                            )
                          : size,
                      fontWeight: 700,
                      lineHeight: 1.14,
                      color: cardInk,
                      whiteSpace: code ? "pre-wrap" : "normal",
                      overflowWrap: code ? "anywhere" : "break-word",
                      overflow: "hidden",
                      display: "-webkit-box",
                      WebkitLineClamp: 2,
                      WebkitBoxOrient: "vertical",
                      maxHeight: horizontal ? 92 : 64,
                    }}
                  >
                    {detail}
                  </div>
                  {horizontal &&
                    j < rowCount - 1 &&
                    ["architecture", "process", "history"].includes(v.kind) && (
                      <span
                        style={{
                          position: "absolute",
                          top: cardH / 2 - 24,
                          right: -40,
                          width: 32,
                          textAlign: "center",
                          fontSize: 34,
                          fontWeight: 800,
                          color: c.accent,
                          pointerEvents: "none",
                        }}
                      >
                        →
                      </span>
                    )}
                </div>
              </Plane25D>
            );
          })}

          {/* Horizontal band divider above the animated isometric SVG strip */}
          {horizontal && (
            <div
              style={{
                position: "absolute",
                left: 110,
                top: 612,
                width: 1700,
                height: 2,
                background: c.border,
                opacity: 0.55,
                transform: `scaleX(${Math.min(1, diagramEnter).toFixed(3)})`,
                transformOrigin: "left center",
              }}
            />
          )}

          {/* Grounded animated isometric tech diagram panel */}
          <Plane25D depth={16}>
            <div
              style={{
                position: "absolute",
                left: diagramBox.left,
                top: diagramBox.top,
                width: diagramBox.width,
                height: diagramBox.height,
                borderRadius: 24,
                background: cardBg,
                border: `1.5px solid ${c.border}`,
                boxShadow: panelShadow,
                padding: horizontal ? "10px 26px" : "20px 22px",
                boxSizing: "border-box",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                opacity: Math.min(1, Math.max(0, diagramEnter * 1.4)),
                transform: `translate3d(0px, ${((1 - diagramEnter) * 20).toFixed(2)}px, 0px)`,
              }}
            >
              <IsometricTechDiagram
                kind={v.kind}
                headline={
                  String(v.concept || "").trim() === s.archetype ||
                  /^[a-z0-9]+(?:_[a-z0-9]+){2,}$/.test(
                    String(v.concept || "").trim(),
                  )
                    ? s.headline
                    : v.concept
                }
                rows={v.rows}
                palette={c}
                durationInFrames={s.durationInFrames}
              />
            </div>
          </Plane25D>
        </CameraRig25D>
      </AbsoluteFill>
    );
  }

  if (!s.surface) {
    return (
      <CameraRig25D
        sceneStartFrame={s.startFrame}
        durationInFrames={s.durationInFrames}
        microBeats={s.micro_beats}
        sceneIndex={sceneIndex}
        transitionMode="dolly"
        maxRotateDeg={1.1}
        driftPx={6}
        dollyScale={0.014}
        preserveTopEdge
      >
        <AbsoluteFill
          dangerouslySetInnerHTML={{ __html: paint(shot, u, true) }}
        />
      </CameraRig25D>
    );
  }

  const dark = s.surface === "obsidian";
  const resolved = resolveTheme(theme, s);
  const color = theme ? resolved.accent : dark ? "#89E4FC" : "#233D92";
  const ink = dark ? "#F8FAFC" : "#10213B";
  const dividerColor = dark
    ? "rgba(248, 250, 252, 0.16)"
    : "rgba(16, 33, 59, 0.14)";
  const svg = paint(
    { ...shot, transition: "cut" },
    s.repair ? (i + t) / Math.max(1, s.micro_beats.length) : u,
    true,
  );
  const headY = interpolate(headEnter, [0, 1], [18, 0]);

  return (
    <CameraRig25D
      sceneStartFrame={s.startFrame}
      durationInFrames={s.durationInFrames}
      microBeats={s.micro_beats}
      sceneIndex={sceneIndex}
      transitionMode={pickCameraMode(s, sceneIndex)}
      maxRotateDeg={1.6}
      driftPx={8}
      dollyScale={0.018}
      preserveTopEdge
    >
      <AbsoluteFill>
        <AbsoluteFill
          style={{ clipPath: "inset(0 0 0 47%)" }}
          dangerouslySetInnerHTML={{ __html: svg }}
        />
        {/* Vertical editorial column divider between headline and vector stage */}
        <div
          style={{
            position: "absolute",
            left: 886,
            top: 96,
            bottom: 188,
            width: 2,
            background: dividerColor,
            transform: `scaleY(${dividerDraw.toFixed(3)})`,
            transformOrigin: "top center",
          }}
        />
        <Plane25D depth={14}>
          <div
            style={{
              position: "absolute",
              left: 94,
              top: 108,
              display: "inline-flex",
              alignItems: "center",
              gap: 14,
              color,
              font: "700 40px Arial",
            }}
          >
            <span
              style={{
                display: "inline-block",
                width: 10,
                height: 36,
                borderRadius: 999,
                background: color,
                transform: `scaleY(${dividerDraw.toFixed(3)})`,
              }}
            />
            <span>{brandLabel}</span>
          </div>
          <div
            style={{
              position: "absolute",
              left: 94,
              top: 170,
              width: 720,
              height: 3,
              background: color,
              opacity: 0.45,
              transform: `scaleX(${dividerDraw.toFixed(3)})`,
              transformOrigin: "left center",
            }}
          />
        </Plane25D>
        <Plane25D depth={20}>
          <div
            style={{
              position: "absolute",
              left: 94,
              top: 224,
              width: 744,
              color: ink,
              font:
                "800 " +
                (shot.headline.length > 29 ? 72 : 86) +
                "px/1.05 Arial",
              letterSpacing: "-0.02em",
              overflowWrap: "break-word",
              opacity: Math.min(1, headEnter * 1.4),
              transform: `translate3d(0px, ${headY.toFixed(2)}px, 0px)`,
            }}
          >
            {shot.headline}
          </div>
        </Plane25D>
        {s.focusWords?.map((word, j) => {
          const progress = j < i ? 1 : j === i ? t : 0;
          if (!word || j > i) return null;
          return (
            <div
              key={j}
              style={{
                position: "absolute",
                left: 94,
                top: 562 + j * 68,
                maxWidth: 740,
                whiteSpace: "normal",
                overflow: "hidden",
                overflowWrap: "break-word",
                fontFamily: "Arial, sans-serif",
                color,
                fontSize: Math.min(40, 1080 / Math.max(1, word.length)),
                fontWeight: 700,
                opacity: j === i ? 0.45 + 0.55 * progress : 0.78,
                transform: `translate3d(${((1 - progress) * 28).toFixed(2)}px, 0px, 0px)`,
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  width: 9,
                  height: 32,
                  borderRadius: 4,
                  background: color,
                  marginRight: 18,
                  transform: `scaleY(${progress.toFixed(3)})`,
                }}
              />
              {word}
            </div>
          );
        })}
      </AbsoluteFill>
    </CameraRig25D>
  );
};

export const InsiderForceLongform: React.FC<LongformProps> = (props) => {
  if (!props.motion?.length && props.illustrations?.length)
    return <IllustratedStory {...props} />;
  const scenes = props.scenes ?? [];
  const slideFromRight = slide({ direction: "from-right" });
  const wipeFromLeft = wipe({ direction: "from-left" });
  const fullCanvasRatio =
    props.full_canvas_ratio ?? computeFullCanvasRatio(scenes, props.motion);

  let prevTransitionShape: TransitionShape | null = null;

  return (
    <AbsoluteFill
      style={{ opacity: 1 }}
      data-full-canvas-ratio={fullCanvasRatio.toFixed(2)}
    >
      {/* Visual Stage Layer */}
      <TransitionSeries>
        {scenes.map((source, idx) => {
          const scene =
            props.themePreset || source.contrastInvert !== undefined
              ? {
                  ...source,
                  surface: resolveTheme(props.themePreset, source).surface,
                }
              : source;
          const outFrames = Math.max(0, scene.transitionOutFrames ?? 0);
          const hasNext = idx < scenes.length - 1 && outFrames > 0;
          const shot = props.motion?.[idx];
          const chosenShape: TransitionShape =
            scene.transition && scene.transition !== prevTransitionShape
              ? scene.transition
              : TRANSITION_CYCLE.find(
                  (cand, cIdx) =>
                    cIdx >= idx % TRANSITION_CYCLE.length &&
                    cand !== prevTransitionShape,
                ) ?? TRANSITION_CYCLE[idx % TRANSITION_CYCLE.length];
          prevTransitionShape = chosenShape;
          const presentation =
            props.animation_style === "3d_cinematic"
              ? { component: CinematicCrossfade, props: {} }
              : scene.transition
                ? { component: Reveal, props: { shape: chosenShape } }
                : chosenShape === "slide_left"
                  ? slideFromRight
                  : chosenShape === "wipe_right"
                    ? wipeFromLeft
                    : { component: Reveal, props: { shape: chosenShape } };
          const semanticVisual = Boolean(scene.visual) && scene.visual?.layout !== "native";
          const useNativeScene =
            !semanticVisual &&
            hasValidatedNativePayload(scene) &&
            !(scene.visual?.layout === "full" && scene.archetype === "story_metaphor_stage" && !scene.svg_markup);

          return (
            <React.Fragment
              key={`${scene.scene_index ?? idx}-${scene.archetype}`}
            >
              <TransitionSeries.Sequence
                durationInFrames={scene.durationInFrames}
              >
                {props.animation_style === "3d_cinematic" && scene.cinematic ? (
                  <CinematicStage
                    spec={scene.cinematic}
                    palette={props.cinematic_palette}
                    durationInFrames={scene.durationInFrames}
                    transitionOutFrames={scene.transitionOutFrames ?? 0}
                  />
                ) : (
                <PaperCanvas
                  surface={scene.surface}
                  background={
                    props.themePreset
                      ? resolveTheme(props.themePreset, scene).background
                      : undefined
                  }
                >
                  {scene.blenderClip ? (
                    <BlenderHybridScene scene={scene} theme={props.themePreset} />
                  ) : !semanticVisual && Object.hasOwn(library, scene.archetype) ? (
                    <CameraRig25D
                      sceneStartFrame={scene.startFrame}
                      durationInFrames={scene.durationInFrames}
                      microBeats={scene.micro_beats}
                      sceneIndex={idx}
                      transitionMode={pickCameraMode(scene, idx)}
                      maxRotateDeg={1.5}
                      driftPx={8}
                      dollyScale={0.02}
                      preserveTopEdge
                    >
                      <Pro s={scene} theme={props.themePreset} />
                    </CameraRig25D>
                  ) : geometric(scene) ? (
                    <CameraRig25D
                      sceneStartFrame={scene.startFrame}
                      durationInFrames={scene.durationInFrames}
                      microBeats={scene.micro_beats}
                      sceneIndex={idx}
                      transitionMode={pickCameraMode(scene, idx)}
                      maxRotateDeg={1.5}
                      driftPx={8}
                      dollyScale={0.02}
                      preserveTopEdge
                    >
                      <Geometry scene={scene} theme={props.themePreset} />
                    </CameraRig25D>
                  ) : useNativeScene ? (
                    <CameraRig25D
                      sceneStartFrame={scene.startFrame}
                      durationInFrames={scene.durationInFrames}
                      microBeats={scene.micro_beats}
                      sceneIndex={idx}
                      transitionMode={pickCameraMode(scene, idx)}
                      maxRotateDeg={1.4}
                      driftPx={6}
                      dollyScale={0.016}
                    >
                      <CameraRig
                        sceneStartFrame={scene.startFrame}
                        microBeats={scene.micro_beats}
                      >
                        {scene.surface === "obsidian" ? (
                          <AbsoluteFill
                            style={{
                              background: "#F7F5F0",
                              borderRadius: 28,
                              boxShadow:
                                "0 28px 60px -20px rgba(0, 0, 0, 0.55), 0 8px 20px -6px rgba(0, 0, 0, 0.3)",
                              transform: "scale(.91)",
                            }}
                          >
                            <SceneRouter scene={scene} />
                          </AbsoluteFill>
                        ) : (
                          <SceneRouter scene={scene} />
                        )}
                      </CameraRig>
                    </CameraRig25D>
                  ) : shot ? (
                    <Shot
                      s={scene}
                      shot={shot}
                      theme={props.themePreset}
                      sceneIndex={idx}
                      brand={props.brand}
                    />
                  ) : (
                    <CameraRig25D
                      sceneStartFrame={scene.startFrame}
                      durationInFrames={scene.durationInFrames}
                      microBeats={scene.micro_beats}
                      sceneIndex={idx}
                      transitionMode={pickCameraMode(scene, idx)}
                      maxRotateDeg={1.4}
                      driftPx={6}
                      dollyScale={0.016}
                    >
                      <CameraRig
                        sceneStartFrame={scene.startFrame}
                        microBeats={scene.micro_beats}
                      >
                        {scene.surface === "obsidian" ? (
                          <AbsoluteFill
                            style={{
                              background: "#F7F5F0",
                              borderRadius: 28,
                              boxShadow:
                                "0 28px 60px -20px rgba(0, 0, 0, 0.55), 0 8px 20px -6px rgba(0, 0, 0, 0.3)",
                              transform: "scale(.91)",
                            }}
                          >
                            <SceneRouter scene={scene} />
                          </AbsoluteFill>
                        ) : (
                          <SceneRouter scene={scene} />
                        )}
                      </CameraRig>
                    </CameraRig25D>
                  )}
                </PaperCanvas>
                )}
              </TransitionSeries.Sequence>

              {hasNext && (
                <TransitionSeries.Transition
                  presentation={presentation as any}
                  timing={
                    scene.transition
                      ? linearTiming({ durationInFrames: outFrames })
                      : springTiming({
                          config: { damping: 200 },
                          durationInFrames: outFrames,
                        })
                  }
                />
              )}
            </React.Fragment>
          );
        })}
      </TransitionSeries>

      {/* Static HUD Overlay Layer OUTSIDE CameraRig (zero caption clipping) */}
      <ActStinger scenes={scenes} durationInFrames={props.durationInFrames} actsMeta={props.acts_meta} />
      <KaraokeCaptions captionGroups={props.caption_groups ?? []} />
    </AbsoluteFill>
  );
};
