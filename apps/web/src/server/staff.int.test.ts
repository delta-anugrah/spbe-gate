import { afterAll, describe, expect, it } from "vitest";

import { db, inTx } from "./db";
import { gateSwitches } from "./gate-settings";
import { disabledFeatures } from "./page-settings";
import { clearGrantsCache } from "./permissions";
import { findProfile } from "./staff";
import { newStaff, unique } from "./testing";

afterAll(() => db().end());

describe("the signed-in staff's profile (/api/auth/me)", () => {
  it("holds the role's name and the grants the sidebar follows", async () => {
    const code = `UJI_${unique()}`;
    await db().query(
      "INSERT INTO roles (code, name, built_in, code_prefix) VALUES ($1, 'Peran Uji', false, $1)",
      [code],
    );
    await db().query(
      "INSERT INTO role_permissions (role, feature, level) VALUES ($1, 'logbook', 'VIEW')",
      [code],
    );
    const staff = await newStaff(code, "135790");
    clearGrantsCache();

    const sites = await db().query<{ code: string; name: string; timezone: string }>(
      "SELECT code, name, timezone FROM sites WHERE deleted_at IS NULL",
    );
    expect(await findProfile(db(), staff.id)).toEqual({
      ...staff,
      roleName: "Peran Uji",
      grants: { logbook: "VIEW" },
      actions: {},
      disabled: [...(await disabledFeatures(db()))].sort(),
      switches: await gateSwitches(db()),
      site: sites.rows[0],
    });
  });

  it("holds no site before the PC is activated, instead of failing", async () => {
    const staff = await newStaff("DEVELOPER", "135790");
    const rollback = new Error("rollback");
    const seen = inTx(db(), async (tx) => {
      await tx.query("UPDATE sites SET deleted_at = now() WHERE deleted_at IS NULL");
      expect((await findProfile(tx, staff.id))?.site).toBeNull();
      throw rollback;
    });
    await expect(seen).rejects.toBe(rollback);
  });

  it("gives a Developer every feature, and nothing for a staff switched off", async () => {
    const staff = await newStaff("DEVELOPER", "135790");
    const profile = await findProfile(db(), staff.id);
    expect(profile?.grants["hak-akses"]).toBe("EDIT");
    expect(typeof profile?.roleName).toBe("string");

    await db().query("UPDATE users SET deleted_at = now() WHERE id = $1", [staff.id]);
    expect(await findProfile(db(), staff.id)).toBeNull();
  });
});
