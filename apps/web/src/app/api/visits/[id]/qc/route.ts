import { systemClock } from "@spbe-gate/core";

import { dataDir } from "@/server/config";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { qcIn, recordQc } from "@/server/visits";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  const files = { dataDir: dataDir(), clock: systemClock };
  return respond(async () => recordQc(db(), await idOf(ctx), await body(req, qcIn), files));
}
