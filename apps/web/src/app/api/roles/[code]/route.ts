import { db } from "@/server/db";
import { body, parse, respond } from "@/server/http";
import { deleteRole, renameIn, renameRole, roleCode } from "@/server/roles";
import { staffOf } from "@/server/session";

type Context = { params: Promise<{ code: string }> };

const codeOf = async (ctx: Context): Promise<string> => parse(roleCode, (await ctx.params).code);

export function PATCH(req: Request, ctx: Context): Promise<Response> {
  return respond(async () => {
    const { name } = await body(req, renameIn);
    return renameRole(db(), staffOf(req), await codeOf(ctx), name);
  });
}

export function DELETE(req: Request, ctx: Context): Promise<Response> {
  return respond(async () => deleteRole(db(), staffOf(req), await codeOf(ctx)));
}
