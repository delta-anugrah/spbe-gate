import { db } from "@/server/db";
import { deleteDocument, editDocument } from "@/server/document-edits";
import { editIn } from "@/server/documents";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { normalizePlate } from "@/server/plates";
import { staffOf } from "@/server/session";
import { recorded } from "@/server/staff-events";

export function PATCH(req: Request, ctx: IdContext): Promise<Response> {
  const hand = { staff: staffOf(req), plates: normalizePlate };
  return recorded(
    req,
    respond(async () => editDocument(db(), await idOf(ctx), await body(req, editIn), hand)),
  );
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => deleteDocument(db(), await idOf(ctx), staffOf(req))),
  );
}
