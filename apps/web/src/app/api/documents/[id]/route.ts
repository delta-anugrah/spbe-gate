import { db } from "@/server/db";
import { editDocument } from "@/server/document-edits";
import { editIn } from "@/server/documents";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { normalizePlate } from "@/server/plates";
import { staffOf } from "@/server/session";

export function PATCH(req: Request, ctx: IdContext): Promise<Response> {
  const hand = { staff: staffOf(req), plates: normalizePlate };
  return respond(async () => editDocument(db(), await idOf(ctx), await body(req, editIn), hand));
}
