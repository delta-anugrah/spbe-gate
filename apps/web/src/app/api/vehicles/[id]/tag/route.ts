import { db } from "@/server/db";
import { body, type IdContext, idOf, respond } from "@/server/http";
import { staffOf } from "@/server/session";
import { recorded } from "@/server/staff-events";
import { cloudAs } from "@/server/tag-cloud";
import { loseTag, setTag, tagIn, tagSetIn } from "@/server/vehicles";

// Developer only: features.ts gives /tag to tag-rfid, a developerOnly feature
export function PUT(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => {
      const input = await body(req, tagSetIn);
      return setTag(db(), await idOf(ctx), input, await cloudAs(staffOf(req)));
    }),
  );
}

// one active tag (by epc) is lost: kept as LOST, the gate no longer knows it
export function DELETE(req: Request, ctx: IdContext): Promise<Response> {
  return recorded(
    req,
    respond(async () => {
      const { epc } = await body(req, tagIn);
      return loseTag(db(), await idOf(ctx), epc);
    }),
  );
}
