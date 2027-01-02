import { createHash } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { dispatchGitHubWorkflow } from "@/lib/github";
import { isAllowedOrigin } from "@/lib/origin";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };
const bucket = "fetchup-editorial";
const valid = (id:string) => /^[a-f0-9-]{36}$/i.test(id);
const error = (message:string, status = 400) => NextResponse.json({error:message},{status});
const PREVIEW_ACTIVE_STATES = new Set(["researching", "writing", "checking"]);
const PREVIEW_CONCURRENCY_WINDOW_MS = 10 * 60 * 1000;

function isNotFoundStorageError(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const rec = err as { statusCode?: string | number; status?: string | number; message?: string; error?: string };
  const code = String(rec.statusCode ?? rec.status ?? "");
  if (code === "404") return true;
  const msg = `${rec.message ?? ""} ${rec.error ?? ""}`.toLowerCase();
  return msg.includes("not found") || msg.includes("nosuchkey") || msg.includes("object not found");
}

async function ensurePrivateBucket() {
  const storage = getSupabaseAdmin().storage;
  const info = await storage.getBucket(bucket);
  if (info.error || info.data?.public !== false) {
    return null;
  }
  return storage.from(bucket);
}

async function readRecoveryState(id: string): Promise<{ ok: true; exists: boolean } | { ok: false; message: string }> {
  const res = await getSupabaseAdmin().storage.from(bucket).download(`${id}/recovery.json`);
  if (res.data) return { ok: true, exists: true };
  if (!res.error || isNotFoundStorageError(res.error)) return { ok: true, exists: false };
  return { ok: false, message: "Unable to verify recovery state in private storage." };
}

async function lifecycle(id:string){
  const {data,error}=await getSupabaseAdmin().storage.from(bucket).download(id+"/lifecycle.json");
  if(error || !data)return null;
  return JSON.parse(await data.text());
}
async function preview(id:string) {
  const store = await ensurePrivateBucket();
  if (!store) return null;
  const {data} = await store.download(`${id}/preview.json`);
  if (!data) return null;
  const raw = await data.text();
  return { revision: createHash("sha256").update(raw).digest("hex"), guide: JSON.parse(raw) };
}

export async function GET(_request:NextRequest, context:RouteContext) {
  const {id} = await context.params;
  if (!valid(id)) return error("Invalid job");
  if(_request.nextUrl.searchParams.has("state")){
    const store = await ensurePrivateBucket();
    if (!store) return error("Private editorial storage unavailable.", 503);
    const life=await lifecycle(id);
    if(life){
      const recovery = await readRecoveryState(id);
      if (!recovery.ok) return error(recovery.message, 503);
      life.recovered=recovery.exists;
    }
    if(life&&!life.revision&&life.validation==="hold"){
      const {data}=await store.download(id+"/candidate.json");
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
  if(!isAllowedOrigin(request))return error("Origin mismatch",403);
  const body = await request.json().catch(()=>null);
  if (!body || !["preview","publish"].includes(body.wpStatus)) return error("Select preview or publication");
  const sb = getSupabaseAdmin();
  const {data:job} = await sb.from("video_jobs").select("id, render_style").eq("id", id).single();
  if (!job) return error("Job not found",404);
  const store = await ensurePrivateBucket();
  if (!store) return error("Private editorial storage unavailable.", 503);
  const state=await lifecycle(id);
  if(body.wpStatus==="preview"){
    const recovery = await readRecoveryState(id);
    if (!recovery.ok) return error(recovery.message, 503);
    if (recovery.exists)
      return error("This companion has preserved recovery evidence. Submit editorial corrections separately.",409);
    const startedMs = state?.startedAt ? Date.parse(String(state.startedAt)) : NaN;
    if (
      state &&
      PREVIEW_ACTIVE_STATES.has(String(state.article || "")) &&
      Number.isFinite(startedMs) &&
      Date.now() - startedMs < PREVIEW_CONCURRENCY_WINDOW_MS
    ) {
      return error("A private preview is already being prepared. Wait for it to finish before retrying.", 409);
    }
  }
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
    const saved = await store.upload(`${id}/approved-${revision}.json`,receipt,
      {contentType:"application/json",upsert:true});
    if (saved.error) return error("Could not record approval",503);
  }
  const dispatch = await dispatchGitHubWorkflow("publish_wp_guide",id,job.render_style || "auto",
    {wp_status:body.wpStatus,wp_revision:revision});
  if (!dispatch.ok) return error(dispatch.message,dispatch.status || 500);
  return NextResponse.json({message:revision ? "Approved revision queued for publication." : "Preparing a private preview. Refresh the draft when generation finishes."});
}
