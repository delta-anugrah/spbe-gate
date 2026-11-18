import { db } from "@/server/db";
import { HTTP, Problem, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { findProfile } from "@/server/staff";

export const dynamic = "force-dynamic";

export function GET(req: Request): Promise<Response> {
  return respond(async () => {
    const me = await findProfile(db(), staffOf(req));
    if (me === null) throw new Problem(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
    return me;
  });
}
