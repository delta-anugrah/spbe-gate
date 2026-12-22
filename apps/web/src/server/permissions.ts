import "server-only";

import { type Clock, systemClock } from "@spbe-gate/core";

import { FEATURES, type Level } from "../lib/features";
import type { Queryable } from "./db";

export const DEVELOPER = "DEVELOPER"; // its rights live here, never in role_permissions (spec 5.3)

export type Grants = Record<string, Level>; // feature code to level, for one role

export type Actions = Record<string, string[]>; // feature code to the actions held in it (role_actions)

const ALL_EDIT: Grants = Object.fromEntries(FEATURES.map((feature) => [feature.code, "EDIT"]));
export const ALL_ACTIONS: Actions = Object.fromEntries(
  FEATURES.flatMap((f) => (f.actions ? [[f.code, Object.keys(f.actions)]] : [])),
);
// on globalThis: the proxy and the route handlers are separate bundles in one process; a save clears it (spec 5.3)
type Cache = {
  grants: Map<string, Grants>;
  actions?: Map<string, Actions>; // optional: a cache made before actions existed lives on in a dev server
  generation: number;
  off?: ReadonlySet<string>;
  offAt?: number; // when off was read: tablet_register is written by the edge's master pull, which never clears this cache
};
const OFF_TTL_MS = 10_000;
const shared = globalThis as { spbeGrantsCache?: Cache };
const cache = (shared.spbeGrantsCache ??= { grants: new Map<string, Grants>(), generation: 0 });

/** The actions the role holds, from role_actions, kept like the grants; a Developer holds every one. */
export async function actionsOf(q: Queryable, role: string): Promise<Actions> {
  if (role === DEVELOPER) return ALL_ACTIONS;
  const map = (cache.actions ??= new Map<string, Actions>());
  const cached = map.get(role);
  if (cached) return cached;
  const generation = cache.generation;
  const sql = "SELECT feature, action FROM role_actions WHERE role = $1 ORDER BY feature, action";
  const rows = (await q.query<{ feature: string; action: string }>(sql, [role])).rows;
  const actions: Actions = {};
  for (const row of rows) (actions[row.feature] ??= []).push(row.action);
  if (generation === cache.generation) map.set(role, actions);
  return actions;
}

/** What the role holds, from role_permissions; an unknown role holds nothing. */
export async function grantsOf(q: Queryable, role: string): Promise<Grants> {
  if (role === DEVELOPER) return ALL_EDIT;
  const cached = cache.grants.get(role);
  if (cached) return cached;
  const generation = cache.generation;
  const sql = "SELECT feature, level FROM role_permissions WHERE role = $1";
  const rows = (await q.query<{ feature: string; level: Level }>(sql, [role])).rows;
  const grants: Grants = Object.fromEntries(rows.map((row) => [row.feature, row.level]));
  // a clear while this read ran may have made it stale: use it once, never store it
  if (generation === cache.generation) cache.grants.set(role, grants);
  return grants;
}

/** The features switched off (page-settings.ts), from load once, then kept until the next clear or OFF_TTL_MS, whichever comes first. */
export async function cachedOff(
  load: () => Promise<ReadonlySet<string>>,
  clock: Clock = systemClock,
): Promise<ReadonlySet<string>> {
  const now = clock.now().getTime();
  if (cache.off && now - (cache.offAt ?? 0) < OFF_TTL_MS) return cache.off;
  const generation = cache.generation;
  const off = await load();
  if (generation === cache.generation) {
    cache.off = off;
    cache.offAt = now;
  }
  return off;
}

/** Call after any change to role_permissions, roles, disabled_features or gate_settings, so the next request reads them again. */
export function clearGrantsCache(): void {
  cache.generation += 1;
  cache.grants.clear();
  cache.actions?.clear();
  delete cache.off;
}
