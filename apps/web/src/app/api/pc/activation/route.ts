import { z } from "zod";

import { agenAktivasi } from "@/server/agen";
import { body, HTTP, respond } from "@/server/http";

export const dynamic = "force-dynamic";

const CODE_MAX = 64; // loose: the screen tidies the code, the agent and the cloud do the real check

const activationIn = z.object({ code: z.string().trim().min(1).max(CODE_MAX) });

export function POST(req: Request): Promise<Response> {
  return respond(async () => agenAktivasi((await body(req, activationIn)).code), HTTP.CREATED);
}
