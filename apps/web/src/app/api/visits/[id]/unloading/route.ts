import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { readingIn, recordUnloading } from "@/server/visits";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => recordUnloading(db(), await idOf(ctx), await body(req, readingIn)));
}
