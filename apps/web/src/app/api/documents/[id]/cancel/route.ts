import { db } from "@/server/db";
import { cancelDocument } from "@/server/document-edits";
import { cancelIn } from "@/server/documents";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export function POST(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () =>
    cancelDocument(db(), await idOf(ctx), await body(req, cancelIn), staffOf(req)),
  );
}
