import "server-only";

import type { Queryable } from "./db";
import { HTTP, Problem } from "./http";

export type Site = { id: string; timezone: string };

/** The edge's own site: its DB holds just that one (central's master data); 503 NO_SITE until it is there. */
export async function theSite(q: Queryable): Promise<Site> {
  // ponytail: one site per edge DB; read the site code from config if an edge ever holds more
  const { rows } = await q.query<Site>("SELECT id, timezone FROM sites WHERE deleted_at IS NULL");
  const [site] = rows;
  if (rows.length !== 1 || site === undefined) throw new Problem(HTTP.UNAVAILABLE, "NO_SITE");
  return site;
}
