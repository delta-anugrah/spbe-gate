import { agenTarikDokumen } from "@/server/agen";
import { respond } from "@/server/http";

export const dynamic = "force-dynamic";

/** "Tarik sekarang": agen-lokasi pulls the SPA/LO from the cloud now instead of at its next minute. */
export function POST(): Promise<Response> {
  return respond(() => agenTarikDokumen());
}
