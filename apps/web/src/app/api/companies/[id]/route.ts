import { companyDetail, deleteCompany, renameCompany, renameIn } from "@/server/companies";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { recorded } from "@/server/staff-events";

export function GET(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => companyDetail(db(), await idOf(ctx)));
}

export function PATCH(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => renameCompany(db(), await idOf(ctx), await body(req, renameIn))),
  );
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => deleteCompany(db(), await idOf(ctx))),
  );
}
