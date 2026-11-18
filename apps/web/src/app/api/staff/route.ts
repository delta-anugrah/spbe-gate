import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { createStaff, listStaff, staffIn } from "@/server/staff-admin";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listStaff(db()));
}

export function POST(req: Request): Promise<Response> {
  return respond(
    async () => createStaff(db(), staffOf(req), await body(req, staffIn)),
    HTTP.CREATED,
  );
}
