"use client";
import {useEffect,useState} from "react";
type Summary={slot:string;title?:string;url?:string;count?:number;reason?:string;job_id?:string;validation?:string};
type Result={policy?:{enabled:boolean;scheduler_active:boolean};summaries?:Summary[];error?:string};
export default function Articles(){
 const [data,setData]=useState<Result>({});
 const [message,setMessage]=useState("");
 const [preview,setPreview]=useState<{html:string;revision:string;error:string}|null>(null);
 async function reload(){try{setData(await (await fetch("/api/articles",{cache:"no-store"})).json());}catch{setMessage("Unable to load article status.");}}
 useEffect(()=>{void reload();},[]);
 async function stop(){
  try{const r=await fetch("/api/articles",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({enabled:false})});
   setMessage(r.ok?"Automatic publication disabled.":"Shutdown failed; retry or inspect the workflow.");await reload();
  }catch{setMessage("Unable to verify shutdown. Retry.");}
 }
 async function inspect(id:string){
  try{const r=await (await fetch("/api/articles?id="+id,{cache:"no-store"})).json();
   if(r.error){setMessage(r.error);return;}
   setPreview({html:r.preview.html,revision:r.state.revision,error:r.state.error||""});
  }catch{setMessage("Private preview unavailable.");}
 }
 return <section className="mx-auto max-w-5xl space-y-5 p-6">
  <h1 className="text-2xl font-bold">FetchUp articles</h1>
  <p>Scheduled for 8:00 AM and 7:00 PM IST. Up to two articles daily, including video companions. Stops at 50 live technology articles. GitHub scheduling can be delayed.</p>
  <p>{data.policy?.enabled?(data.policy.scheduler_active?"Schedule active":"Verification mode; schedule inactive"):"Automatic publication disabled"}</p>
  <button onClick={stop} className="rounded bg-red-700 px-4 py-2 text-white">Disable automatic publication</button>
  {(message||data.error)&&<p role="alert">{message||data.error}</p>}
  <ul className="space-y-4">{data.summaries?.map(s=><li key={s.slot} className="rounded border p-4">
   <p>{s.slot} · {s.title||"Publication held"}</p>
   {s.url&&<a href={s.url} className="underline" target="_blank" rel="noopener noreferrer">Published article</a>}
   {s.count!==undefined&&<p>{s.count} / 50 technology articles</p>}
   <p>{s.reason||s.validation}</p>
   {s.job_id&&<button onClick={()=>inspect(s.job_id!)} className="underline">Private revision and evidence</button>}
  </li>)}</ul>
  {preview&&<section><p>Revision {preview.revision}</p><p>{preview.error}</p>
   <iframe title="Private article preview" sandbox="" srcDoc={preview.html} className="h-[75vh] w-full border"/>
  </section>}
 </section>;
}
