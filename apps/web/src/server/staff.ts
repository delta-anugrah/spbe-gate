import "server-only";

import type { Me, Staff } from "../lib/api";
import type { Queryable } from "./db";
import { gateSwitches } from "./gate-settings";
import { disabledFeatures } from "./page-settings";
import { actionsOf, grantsOf } from "./permissions";
import { siteLabel } from "./site";

export const STAFF_FIELDS = "id, code, name, role";
export const IN_SERVICE = "deleted_at IS NULL AND role IN (SELECT code FROM roles)";

/** The staff in service with this id, or null: switched off, or not an edge role. */
export async function findStaff(q: Queryable, id: string): Promise<Staff | null> {
  const sql = `SELECT ${STAFF_FIELDS} FROM users WHERE id = $1 AND ${IN_SERVICE}`;
  return (await q.query<Staff>(sql, [id])).rows[0] ?? null;
}

/** findStaff plus the role's name and grants, the features switched off, the gate switches and the site; the sidebar and the header follow them. */
export async function findProfile(q: Queryable, id: string): Promise<Me | null> {
  const staff = await findStaff(q, id);
  if (staff === null) return null;
  const sql = "SELECT name FROM roles WHERE code = $1";
  const roleName = (await q.query<{ name: string }>(sql, [staff.role])).rows[0]?.name ?? staff.role;
  const grants = await grantsOf(q, staff.role);
  const disabled = [...(await disabledFeatures(q))].sort();
  return {
    ...staff,
    roleName,
    grants,
    actions: await actionsOf(q, staff.role),
    disabled,
    switches: await gateSwitches(q),
    site: await siteLabel(q),
  };
}
