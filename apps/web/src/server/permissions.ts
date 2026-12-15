import "server-only";

import { FEATURES, type Level } from "../lib/features";
import type { Queryable } from "./db";

export const DEVELOPER = "DEVELOPER"; // its rights live here, never in role_permissions (spec 5.3)

export type Grants = Record<string, Level>; // feature code to level, for one role

const ALL_EDIT: Grants = Object.fromEntries(FEATURES.map((feature) => [feature.code, "EDIT"]));
// on globalThis: the proxy and the route handlers are separate bundles in one process; a save clears it (spec 5.3)
type Cache = { grants: Map<string, Grants>; generation: number; off?: ReadonlySet<string> };
const shared = globalThis as { spbeGrantsCache?: Cache };
const cache = (shared.spbeGrantsCache ??= { grants: new Map<string, Grants>(), generation: 0 });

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

/** The features switched off (page-settings.ts), from load once, then kept until the next clear, as the grants are. */
export async function cachedOff(
  load: () => Promise<ReadonlySet<string>>,
): Promise<ReadonlySet<string>> {
  if (cache.off) return cache.off;
  const generation = cache.generation;
  const off = await load();
  if (generation === cache.generation) cache.off = off;
  return off;
}

/** Call after any change to role_permissions, roles, disabled_features or gate_settings, so the next request reads them again. */
export function clearGrantsCache(): void {
  cache.generation += 1;
  cache.grants.clear();
  delete cache.off;
}
