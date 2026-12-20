import { createHash } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

const name = "fetchup-editorial";
const ids = new Set(["2680","2684","2683","2678","2667","2639","2644","2661"]);
const reply = (body:unknown,status=200) => NextResponse.json(body,{status,headers:{"Cache-Control":"private, no-store"}});
async function store(){
  const storage = getSupabaseAdmin().storage;
  const {data}=await storage.getBucket(name);
  if(data?.public!==false) throw Error("Private storage unavailable");
  return storage.from(name);
}
async function read(id:string) {
  if(!ids.has(id)) return null;
  const bucket=await store();
  const prefix="wp-"+id;
  const file=await bucket.download(prefix+"/preview.json");
  if(!file.data) return null;
  const raw=await file.data.text();
  const guide=JSON.parse(raw);
  if(guide.post!==Number(id)) return null;
  const revision=createHash("sha256").update(raw).digest("hex");
  const path=prefix+"/decision-"+revision+".json";
  const [legacy,decision,context]=await Promise.all([
    bucket.download(prefix+"/approved-"+revision+".json"),
    bucket.download(path),
    bucket.download(prefix+"/context-"+revision+".json")
  ]);
  if(!context.data) return null;
  const evidence=JSON.parse(await context.data.text());
  if(evidence.revision!==revision || evidence.post!==guide.post) return null;
  const record=decision.data?JSON.parse(await decision.data.text()):null;
  const state=record?.action??(legacy.data?"prior review":"pending");
  return {guide,revision,path,state,evidence};
}

export async function GET(request:NextRequest){
  const id=request.nextUrl.searchParams.get("id") || "";
  if(id==="reports"){
    const bucket=await store();
    const reports=await Promise.all(["daily","weekly","monthly"].map(async level=>{
      const r=await bucket.download("monitor/"+level+".json");
      return r.data?JSON.parse(await r.data.text()):{level,status:"No report yet"};
    }));
    return reply({reports});
  }
  const item=await read(id);
  return item?reply(item):reply({error:"This revision is unavailable."},404);
}

// Existing posts must never go through the create-new-post dispatch.
export async function POST(request:NextRequest){
  if(request.headers.get("origin")!==request.nextUrl.origin) return reply({error:"Invalid origin"},403);
  const body=await request.json().catch(()=>null);
  if(!["approve","reject"].includes(body?.action))return reply({error:"Explicit decision required."},400);
  const item=await read(String(body.id));
  if(!item || item.revision!==body.revision || item.evidence.originalHash!==body.originalHash)
    return reply({error:"Revision changed. Reload before deciding."},409);
  if(!["pending","prior review"].includes(item.state))return reply({error:"Already decided. Refresh to check."},409);
  const receipt={post:item.guide.post,revision:item.revision,originalHash:item.evidence.originalHash,
    recordedAt:new Date().toISOString(),action:body.action};
  const {error}=await (await store()).upload(item.path,JSON.stringify(receipt),{contentType:"application/json",upsert:false});
  if(error)return reply({error:"Decision could not be saved. Refresh to check status."},409);
  return reply({state:receipt.action});
}
