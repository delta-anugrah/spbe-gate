import { NextResponse, type NextRequest } from "next/server";
import { securityHeaders } from "./platform/headers";
import { isSourceMapPath } from "./platform/source-map-guard";

const NOT_FOUND = 404;

export function proxy(request: NextRequest): NextResponse {
  // Source maps are private (they are moved out after the build); this answers 404 for any that is asked for.
  if (isSourceMapPath(request.nextUrl.pathname))
    return new NextResponse(null, { status: NOT_FOUND });
  const nonce = btoa(crypto.randomUUID());
  // eslint-disable-next-line no-restricted-properties -- Next inlines NODE_ENV at build time; it is not runtime config.
  const development = process.env.NODE_ENV === "development";
  const headers = securityHeaders(nonce, {
    development,
  });
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  // Next reads the nonce from the request CSP and puts it on its own scripts.
  requestHeaders.set("Content-Security-Policy", headers["Content-Security-Policy"] ?? "");
  const response = NextResponse.next({ request: { headers: requestHeaders } });
  for (const [name, value] of Object.entries(headers)) response.headers.set(name, value);
  return response;
}

export const config = {
  matcher: [
    "/(.*)\\.map",
    {
      // client-errors is left out: the proxy would buffer its body up to 10 MB before the route's own 16 KiB cap.
      source: "/((?!_next/static|_next/image|favicon.ico|client-errors$).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
