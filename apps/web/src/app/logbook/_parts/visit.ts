import type { LogAttempt, LogVisit } from "@/lib/logbook";

import type { AttemptColumn, VisitColumn } from "./log-columns";

export type VisitStatus = "PASSING" | LogVisit["state"];

export const STATUS_TONE: Record<VisitStatus, string> = {
  PASSING: "warn",
  IN_SITE: "",
  COMPLETED: "ok",
  CANCELLED: "bad",
};

const MINUTE_MS = 60_000;

/** Waiting to pass while its last pass holds the barrier open, else the visit's own state. */
export const visitStatus = (v: Pick<LogVisit, "state" | "passing">): VisitStatus =>
  v.passing && v.state !== "CANCELLED" ? "PASSING" : v.state;

/** Whole minutes from entry to exit, or to `now` while inside; never below 0. */
export function durationMinutes(
  v: Pick<LogVisit, "gate_in_at" | "gate_out_at">,
  now: Date,
): number {
  const end = v.gate_out_at ? new Date(v.gate_out_at) : now;
  return Math.max(0, Math.floor((end.getTime() - new Date(v.gate_in_at).getTime()) / MINUTE_MS));
}

/** The day's header counts: visits, those inside (passing in too), those done. */
export function visitSummary(visits: Pick<LogVisit, "state">[]) {
  return {
    visits: visits.length,
    inside: visits.filter((v) => v.state === "IN_SITE").length,
    done: visits.filter((v) => v.state === "COMPLETED").length,
  };
}

/** What each visit column sorts by; the duration at `now`. */
export const visitValue = (now: Date): Record<VisitColumn, (v: LogVisit) => string | number> => ({
  plate: (v) => v.plate,
  company: (v) => v.company,
  document: (v) => v.document ?? "",
  crew: (v) => v.crew ?? "",
  in: (v) => v.gate_in_at,
  out: (v) => v.gate_out_at ?? "",
  duration: (v) => durationMinutes(v, now),
  transaction: (v) => v.transaction?.qty ?? -1,
  status: (v) => visitStatus(v),
});

export const visitText = (v: LogVisit): string =>
  [v.plate, v.company, v.document, v.crew].filter(Boolean).join(" ");

export const ATTEMPT_VALUE: Record<AttemptColumn, (a: LogAttempt) => string | number> = {
  time: (a) => a.started_at,
  plate: (a) => a.plate ?? "",
  lane: (a) => a.lane,
  outcome: (a) => a.outcome ?? "AT_GATE",
};

export const attemptText = (a: LogAttempt): string => [a.plate, a.lane].filter(Boolean).join(" ");
