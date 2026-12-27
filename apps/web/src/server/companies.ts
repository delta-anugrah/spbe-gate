import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Company, CompanyDetail } from "../lib/api";
import { nextCode } from "./codes";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { safeText } from "./text";

type Kind = Company["kind"];

const CODE_PREFIX: Record<Kind, string> = { TRANSPORTER: "TRP", AGENT: "AGT" };
const NAME_MIN = 3;
const NAME_MAX = 100;

export const companyIn = z.object({
  name: safeText(z.string().trim().min(NAME_MIN).max(NAME_MAX)),
  kind: z.enum(["TRANSPORTER", "AGENT"]),
});
export const renameIn = companyIn.pick({ name: true });
type CompanyIn = z.infer<typeof companyIn>;

const LIST = `
  SELECT c.id, c.code, c.name, c.kind, to_json(c.created_at) #>> '{}' AS created_at,
    (SELECT count(*)::int FROM vehicles v WHERE v.company_id = c.id AND v.deleted_at IS NULL) AS vehicles,
    (SELECT count(*)::int FROM crews w WHERE w.company_id = c.id AND w.deleted_at IS NULL) AS crews,
    (SELECT count(*)::int FROM documents d WHERE d.company_id = c.id AND d.deleted_at IS NULL
       AND d.status IN ('OPEN', 'IN_USE')) AS documents
  FROM companies c
  WHERE c.deleted_at IS NULL AND ($1::uuid IS NULL OR c.id = $1)
  ORDER BY c.code`;
// creates and renames read the next code and the free names, then write: one at a time
const LOCK = "LOCK TABLE companies IN SHARE ROW EXCLUSIVE MODE";

/** The companies in use, by code, each with what still belongs to it (vehicles, crews, open documents). */
export async function listCompanies(q: Queryable): Promise<Company[]> {
  return (await q.query<Company>(LIST, [null])).rows;
}

async function one(q: Queryable, id: string): Promise<Company> {
  const [company] = (await q.query<Company>(LIST, [id])).rows;
  if (company === undefined) throw new Problem(HTTP.NOT_FOUND, "COMPANY_NOT_FOUND");
  return company;
}

const VEHICLES_OF = `SELECT plate_display AS plate, type, status FROM vehicles
  WHERE company_id = $1 AND deleted_at IS NULL ORDER BY plate_display`;
const CREWS_OF = `SELECT code, name, role FROM crews
  WHERE company_id = $1 AND deleted_at IS NULL ORDER BY name`;

/** One company with its vehicles and crews, for its detail (Perusahaan); 404 when it is not in use. */
export async function companyDetail(q: Queryable, id: string): Promise<CompanyDetail> {
  const company = await one(q, id);
  const [vehicles, crews] = await Promise.all([
    q.query<CompanyDetail["vehicle_list"][number]>(VEHICLES_OF, [id]),
    q.query<CompanyDetail["crew_list"][number]>(CREWS_OF, [id]),
  ]);
  return { ...company, vehicle_list: vehicles.rows, crew_list: crews.rows };
}

/** The company with this code, for a vehicle or a document to belong to; null when there is none. */
export async function companyByCode(
  q: Queryable,
  code: string,
): Promise<{ id: string; kind: Kind } | null> {
  const sql = "SELECT id, kind FROM companies WHERE code = $1 AND deleted_at IS NULL";
  return (await q.query<{ id: string; kind: Kind }>(sql, [code])).rows[0] ?? null;
}

/** 409 COMPANY_NAME_TAKEN while another company in use has the name, in any case: the pages pick companies by name. */
async function refuseTakenName(tx: PoolClient, name: string, except: string | null): Promise<void> {
  const sql = `SELECT 1 FROM companies WHERE lower(name) = lower($1) AND deleted_at IS NULL
    AND ($2::uuid IS NULL OR id <> $2)`;
  if ((await tx.query(sql, [name, except])).rowCount)
    throw new Problem(HTTP.CONFLICT, "COMPANY_NAME_TAKEN");
}

/** A new transporter or agent, its code the next of its kind (TRP-001, AGT-001, …). */
export async function createCompany(pool: Pool, input: CompanyIn): Promise<Company> {
  const id = await inTx(pool, async (tx) => {
    await tx.query(LOCK);
    await refuseTakenName(tx, input.name, null);
    const code = await nextCode(tx, "companies", CODE_PREFIX[input.kind]);
    const companyId = newId();
    const insert = "INSERT INTO companies (id, code, name, kind) VALUES ($1, $2, $3, $4)";
    await tx.query(insert, [companyId, code, input.name, input.kind]);
    return companyId;
  });
  return one(pool, id);
}

/** A new name; the code and the kind stay (the vehicles and crews were checked against the kind). */
export async function renameCompany(
  pool: Pool,
  id: string,
  input: { name: string },
): Promise<Company> {
  await inTx(pool, async (tx) => {
    await tx.query(LOCK);
    await refuseTakenName(tx, input.name, id);
    const sql = `UPDATE companies SET name = $2, updated_at = now()
      WHERE id = $1 AND deleted_at IS NULL`;
    if ((await tx.query(sql, [id, input.name])).rowCount === 0)
      throw new Problem(HTTP.NOT_FOUND, "COMPANY_NOT_FOUND");
  });
  return one(pool, id);
}

/** Soft delete, only once nothing belongs to it any more; past visits and documents keep it. */
export async function deleteCompany(pool: Pool, id: string): Promise<void> {
  await inTx(pool, async (tx) => {
    // ponytail: a vehicle or crew saved for it in the same instant can still land on it; lock in companyByCode if that matters
    await tx.query("SELECT 1 FROM companies WHERE id = $1 FOR UPDATE", [id]);
    const company = await one(tx, id);
    const { vehicles, crews, documents } = company;
    if (vehicles + crews + documents > 0)
      throw new Problem(HTTP.CONFLICT, "COMPANY_IN_USE", { vehicles, crews, documents });
    await tx.query("UPDATE companies SET deleted_at = now(), updated_at = now() WHERE id = $1", [
      id,
    ]);
  });
}
