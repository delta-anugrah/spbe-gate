import { db } from "@/server/db";
import { gateSwitches, saveGateSwitches, switchesIn } from "@/server/gate-settings";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => gateSwitches(db()));
}

export function PUT(req: Request): Promise<Response> {
  return respond(async () => {
    await saveGateSwitches(db(), staffOf(req), await body(req, switchesIn));
    return gateSwitches(db());
  });
}
