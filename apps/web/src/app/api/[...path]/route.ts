import { processUrl } from "@/server/config";

// Everything under /api this app does not answer itself goes on to the edge's processing service
// (FastAPI: camera streams, ANPR, face, gate lanes), streamed both ways. Its URL is read at run
// time (EDGE_PROCESS_URL), not baked into the build.
export const dynamic = "force-dynamic";

const HOP = ["host", "connection", "content-length", "transfer-encoding", "content-encoding"];

async function forward(
  req: Request,
  ctx: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const { path } = await ctx.params;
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

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const DELETE = forward;
