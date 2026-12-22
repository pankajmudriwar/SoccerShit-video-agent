import { createHash } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };
const bucket = "fetchup-editorial";
const valid = (id:string) => /^[a-f0-9-]{36}$/i.test(id);
const error = (message:string, status = 400) => NextResponse.json({error:message},{status});

async function lifecycle(id:string){
  const {data,error}=await getSupabaseAdmin().storage.from(bucket).download(id+"/lifecycle.json");
  if(error || !data)return null;
  return JSON.parse(await data.text());
}
async function preview(id:string) {
  const storage = getSupabaseAdmin().storage;
  const info = await storage.getBucket(bucket);
  if (info.data?.public !== false) return null;
  const {data} = await storage.from(bucket).download(`${id}/preview.json`);
  if (!data) return null;
  const raw = await data.text();
  return { revision: createHash("sha256").update(raw).digest("hex"), guide: JSON.parse(raw) };
}

export async function GET(_request:NextRequest, context:RouteContext) {
  const {id} = await context.params;
  if (!valid(id)) return error("Invalid job");
  if(_request.nextUrl.searchParams.has("state")){
    const life=await lifecycle(id);
    if(life){
      const {data:recovery}=await getSupabaseAdmin().storage.from(bucket).download(id+"/recovery.json");
      life.recovered=!!recovery;
    }
    if(life&&!life.revision&&life.validation==="hold"){
      const {data}=await getSupabaseAdmin().storage.from(bucket).download(id+"/candidate.json");
      if(data){const held=JSON.parse(await data.text());if(held.at>=life.startedAt||!life.startedAt)life.held=held.draft;}
    }
    return NextResponse.json(life,{headers:{"Cache-Control":"private, no-store"}});
  }
  const state=await lifecycle(id);
  if(state&&!state.revision)return NextResponse.json(null,{headers:{"Cache-Control":"private,no-store"}});
  return NextResponse.json(await preview(id),{headers:{"Cache-Control":"private, no-store"}});
}

export async function POST(request: NextRequest, context: RouteContext) {
  const {id} = await context.params;
  if (!valid(id)) return error("Invalid job");
  if(request.headers.get("origin")!==request.nextUrl.origin)return error("Origin mismatch",403);
  const body = await request.json().catch(()=>null);
  if (!body || !["preview","publish"].includes(body.wpStatus)) return error("Select preview or publication");
  const sb = getSupabaseAdmin();
  const {data:job} = await sb.from("video_jobs").select("id, render_style").eq("id", id).single();
  if (!job) return error("Job not found",404);
  const state=await lifecycle(id);
  if(body.wpStatus==="preview"&&(await sb.storage.from(bucket).download(id+"/recovery.json")).data)
    return error("This companion has preserved recovery evidence. Submit editorial corrections separately.",409);
  if(body.wpStatus==="preview"&&["publishing","verification pending"].includes(state?.wordpress))
    return error("A release is in progress. Retry verification of the same revision.",409);
  if(state?.url)return error("Already published",409);
  if(body.wpStatus==="publish"&&(!state?.qa||state.mode==="draft_only"||state.revision!==body.revision))return error("Approval requires current validated preview, video QA and publication mode",409);
  let revision = "";
  if (body.wpStatus === "publish") {
    const current = await preview(id);
    if (body.approved !== true || !current || current.revision !== body.revision)
      return error("Review the current revision before publication.",409);
    revision = current.revision;
    const receipt = JSON.stringify({job:id, revision, approvedAt:new Date().toISOString()});
    const saved = await sb.storage.from(bucket).upload(`${id}/approved-${revision}.json`,receipt,
      {contentType:"application/json",upsert:true});
    if (saved.error) return error("Could not record approval",503);
  }
  const dispatch = await dispatchGitHubWorkflow("publish_wp_guide",id,job.render_style || "auto",
    {wp_status:body.wpStatus,wp_revision:revision});
  if (!dispatch.ok) return error(dispatch.message,dispatch.status || 500);
  return NextResponse.json({message:revision ? "Approved revision queued for publication." : "Preparing a private preview. Refresh the draft when generation finishes."});
}
