import type { Document } from "@/lib/api";

export type DocState = "CANCELLED" | "CONSUMED" | "IN_USE" | "NOT_YET" | "EXPIRED" | "ACTIVE";

export const DOC_TONE: Record<DocState, "ok" | "warn" | "bad"> = {
  CANCELLED: "bad",
  CONSUMED: "ok",
  IN_USE: "warn",
  NOT_YET: "warn",
  EXPIRED: "bad",
  ACTIVE: "ok",
};

/** Where a document stands at `nowMs`, by the rules the gate matches documents with (repo.active_documents). */
export function docState(
  d: Pick<Document, "status" | "valid_from" | "valid_to">,
  nowMs: number,
): DocState {
  if (d.status !== "OPEN") return d.status;
  if (nowMs < Date.parse(d.valid_from)) return "NOT_YET";
  if (nowMs > Date.parse(d.valid_to)) return "EXPIRED";
  return "ACTIVE";
}

/** A history value as shown: a "Jumlah" of 0 is a document without a quantity (`none`), from the gate or the cloud. */
export function historyValue(field: string, value: string | number | null, none: string): string {
  const text = value === null ? "-" : String(value);
  return field === "Jumlah" && text.trim() !== "" && Number(text) === 0 ? none : text;
}
