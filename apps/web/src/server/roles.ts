import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import { FEATURES, type Level } from "../lib/features";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import {
  type Actions,
  actionsOf,
  clearGrantsCache,
  DEVELOPER,
  type Grants,
  grantsOf,
} from "./permissions";
import { ROLE_CODE, ROLE_CODE_MAX } from "./role-code";
import { safeText } from "./text";

export type Role = { code: string; name: string; builtIn: boolean; codePrefix: string };
export type RoleRow = Role & { staffCount: number };
export type Change = { role: string; feature: string; level: Level | null };

const NAME_MIN = 3;
const NAME_MAX = 50;
const MAX_CHANGES = 500;
// the name becomes the code (upper case, spaces to _), so it holds only what a code can, and no more
const NAME_CHARS = /^[A-Za-z][A-Za-z ]*$/;
const PREFIX = /^[A-Z]{2,4}$/;
const LEVELS = ["VIEW", "EDIT"] as const;
const FIELDS = 'code, name, built_in AS "builtIn", code_prefix AS "codePrefix"';
// creates and renames read the taken names and prefixes, then write: one at a time
const LOCK = "LOCK TABLE roles IN SHARE ROW EXCLUSIVE MODE";
const LOCKED_FEATURES = new Set(FEATURES.filter((f) => f.developerOnly).map((f) => f.code));
const FEATURE_CODES = new Set(FEATURES.map((f) => f.code));

const tidy = (name: string): string => name.trim().replace(/\s+/g, " ");

export const roleCode = z.string().regex(ROLE_CODE);
export const roleIn = z.object({
  name: z.string().trim().min(NAME_MIN).max(ROLE_CODE_MAX).regex(NAME_CHARS),
  codePrefix: z.string().trim().toUpperCase().regex(PREFIX),
  copyFrom: roleCode.optional(),
});
export const renameIn = z.object({ name: safeText(z.string().trim().min(NAME_MIN).max(NAME_MAX)) });
export const changesIn = z.object({
  changes: z
    .array(
      z.object({
        role: roleCode,
        feature: z.string().max(NAME_MAX),
        level: z.enum(LEVELS).nullable(),
      }),
    )
    .max(MAX_CHANGES),
  actions: z
    .array(
      z.object({
        role: roleCode,
        feature: z.string().max(NAME_MAX),
        action: z.string().max(NAME_MAX),
        on: z.boolean(),
      }),
    )
    .max(MAX_CHANGES)
    .default([]),
});
export type ActionChange = { role: string; feature: string; action: string; on: boolean };
const FEATURE_ACTIONS = new Map(FEATURES.map((f) => [f.code, Object.keys(f.actions ?? {})]));

export async function audit(
  tx: PoolClient,
  by: string,
  action: string,
  detail: object,
): Promise<void> {
  const sql = 'INSERT INTO audit_akses (id, "by", action, detail) VALUES ($1, $2, $3, $4)';
  await tx.query(sql, [newId(), by, action, JSON.stringify(detail)]);
}

async function roleOf(tx: PoolClient, code: string): Promise<Role> {
  const sql = `SELECT ${FIELDS} FROM roles WHERE code = $1 FOR UPDATE`;
  const [role] = (await tx.query<Role>(sql, [code])).rows;
  if (role === undefined) throw new Problem(HTTP.NOT_FOUND, "ROLE_NOT_FOUND");
  return role;
}

async function refuseTakenName(tx: PoolClient, name: string, code: string | null): Promise<void> {
  const sql = `SELECT 1 FROM roles
    WHERE lower(regexp_replace(name, '\\s+', ' ', 'g')) = lower($1) AND ($2::text IS NULL OR code <> $2)`;
  if ((await tx.query(sql, [name, code])).rowCount)
    throw new Problem(HTTP.CONFLICT, "ROLE_NAME_TAKEN");
}

/** Every role, built-in first, with the accounts holding it (switched-off ones too: they still block a delete). */
export async function listRoles(q: Queryable): Promise<RoleRow[]> {
  const sql = `SELECT r.code, r.name, r.built_in AS "builtIn", r.code_prefix AS "codePrefix",
      (SELECT count(*)::int FROM users u WHERE u.role = r.code) AS "staffCount"
    FROM roles r ORDER BY r.built_in DESC, r.created_at, r.code`;
  return (await q.query<RoleRow>(sql)).rows;
}

/** A new role, its code made from the name (ADMIN_SPBE), holding the grants of `copyFrom` when given. */
export async function createRole(
  pool: Pool,
  by: string,
  input: { name: string; codePrefix: string; copyFrom?: string | undefined },
): Promise<Role> {
  const name = tidy(input.name);
  const code = name.toUpperCase().replaceAll(" ", "_");
  const prefix = input.codePrefix.toUpperCase();
  // roleIn already checks this; a caller that skipped it must not store a code the session rejects
  if (!ROLE_CODE.test(code) || !PREFIX.test(prefix))
    throw new Problem(HTTP.UNPROCESSABLE, "INVALID_INPUT");
  if (input.copyFrom === DEVELOPER) throw new Problem(HTTP.UNPROCESSABLE, "ROLE_NOT_COPYABLE"); // it has no rows to copy
  const role = await inTx(pool, async (tx) => {
    await tx.query(LOCK);
    await refuseTakenName(tx, name, null);
    if ((await tx.query("SELECT 1 FROM roles WHERE code = $1", [code])).rowCount)
      throw new Problem(HTTP.CONFLICT, "ROLE_NAME_TAKEN");
    if ((await tx.query("SELECT 1 FROM roles WHERE code_prefix = $1", [prefix])).rowCount)
      throw new Problem(HTTP.CONFLICT, "ROLE_PREFIX_TAKEN");
    if (input.copyFrom !== undefined) await roleOf(tx, input.copyFrom);
    const insert =
      "INSERT INTO roles (code, name, built_in, code_prefix) VALUES ($1, $2, false, $3)";
    await tx.query(insert, [code, name, prefix]);
    if (input.copyFrom !== undefined) {
      // a Developer-only feature is never copied: no role may hold one (spec 5.3)
      const copy = `INSERT INTO role_permissions (role, feature, level)
        SELECT $1, feature, level FROM role_permissions WHERE role = $2 AND feature <> ALL($3)`;
      await tx.query(copy, [code, input.copyFrom, [...LOCKED_FEATURES]]);
      const copyActions = `INSERT INTO role_actions (role, feature, action)
        SELECT $1, feature, action FROM role_actions WHERE role = $2 AND feature <> ALL($3)`;
      await tx.query(copyActions, [code, input.copyFrom, [...LOCKED_FEATURES]]);
    }
    await audit(tx, by, "ROLE_CREATED", { code, name, prefix, copyFrom: input.copyFrom ?? null });
    return { code, name, builtIn: false, codePrefix: prefix };
  });
  clearGrantsCache(); // a stale "holds nothing" for this code would outlive a delete and a re-create
  return role;
}

/** A new display name; the code stays, as accounts point at it. */
export async function renameRole(
  pool: Pool,
  by: string,
  code: string,
  name: string,
): Promise<Role> {
  const next = tidy(name);
  return inTx(pool, async (tx) => {
    await tx.query(LOCK);
    const role = await roleOf(tx, code);
    await refuseTakenName(tx, next, code);
    await tx.query("UPDATE roles SET name = $2 WHERE code = $1", [code, next]);
    await audit(tx, by, "ROLE_RENAMED", { code, from: role.name, to: next });
    return { ...role, name: next };
  });
}

/** Deleted with its grants, only a made role and only when no account (switched off or not) holds it. */
export async function deleteRole(pool: Pool, by: string, code: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const role = await roleOf(tx, code);
    if (role.builtIn) throw new Problem(HTTP.CONFLICT, "ROLE_BUILT_IN");
    const used = await tx.query<{ n: number }>(
      "SELECT count(*)::int AS n FROM users WHERE role = $1",
      [code],
    );
    const count = used.rows[0]?.n ?? 0;
    if (count > 0) throw new Problem(HTTP.CONFLICT, "ROLE_IN_USE", { count });
    await tx.query("DELETE FROM roles WHERE code = $1", [code]);
    await audit(tx, by, "ROLE_DELETED", { code, name: role.name });
  });
  clearGrantsCache();
}

/** What the permission table shows: every feature (with its actions) and role (the locked ones marked) and each role's grants and actions. */
export async function matrix(q: Queryable): Promise<{
  features: { code: string; locked: boolean; actions: string[] }[];
  roles: { code: string; name: string; locked: boolean }[];
  grants: Record<string, Grants>;
  actions: Record<string, Actions>;
}> {
  const roles = await listRoles(q);
  const entries = await Promise.all(
    roles.map(async (r) => [r.code, await grantsOf(q, r.code)] as const),
  );
  const held = await Promise.all(
    roles.map(async (r) => [r.code, await actionsOf(q, r.code)] as const),
  );
  return {
    features: FEATURES.map((f) => ({
      code: f.code,
      locked: f.developerOnly === true,
      actions: Object.keys(f.actions ?? {}),
    })),
    roles: roles.map((r) => ({ code: r.code, name: r.name, locked: r.code === DEVELOPER })),
    grants: Object.fromEntries(entries),
    actions: Object.fromEntries(held),
  };
}

async function refuseBad(tx: PoolClient, change: Change): Promise<void> {
  if (!FEATURE_CODES.has(change.feature)) throw new Problem(HTTP.UNPROCESSABLE, "INVALID_INPUT");
  if (change.role === DEVELOPER) throw new Problem(HTTP.FORBIDDEN, "ROLE_LOCKED");
  if (LOCKED_FEATURES.has(change.feature)) throw new Problem(HTTP.FORBIDDEN, "FEATURE_LOCKED");
  await roleOf(tx, change.role);
}

/** An action switched on or off; on only while the role holds the feature (VIEW or EDIT). */
async function saveAction(tx: PoolClient, by: string, change: ActionChange): Promise<void> {
  await refuseBad(tx, { role: change.role, feature: change.feature, level: null });
  if (!FEATURE_ACTIONS.get(change.feature)?.includes(change.action))
    throw new Problem(HTTP.UNPROCESSABLE, "INVALID_INPUT");
  const key = [change.role, change.feature, change.action];
  if (change.on) {
    const level = "SELECT 1 FROM role_permissions WHERE role = $1 AND feature = $2";
    if (!(await tx.query(level, [change.role, change.feature])).rowCount)
      throw new Problem(HTTP.UNPROCESSABLE, "ACTION_NEEDS_VIEW");
  }
  const write = change.on
    ? "INSERT INTO role_actions (role, feature, action) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING"
    : "DELETE FROM role_actions WHERE role = $1 AND feature = $2 AND action = $3";
  await tx.query(write, key);
  await audit(tx, by, "GATE_PERMISSIONS", change);
}

/** All the changes or none (one transaction), levels first, then actions, then the grants are read again; one audit line each. */
export async function saveMatrix(
  pool: Pool,
  by: string,
  changes: Change[],
  actions: ActionChange[] = [],
): Promise<void> {
  await inTx(pool, async (tx) => {
    for (const change of changes) {
      await refuseBad(tx, change);
      const key = [change.role, change.feature];
      const old = "SELECT level FROM role_permissions WHERE role = $1 AND feature = $2";
      const from = (await tx.query<{ level: Level }>(old, key)).rows[0]?.level ?? null;
      const write =
        change.level === null
          ? "DELETE FROM role_permissions WHERE role = $1 AND feature = $2"
          : `INSERT INTO role_permissions (role, feature, level) VALUES ($1, $2, $3)
             ON CONFLICT (role, feature) DO UPDATE SET level = EXCLUDED.level`;
      await tx.query(write, change.level === null ? key : [...key, change.level]);
      // a feature taken away takes its actions with it
      if (change.level === null)
        await tx.query("DELETE FROM role_actions WHERE role = $1 AND feature = $2", key);
      await audit(tx, by, "PERMISSION_CHANGED", { ...change, from });
    }
    for (const change of actions) await saveAction(tx, by, change);
  });
  clearGrantsCache();
}
