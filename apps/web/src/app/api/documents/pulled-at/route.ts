import { db } from "@/server/db";
import { pulledAt } from "@/server/documents";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => pulledAt(db()));
}
