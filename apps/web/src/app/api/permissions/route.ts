import { db } from "@/server/db";
import { body, respond } from "@/server/http";
import { changesIn, matrix, saveMatrix } from "@/server/roles";
import { staffOf } from "@/server/session";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => matrix(db()));
}

export function PUT(req: Request): Promise<Response> {
  return respond(async () => {
    const { changes, actions } = await body(req, changesIn);
    await saveMatrix(db(), staffOf(req), changes, actions);
    return matrix(db());
  });
}
