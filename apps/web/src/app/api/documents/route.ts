import { db } from "@/server/db";
import { createDocument, documentIn, listDocuments } from "@/server/documents";
import { body, HTTP, respond } from "@/server/http";
import { normalizePlate } from "@/server/plates";
import { staffOf } from "@/server/session";
import { recorded } from "@/server/staff-events";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listDocuments(db()));
}

export function POST(req: Request): Promise<Response> {
  const hand = { staff: staffOf(req), plates: normalizePlate };
  const create = async () => createDocument(db(), await body(req, documentIn), hand);
  return recorded(req, respond(create, HTTP.CREATED));
}
