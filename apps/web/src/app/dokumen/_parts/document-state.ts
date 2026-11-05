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
