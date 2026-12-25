import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import type { LongformProps } from './types';
import { KaraokeCaptions } from './components/KaraokeCaptions';

const bound = (p:number) => Math.min(1, Math.max(0, p));
const ease = (p:number) => 1 - (1 - bound(p)) ** 3;

// Draw the compiler's local SVG shapes as an image, isolated from the page DOM.
// All motion follows the render frame so parallel chunk seeks are deterministic.
export const IllustratedStory: React.FC<LongformProps> = props => {
  const frame = useCurrentFrame();
  const t = frame / props.fps;
  const shots = props.illustrations!;
  const index = shots.reduce((current, s, i) => s.start <= t ? i : current, 0);
  const shot = shots[index];
  const age = t - shot.start;
  const p = bound(age / Math.max(.1, shot.end - shot.start));
  const reveal = ease((t - shot.reveal) * 2.3);
  const bob = Math.sin(age * 1.75);
  const style = `
    g { transform-box:fill-box;transform-origin:center }
    .cm-result {opacity:${reveal};transform:translateY(${(1-reveal)*48}px) scale(${.8+.2*reveal})}
    .cm-travel {transform:translate(${400*p-200}px,${32*bob}px)}
    .cm-packet {transform:translateX(${(age%1)*155}px)}
    .cm-float {transform:translateY(${bob*16}px) rotate(${bob*4}deg)}
    .cm-vanish {opacity:${1-.82*reveal};transform:translateY(${reveal*72}px)}
    .cm-row {transform:translateX(${-45*(1-ease(2*p))}px)}
    .cm-draw {clip-path:inset(0 ${100*(1-ease(2*p))}% 0 0)}
  `;
  const image = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-30 -30 960 680"><style>'+
    style+'</style>'+shot.svg+'</svg>';
  const title = [shot.top,shot.bottom];
  const maxChars = Math.max(...title.map(line=>line.length));
  const flip = index%4>=2;
  return <AbsoluteFill style={{background:shot.bg,color:shot.fg,fontFamily:'Arial, sans-serif'}}>
    <div style={{position:'absolute',top:42,left:84,height:8,width:1752*frame/props.durationInFrames,background:'#ff6945'}}/>
    <div style={{position:'absolute',left:84,right:84,top:88,height:74,display:'flex',justifyContent:'space-between',borderBottom:'3px solid currentColor',font:'bold 30px monospace'}}>
      <div>{props.brand?.toUpperCase().slice(0,27)}</div>
      <div>{shot.chapter.slice(0,52)} • {index+1}/{shots.length}</div>
    </div>
    <div style={{position:'absolute',left:flip?1040:84,width:790,top:190,height:630,display:'flex',flexDirection:'column',justifyContent:'center',fontSize:Math.min(133,1170/Math.max(1,maxChars)),fontWeight:900,lineHeight:1,letterSpacing:'-.048em',overflowWrap:'anywhere'}}>
      {title.map((line,i)=><div key={i} style={{color:i?shot.accent:shot.fg,transform:index===0?'none':`translateY(${(1-ease(age*2.7))*i*48}px)`}}>{line}</div>)}
    </div>
    <img src={'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(image)} alt="" style={{
      position:'absolute',width:927,height:666,top:177,left:flip?60:930,
      transform:`translate(${Math.sin(age*1.2)*13}px,${bob*13}px) scale(${.925+.09*p+.035*ease(age*2)})`}}/>
    <KaraokeCaptions captionGroups={props.caption_groups ?? []}/>
    {index>0 && age<.28 && <AbsoluteFill style={{background:shots[index-1].bg,clipPath:`circle(${80*(1-ease(age/.28))}% at 50% 48%)`}}/>}
  </AbsoluteFill>;
};
