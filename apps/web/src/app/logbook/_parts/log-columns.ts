import type { GateSwitches } from "@/lib/gate-settings";

export const VISIT_COLUMNS = [
  "plate",
  "company",
  "document",
  "crew",
  "in",
  "out",
  "duration",
  "transaction",
  "status",
] as const;

export type VisitColumn = (typeof VISIT_COLUMNS)[number];

export const ATTEMPT_COLUMNS = ["time", "plate", "lane", "outcome"] as const;

export type AttemptColumn = (typeof ATTEMPT_COLUMNS)[number];

export const PRESS_COLUMNS = ["time", "lane", "event"] as const;

export type PressColumn = (typeof PRESS_COLUMNS)[number];

/** The visit columns Setelan Gate keeps: no Dokumen without its document check, no GR/GI without the exit check. */
export const visitColumns = (sw: GateSwitches | null): VisitColumn[] =>
  VISIT_COLUMNS.filter(
    (c) => (c !== "document" || sw?.doc_check) && (c !== "transaction" || sw?.exit_check),
  );
