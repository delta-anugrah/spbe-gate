import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { changeRole, roleChangeIn } from "@/server/staff-admin";

// Petugas EDIT reaches this route through the proxy; changeRole itself refuses all but a Developer
export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () =>
    changeRole(db(), staffOf(req), await idOf(ctx), (await body(req, roleChangeIn)).role),
  );
}
