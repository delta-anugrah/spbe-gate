import { db } from "@/server/db";
import { gateSwitches } from "@/server/gate-settings";
import { HTTP, type IdContext, idOf, Problem, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { postGi } from "@/server/sop";
import { findStaff } from "@/server/staff";

/** The gate keeper's Good Issue of a counted agent truck: to the cloud with gi_cloud on, else queued in manual mode. */
export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const id = await idOf(ctx);
    const by = await findStaff(db(), staffOf(req));
    if (by === null) throw new Problem(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
    return postGi(db(), id, by, { cloud: (await gateSwitches(db())).gi_cloud });
  });
}
