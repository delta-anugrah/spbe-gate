import { cookies } from "next/headers";

import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { SESSION_COOKIE, sessionCookie, sign } from "@/server/session";
import { clientIp, loginIn, signIn } from "@/server/sign-in";

export function POST(req: Request): Promise<Response> {
  return respond(async () => {
    const staff = await signIn(db(), await body(req, loginIn), clientIp(req));
    (await cookies()).set(SESSION_COOKIE, sign(staff.id, staff.role), sessionCookie(req));
    return staff;
  });
}
