import "server-only";

import type { Staff } from "../lib/api";
import type { Queryable } from "./db";

export const STAFF_FIELDS = "id, code, name, role";
// central's roles (ADMIN, HQ, REGION) do not sign in at the edge
export const IN_SERVICE = "deleted_at IS NULL AND role IN ('GATE_KEEPER', 'SITE_SUPERVISOR')";

/** The staff in service with this id, or null: switched off, or not an edge role. */
export async function findStaff(q: Queryable, id: string): Promise<Staff | null> {
  const sql = `SELECT ${STAFF_FIELDS} FROM users WHERE id = $1 AND ${IN_SERVICE}`;
  return (await q.query<Staff>(sql, [id])).rows[0] ?? null;
}
