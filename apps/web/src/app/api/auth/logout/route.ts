import { cookies } from "next/headers";

import { respond } from "@/server/http";
import { SESSION_COOKIE, staffOf } from "@/server/session";
import { signedOut } from "@/server/staff-events";

export function POST(req: Request): Promise<Response> {
  return respond(async () => {
    (await cookies()).delete(SESSION_COOKIE);
    void signedOut(staffOf(req));
  });
}
