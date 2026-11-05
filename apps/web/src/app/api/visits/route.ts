import { db } from "@/server/db";
import { query, respond } from "@/server/http";
import { listVisits, visitsQuery } from "@/server/visits";

export function GET(req: Request): Promise<Response> {
  return respond(async () => listVisits(db(), query(req, visitsQuery)));
}
