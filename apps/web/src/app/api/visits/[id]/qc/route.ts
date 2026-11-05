import { systemClock } from "@spbe-gate/core";

import { dataDir } from "@/server/config";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { qcIn, recordQc } from "@/server/visits";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  const files = { dataDir: dataDir(), clock: systemClock };
  return respond(async () => {
    const qc = { ...(await body(req, qcIn)), by: staffOf(req) };
    return recordQc(db(), await idOf(ctx), qc, files);
  });
}
