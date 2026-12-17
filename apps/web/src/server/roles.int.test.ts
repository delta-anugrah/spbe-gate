import { newId } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { parse } from "./http";
import { actionsOf, grantsOf } from "./permissions";
import { ROLE_CODE } from "./role-code";
import { createRole, deleteRole, listRoles, matrix, renameRole, roleIn, saveMatrix } from "./roles";
import { refusal, unique } from "./testing";

const BY = newId();
const NAME = "Admin SPBE";
const PREFIX = "ADM";
// the test DB lives on between runs: the roles of the fixed name and prefix above go before and after
const MINE = "NOT built_in AND (code = 'ADMIN_SPBE' OR code_prefix = 'ADM' OR name LIKE 'Uji %')";
const CLEAN = [
  `DELETE FROM users WHERE role IN (SELECT code FROM roles WHERE ${MINE})`,
  `DELETE FROM roles WHERE ${MINE}`,
];
const letters = (n: number): string =>
  Array.from({ length: n }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join(
    "",
  );
const randomPrefix = (): string => letters(4);
const randomName = (): string => `Uji ${letters(8)}`;
const cleanUp = async (): Promise<void> => {
  for (const sql of CLEAN) await db().query(sql);
};
const auditCount = async (): Promise<number> => {
  const sql = "SELECT count(*)::int AS n FROM audit_akses";
  return (await db().query<{ n: number }>(sql)).rows[0]?.n ?? 0;
};

/** A new role under a name and prefix no other test uses. */
const another = () => createRole(db(), BY, { name: randomName(), codePrefix: randomPrefix() });

beforeAll(cleanUp);
afterAll(async () => {
  await cleanUp();
  await db().end();
});

// refused calls are functions, started where awaited: an earlier rejection is an unhandled error
describe("creating a role", () => {
  it("makes its code from the name and copies the grants of another role", async () => {
    const role = await createRole(db(), BY, {
      name: NAME,
      codePrefix: PREFIX,
      copyFrom: "GATE_KEEPER",
    });

    expect(role).toEqual({
      code: "ADMIN_SPBE",
      name: NAME,
      builtIn: false,
      codePrefix: PREFIX,
    });
    expect(await grantsOf(db(), "ADMIN_SPBE")).toEqual(await grantsOf(db(), "GATE_KEEPER"));
    expect((await listRoles(db())).find((r) => r.code === "ADMIN_SPBE")?.staffCount).toBe(0);
  });

  it("refuses a prefix or a name another role has, in any case", async () => {
    const prefix = () => createRole(db(), BY, { name: randomName(), codePrefix: "gk" });
    const name = () => createRole(db(), BY, { name: "petugas  gate", codePrefix: randomPrefix() });

    expect(await refusal(prefix())).toEqual([409, "ROLE_PREFIX_TAKEN"]);
    expect(await refusal(name())).toEqual([409, "ROLE_NAME_TAKEN"]);
  });

  it("refuses a prefix that is not 2 to 4 letters, and a copy of a role that does not exist", async () => {
    const bad = (codePrefix: string) => () => parse(roleIn, { name: "Uji Baru", codePrefix });

    for (const codePrefix of ["A", "ABCDE", "A1", "A-B"]) expect(bad(codePrefix)).toThrow();
    expect(parse(roleIn, { name: "Uji Baru", codePrefix: " ab " }).codePrefix).toBe("AB");
    const copy = (copyFrom: string) =>
      createRole(db(), BY, { name: randomName(), codePrefix: randomPrefix(), copyFrom });
    expect(await refusal(copy("NOPE"))).toEqual([404, "ROLE_NOT_FOUND"]);
    expect(await refusal(copy("DEVELOPER"))).toEqual([422, "ROLE_NOT_COPYABLE"]); // it has no rows
  });

  it("refuses a name whose code the session would reject, saving nothing", async () => {
    const tooLong = "Abcdefghij Abcdefghij Abcdefghij"; // 32 characters: the longest that fits
    const names = ["Admin 2", "1st Shift", "Admin-SPBE", "Admin SPBE ".repeat(4), `${tooLong}x`];

    for (const name of names) {
      expect(() => parse(roleIn, { name, codePrefix: "ZZZ" }), name).toThrow();
      const direct = createRole(db(), BY, { name, codePrefix: "ZZZ" });
      expect(await refusal(direct), name).toEqual([422, "INVALID_INPUT"]);
    }
    expect(tooLong).toHaveLength(32);
    const fits = parse(roleIn, { name: tooLong, codePrefix: randomPrefix() });
    const role = await createRole(db(), BY, fits);
    expect(ROLE_CODE.test(role.code)).toBe(true);
    expect(role.code).toBe(tooLong.toUpperCase().replaceAll(" ", "_"));
    expect((await listRoles(db())).some((r) => r.code === "ADMIN_2")).toBe(false);
    await deleteRole(db(), BY, role.code);
  });
});

describe("renaming and deleting a role", () => {
  it("renames a role, never to a name another has", async () => {
    const role = await another();
    const renamed = randomName();

    expect((await renameRole(db(), BY, role.code, renamed)).name).toBe(renamed);
    expect(await refusal(renameRole(db(), BY, role.code, "Manager SPBE"))).toEqual([
      409,
      "ROLE_NAME_TAKEN",
    ]);
    expect(await refusal(renameRole(db(), BY, "NOPE", "Apa Saja"))).toEqual([
      404,
      "ROLE_NOT_FOUND",
    ]);
  });

  it("deletes a made role, with its grants, but never a built-in one", async () => {
    const role = await another();
    await saveMatrix(db(), BY, [{ role: role.code, feature: "logbook", level: "VIEW" }]);
    await deleteRole(db(), BY, role.code);

    expect((await listRoles(db())).some((r) => r.code === role.code)).toBe(false);
    const left = "SELECT 1 FROM role_permissions WHERE role = $1";
    expect((await db().query(left, [role.code])).rowCount).toBe(0);
    expect(await refusal(deleteRole(db(), BY, "GATE_KEEPER"))).toEqual([409, "ROLE_BUILT_IN"]);
    expect(await refusal(deleteRole(db(), BY, role.code))).toEqual([404, "ROLE_NOT_FOUND"]);
  });

  it("keeps a role while any account holds it, a switched-off one included", async () => {
    const role = await another();
    const user =
      "INSERT INTO users (id, code, name, role, pin_hash, deleted_at) VALUES ($1, $2, 'Uji', $3, 'x', now())";
    await db().query(user, [newId(), `T-${unique()}`, role.code]);

    const refused = await refusal(deleteRole(db(), BY, role.code));
    expect(refused).toEqual([409, "ROLE_IN_USE"]);
    expect((await listRoles(db())).find((r) => r.code === role.code)?.staffCount).toBe(1);
    await expect(deleteRole(db(), BY, role.code)).rejects.toMatchObject({ extra: { count: 1 } });
  });
});

describe("the permission matrix", () => {
  it("lists every feature and role, the locked ones marked", async () => {
    const { features, roles, grants } = await matrix(db());

    expect(features.find((f) => f.code === "hak-akses")?.locked).toBe(true);
    expect(features.find((f) => f.code === "gate")?.locked).toBe(false);
    expect(roles.find((r) => r.code === "DEVELOPER")?.locked).toBe(true);
    expect(roles.find((r) => r.code === "GATE_KEEPER")?.locked).toBe(false);
    expect(grants.DEVELOPER?.["hak-akses"]).toBe("EDIT");
    expect(grants.GATE_KEEPER?.dokumen).toBe("VIEW"); // migration 0022: the Supervisor's rights, dokumen view only
  });

  it("saves nothing when one change touches Developer or a Developer-only feature", async () => {
    const role = await another();
    const fine = { role: role.code, feature: "logbook", level: "VIEW" as const };
    const before = await auditCount();

    const onDeveloper = () =>
      saveMatrix(db(), BY, [fine, { role: "DEVELOPER", feature: "gate", level: null }]);
    const onFeature = () =>
      saveMatrix(db(), BY, [fine, { role: role.code, feature: "hak-akses", level: "EDIT" }]);

    expect(await refusal(onDeveloper())).toEqual([403, "ROLE_LOCKED"]);
    expect(await refusal(onFeature())).toEqual([403, "FEATURE_LOCKED"]);
    expect(await grantsOf(db(), role.code)).toEqual({});
    expect(await auditCount()).toBe(before);
  });

  it("refuses a feature or a role that does not exist, saving nothing", async () => {
    const role = await another();
    const fine = { role: role.code, feature: "logbook", level: "VIEW" as const };

    const feature = () =>
      saveMatrix(db(), BY, [fine, { role: role.code, feature: "x", level: "VIEW" }]);
    const unknown = () =>
      saveMatrix(db(), BY, [fine, { role: "NOPE", feature: "gate", level: "VIEW" }]);

    expect(await refusal(feature())).toEqual([422, "INVALID_INPUT"]);
    expect(await refusal(unknown())).toEqual([404, "ROLE_NOT_FOUND"]);
    expect(await grantsOf(db(), role.code)).toEqual({});
  });

  it("takes effect at once, and leaves one audit line per change", async () => {
    const role = await another();
    expect(await grantsOf(db(), role.code)).toEqual({}); // cached empty
    const before = await auditCount();

    await saveMatrix(db(), BY, [
      { role: role.code, feature: "gate", level: "EDIT" },
      { role: role.code, feature: "logbook", level: "VIEW" },
    ]);
    expect(await grantsOf(db(), role.code)).toEqual({ gate: "EDIT", logbook: "VIEW" });
    await saveMatrix(db(), BY, [{ role: role.code, feature: "gate", level: null }]);

    expect(await grantsOf(db(), role.code)).toEqual({ logbook: "VIEW" });
    expect(await auditCount()).toBe(before + 3);
  });

  it("ticks an action only while the role can open its feature, and drops it with the feature", async () => {
    const role = await another();
    const tick = (action: string, on = true) => ({
      role: role.code,
      feature: "dokumen",
      action,
      on,
    });
    const before = await auditCount();

    expect(await refusal(saveMatrix(db(), BY, [], [tick("ubah")]))).toEqual([
      422,
      "ACTION_NEEDS_VIEW",
    ]);
    expect(await refusal(saveMatrix(db(), BY, [], [tick("hapus")]))).toEqual([
      422,
      "INVALID_INPUT",
    ]);
    expect(await auditCount()).toBe(before);

    await saveMatrix(
      db(),
      BY,
      [{ role: role.code, feature: "dokumen", level: "VIEW" }],
      [tick("buat_manual")],
    );
    expect(await actionsOf(db(), role.code)).toEqual({ dokumen: ["buat_manual"] });
    expect((await matrix(db())).actions[role.code]).toEqual({ dokumen: ["buat_manual"] });
    expect(await auditCount()).toBe(before + 2); // the level and the action, each a line

    await saveMatrix(db(), BY, [{ role: role.code, feature: "dokumen", level: null }]);
    expect(await actionsOf(db(), role.code)).toEqual({});
  });
});
