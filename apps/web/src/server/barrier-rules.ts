import "server-only";

import type { Pool } from "pg";
import { z } from "zod";

import { BARRIER_CHOICES, type BarrierRules } from "../lib/barrier-rules";
import { inTx, type Queryable } from "./db";
import { audit } from "./roles";

const TYPES = ["SKID_TANK", "AGENT_TRUCK"] as const;

export const rulesIn = z.object({
  SKID_TANK: z.enum(BARRIER_CHOICES),
  AGENT_TRUCK: z.enum(BARRIER_CHOICES),
});

/** barrier_rules (edge migration) per vehicle type; a type with no row opens both barriers. */
export async function barrierRules(q: Queryable): Promise<BarrierRules> {
  const sql = "SELECT vehicle_type, barriers FROM barrier_rules";
  const rows = (await q.query<{ vehicle_type: string; barriers: string }>(sql)).rows;
  const stored = new Map(rows.map((row) => [row.vehicle_type, row.barriers]));
  const pick = (type: (typeof TYPES)[number]) =>
    rulesIn.shape[type].catch("both").parse(stored.get(type));
  return { SKID_TANK: pick("SKID_TANK"), AGENT_TRUCK: pick("AGENT_TRUCK") };
}

/** Saves both types at once and audits what changed; the next barrier the edge opens follows it. */
export async function saveBarrierRules(pool: Pool, by: string, next: BarrierRules): Promise<void> {
  await inTx(pool, async (tx) => {
    const before = await barrierRules(tx);
    const sql = `INSERT INTO barrier_rules (vehicle_type, barriers, updated_at, updated_by)
                 VALUES ($1, $2, now(), $3)
                 ON CONFLICT (vehicle_type) DO UPDATE
                 SET barriers = EXCLUDED.barriers, updated_at = now(), updated_by = EXCLUDED.updated_by`;
    const changed = TYPES.filter((type) => before[type] !== next[type]);
    for (const type of changed) await tx.query(sql, [type, next[type], by]);
    if (changed.length > 0) {
      const detail = Object.fromEntries(changed.map((type) => [type, next[type]]));
      await audit(tx, by, "BARRIER_RULES", detail);
    }
  });
}
