import { systemClock } from "@spbe-gate/core";

import { db } from "@/server/db";
import { deviceOutages, outageQuery } from "@/server/device-outages";
import { query, respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(req: Request): Promise<Response> {
  return respond(async () => deviceOutages(db(), query(req, outageQuery), systemClock));
}
