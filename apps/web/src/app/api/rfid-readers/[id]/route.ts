import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { deleteReader, readerIn, updateReader } from "@/server/rfid-readers";
import { staffOf } from "@/server/session";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () =>
    updateReader(db(), staffOf(req), await idOf(ctx), await body(req, readerIn)),
  );
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deleteReader(db(), staffOf(req), await idOf(ctx)));
}
