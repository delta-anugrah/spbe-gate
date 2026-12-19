import { db } from "@/server/db";
import { respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { cloudAs } from "@/server/tag-cloud";
import { uploadTags } from "@/server/vehicles";

export const dynamic = "force-dynamic";

/** Developer only (tag-rfid): the tags made here before the cloud registered tags go to it once. */
export function POST(req: Request): Promise<Response> {
  return respond(async () => uploadTags(db(), await cloudAs(staffOf(req))));
}
