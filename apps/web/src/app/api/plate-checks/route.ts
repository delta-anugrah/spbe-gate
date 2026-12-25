import { systemClock } from "@spbe-gate/core";

import { db } from "@/server/db";
import { query, respond } from "@/server/http";
import { logbookQuery } from "@/server/logbook";
import { plateChecks } from "@/server/plate-checks";

export const dynamic = "force-dynamic";

export function GET(req: Request): Promise<Response> {
  return respond(async () => plateChecks(db(), query(req, logbookQuery).day ?? null, systemClock));
}
