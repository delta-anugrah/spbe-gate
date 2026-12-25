import "server-only";

import type { Clock } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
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
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { audit } from "./roles";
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
  WHERE a.deleted_at IS NULL AND a.started_at >= $1 AND a.started_at < $2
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
  FROM gate_events e WHERE e.attempt_id = $1 AND e.type <> 'ANPR' ORDER BY e.ts`; // ANPR: plate-checks.ts, the Developer's alone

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

// a pass runs until it has an outcome; one a restart cut short never gets it, but its lane has gone on since
const RUNNING = `SELECT 1 FROM attempts a WHERE a.id = ANY($1::uuid[]) AND a.outcome IS NULL
  AND NOT EXISTS (SELECT 1 FROM attempts n WHERE n.lane_id = a.lane_id AND n.started_at > a.started_at)`;
// the overrides go with their pass: the cloud lists them on their own
const DELETE_OVERRIDES = `UPDATE overrides SET deleted_at = now(), updated_at = now()
  WHERE attempt_id = ANY($1::uuid[]) AND deleted_at IS NULL`;

/** 409 PASS_RUNNING while a lane still works on one of these passes; their overrides are deleted otherwise. */
async function closePasses(tx: PoolClient, passes: string[]): Promise<void> {
  if ((await tx.query(RUNNING, [passes])).rowCount)
    throw new Problem(HTTP.CONFLICT, "PASS_RUNNING");
  await tx.query(DELETE_OVERRIDES, [passes]);
}

/** Soft delete of a visit that has ended, a Developer's: the outbox tells the cloud, its passes stay hidden with it. */
export async function deleteVisit(pool: Pool, id: string, staff: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `SELECT state, in_attempt_id, out_attempt_id FROM visits
      WHERE id = $1 AND deleted_at IS NULL FOR UPDATE`;
    type Row = { state: string; in_attempt_id: string; out_attempt_id: string | null };
    const [visit] = (await tx.query<Row>(sql, [id])).rows;
    if (visit === undefined) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_VISIT");
    if (visit.state === "IN_SITE") throw new Problem(HTTP.CONFLICT, "VISIT_INSIDE");
    await closePasses(
      tx,
      [visit.in_attempt_id, visit.out_attempt_id].filter((a) => a !== null),
    );
    await tx.query("UPDATE visits SET deleted_at = now(), updated_at = now() WHERE id = $1", [id]);
    await audit(tx, staff, "VISIT_DELETED", { id });
  });
}

/** Soft delete of a pass that became no visit, a Developer's; the cloud only knows its overrides. */
export async function deletePass(pool: Pool, id: string, staff: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `SELECT 1 FROM attempts a WHERE a.id = $1 AND a.deleted_at IS NULL
      AND NOT EXISTS (SELECT 1 FROM visits vi WHERE vi.in_attempt_id = a.id OR vi.out_attempt_id = a.id)
      FOR UPDATE`;
    if (!(await tx.query(sql, [id])).rowCount) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_PASS");
    await closePasses(tx, [id]);
    await tx.query("UPDATE attempts SET deleted_at = now(), updated_at = now() WHERE id = $1", [
      id,
    ]);
    await audit(tx, staff, "PASS_DELETED", { id });
  });
}
