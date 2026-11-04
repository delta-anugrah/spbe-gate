import { companyIn, createCompany, listCompanies } from "@/server/companies";
import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listCompanies(db()));
}

export function POST(req: Request): Promise<Response> {
  return respond(async () => createCompany(db(), await body(req, companyIn)), HTTP.CREATED);
}
