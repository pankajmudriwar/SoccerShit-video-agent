import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME, verifySignedToken } from "@/lib/auth";
import { getSupabaseAdmin } from "@/lib/supabase";

type RouteContext = { params: Promise<{ id: string }> };

const UUID_RE = /^[a-f0-9-]{36}$/i;
const EXPORTS_BUCKET = "job-exports";
const SIGNED_URL_TTL_SEC = 3600;

function extractStoragePath(urlOrPath: unknown): string | null {
  if (typeof urlOrPath !== "string") return null;
  const trimmed = urlOrPath.trim();
  if (!trimmed) return null;
  if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
    return trimmed.replace(/^\/+/, "");
  }
  const markers = [
    `/storage/v1/object/public/${EXPORTS_BUCKET}/`,
    `/storage/v1/object/sign/${EXPORTS_BUCKET}/`,
    `/storage/v1/object/authenticated/${EXPORTS_BUCKET}/`,
  ];
  for (const marker of markers) {
    const idx = trimmed.indexOf(marker);
    if (idx >= 0) {
      const rest = trimmed.slice(idx + marker.length).split("?")[0];
      try {
        return decodeURIComponent(rest);
      } catch {
        return rest;
      }
    }
  }
  return null;
}

async function signPath(
  sb: ReturnType<typeof getSupabaseAdmin>,
  path: string | null
): Promise<string | null> {
  if (!path || path.includes("..")) return null;
  try {
    const { data, error } = await sb.storage
      .from(EXPORTS_BUCKET)
      .createSignedUrl(path, SIGNED_URL_TTL_SEC);
    if (error || !data?.signedUrl) return null;
    return data.signedUrl;
  } catch {
    return null;
  }
}

export async function GET(request: NextRequest, context: RouteContext) {
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  const session = await verifySignedToken(token);
  if (!session) {
    return NextResponse.json(
      { error: "Unauthorized" },
      { status: 401, headers: { "Cache-Control": "private, no-store" } }
    );
  }

  const { id } = await context.params;
  if (!UUID_RE.test(id)) {
    return NextResponse.json(
      { error: "Invalid job ID." },
      { status: 400, headers: { "Cache-Control": "private, no-store" } }
    );
  }

  try {
    const sb = getSupabaseAdmin();
    const { data: job, error: fetchErr } = await sb
      .from("video_jobs")
      .select("id, video_storage_path, video_public_url, thumbnail_public_url, storyboard_json")
      .eq("id", id)
      .maybeSingle();

    if (fetchErr) {
      return NextResponse.json({ error: fetchErr.message }, { status: 500 });
    }
    if (!job) {
      return NextResponse.json({ error: "Job not found." }, { status: 404 });
    }

    const sbJson =
      job.storyboard_json && typeof job.storyboard_json === "object"
        ? (job.storyboard_json as Record<string, unknown>)
        : {};
    const meta =
      sbJson.meta && typeof sbJson.meta === "object"
        ? (sbJson.meta as Record<string, unknown>)
        : {};
    const isLongform = meta.format_mode === "long_16x9";

    const videoPath =
      extractStoragePath(job.video_storage_path) ||
      extractStoragePath(job.video_public_url) ||
      (isLongform ? `${id}/video_16x9.mp4` : `${id}/video.mp4`);
    const thumbPath =
      extractStoragePath(job.thumbnail_public_url) ||
      (isLongform ? `${id}/thumb_16x9.jpg` : `${id}/thumb.jpg`);
    const posterPath = extractStoragePath(meta.poster_url) || `${id}/poster.jpg`;
    const contactSheetPath = `${id}/qa_contact_sheet.jpg`;

    const rawShots = Array.isArray(meta.blender3d_shots) ? meta.blender3d_shots : [];
    const shotEntries: Array<{ shotId: string; path: string | null; fallbackUrl: string | null }> = [];
    for (const entry of rawShots) {
      if (!entry || typeof entry !== "object") continue;
      const rec = entry as Record<string, unknown>;
      const shotId = typeof rec.shot_id === "string" ? rec.shot_id.trim() : "";
      if (!shotId) continue;
      const path =
        extractStoragePath(rec.thumb_storage_path) ||
        extractStoragePath(rec.contact_thumb_url);
      const fallbackUrl =
        typeof rec.contact_thumb_url === "string" && rec.contact_thumb_url.startsWith("http")
          ? rec.contact_thumb_url
          : null;
      shotEntries.push({ shotId, path, fallbackUrl });
    }

    const rawCands = Array.isArray(meta.cover_candidates) ? meta.cover_candidates : [];
    const candPaths: string[] = [];
    for (let i = 0; i < Math.min(3, rawCands.length); i++) {
      const entry = rawCands[i];
      if (entry && typeof entry === "object") {
        const rec = entry as Record<string, unknown>;
        const p =
          extractStoragePath(rec.storage_path) ||
          extractStoragePath(rec.path) ||
          (isLongform ? `${id}/thumb_cand_${i + 1}.jpg` : `${id}/cover_cand_${i + 1}.jpg`);
        if (p) candPaths.push(p);
      }
    }
    if (candPaths.length === 0) {
      for (let i = 1; i <= 3; i++) {
        candPaths.push(isLongform ? `${id}/thumb_cand_${i}.jpg` : `${id}/cover_cand_${i}.jpg`);
      }
    }

    const [videoUrl, thumbnailUrl, posterUrl, contactSheetUrl, signedShots, signedCands] = await Promise.all([
      signPath(sb, videoPath),
      signPath(sb, thumbPath),
      signPath(sb, posterPath),
      signPath(sb, contactSheetPath),
      Promise.all(
        shotEntries.map(async (s) => [s.shotId, (await signPath(sb, s.path)) || s.fallbackUrl] as const)
      ),
      Promise.all(candPaths.map((p) => signPath(sb, p))),
    ]);

    const requestedAsset = request.nextUrl.searchParams.get("asset");
    if (requestedAsset) {
      const candMatch = /^cand([1-3])$/.exec(requestedAsset);
      const targetUrl =
        requestedAsset === "video"
          ? videoUrl
          : requestedAsset === "thumbnail"
            ? thumbnailUrl
            : requestedAsset === "poster"
              ? posterUrl
              : requestedAsset === "contactSheet"
                ? contactSheetUrl
                : candMatch
                  ? signedCands[Number(candMatch[1]) - 1] || null
                  : null;
      if (!targetUrl) {
        return NextResponse.json({ error: "Preview asset not found." }, { status: 404 });
      }
      const upstreamHeaders: Record<string, string> = {};
      const range = request.headers.get("range");
      if (range) upstreamHeaders.Range = range;
      const upstream = await fetch(targetUrl, { headers: upstreamHeaders, cache: "no-store" });
      if (!upstream.ok && upstream.status !== 206) {
        return NextResponse.json({ error: "Failed to read preview asset." }, { status: upstream.status });
      }
      const respHeaders = new Headers({
        "Cache-Control": "private, no-store",
        "Content-Type": upstream.headers.get("content-type") || "application/octet-stream",
      });
      for (const hdr of ["content-length", "content-range", "accept-ranges"]) {
        const val = upstream.headers.get(hdr);
        if (val) respHeaders.set(hdr, val);
      }
      return new NextResponse(upstream.body, { status: upstream.status, headers: respHeaders });
    }

    const blender3dThumbs: Record<string, string> = {};
    for (const [shotId, url] of signedShots) {
      if (url) blender3dThumbs[shotId] = url;
    }
    const thumbnailCandidates = signedCands.filter((u): u is string => Boolean(u));

    return NextResponse.json(
      {
        videoUrl,
        thumbnailUrl,
        posterUrl,
        contactSheetUrl,
        thumbnailCandidates,
        blender3dThumbs,
        expiresInSec: SIGNED_URL_TTL_SEC,
      },
      { headers: { "Cache-Control": "private, no-store" } }
    );
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load signed preview URLs." },
      { status: 500, headers: { "Cache-Control": "private, no-store" } }
    );
  }
}
