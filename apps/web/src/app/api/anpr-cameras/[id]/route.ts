import { cameraIn, deleteCamera, updateCamera } from "@/server/anpr-cameras";
import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";

export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () =>
    updateCamera(db(), staffOf(req), await idOf(ctx), await body(req, cameraIn)),
  );
}

export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return respond(async () => deleteCamera(db(), staffOf(req), await idOf(ctx)));
}
