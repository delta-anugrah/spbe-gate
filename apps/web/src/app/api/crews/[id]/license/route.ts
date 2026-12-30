import { licenseIn, setLicense } from "@/server/crews";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { recorded } from "@/server/staff-events";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => setLicense(db(), await idOf(ctx), await body(req, licenseIn))),
  );
}
