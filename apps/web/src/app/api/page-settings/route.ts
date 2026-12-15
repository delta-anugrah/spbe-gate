import { db } from "@/server/db";
import { pagesIn, pagesOff, savePagesOff } from "@/server/page-settings";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => pagesOff(db()));
}

export function PUT(req: Request): Promise<Response> {
  return respond(async () => {
    await savePagesOff(db(), staffOf(req), await body(req, pagesIn));
    return pagesOff(db());
  });
}
