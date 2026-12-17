import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { clientIp } from "@/server/sign-in";
import { actor, facilityIn, facilityReady, MANAGER, setFacility } from "@/server/sop";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(async () => ({ ready: await facilityReady(db()) }));
}

/** The Manager SPBE says the facility is ready for a skid tank, or not, with its own code and PIN. */
export function POST(req: Request): Promise<Response> {
  return respond(async () => {
    const input = await body(req, facilityIn);
    const manager = await actor(db(), input, [MANAGER], clientIp(req));
    return { ready: await setFacility(db(), manager, input.ready) };
  });
}
