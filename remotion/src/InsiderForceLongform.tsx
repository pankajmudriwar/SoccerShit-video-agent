import {Pro,library} from "./scenes/Pro";
import {resolveTheme} from "./theme";
import { IllustratedStory } from "./IllustratedStory";
import React from "react";
import { paint } from "./fetchup.js";
import { AbsoluteFill, useCurrentFrame } from "remotion";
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
import { KaraokeCaptions } from "./components/KaraokeCaptions";
import { ActStinger } from "./components/ActStinger";
import { EditorialHookScene } from "./scenes/EditorialHookScene";
import { MechanismFlowScene } from "./scenes/MechanismFlowScene";
import { ClashScorecardScene } from "./scenes/ClashScorecardScene";
import { PressEvidenceScene } from "./scenes/PressEvidenceScene";
import { EconomicsChartScene } from "./scenes/EconomicsChartScene";
import { TimelineEscalationScene } from "./scenes/TimelineEscalationScene";
import { StoryMetaphorScene } from "./scenes/StoryMetaphorScene";

const SceneRouter: React.FC<{ scene: SceneProps }> = ({ scene }) => {
  switch (scene.archetype) {
    case "editorial_headline_hook":
      return <EditorialHookScene scene={scene} />;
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

import { Geometry, geometric, phase } from "./scenes/Geometry";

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

const Shot = ({
  s,
  shot,theme,
}: {
  theme?: LongformProps["themePreset"];
  s: SceneProps;
  shot: NonNullable<LongformProps["motion"]>[number];
}) => {
  const f = useCurrentFrame();
  const { i, t } = phase(s, f);
  const u = Math.min(1, f / (s.durationInFrames - s.transitionOutFrames));
  if (!s.surface)
    return (
      <AbsoluteFill
        dangerouslySetInnerHTML={{ __html: paint(shot, u, true) }}
      />
    );

  const dark = s.surface === "obsidian";
  const color = theme?resolveTheme(theme,s).accent:dark ? "#89E4FC" : "#233D92";
  const ink = dark ? "#F8FAFC" : "#10213B";
  const svg = paint(
    { ...shot, transition: "cut" },
    s.repair ? (i + t) / s.micro_beats.length : u,
    true,
  );
  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{ clipPath: "inset(0 0 0 47%)" }}
        dangerouslySetInnerHTML={{ __html: svg }}
      />
      <div
        style={{
          position: "absolute",
          left: 94,
          top: 114,
          color,
          font: "700 42px Arial",
        }}
      >
        FetchUp
      </div>
      <div
        style={{
          position: "absolute",
          left: 94,
          top: 228,
          width: 750,
          color: ink,
          font:
            "800 " + (shot.headline.length > 29 ? 74 : 88) + "px/1.04 Arial",
          overflowWrap: "anywhere",
        }}
      >
        {shot.headline}
      </div>
      {s.focusWords?.map((word, j) => {
        const progress = j < i ? 1 : j === i ? t : 0;
        if (!word || j > i) return null;
        return (
          <div
            key={j}
            style={{
              position: "absolute",
              left: 94,
              top: 570 + j * 72,
              fontFamily: "Arial, sans-serif",
              color,
              fontSize: Math.min(42, 1090 / word.length),
              fontWeight: 700,
              opacity: j === i ? 0.45 + 0.55 * progress : 0.72,
              transform: `translateX(${(1 - progress) * 32}px)`,
            }}
          >
            <span
              style={{
                display: "inline-block",
                width: 9,
                height: 34,
                background: color,
                marginRight: 20,
                transform: `scaleY(${progress})`,
              }}
            />
            {word}
          </div>
        );
      })}
    </AbsoluteFill>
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
          const scene=props.themePreset||source.contrastInvert!==undefined?{...source,surface:resolveTheme(props.themePreset,source).surface}:source;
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
                <PaperCanvas surface={scene.surface} background={props.themePreset?resolveTheme(props.themePreset,scene).background:undefined}>
                  {Object.hasOwn(library,scene.archetype)?<Pro s={scene} theme={props.themePreset}/>:geometric(scene) ? (
                    <Geometry scene={scene} theme={props.themePreset}/>
                  ) : shot ? (
                    <Shot s={scene} shot={shot} theme={props.themePreset}/>
                  ) : (
                    <CameraRig
                      sceneStartFrame={scene.startFrame}
                      microBeats={scene.micro_beats}
                    >
                      {scene.surface === "obsidian" ? (
                        <AbsoluteFill
                          style={{
                            background: "#F7F5F0",
                            borderRadius: 28,
                            transform: "scale(.91)",
                          }}
                        >
                          <SceneRouter scene={scene} />
                        </AbsoluteFill>
                      ) : (
                        <SceneRouter scene={scene} />
                      )}
                    </CameraRig>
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
