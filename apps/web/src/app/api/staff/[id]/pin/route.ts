import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { pinIn, setPin } from "@/server/staff-admin";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => setPin(db(), await idOf(ctx), await body(req, pinIn), staffOf(req)));
}
