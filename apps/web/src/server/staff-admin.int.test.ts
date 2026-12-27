import { newId } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import type { Level } from "../lib/features";
import { db } from "./db";
import { parse } from "./http";
import { signIn } from "./sign-in";
import { findStaff } from "./staff";
import {
  changeOwnPin,
  changeRole,
  createStaff,
  deactivateStaff,
  listStaff,
  setPin,
  staffIn,
} from "./staff-admin";
import { createRole, deleteRole, saveMatrix } from "./roles";
import { newStaff, refusal, unique } from "./testing";

const PIN = "112233";
const NEW_PIN = "445566";
const NOBODY = "0190f000-0000-7000-8000-000000000000";
const BY = newId();
const NOT_ALLOWED = [403, "ROLE_NOT_ALLOWED"];
const DEV_ONLY = [403, "DEVELOPER_ONLY"];
const numberOf = (code: string): number => Number(code.split("-")[1]);
const named = (role: string) => ({ name: `Petugas ${unique()}`, role, pin: PIN });
const gateKeeper = () => named("GATE_KEEPER");
const letters = (n: number): string =>
  Array.from({ length: n }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join(
    "",
  );
// roles.int.test.ts cleans the same names: the test DB lives on between runs
const MINE = "NOT built_in AND (code = 'ADMIN_SPBE' OR code_prefix = 'ADM' OR name LIKE 'Uji %')";
const cleanUp = async (): Promise<void> => {
  await db().query(`DELETE FROM users WHERE role IN (SELECT code FROM roles WHERE ${MINE})`);
  await db().query(`DELETE FROM roles WHERE ${MINE}`);
};
/** A made role holding exactly these grants. */
async function roleWith(grants: Record<string, Level>): Promise<string> {
  const role = await createRole(db(), BY, { name: `Uji ${letters(8)}`, codePrefix: letters(4) });
  const changes = Object.entries(grants).map(([feature, level]) => ({
    role: role.code,
    feature,
    level,
  }));
  await saveMatrix(db(), BY, changes);
  return role.code;
}
/** The only active Developer, and the one who is it. */
async function onlyDeveloper() {
  await db().query(
    "UPDATE users SET deleted_at = now() WHERE role = 'DEVELOPER' AND deleted_at IS NULL",
  );
  return newStaff("DEVELOPER", PIN);
}
const auditCount = async (): Promise<number> => {
  const sql = "SELECT count(*)::int AS n FROM audit_akses";
  return (await db().query<{ n: number }>(sql)).rows[0]?.n ?? 0;
};

beforeAll(cleanUp);
afterAll(async () => {
  await cleanUp();
  await db().end();
});

describe("staff", () => {
  it("refuses a name the cloud would refuse as created_by_name / edited_by_name", () => {
    const unsafe = (name: string) => () => parse(staffIn, { ...gateKeeper(), name });
    const lineSeps = [0x2028, 0x2029].map((c) => `Budi${String.fromCharCode(c)}X`);
    const refused = ["A<b>", "Budi > Andi", "Budi\u0007 Santoso", "Budi\nSantoso", "Budi\u0085X"];
    for (const name of [...refused, ...lineSeps, "Budi \ud800X"])
      expect(unsafe(name)).toThrow(expect.objectContaining({ reason: "UNSAFE_TEXT" }));
    for (const name of ["Budi Santoso", "Ujang Ma'ruf & Co", "D\"Angelo `Sa'id`", "Budi \u{1F600}"])
      expect(parse(staffIn, { ...gateKeeper(), name }).name).toBe(name);
  });

  it("gives a new staff the next code of its role, and it signs in with its PIN", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);
    const first = await createStaff(db(), boss.id, gateKeeper());
    const second = await createStaff(db(), boss.id, gateKeeper());

    expect(first.code).toMatch(/^GK-\d{3,}$/);
    expect(numberOf(second.code)).toBe(numberOf(first.code) + 1);
    expect(await signIn(db(), { code: first.code, pin: PIN })).toEqual(first);
    expect(await listStaff(db(), boss.id)).toContainEqual({
      ...first,
      roleName: "Petugas Gate",
      created_at: expect.any(String) as string,
    });
  });

  it("lists Developer accounts to a Developer only", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const keeper = await newStaff("GATE_KEEPER", PIN);
    const ids = async (by: string) => (await listStaff(db(), by)).map((s) => s.id);

    expect(await ids(keeper.id)).not.toContain(dev.id);
    expect(await ids(keeper.id)).toContain(keeper.id);
    expect(await ids(dev.id)).toEqual(expect.arrayContaining([dev.id, keeper.id]));
  });

  it("takes a typed code, upper-cased, once; empty is the automatic one; a bad shape is refused", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);
    const code = `gk-budi-${unique()}`.slice(0, 20);
    const typed = await createStaff(db(), boss.id, parse(staffIn, { ...gateKeeper(), code }));
    const again = parse(staffIn, { ...gateKeeper(), code: ` ${code} ` });
    const empty = await createStaff(db(), boss.id, parse(staffIn, { ...gateKeeper(), code: "" }));

    expect(typed.code).toBe(code.toUpperCase());
    expect(await refusal(createStaff(db(), boss.id, again))).toEqual([409, "STAFF_CODE_TAKEN"]);
    expect(empty.code).toMatch(/^GK-\d{3,}$/);
    expect(await signIn(db(), { code: typed.code, pin: PIN })).toEqual(typed);
    for (const bad of ["A", "GK 001", "GK--1", "-GK", "GK-", "GK_1", "A".repeat(21)])
      expect(() => parse(staffIn, { ...gateKeeper(), code: bad })).toThrow(
        expect.objectContaining({ reason: "INVALID_INPUT" }),
      );
  });

  it("changes a PIN, after which the old one no longer signs in", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    await setPin(db(), staff.id, { pin: NEW_PIN }, staff.id);

    expect(await refusal(signIn(db(), { code: staff.code, pin: PIN }))).toEqual([401, "WRONG_PIN"]);
    expect(await signIn(db(), { code: staff.code, pin: NEW_PIN })).toEqual(staff);
  });

  it("lets a staff change its own PIN, only with its current one", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    const wrong = changeOwnPin(db(), staff.id, { current: NEW_PIN, pin: NEW_PIN });

    expect(await refusal(wrong)).toEqual([422, "CURRENT_PIN_WRONG"]);
    await changeOwnPin(db(), staff.id, { current: PIN, pin: NEW_PIN });
    expect(await signIn(db(), { code: staff.code, pin: NEW_PIN })).toEqual(staff);
  });

  it("switches a staff off, but never oneself", async () => {
    const boss = await newStaff("DEVELOPER", PIN);
    const staff = await newStaff("GATE_KEEPER", PIN);
    await deactivateStaff(db(), staff.id, boss.id);

    expect(await findStaff(db(), staff.id)).toBeNull();
    expect(await refusal(deactivateStaff(db(), boss.id, boss.id))).toEqual([409, "STAFF_IS_YOU"]);
    expect(await refusal(deactivateStaff(db(), staff.id, boss.id))).toEqual([
      404,
      "STAFF_NOT_FOUND",
    ]);
    const pin = setPin(db(), NOBODY, { pin: NEW_PIN }, boss.id);
    expect(await refusal(pin)).toEqual([404, "STAFF_NOT_FOUND"]);
  });
});

describe("the role a staff may be given", () => {
  it("lets only a Developer make a Developer", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);
    const dev = await newStaff("DEVELOPER", PIN);

    expect(await refusal(createStaff(db(), boss.id, named("DEVELOPER")))).toEqual(NOT_ALLOWED);
    const made = await createStaff(db(), dev.id, named("DEVELOPER"));
    expect(made.code).toMatch(/^DEV-\d{3,}$/);
  });

  it("never gives a role that holds more than the giver, feature by feature", async () => {
    const giver = await roleWith({ petugas: "EDIT", logbook: "EDIT" });
    const same = await roleWith({ petugas: "EDIT", logbook: "EDIT" });
    const less = await roleWith({ logbook: "VIEW" });
    const boss = await newStaff(giver, PIN);

    expect(await refusal(createStaff(db(), boss.id, gateKeeper()))).toEqual(NOT_ALLOWED); // gate
    expect((await createStaff(db(), boss.id, named(less))).role).toBe(less);
    expect((await createStaff(db(), boss.id, named(same))).role).toBe(same);
  });

  it("lets a gate keeper give Petugas Gate, its own role", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);

    expect((await createStaff(db(), boss.id, gateKeeper())).role).toBe("GATE_KEEPER");
  });

  it("numbers a made role's accounts from its prefix", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    await createRole(db(), BY, { name: "Admin SPBE", codePrefix: "ADM" });

    const first = await createStaff(db(), dev.id, named("ADMIN_SPBE"));
    expect(first.code).toBe("ADM-001");
  });

  it("answers ROLE_UNKNOWN for a role that is not there, creating nothing", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const role = await roleWith({});
    await deleteRole(db(), BY, role);
    const staff = named(role);

    expect(await refusal(createStaff(db(), dev.id, staff))).toEqual([422, "ROLE_UNKNOWN"]);
    expect(await refusal(createStaff(db(), dev.id, named("NOPE")))).toEqual([422, "ROLE_UNKNOWN"]);
    expect((await db().query("SELECT 1 FROM users WHERE name = $1", [staff.name])).rowCount).toBe(
      0,
    );
  });

  it("keeps a role that a staff is being given from being deleted at the same time", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const role = await roleWith({});
    const race = await Promise.all([
      refusal(createStaff(db(), dev.id, named(role))),
      refusal(deleteRole(db(), BY, role)),
    ]);

    // a refusal comes back as [status, reason]; a raw database error would be an Error
    expect(race.filter((answer) => answer instanceof Error)).toEqual([]);
    const sql =
      "SELECT (SELECT count(*) FROM users WHERE role = $1)::int AS users, (SELECT count(*) FROM roles WHERE code = $1)::int AS roles";
    const { rows } = await db().query<{ users: number; roles: number }>(sql, [role]);
    expect(rows[0]?.users === 0 || rows[0]?.roles === 1).toBe(true); // never an account on a role that is gone
  });
});

describe("another account's PIN and switch-off", () => {
  it("are refused to a gate keeper, even for another gate keeper, changing nothing", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);
    const other = await newStaff("GATE_KEEPER", PIN);
    const dev = await newStaff("DEVELOPER", PIN);
    const made = await newStaff(await roleWith({ petugas: "EDIT", gate: "EDIT" }), PIN);

    for (const target of [other, dev]) {
      expect(await refusal(setPin(db(), target.id, { pin: NEW_PIN }, boss.id))).toEqual(DEV_ONLY);
      expect(await refusal(deactivateStaff(db(), target.id, boss.id))).toEqual(DEV_ONLY);
    }
    expect(await refusal(setPin(db(), other.id, { pin: NEW_PIN }, made.id))).toEqual(DEV_ONLY);
    expect(await refusal(changeRole(db(), boss.id, other.id, "GATE_KEEPER"))).toEqual(NOT_ALLOWED);
    expect(await signIn(db(), { code: other.code, pin: PIN })).toEqual(other); // PIN unchanged
    expect(await findStaff(db(), other.id)).not.toBeNull(); // still in service
  });

  it("are a Developer's: a new PIN and a switch-off of a gate keeper", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const keeper = await newStaff("GATE_KEEPER", PIN);

    await setPin(db(), keeper.id, { pin: NEW_PIN }, dev.id);
    expect(await signIn(db(), { code: keeper.code, pin: NEW_PIN })).toEqual(keeper);
    await deactivateStaff(db(), keeper.id, dev.id);
    expect(await findStaff(db(), keeper.id)).toBeNull();
  });

  it("leave a gate keeper its own PIN", async () => {
    const keeper = await newStaff("GATE_KEEPER", PIN);

    await changeOwnPin(db(), keeper.id, { current: PIN, pin: NEW_PIN });
    expect(await signIn(db(), { code: keeper.code, pin: NEW_PIN })).toEqual(keeper);
  });
});

describe("changing the role of an account", () => {
  it("is for a Developer only, writes an audit line, and holds from the next sign-in", async () => {
    const boss = await newStaff("GATE_KEEPER", PIN);
    const dev = await newStaff("DEVELOPER", PIN);
    const staff = await newStaff("GATE_KEEPER", PIN);
    const before = await auditCount();

    expect(await refusal(changeRole(db(), boss.id, staff.id, "DEVELOPER"))).toEqual(NOT_ALLOWED);
    expect(await auditCount()).toBe(before);
    const changed = await changeRole(db(), dev.id, staff.id, "DEVELOPER");

    expect(changed).toEqual({ ...staff, role: "DEVELOPER" });
    expect(await auditCount()).toBe(before + 1);
    expect(await signIn(db(), { code: staff.code, pin: PIN })).toEqual(changed);
  });

  it("refuses a role or an account that is not there", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const staff = await newStaff("GATE_KEEPER", PIN);

    expect(await refusal(changeRole(db(), dev.id, staff.id, "NOPE"))).toEqual([
      422,
      "ROLE_UNKNOWN",
    ]);
    expect(await refusal(changeRole(db(), dev.id, NOBODY, "GATE_KEEPER"))).toEqual([
      404,
      "STAFF_NOT_FOUND",
    ]);
    expect((await findStaff(db(), staff.id))?.role).toBe("GATE_KEEPER");
  });

  it("moves an account off a role so the role can be deleted", async () => {
    const dev = await newStaff("DEVELOPER", PIN);
    const role = await roleWith({ logbook: "VIEW" });
    const staff = await newStaff(role, PIN);

    expect(await refusal(deleteRole(db(), BY, role))).toEqual([409, "ROLE_IN_USE"]);
    await changeRole(db(), dev.id, staff.id, "GATE_KEEPER");
    await deleteRole(db(), BY, role);
  });
});

describe("the last Developer", () => {
  it("cannot be moved to another role, not even by itself", async () => {
    const last = await onlyDeveloper();

    expect(await refusal(changeRole(db(), last.id, last.id, "GATE_KEEPER"))).toEqual([
      409,
      "LAST_DEVELOPER",
    ]);
    expect((await findStaff(db(), last.id))?.role).toBe("DEVELOPER");
    const other = await newStaff("DEVELOPER", PIN);
    await changeRole(db(), last.id, last.id, "GATE_KEEPER"); // two: one may step down
    expect((await findStaff(db(), other.id))?.role).toBe("DEVELOPER");
  });

  it("cannot be switched off, even by a Developer whose session is out of date", async () => {
    const last = await onlyDeveloper();
    const gone = await newStaff("DEVELOPER", PIN);
    await db().query("UPDATE users SET deleted_at = now() WHERE id = $1", [gone.id]);

    expect(await refusal(deactivateStaff(db(), last.id, gone.id))).toEqual([409, "LAST_DEVELOPER"]);
    expect(await findStaff(db(), last.id)).not.toBeNull();
  });

  it("lets only one of two Developers switch the other off at once", async () => {
    const first = await onlyDeveloper();
    const second = await newStaff("DEVELOPER", PIN);
    const answers = await Promise.all([
      refusal(deactivateStaff(db(), first.id, second.id)),
      refusal(deactivateStaff(db(), second.id, first.id)),
    ]);

    expect(answers.filter((a) => a === undefined)).toHaveLength(1);
    expect(answers.filter((a) => JSON.stringify(a) === '[409,"LAST_DEVELOPER"]')).toHaveLength(1);
  });
});
