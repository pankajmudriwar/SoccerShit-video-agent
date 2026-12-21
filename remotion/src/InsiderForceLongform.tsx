import { IllustratedStory } from "./IllustratedStory";
import React from "react";
import { paint } from "./fetchup.js";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { TransitionSeries, springTiming } from "@remotion/transitions";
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

const FetchUpStage:React.FC<LongformProps>=({motion=[],fps,caption_groups})=>{
  const time=useCurrentFrame()/fps;
  const shot=motion.reduce((current,row)=>row.start<=time?row:current,motion[0]);
  return <AbsoluteFill>
    <AbsoluteFill dangerouslySetInnerHTML={{__html:paint(shot,(time-shot.start)/shot.duration,true)}}/>
    <KaraokeCaptions captionGroups={caption_groups??[]}/>
  </AbsoluteFill>;
};

export const InsiderForceLongform: React.FC<LongformProps> = (props) => {
  if (props.motion?.length)return <FetchUpStage {...props}/>;
  if (props.illustrations?.length) return <IllustratedStory {...props} />;
  const scenes = props.scenes ?? [];
  const slideFromRight = slide({ direction: "from-right" });
  const wipeFromLeft = wipe({ direction: "from-left" });

  return (
    <AbsoluteFill style={{ opacity: 1 }}>
      {/* Visual Stage Layer */}
      <TransitionSeries>
        {scenes.map((scene, idx) => {
          const outFrames = Math.max(0, scene.transitionOutFrames ?? 0);
          const hasNext = idx < scenes.length - 1 && outFrames > 0;
          const presentation = idx % 2 === 0 ? slideFromRight : wipeFromLeft;

          return (
            <React.Fragment key={`${scene.scene_index ?? idx}-${scene.archetype}`}>
              <TransitionSeries.Sequence durationInFrames={scene.durationInFrames}>
                <PaperCanvas>
                  <CameraRig
                    sceneStartFrame={scene.startFrame}
                    microBeats={scene.micro_beats}
                  >
                    <SceneRouter scene={scene} />
                  </CameraRig>
                </PaperCanvas>
              </TransitionSeries.Sequence>

              {hasNext && (
                <TransitionSeries.Transition
                  presentation={presentation as any}
                  timing={springTiming({
                    config: { damping: 200 },
                    durationInFrames: outFrames,
                  })}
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
