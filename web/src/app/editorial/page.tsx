"use client";
import { useEffect,useState } from "react";
const posts:Record<string,string>={"2680":"Context Mode","2684":"Kubernetes logs","2683":"AI refunds","2678":"Astro","2667":"Local Telegram bot","2639":"AgentJam","2644":"Vigilo","2661":"Code Proof"};
type Review={state:string;evidence:{originalHash:string;original:string;title:string;description:string;changed:string;proof:string;warning:string;modified:string;sources:string[]};revision:string;guide:{post:number;url:string;title:string;description:string;image:string;alt:string;links:string[];notes:string;html:string}};
export default function Editorial(){
 const [mode,view]=useState("Final");
 const [busy,setBusy]=useState(false);
 const [id,setId]=useState("");
 const [item,setItem]=useState<Review|null>(null);
 const [reports,setReports]=useState<unknown>(null);
 const [message,setMessage]=useState("");
 useEffect(()=>{const value=new URLSearchParams(location.search).get("id")||"2680";setId(Object.prototype.hasOwnProperty.call(posts,value)||value==="reports"?value:"2680")},[]);
 useEffect(()=>{
   if(!id)return;
   let active=true;
   fetch("/api/editorial?id="+id,{cache:"no-store"}).then(r=>r.json()).then(data=>{
     if(!active)return;
     if(data.error)setMessage(data.error);
     else if(data.reports)setReports(data.reports);
     else setItem(data);
   }).catch(()=>{if(active)setMessage("Unable to load this private preview.")});
   return ()=>{active=false};
 },[id]);
 async function decide(action:"approve"|"reject"){
   if(!item||busy||!confirm(action==="approve"?"Make this exact revision eligible for publication? This records approval without changing WordPress.":"Reject this exact revision? A new revision will be required."))return;
   setBusy(true);
   try{
    const res=await fetch("/api/editorial",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id,revision:item.revision,originalHash:item.evidence.originalHash,action})});
    const result=await res.json();
    if(result.state)setItem({...item,state:result.state});else setMessage(result.error);
   }catch{setMessage("Refresh to verify the decision status.")}finally{setBusy(false)}
 }
 const g=item?.guide,e=item?.evidence;
 return <section className="mx-auto max-w-6xl py-4 space-y-5 pb-32">
 <h1 className="text-2xl font-bold">FetchUp editorial review</h1>
 <nav className="flex flex-wrap gap-2">{Object.entries({...posts,reports:"Monitoring"}).map(([key,label])=><a key={key} href={"/editorial?id="+key} aria-current={id===key?"page":undefined} className={"rounded-xl px-3 py-2 text-sm "+(id===key?"bg-blue-700 text-white":"bg-slate-100 text-slate-900")}>{label}</a>)}</nav>
 {message&&<p role="alert">{message}</p>}
 {!!reports&&<pre className="overflow-auto text-xs whitespace-pre-wrap break-words">{JSON.stringify(reports,null,2)}</pre>}
 {g&&item&&e&&<>
 <div className="space-y-2"><a href={g.url} className="underline">Published article {g.post}</a>
 <h2 className="text-xl font-bold">{g.title}</h2><p>{g.description}</p>
 <p className="text-sm">{g.notes}</p></div>
 <div className="rounded-xl border p-4 space-y-2 text-sm">
 <p><strong>What changed</strong> · {e.changed}</p><p><strong>Evidence</strong> · {e.proof}</p>
 <p><strong>Review carefully</strong> · {e.warning}</p></div>
 <div className="flex flex-wrap gap-2">{["Final","Original","Compare","Mobile"].map(m=><button key={m} aria-pressed={mode===m} onClick={()=>view(m)} className={"px-4 py-2 rounded-lg "+(m===mode?"bg-blue-700 text-white":"bg-slate-100 text-slate-900")}>{m}</button>)}</div>
 <div className={mode==="Compare"?"grid gap-4 lg:grid-cols-2":""}>
 {(mode==="Compare"?[true,false]:[mode==="Original"]).map(original=><section className="min-w-0 space-y-2" key={String(original)}>
 <strong>{original?"Original text · "+e.modified+" UTC":"Proposed revision"}</strong>
 <h3 className="font-bold">{original?e.title:g.title}</h3>
 <p className="text-sm">{original?e.description:g.description}</p>
 <iframe className="mx-auto block w-full rounded-lg bg-white border" style={{height:"68vh",maxWidth:mode==="Mobile"?390:undefined}} title={original?"Original article":"Proposed article"} sandbox="" srcDoc={`<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"><style>body{font:17px/1.6 system-ui;max-width:680px;padding:12px;margin:auto;overflow-wrap:anywhere}img{width:100%;height:auto}pre{overflow:auto;background:#0b1120;color:white;padding:14px;font-size:14px}h2{line-height:1.2}a{color:#184ac0}blockquote{margin:1em;padding-left:1em;border-left:3px solid #2365dd}@media(prefers-color-scheme:dark){body{background:#0b1120;color:#f6faff}a{color:#6ccfff}pre{background:#1e293b}}</style>${original?"":'<img src="'+g.image+'" alt="'+g.alt+'">'}${original?e.original:g.html}</html>`}/>
 </section>)}</div>
 <details open><summary>Checked primary sources</summary>{e.sources.map(url=><a key={url} className="block break-all py-1 text-sm underline" href={url} target="_blank" rel="noopener noreferrer">{url}</a>)}</details>
 <details><summary>Article links and primary sources</summary>{g.links.map(url=><a key={url} className="block break-all text-sm underline py-1" href={url} target="_blank" rel="noopener noreferrer">{url}</a>)}</details>
 <p className="text-xs break-all">Revision {item.revision}</p>
 {["pending","prior review"].includes(item.state)?<div className="flex gap-3">
 <button disabled={busy} className="bg-blue-700 text-white rounded-xl px-4 py-3" onClick={()=>decide("approve")}>Approve for publication</button>
 <button disabled={busy} className="border rounded-xl px-4 py-3" onClick={()=>decide("reject")}>Reject revision</button></div>:
 <p role="status">{item.state==="approve"?"Approved · eligible for publication":"Rejected · revision required"}</p>}
 <p className="text-sm">Each decision applies only to this revision. Publication is a separate step. Original text omits embeds, scripts and styling.</p></>}
 </section>;
}
