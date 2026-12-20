import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME, verifySignedToken } from "@/lib/auth";

const PUBLIC_PATHS = new Set([
  "/login",
  "/r",
  "/manifest.webmanifest",
  "/sw.js",
  "/favicon.ico",
  "/api/auth/login",
  "/api/auth/logout",
  "/api/youtube/callback",
]);

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (
    PUBLIC_PATHS.has(pathname) ||
    pathname.startsWith("/_next/") ||
    pathname.startsWith("/icons/") ||
    pathname.startsWith("/r/")
  ) {
    return NextResponse.next();
  }

  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  const session = await verifySignedToken(token);

  if (!session) {
    if (pathname.startsWith("/api/")) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    const loginUrl = new URL("/login", request.url);
    if (pathname !== "/") {
      loginUrl.searchParams.set("next", pathname === "/editorial" ? pathname + request.nextUrl.search : pathname);
    }
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image).*)"],
};
