import "server-only";

import type { Queryable } from "./db";
import { HTTP, Problem } from "./http";

export type Site = { id: string; code: string; name: string; timezone: string };

/** The edge's own site: its DB holds just that one (central's master data); 503 NO_SITE until it is there. */
export async function theSite(q: Queryable): Promise<Site> {
  // ponytail: one site per edge DB; read the site code from config if an edge ever holds more
  const { rows } = await q.query<Site>(
    "SELECT id, code, name, timezone FROM sites WHERE deleted_at IS NULL",
  );
  const [site] = rows;
  if (rows.length !== 1 || site === undefined) throw new Problem(HTTP.UNAVAILABLE, "NO_SITE");
  return site;
}

/** The site's code and name for the header, and its time zone for the date fields; null before the PC is activated (theSite's NO_SITE). */
export async function siteLabel(
  q: Queryable,
): Promise<{ code: string; name: string; timezone: string } | null> {
  try {
    const { code, name, timezone } = await theSite(q);
    return { code, name, timezone };
  } catch (e) {
    if (e instanceof Problem && e.reason === "NO_SITE") return null;
    throw e;
  }
}
