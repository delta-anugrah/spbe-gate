import { barrierRules, rulesIn, saveBarrierRules } from "@/server/barrier-rules";
import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => barrierRules(db()));
}

export function PUT(req: Request): Promise<Response> {
  return respond(async () => {
    await saveBarrierRules(db(), staffOf(req), await body(req, rulesIn));
    return barrierRules(db());
  });
}
