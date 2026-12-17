import { db } from "@/server/db";
import { gateSwitches } from "@/server/gate-settings";
import { type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { postGi, signedIn } from "@/server/sop";

/** The gate keeper's Good Issue of a counted agent truck: to the cloud with gi_cloud on, else queued in manual mode. */
export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const id = await idOf(ctx);
    const by = await signedIn(db(), staffOf(req));
    return postGi(db(), id, by, { cloud: (await gateSwitches(db())).gi_cloud });
  });
}
