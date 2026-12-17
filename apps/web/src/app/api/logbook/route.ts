import { systemClock } from "@spbe-gate/core";

import { db } from "@/server/db";
import { query, respond } from "@/server/http";
import { logbook, logbookQuery } from "@/server/logbook";

export function GET(req: Request): Promise<Response> {
  return respond(async () => {
    const { day, order } = query(req, logbookQuery);
    return logbook(db(), day ?? null, systemClock, order);
  });
}
