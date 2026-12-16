import { anprSetup, cameraIn, createCamera } from "@/server/anpr-cameras";
import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => anprSetup(db()));
}

export function POST(req: Request): Promise<Response> {
  return respond(
    async () => createCamera(db(), staffOf(req), await body(req, cameraIn)),
    HTTP.CREATED,
  );
}
