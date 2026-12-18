import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { signedIn, verifyLoad } from "@/server/sop";

/** The signed-in gate keeper checked an agent truck's load. */
export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const id = await idOf(ctx);
    await verifyLoad(db(), id, await signedIn(db(), staffOf(req)));
  });
}
