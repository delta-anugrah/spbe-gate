import { db } from "@/server/db";
import { cancelDocument } from "@/server/document-edits";
import { cancelIn } from "@/server/documents";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { recorded } from "@/server/staff-events";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () =>
      cancelDocument(db(), await idOf(ctx), await body(req, cancelIn), staffOf(req)),
    ),
  );
}
