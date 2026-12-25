import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { deletePass, steps } from "@/server/logbook";
import { staffOf } from "@/server/session";

export function GET(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => steps(db(), await idOf(ctx)));
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deletePass(db(), await idOf(ctx), staffOf(req)));
}
