import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { extraRolesIn, setExtraRoles } from "@/server/sop";

// Petugas EDIT reaches this route through the proxy; setExtraRoles itself refuses all but a Developer
export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const { roles } = await body(req, extraRolesIn);
    await setExtraRoles(db(), staffOf(req), await idOf(ctx), roles);
  });
}
