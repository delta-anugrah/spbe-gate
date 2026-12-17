import { z } from "zod";

import { processUrl } from "@/server/config";
import { db } from "@/server/db";
import { body, HTTP, parse, Problem, respond } from "@/server/http";
import { clientIp } from "@/server/sign-in";
import { actor, decideIn, MANAGER } from "@/server/sop";

export const dynamic = "force-dynamic";

const LANE = z.string().regex(/^[A-Za-z0-9_-]{1,20}$/);

/** The Manager SPBE's answer to a HOLD on the gate keeper's tablet: its own code and PIN, then the edge's override in its name. */
export function POST(req: Request, ctx: { params: Promise<{ lane: string }> }): Promise<Response> {
  return respond(async () => {
    const lane = parse(LANE, (await ctx.params).lane);
    const input = await body(req, decideIn);
    const manager = await actor(db(), input, [MANAGER], clientIp(req));
    const res = await fetch(processUrl(`/lanes/${encodeURIComponent(lane)}/override`), {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-staff-id": manager.id },
      body: JSON.stringify({ action: input.action, reason: input.reason }),
    }).catch(() => {
      throw new Problem(HTTP.BAD_GATEWAY, "PROCESS_DOWN");
    });
    const json: unknown = await res.json().catch(() => undefined);
    if (res.ok) return json;
    const reason = z.object({ detail: z.object({ reason: z.string() }) }).safeParse(json);
    throw new Problem(res.status, reason.success ? reason.data.detail.reason : "PROCESS_DOWN");
  });
}
