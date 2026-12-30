import { cookies } from "next/headers";

import { db } from "@/server/db";
import { body, HTTP, Problem, respond } from "@/server/http";
import { SESSION_COOKIE, sessionCookie, sign } from "@/server/session";
import { clientIp, loginIn, signIn } from "@/server/sign-in";
import { signedIn, signInFailed } from "@/server/staff-events";

export function POST(req: Request): Promise<Response> {
  return respond(async () => {
    const input = await body(req, loginIn);
    const staff = await signIn(db(), input, clientIp(req)).catch((error: unknown) => {
      const wrong = error instanceof Problem && error.status === HTTP.UNAUTHORIZED;
      if (wrong) void signInFailed(input.code);
      throw error;
    });
    void signedIn(staff.id);
    (await cookies()).set(SESSION_COOKIE, sign(staff.id, staff.role), sessionCookie(req));
    return staff;
  });
}
