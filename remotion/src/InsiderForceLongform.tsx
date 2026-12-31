import { Pro, library } from "./scenes/Pro";
import { resolveTheme, checkTextContrast } from "./theme";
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

type Shape = { shape: "circle_reveal" | "diagonal_wipe" };
const Reveal = ({
  children,
  presentationDirection,
  presentationProgress: t,
  passedProps: { shape },
}: TransitionPresentationComponentProps<Shape>) => {
  const clip =
    shape === "circle_reveal"
      ? `circle(${100 * t}% at 50% 50%)`
      : `polygon(0 0,${120 * t}% 0,${120 * t - 20}% 100%,0 100%)`;
  return (
    <AbsoluteFill
      style={{ clipPath: presentationDirection === "entering" ? clip : "none" }}
    >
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
}: {
  theme?: LongformProps["themePreset"];
  s: SceneProps;
  shot: NonNullable<LongformProps["motion"]>[number];
  sceneIndex: number;
}) => {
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
        {/* Top y=0 progress bar lives outside CameraRig25D so it never clips */}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            right: 0,
            height: 5,
            background: dark
              ? "rgba(248, 250, 252, 0.12)"
              : "rgba(15, 23, 42, 0.08)",
            zIndex: 5,
          }}
        >
          <div
            style={{
              height: "100%",
              width: `${Math.min(100, Math.max(1, u * 100)).toFixed(2)}%`,
              background: c.accent,
              opacity: 0.92,
            }}
          />
        </div>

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
                FetchUp　/　{v.kind.toUpperCase()}　/　{v.basis.toUpperCase()}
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
                fontSize: heading,
                lineHeight: 1.07,
                letterSpacing: "-0.02em",
                overflowWrap: "break-word",
                opacity: headOpacity,
                transform: `translate3d(0px, ${headY.toFixed(2)}px, 0px)`,
              }}
            >
              {/^[a-z0-9]+(?:_[a-z0-9]+)+$/.test(String(v.concept || "").trim())
                ? s.headline
                : v.concept}
            </div>
          </Plane25D>

          {/* Layered 2.5D row cards strictly clear of bottom KaraokeCaptions safe zone */}
          {v.rows.map(({ label, detail }, j) => {
            const reveal = Math.min(
              1,
              Math.max(
                0.08,
                ((i + t) / Math.max(1, s.micro_beats.length)) * rowCount - j,
              ),
            );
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
                    opacity: Math.min(1, reveal * 4.5),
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
                      transform: `scaleX(${reveal.toFixed(3)})`,
                      transformOrigin: "left center",
                    }}
                  />
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      fontSize: horizontal
                        ? Math.min(28, ((cardW - 60) * 1.35) / Math.max(1, label.length))
                        : 25,
                      color: c.accent,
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
                    <span>{label}</span>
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
                      whiteSpace: code ? "pre-wrap" : "normal",
                      overflowWrap: code ? "anywhere" : "break-word",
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
            <span>FetchUp</span>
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
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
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

  return (
    <AbsoluteFill style={{ opacity: 1 }}>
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
          const presentation = scene.transition
            ? { component: Reveal, props: { shape: scene.transition } }
            : idx % 2 === 0
              ? slideFromRight
              : wipeFromLeft;

          return (
            <React.Fragment
              key={`${scene.scene_index ?? idx}-${scene.archetype}`}
            >
              <TransitionSeries.Sequence
                durationInFrames={scene.durationInFrames}
              >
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
                  ) : Object.hasOwn(library, scene.archetype) ? (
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
                  ) : shot ? (
                    <Shot
                      s={scene}
                      shot={shot}
                      theme={props.themePreset}
                      sceneIndex={idx}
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
      <ActStinger scenes={scenes} durationInFrames={props.durationInFrames} />
      <KaraokeCaptions captionGroups={props.caption_groups ?? []} />
    </AbsoluteFill>
  );
};
