import { NextResponse, type NextRequest } from "next/server";
import { securityHeaders } from "./platform/headers";
import { isSourceMapPath } from "./platform/source-map-guard";
import { authorize } from "./server/auth-gate";
import { unversioned } from "./server/edge-path";
import { STAFF_HEADER } from "./server/session";

const NOT_FOUND = 404;
// the face check may use the tablet's own camera (this origin only); the template's headers allow none
const PERMISSIONS = "camera=(self), microphone=(), geolocation=()";

/** The request on its way, told who signed in (only the proxy sets the staff header) and its CSP nonce. */
function pass(
  request: NextRequest,
  staff: string | null,
  csp: string,
  nonce: string,
): NextResponse {
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  // Next reads the nonce from the request CSP and puts it on its own scripts.
  requestHeaders.set("Content-Security-Policy", csp);
  requestHeaders.delete(STAFF_HEADER);
  if (staff) requestHeaders.set(STAFF_HEADER, staff);
  const init = { request: { headers: requestHeaders } };
  const path = unversioned(request.nextUrl.pathname); // the same path authorize judged
  if (path === request.nextUrl.pathname) return NextResponse.next(init);
  const url = request.nextUrl.clone();
  url.pathname = path;
  return NextResponse.rewrite(url, init);
}

export async function proxy(request: NextRequest): Promise<NextResponse> {
  // Source maps are private (they are moved out after the build); this answers 404 for any that is asked for.
  if (isSourceMapPath(request.nextUrl.pathname))
    return new NextResponse(null, { status: NOT_FOUND });
  const nonce = btoa(crypto.randomUUID());
  // eslint-disable-next-line no-restricted-properties -- Next inlines NODE_ENV at build time; it is not runtime config.
  const development = process.env.NODE_ENV === "development";
  const headers: Record<string, string> = securityHeaders(nonce, { development });
  const staff = await authorize(request);
  const response =
    staff instanceof NextResponse
      ? staff
      : pass(request, staff, headers["Content-Security-Policy"] ?? "", nonce);
  for (const [name, value] of Object.entries(headers)) response.headers.set(name, value);
  response.headers.set("Permissions-Policy", PERMISSIONS);
  return response;
}

export const config = {
  matcher: [
    "/(.*)\\.map",
    // every API call, prefetch headers or not: none may skip the sign-in check
    "/api/:path*",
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
