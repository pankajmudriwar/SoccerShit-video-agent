"use client";
import { useEffect,useState } from "react";
const posts:Record<string,string>={"2680":"Context Mode","2684":"Kubernetes logs","2683":"AI refunds","2678":"Astro","2667":"Local Telegram bot","2639":"AgentJam"};
type Review={approved:boolean;revision:string;guide:{post:number;url:string;title:string;description:string;image:string;alt:string;links:string[];notes:string;html:string}};
export default function Editorial(){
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
 async function approve(){
   if(!item||!confirm("Approve this exact article and its proposed metadata for a later update? Nothing will be published now."))return;
   try{
    const res=await fetch("/api/editorial",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id,revision:item.revision,approve:true})});
    const result=await res.json();
    if(result.approved)setItem({...item,approved:true});else setMessage(result.error);
   }catch{setMessage("Refresh to verify the approval status.")}
 }
 const g=item?.guide;
 return <main className="mx-auto max-w-4xl p-4 space-y-5 pb-32">
 <h1 className="text-2xl font-bold">FetchUp editorial review</h1>
 <nav className="flex flex-wrap gap-2">{Object.entries({...posts,reports:"Monitoring"}).map(([key,label])=><a key={key} href={"/editorial?id="+key} aria-current={id===key?"page":undefined} className={"rounded-xl px-3 py-2 text-sm "+(id===key?"bg-blue-700 text-white":"bg-slate-100 text-slate-900")}>{label}</a>)}</nav>
 {message&&<p role="alert">{message}</p>}
 {!!reports&&<pre className="overflow-auto text-xs whitespace-pre-wrap break-words">{JSON.stringify(reports,null,2)}</pre>}
 {g&&item&&<>
 <div className="space-y-2"><a href={g.url} className="underline">Published article {g.post}</a>
 <h2 className="text-xl font-bold">{g.title}</h2><p>{g.description}</p>
 <p className="text-sm">{g.notes}</p></div>
 <iframe className="w-full rounded-lg bg-white" style={{height:"68vh"}} title="Proposed article" sandbox="" srcDoc={`<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"><style>body{font:17px/1.6 system-ui;max-width:680px;padding:12px;margin:auto;overflow-wrap:anywhere}img{width:100%;height:auto}pre{overflow:auto;background:#0b1120;color:white;padding:14px;font-size:14px}h2{line-height:1.2}a{color:#184ac0}blockquote{margin:1em;padding-left:1em;border-left:3px solid #2365dd}@media(prefers-color-scheme:dark){body{background:#0b1120;color:#f6faff}a{color:#6ccfff}pre{background:#1e293b}}</style><img src="${g.image}" alt="${g.alt}">${g.html}</html>`}/>
 <details><summary>Article links and primary sources</summary>{g.links.map(url=><a key={url} className="block break-all text-sm underline py-1" href={url} target="_blank" rel="noopener noreferrer">{url}</a>)}</details>
 <p className="text-xs break-all">Revision {item.revision}</p>
 <button className="bg-blue-700 text-white rounded-xl px-4 py-3 disabled:opacity-70" disabled={item.approved} onClick={approve}>{item.approved?"Approved for later update":"Approve this revision"}</button>
 <p className="text-sm">Approval is recorded separately for each article. This page never writes to WordPress.</p></>}
 </main>;
}
