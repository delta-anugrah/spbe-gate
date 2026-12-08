import type { GateSwitches } from "@/lib/gate-settings";

export const LOG_COLUMNS = [
  "time",
  "plate",
  "lane",
  "company",
  "document",
  "crew",
  "transaction",
  "outcome",
] as const;

export type LogColumn = (typeof LOG_COLUMNS)[number];

/** The columns Setelan Gate keeps: no Dokumen without its document check, no GR/GI without the exit check. */
export const logColumns = (sw: GateSwitches | null): LogColumn[] =>
  LOG_COLUMNS.filter(
    (c) => (c !== "document" || sw?.doc_check) && (c !== "transaction" || sw?.exit_check),
  );
