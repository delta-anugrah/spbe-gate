import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { recorded } from "@/server/staff-events";
import { deleteVehicle, detailsIn, setDetails } from "@/server/vehicles";

export function PATCH(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => setDetails(db(), await idOf(ctx), await body(req, detailsIn))),
  );
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => deleteVehicle(db(), await idOf(ctx))),
  );
}
