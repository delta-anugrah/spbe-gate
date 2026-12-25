import "server-only";

import type { Clock } from "@spbe-gate/core";

import { dayBounds, localDate } from "../lib/days";
import type { PlateCheck } from "../lib/plate-checks";
import type { Queryable } from "./db";
import { theSite } from "./site";

const CHECKS = `
  SELECT e.id, e.attempt_id AS attempt, to_json(e.ts) #>> '{}' AS ts, l.code AS lane,
         e.payload ->> 'tag' AS tag, e.payload ->> 'camera' AS camera,
         (e.payload ->> 'same')::boolean AS same,
         coalesce((e.payload ->> 'claude')::boolean, false) AS claude,
         coalesce(e.payload -> 'tries', '[]') AS tries
  FROM gate_events e
  JOIN lanes l ON l.id = e.lane_id
  JOIN attempts a ON a.id = e.attempt_id AND a.deleted_at IS NULL
  WHERE e.type = 'ANPR' AND e.ts >= $1 AND e.ts < $2
  ORDER BY e.ts DESC`;

/** What the plate camera read beside each tag's plate on `day` (site time, today by default), newest first. A Developer's only: the gate keeper is never told of a misread. */
export async function plateChecks(
  q: Queryable,
  day: string | null,
  clock: Clock,
): Promise<PlateCheck[]> {
  const { timezone } = await theSite(q);
  const bounds = dayBounds(day ?? localDate(clock.now(), timezone), timezone);
  return (await q.query<PlateCheck>(CHECKS, bounds)).rows;
}
