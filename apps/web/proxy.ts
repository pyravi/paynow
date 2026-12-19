import { NextResponse, type NextRequest } from "next/server";

// UX guard only: real authentication and authorization are enforced by the backend on every API call.
export function proxy(req: NextRequest) {
  if (!req.cookies.has("bbps_session")) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/admin/:path*", "/merchant/:path*"] };
