import {Pro,library} from "./scenes/Pro";
import {resolveTheme,checkTextContrast} from "./theme";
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
import { IllustratedScene } from "./scenes/IllustratedScene";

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
  if (s.visual) {
    const v=s.visual,c=resolveTheme(theme,s),wide=v.layout==="full";
    checkTextContrast(c);
    if (v.graphicLayout && v.graphic) {
      return <IllustratedScene scene={s} theme={theme}/>;
    }
    if (v.statementLayout && v.statement) {
      const size=Math.max(42, Math.min(84, v.statementSize || 64));
      const words=v.statement.split(/\s+/).filter(Boolean);
      const beatCount=Math.max(1, s.micro_beats.length);
      const phrases=(v.statementPhrases && v.statementPhrases.length===beatCount)
        ? v.statementPhrases
        : Array.from({length:beatCount}, (_,j)=>{
            const start=Math.floor(j*words.length/beatCount);
            const end=Math.floor((j+1)*words.length/beatCount);
            return words.slice(start, Math.max(start+1, end)).join(" ") || words[words.length-1] || v.statement;
          });
      const last=i>=beatCount-1;
      const sweep=Math.max(0.08, Math.min(1, (i+t)/beatCount));
      return <AbsoluteFill style={{background:c.background,color:c.ink,fontFamily:c.font}}>
        <div style={{position:"absolute",left:120,right:120,top:150,bottom:210,display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",gap:28}}>
          <div style={{width:"100%",fontWeight:800,fontSize:size,lineHeight:1.18,textAlign:"center",overflowWrap:"anywhere"}}>
            {phrases.map((phrase,j)=>{
              const emphasized=last || j<=i;
              return <span key={j} style={{color:emphasized?c.ink:c.muted}}>
                {phrase}{j<phrases.length-1?" ":""}
              </span>;
            })}
          </div>
          <div style={{width:"72%",height:10,background:c.border}}>
            <div style={{height:"100%",width:`${Math.round(sweep*100)}%`,background:c.accent}}/>
          </div>
        </div>
      </AbsoluteFill>
    }
    const horizontal=wide&&["architecture","process","history","metric","comparison"].includes(v.kind);
    const code=["terminal","code"].includes(v.kind);
    const rows=v.rows||[];
    const width=horizontal?1700/Math.max(1,rows.length):wide?1660:940;
    const heading=wide?Math.min(84,2700/v.concept.length):66;
    return <AbsoluteFill style={{background:c.background,color:c.ink,fontFamily:c.font}}>
      <div style={{position:"absolute",left:110,top:96,fontSize:30,fontWeight:700,color:c.accent}}>
        FetchUp　/　{v.kind.toUpperCase()}　/　{v.basis.toUpperCase()}</div>
      <div style={{position:"absolute",left:110,top:wide?167:285,width:wide?1700:650,fontWeight:800,fontSize:heading,lineHeight:1.08,overflowWrap:"anywhere"}}>{v.concept}</div>
      {rows.map(({label,detail},j)=>{
        const a=Math.min(1,Math.max(0,(i+t)/s.micro_beats.length*Math.max(1,rows.length)-j));
        const x=horizontal?110+width*j:wide?110:842;
        const y=horizontal?405:wide?310+j*129:190+j*154;
        const size=Math.min(horizontal?48:42,(width-75)*1.65/(Math.max(12,detail.length)));
        return <div key={j} style={{position:"absolute",left:x,top:y,width:width-32,height:horizontal?330:122,
          borderTop:"3px solid "+c.border,opacity:Math.min(1,a*6),transform:"translateY("+32*(1-a)+"px)"}}>
          <div style={{height:6,background:c.accent,transform:"scaleX("+a+")",transformOrigin:"left"}}/>
          <div style={{paddingTop:horizontal?30:8,fontSize:horizontal?Math.min(34,(width-52)*1.4/label.length):30,color:c.accent,fontWeight:700}}>{label}</div>
          <div style={{marginTop:horizontal?34:6,fontFamily:code?c.mono:c.font,fontSize:v.kind==="metric"?Math.min(86,(width-50)*1.5/detail.length):size,
            fontWeight:700,lineHeight:1.12,whiteSpace:code?"pre-wrap":"normal",overflowWrap:"anywhere"}}>{detail}</div>
          {horizontal&&j<rows.length-1&&["architecture","process","history"].includes(v.kind)&&
            <span style={{position:"absolute",top:-36,right:-27,fontSize:48,color:c.accent}}>→</span>}
        </div>
      })}
    </AbsoluteFill>
  }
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
