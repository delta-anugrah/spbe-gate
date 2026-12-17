import { systemClock } from "@spbe-gate/core";

import { dataDir } from "@/server/config";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { clientIp } from "@/server/sign-in";
import { actor, bastIn, PETUGAS_ADMINISTRASI, recordBast } from "@/server/sop";

/** A skid tank's BAST, by the Petugas Administrasi with its own code and PIN: a photo or the manual form. */
export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const id = await idOf(ctx);
    const input = await body(req, bastIn);
    const by = await actor(db(), input, [PETUGAS_ADMINISTRASI], clientIp(req));
    await recordBast(db(), id, { ...input, by }, { dataDir: dataDir(), clock: systemClock });
  });
}
