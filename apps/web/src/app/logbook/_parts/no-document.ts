import type { LogStep } from "@/lib/logbook";

/** "Lanjut tanpa dokumen" (reason NO_DOCUMENT): who went on, the staff code the edge put in payload.typed; otherwise null. */
export function noDocumentBy(p: LogStep["payload"]): string | null {
  const typed = p.typed as { user_code?: unknown } | undefined;
  const by = p.reason === "NO_DOCUMENT" ? typed?.user_code : undefined;
  return typeof by === "string" ? by : null;
}

/** A step's reason text, followed by who went on without a document when it is that step. */
export function withNoDocumentBy(reason: string, p: LogStep["payload"]): string {
  const by = noDocumentBy(p);
  return by === null ? reason : `${reason}, ${by}`;
}
