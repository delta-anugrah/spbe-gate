import { db } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { createReader, readerIn, rfidSetup } from "@/server/rfid-readers";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => rfidSetup(db()));
}

export function POST(req: Request): Promise<Response> {
  return respond(
    async () => createReader(db(), staffOf(req), await body(req, readerIn)),
    HTTP.CREATED,
  );
}
