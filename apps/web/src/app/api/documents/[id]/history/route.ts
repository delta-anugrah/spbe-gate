import { db } from "@/server/db";
import { documentHistory } from "@/server/document-edits";
import { type IdContext, idOf, respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(_req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => documentHistory(db(), await idOf(ctx)));
}
