import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { facilityIn, facilityReady, setFacility, signedIn } from "@/server/sop";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(async () => ({ ready: await facilityReady(db()) }));
}

/** The signed-in gate keeper says the facility is ready for a skid tank, or not. */
export function POST(req: Request): Promise<Response> {
  return respond(async () => {
    const input = await body(req, facilityIn);
    const by = await signedIn(db(), staffOf(req));
    return { ready: await setFacility(db(), by, input.ready) };
  });
}
