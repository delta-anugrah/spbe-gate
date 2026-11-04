import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { deactivateStaff } from "@/server/staff-admin";

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deactivateStaff(db(), await idOf(ctx), staffOf(req)));
}
