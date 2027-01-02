import { NextRequest } from "next/server";

export function resolveAppOrigin(request: NextRequest): string {
  if (process.env.NEXT_PUBLIC_APP_URL) {
    return process.env.NEXT_PUBLIC_APP_URL.replace(/\/+$/, "");
  }
  const forwardedHost = request.headers.get("x-forwarded-host");
  const forwardedProto = request.headers.get("x-forwarded-proto") || "https";
  if (forwardedHost) {
    return `${forwardedProto}://${forwardedHost}`.replace(/\/+$/, "");
  }
  return request.nextUrl.origin;
}

export function isAllowedOrigin(request: NextRequest): boolean {
  const origin = (request.headers.get("origin") || "").trim().replace(/\/+$/, "");
  if (!origin) return false;
  if (origin === request.nextUrl.origin.replace(/\/+$/, "")) return true;
  if (origin === resolveAppOrigin(request)) return true;
  const forwardedHost = request.headers.get("x-forwarded-host");
  if (forwardedHost) {
    const forwardedProto = request.headers.get("x-forwarded-proto") || "https";
    if (origin === `${forwardedProto}://${forwardedHost}`.replace(/\/+$/, "")) {
      return true;
    }
  }
  return false;
}
