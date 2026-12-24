import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { deleteVisit } from "@/server/logbook";
import { staffOf } from "@/server/session";

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deleteVisit(db(), await idOf(ctx), staffOf(req)));
}
