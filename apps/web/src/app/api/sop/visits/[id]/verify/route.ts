import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { clientIp } from "@/server/sign-in";
import { actor, actorIn, KEPALA_REGU, verifyLoad } from "@/server/sop";

/** The Kepala Regu verifies an agent truck's load with its own code and PIN. */
export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const id = await idOf(ctx);
    const by = await actor(db(), await body(req, actorIn), [KEPALA_REGU], clientIp(req));
    await verifyLoad(db(), id, by);
  });
}
