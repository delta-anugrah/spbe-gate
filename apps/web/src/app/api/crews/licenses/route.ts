import { listLicenses } from "@/server/crews";
import { db } from "@/server/db";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

// the crews themselves come from the edge processing service (GET /crews, with their faces)
export function GET(): Promise<Response> {
  return respond(() => listLicenses(db()));
}
