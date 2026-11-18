import { agenStatus } from "@/server/agen";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

export function GET(): Promise<Response> {
  return respond(() => agenStatus());
}
