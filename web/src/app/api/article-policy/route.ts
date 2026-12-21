import { NextRequest,NextResponse } from "next/server";
import { getSupabaseAdmin } from "@/lib/supabase";
const key="policy/smart.json";
export async function GET(){
 const {data}=await getSupabaseAdmin().storage.from("fetchup-editorial").download(key);
 const policy=data?JSON.parse(await data.text()):null;
 return NextResponse.json({enabled:policy?.enabled===true&&!!policy?.validatedAt},{headers:{"Cache-Control":"private,no-store"}});
}
export async function POST(request:NextRequest){
 if(request.headers.get("origin")!==request.nextUrl.origin || (await request.json()).enabled!==false)
   return NextResponse.json({error:"Disable only"},{status:403});
 const {error}=await getSupabaseAdmin().storage.from("fetchup-editorial").upload(key,JSON.stringify({enabled:false,disabledAt:new Date().toISOString()}),{upsert:true,contentType:"application/json",cacheControl:"0"});
 return NextResponse.json({enabled:error?null:false},{status:error?503:200});
}
