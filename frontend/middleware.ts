import { NextResponse, type NextRequest } from "next/server";

/** Pages need a session cookie; without one the browser is sent to /login first.
 *  (This is only a convenience redirect - the API checks the session on every request.) */
const PUBLIC = ["/login", "/accept-invite"];

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  if (PUBLIC.some((p) => pathname.startsWith(p)) || req.cookies.get("cbi_session")) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = `?next=${encodeURIComponent(pathname + search)}`;
  return NextResponse.redirect(url);
}

// everything except the API proxy, Next.js internals and static files
export const config = { matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"] };
