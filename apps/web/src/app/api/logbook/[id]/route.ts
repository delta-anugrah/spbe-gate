import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { steps } from "@/server/logbook";

export function GET(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => steps(db(), await idOf(ctx)));
}
