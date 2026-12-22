import { readAreaIn, setCameraReadArea } from "@/server/anpr-cameras";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const { area } = await body(req, readAreaIn);
    await setCameraReadArea(db(), staffOf(req), await idOf(ctx), area);
  });
}
