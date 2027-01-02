import React from 'react';
import {useCurrentFrame} from 'remotion';
import type {SceneProps} from '../types';
import {phase} from './Geometry';
import {resolveTheme,Theme} from '../theme';
const limit=(x:number)=>Math.max(0,Math.min(1,x));
type Cue={t:number;color:string};
export function CharacterScrambleText({text,t,seed=1}:{text:string;t:number;seed?:number}){
 return <>{[...text].map((c,i)=>i<text.length*t||c===' '?c:'ABCDE01234'[(i*7+seed+Math.floor(t*16))%10]).join('')}</>
}
export function FigmaSelectionBox({t,color,width,height}:Cue&{width:number;height:number}){
 return <g opacity={limit(t*4)}><rect width={width} height={height} fill="none" stroke={color} strokeWidth={4} pathLength={1} strokeDasharray={`${t} 1`}/>
 {[0,width].flatMap(x=>[0,height].map(y=><rect key={x+'-'+y} x={x-6} y={y-6} width={12} height={12} fill={color}/>))}</g>
}
export function CursorAction({t,color,from,to}:Cue&{from:number;to:number}){
 return <path d="M0 0L12 54L24 35L48 34Z" fill={color} transform={`translate(${from+(to-from)*t},${56-42*t})`}/>
}
type Props={s:SceneProps;p:number;c:ReturnType<typeof resolveTheme>};
export function RadialMapScene({s,p,c}:Props){
 const nodes=s.entries!;
 return <g transform="translate(1290 468)"><circle r="76" stroke={c.accent} strokeWidth="5" fill={c.background}/>
 <text textAnchor="middle" y="11" fontSize="30">CORE</text>
 {nodes.map(({label},i)=>{const angle=i*2*Math.PI/nodes.length-Math.PI/2,x=390*Math.cos(angle),y=310*Math.sin(angle),t=limit(p*nodes.length-i);
 return <g key={i}><line x1={x*.25} y1={y*.25} x2={x*t} y2={y*t} stroke={c.accent} strokeWidth={5}/>
 <g transform={`translate(${x},${y})`} opacity={t}><rect x="-93" y="-31" width="186" height="62" rx="12" fill={c.background} stroke={c.border} strokeWidth="3"/><text textAnchor="middle" y="9" fontSize={Math.min(30,225/label.length)}>{label}</text></g></g>})}</g>
}
export function RankedPillarsScene({s,p,c}:Props){
 const a=s.entries!,w=900/a.length;
 return <g>{a.map((e,i)=>{const t=limit(p*a.length-i),h=480*t*e.value!/a[0].value!;
 return <g key={i} transform={`translate(${872+w*i} 705)`} opacity={limit(t*5)}>
 <rect y={-h} width={w-32} height={h} rx="14" fill={i?c.muted:c.accent}/><text y={-h-20} fontSize={40}>{e.value}</text>
 <text y={54} fontSize={Math.min(32,(w-35)*1.25/e.label.length)}>{e.label}</text></g>})}</g>
}
export function LiveCodeTddScene({s,p,c}:Props){
 return <g transform="translate(805 235)" fontFamily={c.mono}>
 {s.entries!.map(({label},i)=>{const t=limit(p*s.entries!.length-i);return <g key={i} transform={`translate(0 ${i*130})`}>
 <text y="55" fontSize="34" fill={c.accent}>{'0'+(i+1)}</text>
 <text x="90" y="55" fontSize="34">{label.slice(0,Math.ceil(label.length*t))}</text>
 {i===s.entries!.length-1&&<g transform="translate(73 0)"><FigmaSelectionBox t={t} width={label.length*21+32} height={80} color={c.accent}/></g>}</g>})}</g>
}
export function ScrubbingTimelineRulerScene({s,p,c}:Props){
 const rows=s.entries!;
 return <g transform="translate(810 250)"><path d="M0 0H940" stroke={c.border} strokeWidth="5"/>
 {Array.from({length:48},(_,i)=><path key={i} d={`M${i*20} 0v${i%4?18:36}`} stroke={c.muted} strokeWidth="3"/>)}
 <CursorAction from={0} to={940} t={p} color={c.accent}/>
 {rows.map((e,i)=><g key={i} opacity={limit(p*rows.length-i)} transform={`translate(0 ${160+i*118})`}>
 <text fontSize="40" fill={c.accent}>{e.year}</text><text x="155" fontSize="34">{e.label}</text><text x="155" y="37" fontSize="24" fill={c.muted}>{e.forecast?'FORECAST':'HISTORY'}</text></g>)}</g>
}
export function AnimatedCtaCardScene({s,p,c}:Props){
 const steps=(s.entries||[]).slice(0,3).map((e)=>e.label).filter((label)=>Boolean(label&&label.trim()));
 if(!steps.length){
  return <g transform="translate(840 264)">{[0,1,2].map((i)=>{
   const t=limit(3*p-i);
   const barW=Math.max(40,680*t);
   return <g key={i} transform={`translate(${(1-t)*72} ${i*180})`} opacity={0.18+0.82*t}>
    <circle r="33" cy="-17" fill="none" stroke={c.border} strokeWidth="6"/>
    <circle r="33" cy="-17" fill="none" stroke={c.accent} strokeWidth="6" pathLength="1" strokeDasharray={`${t} 1`}/>
    <rect x="74" y="-34" width="680" height="34" rx="17" fill={c.muted} opacity={0.22}/>
    <rect x="74" y="-34" width={barW} height="34" rx="17" fill={i===0?c.accent:c.ink} opacity={i===0?0.95:0.75}/>
    <circle cx={74+barW} cy="-17" r={8+4*Math.sin(t*Math.PI)} fill={c.accent}/>
   </g>;
  })}</g>;
 }
 return <g transform="translate(840 264)">{steps.map((label,i)=>{const t=limit(3*p-i);return <g key={i} transform={`translate(${(1-t)*90} ${i*180})`} opacity={t}>
 <circle r="33" cy="-17" fill="none" stroke={c.accent} strokeWidth="6" pathLength="1" strokeDasharray={`${t} 1`}/><text x="74" fontSize="56">{label}</text></g>})}</g>
}
export const library={radial_map:RadialMapScene,ranked_pillars:RankedPillarsScene,live_code_tdd:LiveCodeTddScene,scrubbing_timeline_ruler:ScrubbingTimelineRulerScene,animated_cta_card:AnimatedCtaCardScene};
export function Pro({s,theme}:{s:SceneProps;theme?:Theme}){
 const c=resolveTheme(theme,s),f=useCurrentFrame(),p=phase(s,f).p/3;
 const Draw=library[s.archetype as keyof typeof library];
 const title=String(s.visual?.concept||s.headline||"").trim()||s.headline;
 return <svg width="1920" height="1080" style={{position:'absolute',background:c.background,fontFamily:c.font,fontWeight:700}} fill={c.ink}>
 <text x="100" y="136" fontSize="42" fill={c.accent}>FetchUp</text>
 <text x="100" y="310" fontSize="27" fill={c.muted}>{s.archetype==='animated_cta_card'?'NEXT STEP':s.archetype==='scrubbing_timeline_ruler'?'CHRONOLOGY':'ILLUSTRATIVE EXAMPLE'}</text>
 <foreignObject x="100" y="356" width="625" height="470"><div style={{fontSize:title.length>32?58:76,color:c.ink,lineHeight:1.1,overflowWrap:'anywhere',overflow:'hidden',display:'-webkit-box',WebkitLineClamp:3,WebkitBoxOrient:'vertical'}}>{s.archetype==='live_code_tdd'?<CharacterScrambleText text={title} t={limit(f/12)}/>:title}</div></foreignObject>
 <Draw s={s} c={c} p={p}/></svg>
}
