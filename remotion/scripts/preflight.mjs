import fs from 'node:fs';
import {buildSync} from 'esbuild';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const entry=fileURLToPath(new URL('../src/types.ts',import.meta.url));
const {outputFiles}=buildSync({entryPoints:[entry],platform:'node',format:'cjs',bundle:true,write:false});
const mod={exports:{}};
new Function('module','exports','require',outputFiles[0].text)(mod,mod.exports,createRequire(import.meta.url));
const {PropsSchema,compositionMetadata}=mod.exports;
const p=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const result=PropsSchema.safeParse(p);
if(!result.success){
 console.error(JSON.stringify(result.error.issues.map(({path,code,message,maximum})=>({path,code,message,maximum}))));
 process.exit(2);
}
compositionMetadata(p);
if(process.argv.includes('--test')){
 const test=(fn,ok=false)=>{const q=structuredClone(p);fn(q);assert.equal(PropsSchema.safeParse(q).success,ok)};
 for(const n of [43,44,250])test(q=>q.motion[0].headline='x'.repeat(n),n===43);
 for(const themePreset of ['paper','marine','terminal','orchard'])test(q=>q.themePreset=themePreset,true);
 test(q=>q.motion[0].camera='broken');
 test(q=>q.scenes[0].archetype='unsupported');
 test(q=>q.scenes[0].micro_beats[0].intensity='broken');
 test(q=>Object.assign(q.scenes[0],{archetype:'icon_array_analogy',iconType:'chip',idleCount:41,totalCount:40}));
 const visual={kind:'takeaway',concept:'Context length',objective:'Explain memory usage',basis:'illustration',layout:'full',component:'mechanism_flow',narration:'Context consumes memory',quote:'',rows:[{label:'VRAM',detail:'Device memory'},{label:'RAM',detail:'Host memory'}]};
 test(q=>q.scenes[0].visual=structuredClone(visual),true);
 for(const [key,n] of [['label',25],['detail',43]])test(q=>{q.scenes[0].visual=structuredClone(visual);q.scenes[0].visual.rows[0][key]='x'.repeat(n)});
 assert.equal(p.motion[0].headline,'Why Longer Chats Consume More VRAM');
}
