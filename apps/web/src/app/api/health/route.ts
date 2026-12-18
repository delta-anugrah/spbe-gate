import { cloudOnline } from "@/server/cloud";
import { processUrl } from "@/server/config";

// The edge's health plus `cloud_online`, agen-lokasi's heartbeat: an empty outbox alone kept the Cloud light green offline
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const [edge, cloud_online] = await Promise.all([
    fetch(processUrl("/health"), { signal: req.signal })
      .then(async (res) => (res.ok ? ((await res.json()) as Record<string, unknown>) : null))
      .catch(() => null),
    cloudOnline(),
  ]);
  if (!edge) return Response.json({ detail: { reason: "PROCESS_DOWN" } }, { status: 502 });
  return Response.json({ ...edge, cloud_online });
}
