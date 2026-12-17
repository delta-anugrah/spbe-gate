import type { Visit } from "./api";

/** A visit on the Logbook: the passes that opened and closed it, and how they went. */
export type LogVisit = Visit & {
  in_attempt_id: string;
  out_attempt_id: string | null;
  lane_in: string | null;
  lane_out: string | null;
  passing: boolean; // its last pass opened the barrier, the loop is not clear yet
  manual: boolean; // a gate keeper allowed a HOLD on the way in or out
};

/** A pass that opened or closed no visit: turned away, backed off, or still at the gate. */
export type LogAttempt = {
  id: string;
  lane: string;
  direction: "IN" | "OUT";
  started_at: string;
  ended_at: string | null;
  outcome: "PASSED" | "REJECTED" | "ABANDONED" | null; // null: still at the gate
  flags: string[];
  plate: string | null;
  vehicle_type: string | null;
};

/** How the Logbook lists a day: newest pass first (the default) or oldest first. */
export const LOG_ORDERS = ["newest", "oldest"] as const;
export type LogOrder = (typeof LOG_ORDERS)[number];

/** The Logbook of a day: its visits, and apart the passes that became no visit. */
export type Logbook = { visits: LogVisit[]; attempts: LogAttempt[] };

export type LogStep = { type: string; payload: Record<string, unknown>; ts: string };
