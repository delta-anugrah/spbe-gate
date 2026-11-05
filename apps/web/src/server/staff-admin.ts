import "server-only";

import { hash, verify } from "@node-rs/argon2";
import { newId, systemClock } from "@spbe-gate/core";
import type { Pool } from "pg";
import { z } from "zod";

import type { Staff, StaffRole } from "../lib/api";
import { createRateLimiter } from "../platform/rate-limit";
import { nextCode } from "./codes";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { PIN } from "./sign-in";
import { IN_SERVICE, STAFF_FIELDS } from "./staff";

const CODE_PREFIX: Record<StaffRole, string> = { GATE_KEEPER: "GK", SITE_SUPERVISOR: "SPV" };
const NAME_MIN = 3;
const NAME_MAX = 100;

export const pinIn = z.object({ pin: z.string().regex(PIN) });
export const ownPinIn = pinIn.extend({ current: z.string().regex(PIN) });

const TRIES = 5;
const TRY_WINDOW_MS = 300_000; // 5 minutes, as at sign-in
const pinTries = createRateLimiter({ limit: TRIES, windowMs: TRY_WINDOW_MS, clock: systemClock });
export const staffIn = pinIn.extend({
  name: z.string().trim().min(NAME_MIN).max(NAME_MAX),
  role: z.enum(["GATE_KEEPER", "SITE_SUPERVISOR"]),
});

/** The staff in service, supervisors first, by code. */
export async function listStaff(q: Queryable): Promise<Staff[]> {
  const sql = `SELECT ${STAFF_FIELDS} FROM users WHERE ${IN_SERVICE} ORDER BY role DESC, code`;
  return (await q.query<Staff>(sql)).rows;
}

/** A new staff with the next code of its role (GK-001, SPV-001, …) and its PIN, hashed (argon2). */
export async function createStaff(pool: Pool, input: z.infer<typeof staffIn>): Promise<Staff> {
  const pinHash = await hash(input.pin);
  return inTx(pool, async (tx) => {
    const code = await nextCode(tx, "users", CODE_PREFIX[input.role]);
    const staff = { id: newId(), code, name: input.name, role: input.role };
    const sql = "INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, $2, $3, $4, $5)";
    await tx.query(sql, [staff.id, code, staff.name, staff.role, pinHash]);
    return staff;
  });
}

/** A new PIN for a staff in service; the old one no longer signs in. */
export async function setPin(pool: Pool, id: string, input: z.infer<typeof pinIn>): Promise<void> {
  const sql = `UPDATE users SET pin_hash = $2, updated_at = now() WHERE id = $1 AND ${IN_SERVICE}`;
  if ((await pool.query(sql, [id, await hash(input.pin)])).rowCount === 0)
    throw new Problem(HTTP.NOT_FOUND, "STAFF_NOT_FOUND");
}

/** The signed-in staff's new PIN, once its current one checks out: 422 CURRENT_PIN_WRONG, 429 TOO_MANY_TRIES past 5 tries in 5 minutes. */
export async function changeOwnPin(
  pool: Pool,
  id: string,
  input: z.infer<typeof ownPinIn>,
): Promise<void> {
  if (!pinTries.allow(id)) throw new Problem(HTTP.TOO_MANY, "TOO_MANY_TRIES");
  const sql = `SELECT pin_hash FROM users WHERE id = $1 AND ${IN_SERVICE}`;
  const [row] = (await pool.query<{ pin_hash: string }>(sql, [id])).rows;
  if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "STAFF_NOT_FOUND");
  if (!(await verify(row.pin_hash, input.current)))
    throw new Problem(HTTP.UNPROCESSABLE, "CURRENT_PIN_WRONG");
  await setPin(pool, id, input);
}

/** Switched off (soft delete): it no longer signs in and its open session stops at once; never oneself. */
export async function deactivateStaff(pool: Pool, id: string, by: string): Promise<void> {
  if (id === by) throw new Problem(HTTP.CONFLICT, "STAFF_IS_YOU");
  const sql = `UPDATE users SET deleted_at = now(), updated_at = now() WHERE id = $1 AND ${IN_SERVICE}`;
  if ((await pool.query(sql, [id])).rowCount === 0)
    throw new Problem(HTTP.NOT_FOUND, "STAFF_NOT_FOUND");
}
