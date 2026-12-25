import "server-only";

import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import { FEATURES, REPLACED, SWITCHABLE, SWITCHED } from "../lib/features";
import type { PagesOff } from "../lib/page-settings";
import { inTx, type Queryable } from "./db";
import { gateSwitches } from "./gate-settings";
import { HTTP, Problem } from "./http";
import { cachedOff, clearGrantsCache } from "./permissions";
import { audit } from "./roles";

const CODE_MAX = 50;
const CODES = new Set(FEATURES.map((f) => f.code));

export const pagesIn = z.object({
  disabled: z.array(z.string().max(CODE_MAX)).max(FEATURES.length),
});

/** The pages a Developer switched off (disabled_features); a row for a code that may not be switched counts for nothing. */
export async function pagesOff(q: Queryable): Promise<PagesOff> {
  const sql = "SELECT feature FROM disabled_features ORDER BY feature";
  const rows = (await q.query<{ feature: string }>(sql)).rows;
  return { disabled: rows.map((row) => row.feature).filter((code) => SWITCHABLE.includes(code)) };
}

/** Every feature off: the pages switched off and those another page replaces (both open to a DEVELOPER still), and those whose gate switch is off (off for every role). */
export function disabledFeatures(q: Queryable): Promise<ReadonlySet<string>> {
  return cachedOff(async () => {
    const switches = await gateSwitches(q);
    const gated = Object.entries(SWITCHED).filter(([, key]) => !switches[key]);
    const replaced = Object.entries(REPLACED).filter(([, key]) => switches[key]);
    const byGate = [...gated, ...replaced].map(([code]) => code);
    return new Set([...(await pagesOff(q)).disabled, ...byGate]);
  });
}

function refuseBad(code: string): void {
  if (!CODES.has(code)) throw new Problem(HTTP.UNPROCESSABLE, "INVALID_INPUT");
  // a Developer page (never locked out), one that follows its gate switch, or uji-wajah (its page is always open)
  if (!SWITCHABLE.includes(code)) throw new Problem(HTTP.FORBIDDEN, "FEATURE_LOCKED");
}

async function write(tx: PoolClient, by: string, code: string, off: boolean): Promise<void> {
  const sql = off
    ? `INSERT INTO disabled_features (feature, updated_at, updated_by) VALUES ($1, now(), $2)
       ON CONFLICT (feature) DO UPDATE SET updated_at = now(), updated_by = EXCLUDED.updated_by`
    : "DELETE FROM disabled_features WHERE feature = $1";
  await tx.query(sql, off ? [code, by] : [code]);
}

/** Saves the whole off-set at once and audits what changed (true: on again); every next request follows it. */
export async function savePagesOff(pool: Pool, by: string, next: PagesOff): Promise<void> {
  next.disabled.forEach(refuseBad);
  const wanted = new Set(next.disabled);
  await inTx(pool, async (tx) => {
    // two Developers saving at once: the second waits, so the result is one of the sets asked for
    await tx.query("SELECT pg_advisory_xact_lock(hashtext('page_settings'))");
    const before = new Set((await pagesOff(tx)).disabled);
    const changed = SWITCHABLE.filter((code) => before.has(code) !== wanted.has(code));
    for (const code of changed) await write(tx, by, code, wanted.has(code));
    if (changed.length > 0) {
      const detail = Object.fromEntries(changed.map((code) => [code, !wanted.has(code)]));
      await audit(tx, by, "PAGE_SETTINGS", detail);
    }
  });
  clearGrantsCache();
}
