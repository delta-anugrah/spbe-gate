import { listCompanies } from "@/server/companies";
import { db } from "@/server/db";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listCompanies(db()));
}
