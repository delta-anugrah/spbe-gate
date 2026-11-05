import "server-only";

import type { Clock } from "@spbe-gate/core";
import { z } from "zod";

import type { LogEntry, LogStep } from "../lib/api";
import { dayBounds, localDate } from "../lib/days";
import type { Queryable } from "./db";
import { theSite } from "./site";
import { visitsById } from "./visits";

export const logbookQuery = z.object({ day: z.iso.date().optional() });
type AttemptRow = Omit<LogEntry, "visit"> & { visit_id: string | null };

const DAY = `
  SELECT a.id, l.code AS lane, l.direction, to_json(a.started_at) #>> '{}' AS started_at,
         to_json(a.ended_at) #>> '{}' AS ended_at, a.outcome, a.flags,
         ve.plate_display AS plate, ve.type AS vehicle_type,
         (SELECT vi.id FROM visits vi WHERE vi.in_attempt_id = a.id OR vi.out_attempt_id = a.id
          LIMIT 1) AS visit_id
  FROM attempts a
  JOIN lanes l ON l.id = a.lane_id
  LEFT JOIN vehicles ve ON ve.id = a.vehicle_id
  WHERE a.started_at >= $1 AND a.started_at < $2
  ORDER BY a.started_at DESC`;
const STEPS = `SELECT e.type, e.payload, to_json(e.ts) #>> '{}' AS ts
  FROM gate_events e WHERE e.attempt_id = $1 ORDER BY e.ts`;

/** Every pass through the gates of the site on `day` (midnight to midnight site time, today by default), newest first: who, which lane, how it ended, and the visit it opened or closed. */
export async function logbook(q: Queryable, day: string | null, clock: Clock): Promise<LogEntry[]> {
  const { timezone } = await theSite(q);
  const bounds = dayBounds(day ?? localDate(clock.now(), timezone), timezone);
  const { rows } = await q.query<AttemptRow>(DAY, bounds);
  const ids = rows.flatMap((a) => (a.visit_id === null ? [] : [a.visit_id]));
  const visits = new Map((await visitsById(q, ids)).map((v) => [v.id, v]));
  return rows.map(({ visit_id, ...a }) => ({
    ...a,
    visit: visit_id === null ? null : (visits.get(visit_id) ?? null),
  }));
}

/** The steps of one pass, in order: state changes, barrier, overrides. */
export async function steps(q: Queryable, attemptId: string): Promise<LogStep[]> {
  return (await q.query<LogStep>(STEPS, [attemptId])).rows;
}
