import { cookies } from "next/headers";

import { respond } from "@/server/http";
import { SESSION_COOKIE } from "@/server/session";

export function POST(): Promise<Response> {
  return respond(async () => {
    (await cookies()).delete(SESSION_COOKIE);
  });
}
