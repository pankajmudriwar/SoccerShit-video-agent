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
