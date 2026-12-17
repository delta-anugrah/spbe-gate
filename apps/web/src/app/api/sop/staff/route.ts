import { db } from "@/server/db";
import { query, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { holders, holdersIn } from "@/server/sop";

export const dynamic = "force-dynamic";

/** Who may act as a SOP step's role, for the code picker on the signed-in gate keeper's tablet: name, code and role only. */
export function GET(req: Request): Promise<Response> {
  return respond(async () => {
    staffOf(req);
    return holders(db(), query(req, holdersIn).role);
  });
}
