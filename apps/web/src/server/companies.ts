import "server-only";

import type { Company } from "../lib/api";
import type { Queryable } from "./db";

type Kind = Company["kind"];

export async function listCompanies(q: Queryable): Promise<Company[]> {
  const sql = "SELECT code, name, kind FROM companies WHERE deleted_at IS NULL ORDER BY code";
  return (await q.query<Company>(sql)).rows;
}

/** The company with this code, for a vehicle or a document to belong to; null when there is none. */
export async function companyByCode(
  q: Queryable,
  code: string,
): Promise<{ id: string; kind: Kind } | null> {
  const sql = "SELECT id, kind FROM companies WHERE code = $1 AND deleted_at IS NULL";
  return (await q.query<{ id: string; kind: Kind }>(sql, [code])).rows[0] ?? null;
}
