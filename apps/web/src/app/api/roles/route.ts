import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { createRole, listRoles, roleIn } from "@/server/roles";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listRoles(db()));
}

export function POST(req: Request): Promise<Response> {
  return respond(async () => createRole(db(), staffOf(req), await body(req, roleIn)), HTTP.CREATED);
}
