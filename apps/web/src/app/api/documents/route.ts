import { db } from "@/server/db";
import { createDocument, documentIn, listDocuments } from "@/server/documents";
import { body, HTTP, respond } from "@/server/http";
import { normalizePlate } from "@/server/plates";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => listDocuments(db()));
}

export function POST(req: Request): Promise<Response> {
  const create = async () => createDocument(db(), await body(req, documentIn), normalizePlate);
  return respond(create, HTTP.CREATED);
}
