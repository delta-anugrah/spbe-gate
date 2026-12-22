import { afterAll, describe, expect, it } from "vitest";

import { db, type Queryable } from "./db";
import { ALL_ACTIONS, actionsOf, clearGrantsCache, grantsOf } from "./permissions";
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
    expect((await grantsOf(db(), "GATE_KEEPER"))["hak-akses"]).toBeUndefined();
    expect((await grantsOf(db(), "DEVELOPER"))["hak-akses"]).toBe("EDIT");
  });
});

describe("a role's actions", () => {
  it("are read from role_actions, and read again once the cache is cleared", async () => {
    const role = await newRole();
    await db().query(
      "INSERT INTO role_permissions (role, feature, level) VALUES ($1, 'dokumen', 'VIEW')",
      [role],
    );
    expect(await actionsOf(db(), role)).toEqual({});

    const sql = "INSERT INTO role_actions (role, feature, action) VALUES ($1, 'dokumen', $2)";
    await db().query(sql, [role, "buat_manual"]);
    expect(await actionsOf(db(), role)).toEqual({}); // cached until cleared
    clearGrantsCache();
    expect(await actionsOf(db(), role)).toEqual({ dokumen: ["buat_manual"] });
  });

  it("are every action for a Developer, and the gate keeper's manual document and edit, never cancel", async () => {
    expect(await actionsOf(db(), "DEVELOPER")).toEqual(ALL_ACTIONS);
    clearGrantsCache();
    // ubah from migration 0030 (temporary, until the cloud fills every SPA/LO field)
    expect((await actionsOf(db(), "GATE_KEEPER")).dokumen).toEqual(["buat_manual", "ubah"]);
  });
});
