import { passwordIn, setCameraPassword } from "@/server/anpr-cameras";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => {
    const { password } = await body(req, passwordIn);
    await setCameraPassword(db(), staffOf(req), { id: await idOf(ctx), password });
  });
}
