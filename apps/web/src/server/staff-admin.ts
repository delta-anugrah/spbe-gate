import "server-only";

import { hash, verify } from "@node-rs/argon2";
import { newId, systemClock } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Staff, StaffEntry } from "../lib/api";
import type { Level } from "../lib/features";
import { createRateLimiter } from "../platform/rate-limit";
import { nextCode } from "./codes";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { actionsOf, DEVELOPER, grantsOf } from "./permissions";
import { audit, roleCode } from "./roles";
import { CODE_MAX, PIN } from "./sign-in";
import { IN_SERVICE, STAFF_FIELDS } from "./staff";
import { cloudText } from "./text";

const NAME_MIN = 3;
const NAME_MAX = 100;

export const pinIn = z.object({ pin: z.string().regex(PIN) });
export const ownPinIn = pinIn.extend({ current: z.string().regex(PIN) });

const TRIES = 5;
const TRY_WINDOW_MS = 60_000; // 1 minute, as at sign-in
const pinTries = createRateLimiter({ limit: TRIES, windowMs: TRY_WINDOW_MS, clock: systemClock });
const STAFF_CODE = /^[A-Z0-9]+(-[A-Z0-9]+)*$/; // GK-001, SPV-BUDI: letters and digits, single dashes between
const CODE_MIN = 2;
export const staffIn = pinIn.extend({
  name: cloudText(z.string().trim().min(NAME_MIN).max(NAME_MAX)), // goes up as created_by_name
  role: roleCode,
  // typed by hand; empty or left out: the next code of the role's prefix
  code: z
    .union([
      z.literal(""),
      z.string().trim().toUpperCase().min(CODE_MIN).max(CODE_MAX).regex(STAFF_CODE),
    ])
    .optional(),
});
export const roleChangeIn = z.object({ role: roleCode });

const RANK: Record<Level, number> = { VIEW: 1, EDIT: 2 };
const rankOf = (level: Level | undefined): number => (level === undefined ? 0 : RANK[level]);
// the Developers in service, locked in one order: two requests that may each remove the other wait here
const LOCK_DEVELOPERS =
  "SELECT id FROM users WHERE role = 'DEVELOPER' AND deleted_at IS NULL ORDER BY id FOR UPDATE";
// a share lock keeps deleteRole (which takes the role FOR UPDATE) from removing a role being handed out
const ROLE_NAME = "SELECT code_prefix AS prefix FROM roles WHERE code = $1 FOR SHARE";

/** The staff in service, supervisors first, by code; Developer accounts only to a Developer (Abel 2026-12-23). */
export async function listStaff(q: Queryable, by: string): Promise<StaffEntry[]> {
  const sql = `SELECT u.id, u.code, u.name, u.role, r.name AS "roleName",
      to_json(u.created_at) #>> '{}' AS created_at
    FROM users u JOIN roles r ON r.code = u.role
    WHERE u.deleted_at IS NULL
      AND (u.role <> '${DEVELOPER}' OR (SELECT role FROM users WHERE id = $1) = '${DEVELOPER}')
    ORDER BY u.role DESC, u.code`;
  return (await q.query<StaffEntry>(sql, [by])).rows;
}

async function lockDevelopers(tx: PoolClient): Promise<string[]> {
  return (await tx.query<{ id: string }>(LOCK_DEVELOPERS)).rows.map((row) => row.id);
}

/** The giver's role; its row may be switched off a moment ago (an open session), so only a missing row is refused. */
async function roleOfGiver(tx: PoolClient, by: string): Promise<string> {
  const [row] = (await tx.query<{ role: string }>("SELECT role FROM users WHERE id = $1", [by]))
    .rows;
  if (row === undefined) throw new Problem(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
  return row.role;
}

async function lockStaff(tx: PoolClient, id: string): Promise<Staff> {
  const sql = `SELECT ${STAFF_FIELDS} FROM users WHERE id = $1 AND ${IN_SERVICE} FOR UPDATE`;
  const [staff] = (await tx.query<Staff>(sql, [id])).rows;
  if (staff === undefined) throw new Problem(HTTP.NOT_FOUND, "STAFF_NOT_FOUND");
  return staff;
}

/** 403 DEVELOPER_ONLY unless `by` is a Developer: a gate keeper who reset another's PIN could sign in as them. */
async function refuseNonDeveloper(tx: PoolClient, by: string): Promise<void> {
  if ((await roleOfGiver(tx, by)) !== DEVELOPER)
    throw new Problem(HTTP.FORBIDDEN, "DEVELOPER_ONLY");
}

/** 403 ROLE_NOT_ALLOWED unless, feature by feature, `role` holds no more than the giver's role: nobody makes an account above itself. */
async function refuseAbove(tx: PoolClient, giver: string, role: string): Promise<void> {
  const reason = "ROLE_NOT_ALLOWED";
  if (giver === role) return;
  const mine = await grantsOf(tx, giver);
  const theirs = Object.entries(await grantsOf(tx, role));
  const above = theirs.some(([feature, level]) => RANK[level] > rankOf(mine[feature]));
  const myActions = await actionsOf(tx, giver);
  const extra = Object.entries(await actionsOf(tx, role)).some(([feature, held]) =>
    held.some((action) => !myActions[feature]?.includes(action)),
  ); // an action the giver lacks is above it too
  if (above || extra || (role === DEVELOPER && giver !== DEVELOPER))
    throw new Problem(HTTP.FORBIDDEN, reason);
}

/** The typed code, unless an account holds it (a switched-off one too: its code stays taken): 409 STAFF_CODE_TAKEN. */
async function typedCode(tx: PoolClient, code: string): Promise<string> {
  await tx.query("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"); // as nextCode: two saves never both pass
  if ((await tx.query("SELECT 1 FROM users WHERE code = $1", [code])).rowCount)
    throw new Problem(HTTP.CONFLICT, "STAFF_CODE_TAKEN");
  return code;
}

/** A new staff with its typed code, or the next code of its role's prefix (GK-001, ADM-001, …), and its PIN, hashed (argon2). */
export async function createStaff(
  pool: Pool,
  by: string,
  input: z.infer<typeof staffIn>,
): Promise<Staff> {
  const pinHash = await hash(input.pin);
  return inTx(pool, async (tx) => {
    const [role] = (await tx.query<{ prefix: string }>(ROLE_NAME, [input.role])).rows;
    if (role === undefined) throw new Problem(HTTP.UNPROCESSABLE, "ROLE_UNKNOWN");
    await refuseAbove(tx, await roleOfGiver(tx, by), input.role);
    const code = input.code
      ? await typedCode(tx, input.code)
      : await nextCode(tx, "users", role.prefix);
    const staff = { id: newId(), code, name: input.name, role: input.role };
    const sql = "INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, $2, $3, $4, $5)";
    await tx.query(sql, [staff.id, code, staff.name, staff.role, pinHash]);
    if (staff.role === DEVELOPER) await audit(tx, by, "DEVELOPER_CREATED", { id: staff.id, code });
    return staff;
  });
}

/** Another role for an account: Developer only (spec 5.3). The last Developer cannot leave the role: 409 LAST_DEVELOPER. */
export async function changeRole(pool: Pool, by: string, id: string, role: string): Promise<Staff> {
  return inTx(pool, async (tx) => {
    if ((await roleOfGiver(tx, by)) !== DEVELOPER)
      throw new Problem(HTTP.FORBIDDEN, "ROLE_NOT_ALLOWED");
    const developers = await lockDevelopers(tx); // before any staff row: the same lock order as deactivateStaff
    const staff = await lockStaff(tx, id);
    if ((await tx.query(ROLE_NAME, [role])).rowCount === 0)
      throw new Problem(HTTP.UNPROCESSABLE, "ROLE_UNKNOWN");
    if (staff.role === DEVELOPER && role !== DEVELOPER && developers.every((dev) => dev === id))
      throw new Problem(HTTP.CONFLICT, "LAST_DEVELOPER");
    await tx.query("UPDATE users SET role = $2, updated_at = now() WHERE id = $1", [id, role]);
    await audit(tx, by, "STAFF_ROLE_CHANGED", { id, code: staff.code, from: staff.role, to: role });
    return { ...staff, role };
  });
}

/** A new PIN for a staff in service: its own, or another's by a Developer only; the old one no longer signs in. */
export async function setPin(
  pool: Pool,
  id: string,
  input: z.infer<typeof pinIn>,
  by: string,
): Promise<void> {
  const pinHash = await hash(input.pin);
  await inTx(pool, async (tx) => {
    if (by !== id) await refuseNonDeveloper(tx, by);
    await lockStaff(tx, id);
    await tx.query("UPDATE users SET pin_hash = $2, updated_at = now() WHERE id = $1", [
      id,
      pinHash,
    ]);
  });
}

/** The signed-in staff's new PIN, once its current one checks out: 422 CURRENT_PIN_WRONG, 429 TOO_MANY_TRIES past 5 tries in 1 minute. */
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
  await setPin(pool, id, input, id);
}

/** Switched off (soft delete) by a Developer: it no longer signs in and its open session stops at once; never oneself, never the last Developer. */
export async function deactivateStaff(pool: Pool, id: string, by: string): Promise<void> {
  if (id === by) throw new Problem(HTTP.CONFLICT, "STAFF_IS_YOU");
  await inTx(pool, async (tx) => {
    const developers = await lockDevelopers(tx);
    await refuseNonDeveloper(tx, by);
    const staff = await lockStaff(tx, id);
    if (staff.role === DEVELOPER && developers.every((dev) => dev === id))
      throw new Problem(HTTP.CONFLICT, "LAST_DEVELOPER");
    await tx.query("UPDATE users SET deleted_at = now(), updated_at = now() WHERE id = $1", [id]);
    if (staff.role === DEVELOPER)
      await audit(tx, by, "DEVELOPER_DEACTIVATED", { id, code: staff.code });
  });
}
