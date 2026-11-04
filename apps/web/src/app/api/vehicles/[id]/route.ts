import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { deleteVehicle, detailsIn, setDetails } from "@/server/vehicles";

export function PATCH(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => setDetails(db(), await idOf(ctx), await body(req, detailsIn)));
}

export function DELETE(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deleteVehicle(db(), await idOf(ctx)));
}
