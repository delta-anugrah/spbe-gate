import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { signIn } from "./sign-in";
import { findStaff } from "./staff";
import { changeOwnPin, createStaff, deactivateStaff, listStaff, setPin } from "./staff-admin";
import { refusal, unique } from "./testing";

const PIN = "112233";
const NEW_PIN = "445566";
const NOBODY = "0190f000-0000-7000-8000-000000000000";
const numberOf = (code: string): number => Number(code.split("-")[1]);
const gateKeeper = () => ({ name: `Petugas ${unique()}`, role: "GATE_KEEPER" as const, pin: PIN });
const supervisor = () => ({
  name: `Kepala ${unique()}`,
  role: "SITE_SUPERVISOR" as const,
  pin: PIN,
});

afterAll(() => db().end());

describe("staff", () => {
  it("gives a new staff the next code of its role, and it signs in with its PIN", async () => {
    const first = await createStaff(db(), gateKeeper());
    const second = await createStaff(db(), gateKeeper());
    const boss = await createStaff(db(), supervisor());

    expect(first.code).toMatch(/^GK-\d{3,}$/);
    expect(numberOf(second.code)).toBe(numberOf(first.code) + 1);
    expect(boss.code).toMatch(/^SPV-\d{3,}$/);
    expect(await signIn(db(), { code: first.code, pin: PIN })).toEqual(first);
    expect(await listStaff(db())).toContainEqual(first);
  });

  it("changes a PIN, after which the old one no longer signs in", async () => {
    const staff = await createStaff(db(), gateKeeper());
    await setPin(db(), staff.id, { pin: NEW_PIN });

    expect(await refusal(signIn(db(), { code: staff.code, pin: PIN }))).toEqual([401, "WRONG_PIN"]);
    expect(await signIn(db(), { code: staff.code, pin: NEW_PIN })).toEqual(staff);
  });

  it("lets a staff change its own PIN, only with its current one", async () => {
    const staff = await createStaff(db(), gateKeeper());
    const wrong = changeOwnPin(db(), staff.id, { current: NEW_PIN, pin: NEW_PIN });

    expect(await refusal(wrong)).toEqual([422, "CURRENT_PIN_WRONG"]);
    await changeOwnPin(db(), staff.id, { current: PIN, pin: NEW_PIN });
    expect(await signIn(db(), { code: staff.code, pin: NEW_PIN })).toEqual(staff);
  });

  it("switches a staff off, but never oneself", async () => {
    const boss = await createStaff(db(), supervisor());
    const staff = await createStaff(db(), gateKeeper());
    await deactivateStaff(db(), staff.id, boss.id);

    expect(await findStaff(db(), staff.id)).toBeNull();
    expect(await refusal(deactivateStaff(db(), boss.id, boss.id))).toEqual([409, "STAFF_IS_YOU"]);
    expect(await refusal(deactivateStaff(db(), staff.id, boss.id))).toEqual([
      404,
      "STAFF_NOT_FOUND",
    ]);
    expect(await refusal(setPin(db(), NOBODY, { pin: NEW_PIN }))).toEqual([404, "STAFF_NOT_FOUND"]);
  });
});
