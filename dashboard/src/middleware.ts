import { NextResponse, type NextRequest } from "next/server";

// DNS-rebinding guard. The website only answers when it's addressed as this Mac. A page on another
// site that re-points its domain at 127.0.0.1 arrives with its own Host header and is refused here,
// before the /api proxy (which would otherwise rewrite Host to localhost:8000 and slip past the API's check).
const HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

export function middleware(req: NextRequest) {
  const raw = req.headers.get("host") ?? "";
  const host = raw.startsWith("[") ? raw.slice(0, raw.indexOf("]") + 1) : raw.split(":")[0];
  if (!HOSTS.has(host.toLowerCase())) {
    return new NextResponse("Not allowed", { status: 403 });
  }
  return NextResponse.next();
}

export const config = { matcher: "/:path*" };
