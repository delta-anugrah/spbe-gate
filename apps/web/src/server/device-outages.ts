import "server-only";

import type { Clock } from "@spbe-gate/core";
import { z } from "zod";

import { dayBounds } from "../lib/days";
import type { Outage } from "../lib/device-outages";
import type { Queryable } from "./db";
import { theSite } from "./site";

export const outageQuery = z.object({ from: z.iso.date(), to: z.iso.date() });

// device_id is "<kind>:<code>"; a DOWN row ends at the device's next row, UP or REMOVED
const OUTAGES = `
  SELECT id, split_part(device_id, ':', 1) AS kind,
         substr(device_id, strpos(device_id, ':') + 1) AS code,
         to_json(ts) #>> '{}' AS down, to_json(up_at) #>> '{}' AS up,
         coalesce(next = 'REMOVED', false) AS removed,
         greatest(0, extract(epoch FROM coalesce(up_at, $3) - ts))::int AS seconds
  FROM (
    SELECT id, device_id, status, ts, lead(ts) OVER w AS up_at, lead(status) OVER w AS next
    FROM device_heartbeats WHERE deleted_at IS NULL
    WINDOW w AS (PARTITION BY device_id ORDER BY ts, id)
  ) h
  WHERE status = 'DOWN' AND ts < $2 AND (up_at IS NULL OR up_at > $1)
  ORDER BY ts DESC`;

/** Every device outage that touches the days `from`..`to` (site time), newest first; one still open counts until now. */
export async function deviceOutages(
  q: Queryable,
  { from, to }: z.infer<typeof outageQuery>,
  clock: Clock,
): Promise<Outage[]> {
  const { timezone } = await theSite(q);
  const span = [dayBounds(from, timezone)[0], dayBounds(to, timezone)[1]];
  return (await q.query<Outage>(OUTAGES, [...span, clock.now()])).rows;
}
