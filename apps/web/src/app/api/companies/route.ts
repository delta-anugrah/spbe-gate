import { companyIn, createCompany, listCompanies } from "@/server/companies";
import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { recorded } from "@/server/staff-events";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listCompanies(db()));
}

export function POST(req: Request): Promise<Response> {
  return recorded(
    req,
    respond(async () => createCompany(db(), await body(req, companyIn)), HTTP.CREATED),
  );
}
