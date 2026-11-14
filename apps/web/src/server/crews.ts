import "server-only";

import type { Pool } from "pg";
import { z } from "zod";

import type { CrewLicense } from "../lib/api";
import type { Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { safeText } from "./text";

const LICENSE_MAX = 30; // a SIM number is 12 to 14 digits; room for its separators

export const licenseIn = z.object({
  license_no: safeText(z.string().trim().min(1).max(LICENSE_MAX)).nullable(),
  license_valid_until: z.iso.date().nullable(), // the SIM's last valid day, WIB
});
type LicenseIn = z.infer<typeof licenseIn>;

const FIELDS = "id, license_no, license_valid_until::text AS license_valid_until";

/** Each crew's driving licence (SIM); the gate holds a crew past its last valid day (LICENSE_EXPIRED). */
export async function listLicenses(q: Queryable): Promise<CrewLicense[]> {
  const sql = `SELECT ${FIELDS} FROM crews WHERE deleted_at IS NULL`;
  return (await q.query<CrewLicense>(sql)).rows;
}

export async function setLicense(pool: Pool, id: string, input: LicenseIn): Promise<CrewLicense> {
  const sql = `UPDATE crews SET license_no = $2, license_valid_until = $3, updated_at = now()
    WHERE id = $1 AND deleted_at IS NULL RETURNING ${FIELDS}`;
  const values = [id, input.license_no, input.license_valid_until];
  const [license] = (await pool.query<CrewLicense>(sql, values)).rows;
  if (license === undefined) throw new Problem(HTTP.NOT_FOUND, "CREW_NOT_FOUND");
  return license;
}
