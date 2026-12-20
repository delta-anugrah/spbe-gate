import { agenTarikDokumen } from "@/server/agen";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

/** "Tarik data": agen-lokasi pulls the SPA/LO and the masters from the cloud now instead of at its next minute. */
export function POST(): Promise<Response> {
  return respond(() => agenTarikDokumen());
}
