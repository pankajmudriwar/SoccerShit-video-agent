import {NextRequest,NextResponse} from "next/server";
import {getSupabaseAdmin} from "@/lib/supabase";
const key="policy/articles.json";
const headers={"Cache-Control":"private,no-store"};
export async function GET(request:NextRequest){
 const bucket=getSupabaseAdmin().storage.from("fetchup-editorial");
 async function read(path:string){
  const {data,error}=await bucket.download(path);
  if(error)throw new Error("Private article storage unavailable");
  return JSON.parse(await data.text());
 }
 try{
  const id=request.nextUrl.searchParams.get("id");
  if(id){
   if(!/^[0-9a-f]{8}-[0-9a-f-]{27}$/.test(id))return NextResponse.json({error:"Invalid ID"},{status:400,headers});
   return NextResponse.json({state:await read(id+"/lifecycle.json"),preview:await read(id+"/preview.json")},{headers});
  }
  const {data,error}=await bucket.list("articles/summaries",{limit:100,sortBy:{column:"name",order:"desc"}});
  if(error)throw error;
  const summaries=await Promise.all((data||[]).filter(x=>x.name.endsWith(".json")).map(x=>read("articles/summaries/"+x.name)));
  return NextResponse.json({policy:await read(key),summaries},{headers});
 }catch{return NextResponse.json({error:"Article automation is not configured or storage is unavailable."},{status:503,headers});}
}
export async function POST(request:NextRequest){
 if(request.headers.get("origin")!==request.nextUrl.origin)return NextResponse.json({error:"Forbidden"},{status:403,headers});
 const body=await request.json();
 if(body.enabled!==false)return NextResponse.json({error:"Disable only"},{status:403,headers});
 const bucket=getSupabaseAdmin().storage.from("fetchup-editorial");
 const {data,error}=await bucket.download(key);
 if(error||!data)return NextResponse.json({error:"Unable to read policy"},{status:503,headers});
 const policy=JSON.parse(await data.text());
 const result=await bucket.upload(key,JSON.stringify({...policy,enabled:false,scheduler_active:false,disabled_at:new Date().toISOString()}),{upsert:true,contentType:"application/json",cacheControl:"0"});
 return NextResponse.json({enabled:result.error?null:false},{status:result.error?503:200,headers});
}
