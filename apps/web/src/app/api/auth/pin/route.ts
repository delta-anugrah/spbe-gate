import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { changeOwnPin, ownPinIn } from "@/server/staff-admin";

/** The signed-in staff's own PIN, from the account page; any role. */
export function PUT(req: Request): Promise<Response> {
  return respond(async () => changeOwnPin(db(), staffOf(req), await body(req, ownPinIn)));
}
