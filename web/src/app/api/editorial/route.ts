import { createHash } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";

const name = "fetchup-editorial";
const ids = new Set(["2680","2684","2683","2678","2667","2639"]);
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
  const path=prefix+"/approved-"+revision+".json";
  const approval=await bucket.download(path);
  return {guide,revision,path,approved:!!approval.data};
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
  if(body?.approve!==true) return reply({error:"Explicit approval required."},400);
  const item=await read(String(body.id));
  if(!item || item.revision!==body.revision) return reply({error:"Revision changed. Reload before approving."},409);
  if(!item.approved){
    const receipt={post:item.guide.post,revision:item.revision,approvedAt:new Date().toISOString(),action:"review-only"};
    const {error}=await (await store()).upload(item.path,JSON.stringify(receipt),{contentType:"application/json",upsert:false});
    if(error) return reply({error:"Approval could not be saved. Refresh to check status."},409);
  }
  return reply({approved:true});
}
