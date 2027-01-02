export const presets=['paper','terminal','marine','orchard'] as const;
export type Theme=typeof presets[number];
const colors={
 paper:['#F7F5F0','#0B1120','#3446BA','#89E4FC'],
 terminal:['#EDF7EE','#091D1A','#006346','#73F3B4'],
 marine:['#ECF6FF','#081832','#174FB6','#71D9FF'],
 orchard:['#FFF2E9','#261429','#992944','#FFB090']
} as const;
export function resolveTheme(theme:Theme='paper',scene:{surface?:'cream'|'obsidian';contrastInvert?:boolean}={}){
 const d=scene.surface?scene.surface==='obsidian':(theme==='terminal'||theme==='marine')!==Boolean(scene.contrastInvert);
 const c=colors[theme];
 return {surface:d?'obsidian' as const:'cream' as const,background:c[d?1:0],ink:d?'#F8FAFC':'#10213B',accent:c[d?3:2],
 muted:d?'#BDD0DE':'#43546A',border:d?'#496078':'#A7BACD',success:d?'#75EABA':'#006143',error:d?'#FF9999':'#AA173B',
 caption:'#FFFFFF',captionBg:'#0F172A',highlight:'#4F46E5',font:'Arial, sans-serif',mono:'monospace'};
}

export function contrastRatio(foreground:string, background:string){
  const luminance=(rgb:string)=>[1,3,5].reduce((sum,start,i)=>{
    const x=parseInt(rgb.slice(start,start+2),16)/255;
    return sum+[.2126,.7152,.0722][i]*(x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));
  },.05);
  const r=luminance(foreground)/luminance(background);
  if(!Number.isFinite(r)||r<=0)return 1;
  return Math.max(r,1/r);
}

export function readableInk(preferred:string, background:string, minimum=4.5){
  if(contrastRatio(preferred, background)>=minimum)return preferred;
  const light="#F8FAFC";
  const dark="#10213B";
  return contrastRatio(light, background)>=contrastRatio(dark, background)?light:dark;
}

export function checkTextContrast(c:ReturnType<typeof resolveTheme>){
  for(const [a,b] of [[c.ink,c.background],[c.accent,c.background],[c.caption,c.captionBg],[c.caption,c.highlight]]){
    if(contrastRatio(a,b)<4.5)throw new Error("Insufficient text contrast "+a+" on "+b);
  }
}
