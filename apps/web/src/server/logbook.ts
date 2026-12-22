import "server-only";

import type { Clock } from "@spbe-gate/core";
import { z } from "zod";

import type { Visit } from "../lib/api";
import { dayBounds, localDate } from "../lib/days";
import {
  type LogAttempt,
  type Logbook,
  LOG_ORDERS,
  type LogOrder,
  type LogPress,
  type LogStep,
  type LogVisit,
} from "../lib/logbook";
import type { Queryable } from "./db";
import { theSite } from "./site";
import { visitsById } from "./visits";

export const logbookQuery = z.object({
  day: z.iso.date().optional(),
  order: z.enum(LOG_ORDERS).optional(),
});
const DIRECTION: Record<LogOrder, string> = { newest: "DESC", oldest: "ASC" };
type VisitRow = Omit<LogVisit, keyof Visit> & { id: string };

// a visit belongs to the day it entered or left on; passing: its last pass has not ended yet
const VISITS = `
  SELECT vi.id, vi.in_attempt_id, vi.out_attempt_id, li.code AS lane_in, lo.code AS lane_out,
         CASE WHEN vi.out_attempt_id IS NULL THEN ai.outcome IS NULL
              ELSE ao.outcome IS NULL END AS passing,
         ('OVERRIDE' = ANY(vi.flags) OR EXISTS (
            SELECT 1 FROM overrides o WHERE o.action = 'ALLOW'
              AND o.attempt_id IN (vi.in_attempt_id, vi.out_attempt_id))) AS manual
  FROM visits vi
  LEFT JOIN attempts ai ON ai.id = vi.in_attempt_id
  LEFT JOIN lanes li ON li.id = ai.lane_id
  LEFT JOIN attempts ao ON ao.id = vi.out_attempt_id
  LEFT JOIN lanes lo ON lo.id = ao.lane_id
  WHERE vi.deleted_at IS NULL
    AND ((vi.gate_in_at >= $1 AND vi.gate_in_at < $2)
         OR (vi.gate_out_at >= $1 AND vi.gate_out_at < $2))
  ORDER BY vi.gate_in_at`;
const ATTEMPTS = `
  SELECT a.id, l.code AS lane, l.direction, to_json(a.started_at) #>> '{}' AS started_at,
         to_json(a.ended_at) #>> '{}' AS ended_at, a.outcome, a.flags,
         ve.plate_display AS plate, ve.type AS vehicle_type
  FROM attempts a
  JOIN lanes l ON l.id = a.lane_id
  LEFT JOIN vehicles ve ON ve.id = a.vehicle_id
  WHERE a.started_at >= $1 AND a.started_at < $2
    AND NOT EXISTS (SELECT 1 FROM visits vi
                    WHERE vi.in_attempt_id = a.id OR vi.out_attempt_id = a.id)
  ORDER BY a.started_at`;
// a press by hand is recorded outside any pass (edge api/barrier.py _record); ix_gate_events_attempt_ts serves attempt_id IS NULL
const PRESSES = `
  SELECT e.id, to_json(e.ts) #>> '{}' AS ts, l.code AS lane, e.payload, u.name AS staff
  FROM gate_events e
  JOIN lanes l ON l.id = e.lane_id
  LEFT JOIN users u ON u.id::text = e.payload ->> 'staff_id'
  WHERE e.type = 'BARRIER' AND e.attempt_id IS NULL AND e.ts >= $1 AND e.ts < $2
  ORDER BY e.ts`;
const STEPS = `SELECT e.type, e.payload, to_json(e.ts) #>> '{}' AS ts
  FROM gate_events e WHERE e.attempt_id = $1 ORDER BY e.ts`;

/** The gates of the site on `day` (midnight to midnight site time, today by default), newest first unless `order` says oldest: each visit that entered or left that day, the passes that became no visit, and the barrier presses by hand. */
export async function logbook(
  q: Queryable,
  day: string | null,
  clock: Clock,
  order: LogOrder = "newest",
): Promise<Logbook> {
  const { timezone } = await theSite(q);
  const bounds = dayBounds(day ?? localDate(clock.now(), timezone), timezone);
  const dir = DIRECTION[order];
  const rows = (await q.query<VisitRow>(`${VISITS} ${dir}`, bounds)).rows;
  const found = await visitsById(
    q,
    rows.map((r) => r.id),
  );
  const full = new Map(found.map((v) => [v.id, v]));
  const visits = rows.flatMap((r) => {
    const v = full.get(r.id);
    return v ? [{ ...v, ...r }] : [];
  });
  const attempts = (await q.query<LogAttempt>(`${ATTEMPTS} ${dir}`, bounds)).rows;
  const presses = (await q.query<LogPress>(`${PRESSES} ${dir}`, bounds)).rows;
  return { visits, attempts, presses };
}

/** The steps of one pass, in order: state changes, barrier, overrides. */
export async function steps(q: Queryable, attemptId: string): Promise<LogStep[]> {
  return (await q.query<LogStep>(STEPS, [attemptId])).rows;
}
