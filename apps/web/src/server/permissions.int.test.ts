import { afterAll, describe, expect, it } from "vitest";

import { db, type Queryable } from "./db";
import { clearGrantsCache, grantsOf } from "./permissions";
import { unique } from "./testing";

afterAll(() => db().end());

/** A new role holding logbook at VIEW, as the Peran page will make one. */
async function newRole(): Promise<string> {
  const code = `UJI_${unique()}`;
  const role =
    "INSERT INTO roles (code, name, built_in, code_prefix) VALUES ($1, 'Uji', false, $1)";
  await db().query(role, [code]);
  const perm = "INSERT INTO role_permissions (role, feature, level) VALUES ($1, 'logbook', 'VIEW')";
  await db().query(perm, [code]);
  return code;
}

describe("a role's grants", () => {
  it("are read from role_permissions, and read again once the cache is cleared", async () => {
    const role = await newRole();
    expect(await grantsOf(db(), role)).toEqual({ logbook: "VIEW" });

    const sql = "UPDATE role_permissions SET level = 'EDIT' WHERE role = $1";
    await db().query(sql, [role]);
    expect(await grantsOf(db(), role)).toEqual({ logbook: "VIEW" }); // cached until cleared
    clearGrantsCache();
    expect(await grantsOf(db(), role)).toEqual({ logbook: "EDIT" });
  });

  it("are not cached from a read that a clear overtook", async () => {
    const role = `UJI_${unique()}`;
    let release = (): void => undefined;
    const slow = {
      query: async () => {
        await new Promise<void>((resolve) => (release = resolve));
        return { rows: [{ feature: "logbook", level: "VIEW" }] };
      },
    } as unknown as Queryable;
    const pending = grantsOf(slow, role);
    clearGrantsCache();
    release();

    expect(await pending).toEqual({ logbook: "VIEW" }); // that caller gets what it read
    expect(await grantsOf(db(), role)).toEqual({}); // the next one reads again: there is no such role
  });

  it("are nothing for a role that does not exist", async () => {
    expect(await grantsOf(db(), `NONE_${unique()}`)).toEqual({});
  });

  it("are the seeded ones for the built-in roles, and every feature for a Developer", async () => {
    clearGrantsCache();
    expect((await grantsOf(db(), "GATE_KEEPER")).gate).toBe("EDIT");
    expect((await grantsOf(db(), "SITE_SUPERVISOR"))["hak-akses"]).toBeUndefined();
    expect((await grantsOf(db(), "DEVELOPER"))["hak-akses"]).toBe("EDIT");
  });
});
