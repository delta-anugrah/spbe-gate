import "server-only";

import type { PoolClient } from "pg";

const DIGITS = 3;

/** The next code with this prefix (PREFIX-001, …), the table locked for the rest of the transaction; deleted rows count too, as their codes stay taken. */
export async function nextCode(
  tx: PoolClient,
  table: "companies" | "users" | "rfid_readers" | "anpr_cameras",
  prefix: string,
): Promise<string> {
  await tx.query(`LOCK TABLE ${table} IN SHARE ROW EXCLUSIVE MODE`);
  const sql = `SELECT COALESCE(max(substring(code from '-([0-9]+)$')::int), 0) + 1 AS n
    FROM ${table} WHERE code LIKE $1`;
  const { rows } = await tx.query<{ n: number }>(sql, [`${prefix}-%`]);
  return `${prefix}-${String(rows[0]?.n ?? 1).padStart(DIGITS, "0")}`;
}
