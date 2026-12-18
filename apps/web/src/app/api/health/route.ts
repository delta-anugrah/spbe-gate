import { systemClock } from "@spbe-gate/core";

import { cloudHealth } from "@/server/cloud";
import { processUrl } from "@/server/config";

// The edge's health plus `cloud_online`, agen-lokasi's heartbeat: an empty outbox alone kept the Cloud light green offline
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const [edge, cloud] = await Promise.all([
    fetch(processUrl("/health"), { signal: req.signal })
      .then(async (res) => (res.ok ? ((await res.json()) as Record<string, unknown>) : null))
      .catch(() => null),
    cloudHealth(),
  ]);
  if (!edge) return Response.json({ detail: { reason: "PROCESS_DOWN" } }, { status: 502 });
  // checked_at: the PC's clock, so "N dtk lalu" never leans on the tablet's
  return Response.json({ ...edge, ...cloud, checked_at: systemClock.now().toISOString() });
}
