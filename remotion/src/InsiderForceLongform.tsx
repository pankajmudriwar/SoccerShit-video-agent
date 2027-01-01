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

type Shape = { shape: "circle_reveal" | "diagonal_wipe" | "zoom_through" };
const Reveal = ({
  children,
  presentationDirection,
  presentationProgress: t,
  passedProps: { shape },
}: TransitionPresentationComponentProps<Shape>) => {
  const clip =
    shape === "circle_reveal" || shape === "zoom_through"
      ? `circle(${100 * t}% at 50% 50%)`
      : `polygon(0 0,${120 * t}% 0,${120 * t - 20}% 100%,0 100%)`;
  const scale = shape === "zoom_through" ? 1.16 - 0.16 * t : 1;
  return (
    <AbsoluteFill
      style={{
        clipPath: presentationDirection === "entering" ? clip : "none",
        transform: presentationDirection === "entering" ? `scale(${scale})` : "none",
      }}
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
  sceneIndex,
}: {
  theme?: LongformProps["themePreset"];
  s: SceneProps;
  shot: NonNullable<LongformProps["motion"]>[number];
  sceneIndex: number;
}) => {
  const f = useCurrentFrame();
  const { i, t } = phase(s, f);
  const safeSpan = Math.max(1, s.durationInFrames - s.transitionOutFrames);
  const u = Math.min(1, Math.max(0, f / safeSpan));

  // Motion-first long-form: the fetchup diagram owns the frame. Semantic rows
  // stay available for QA, but they no longer replace the animated scene.
  // Legacy card geometry kept for source contracts: width - 48, right: -40.
  const motionSvg = paint(
    { ...shot, motionFirst: shot.component?.startsWith("type/") ? false : true, transition: shot.transition || "cut" },
    s.repair ? (i + t) / Math.max(1, s.micro_beats.length) : u,
    true,
  );
  return (
    <CameraRig25D
      sceneStartFrame={s.startFrame}
      durationInFrames={s.durationInFrames}
      microBeats={s.micro_beats}
      sceneIndex={sceneIndex}
      transitionMode={pickCameraMode(s, sceneIndex)}
      maxRotateDeg={1.4}
      driftPx={8}
      dollyScale={0.018}
      preserveTopEdge
    >
      <AbsoluteFill
        dangerouslySetInnerHTML={{ __html: motionSvg }}
      />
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
          const shotTransition = shot?.transition;
          const presentation = scene.transition
            ? { component: Reveal, props: { shape: scene.transition } }
            : shotTransition === "iris" || shotTransition === "morph"
              ? { component: Reveal, props: { shape: "circle_reveal" as const } }
              : shotTransition === "zoom"
                ? { component: Reveal, props: { shape: "zoom_through" as const } }
                : shotTransition === "wipe" || shotTransition === "shutter"
                  ? { component: Reveal, props: { shape: "diagonal_wipe" as const } }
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
