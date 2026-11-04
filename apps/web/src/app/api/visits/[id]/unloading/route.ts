import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { readingIn, recordUnloading } from "@/server/visits";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const reading = { ...(await body(req, readingIn)), by: staffOf(req) };
    return recordUnloading(db(), await idOf(ctx), reading);
  });
}
