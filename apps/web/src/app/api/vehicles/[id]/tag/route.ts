import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { setTag, tagIn } from "@/server/vehicles";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => setTag(db(), await idOf(ctx), (await body(req, tagIn)).epc));
}
