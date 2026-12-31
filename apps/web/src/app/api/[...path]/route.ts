// relative, not @/: its unit test (server/edge-path.test.ts) runs under vitest, which has no @ alias
import { processUrl } from "../../../server/config";
import { safeSegments } from "../../../server/edge-path";
import { recorded } from "../../../server/staff-events";

// the /api routes with no handler here go on to the edge processing service, streamed both ways
export const dynamic = "force-dynamic";

const HOP = ["host", "connection", "content-length", "transfer-encoding", "content-encoding"];

type Context = { params: Promise<{ path: string[] }> };

async function send(req: Request, ctx: Context): Promise<Response> {
  // a segment that would move the rebuilt path (%2e%2e, %2f) was refused by the proxy already; refused again here
  const path = safeSegments((await ctx.params).path);
  // the web server's own call (server/anpr-cameras.ts), audited there: never straight from a browser
  if (path === null || path[0] === "anpr-secrets")
    return Response.json({ detail: { reason: "NOT_FOUND" } }, { status: 404 });
  const target = processUrl(`/${path.map(encodeURIComponent).join("/")}${new URL(req.url).search}`);
  const headers = new Headers(req.headers);
  HOP.forEach((h) => headers.delete(h));
  const init: RequestInit & { duplex?: "half" } = {
    method: req.method,
    headers,
    signal: req.signal, // the tablet closing a camera stream closes it on the edge too
    redirect: "manual",
  };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = req.body;
    init.duplex = "half";
  }
  try {
    const res = await fetch(target, init);
    const out = new Headers(res.headers);
    HOP.forEach((h) => out.delete(h));
    return new Response(res.body, { status: res.status, headers: out });
  } catch {
    if (req.signal.aborted) return new Response(null, { status: 499 });
    return Response.json({ detail: { reason: "PROCESS_DOWN" } }, { status: 502 });
  }
}

const forward = (req: Request, ctx: Context): Promise<Response> => recorded(req, send(req, ctx));

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const DELETE = forward;
