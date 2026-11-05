import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { loseTag, setTag, tagIn } from "@/server/vehicles";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => setTag(db(), await idOf(ctx), (await body(req, tagIn)).epc));
}

// the active tag is lost: kept as LOST, the gate no longer knows it
export function DELETE(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => loseTag(db(), await idOf(ctx)));
}
