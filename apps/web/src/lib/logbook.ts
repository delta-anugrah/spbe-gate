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

/** A barrier button pressed by hand outside any pass (Palang Darurat, Perangkat's tab Palang): a gate_events BARRIER row with no attempt. */
export type LogPress = {
  id: string;
  ts: string;
  lane: string;
  payload: Record<string, unknown>; // source, action, which, result, staff_id (edge api/barrier.py); reason on rows before 2026-12-22
  staff: string | null; // the staff's name, null when unknown
};

/** The Logbook of a day: its visits, apart the passes that became no visit, and the barrier presses by hand. */
export type Logbook = { visits: LogVisit[]; attempts: LogAttempt[]; presses: LogPress[] };

export type LogStep = { type: string; payload: Record<string, unknown>; ts: string };
