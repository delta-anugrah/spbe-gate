import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { normalizeTypedPlate } from "@/server/plates";
import { staffOf } from "@/server/session";
import { createVehicle, listVehicles, vehicleIn } from "@/server/vehicles";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listVehicles(db()));
}

export function POST(req: Request): Promise<Response> {
  const create = async () =>
    createVehicle(db(), await body(req, vehicleIn), normalizeTypedPlate, staffOf(req));
  return respond(create, HTTP.CREATED);
}
