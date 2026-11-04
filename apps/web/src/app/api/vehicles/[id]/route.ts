import { db } from "@/server/db";
import { type IdContext, idOf, respond } from "@/server/http";
import { deleteVehicle } from "@/server/vehicles";

export function DELETE(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deleteVehicle(db(), await idOf(ctx)));
}
