import { randomInt } from "node:crypto";

import { hash } from "@node-rs/argon2";
import { newId } from "@spbe-gate/core";
import { z } from "zod";

import { testRoutesEnabled } from "@/platform/test-only";
import { nextCode } from "@/server/codes";
import { db, inTx } from "@/server/db";
import { body, HTTP, respond } from "@/server/http";
import { DEVELOPER } from "@/server/permissions";
import { roleCode } from "@/server/roles";

// shortcut: a site PC started with APP_ENV=test lets anyone mint a Developer here; upgrade to a DB global setup in e2e before any site config can set APP_ENV.
const PIN_LOW = 10_000_000; // eight digits
const PIN_HIGH = 100_000_000;
const input = z.object({ clearRole: roleCode });

/** Test-only (e2e): a fresh Developer with a random PIN, after removing a made role a previous run left with its accounts; 404 unless APP_ENV=test. */
export async function POST(req: Request): Promise<Response> {
  if (!testRoutesEnabled()) return new Response(null, { status: HTTP.NOT_FOUND });
  return respond(async () => {
    const { clearRole } = await body(req, input);
    const pin = String(randomInt(PIN_LOW, PIN_HIGH));
    const pinHash = await hash(pin);
    return inTx(db(), async (tx) => {
      const code = await nextCode(tx, "users", "DEV"); // its table lock first: desktop and mobile call this at once
      const made = "SELECT 1 FROM roles WHERE code = $1 AND NOT built_in";
      if ((await tx.query(made, [clearRole])).rowCount) {
        await tx.query("DELETE FROM users WHERE role = $1", [clearRole]);
        await tx.query("DELETE FROM roles WHERE code = $1", [clearRole]);
      }
      const sql = `INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, $2, 'Developer Uji', $3, $4)`;
      await tx.query(sql, [newId(), code, DEVELOPER, pinHash]);
      return { code, pin };
    });
  });
}
