import { afterAll, describe, expect, it, vi } from "vitest";

import { db } from "./db";
import { signIn } from "./sign-in";
import { newStaff, refusal, unique } from "./testing";

const PIN = "135790";
const WRONG = "000000";
const FIRST_PIN = "246813";
const TRIES = 5;

afterAll(() => db().end());

describe("signing in", () => {
  it("lets a staff in with its code and its PIN only", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);

    expect(await signIn(db(), { code: staff.code, pin: PIN })).toEqual(staff);
    expect(await refusal(signIn(db(), { code: staff.code, pin: WRONG }))).toEqual([
      401,
      "WRONG_PIN",
    ]);
    expect(await refusal(signIn(db(), { code: `NO-${unique()}`, pin: PIN }))).toEqual([
      401,
      "WRONG_PIN",
    ]);
  });

  it("stops a code after 5 tries in 5 minutes, the right PIN too", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    for (let i = 0; i < TRIES; i += 1)
      await refusal(signIn(db(), { code: staff.code, pin: WRONG }));

    expect(await refusal(signIn(db(), { code: staff.code, pin: PIN }))).toEqual([
      429,
      "TOO_MANY_TRIES",
    ]);
  });

  it("makes the first supervisor from SUPERVISOR_PIN while there is none", async () => {
    const sql = "UPDATE users SET deleted_at = now() WHERE role = 'SITE_SUPERVISOR'";
    await db().query(`${sql} AND deleted_at IS NULL`);
    vi.stubEnv("SUPERVISOR_PIN", FIRST_PIN);
    const first = await signIn(db(), { code: "SPV-001", pin: FIRST_PIN }).finally(() =>
      vi.unstubAllEnvs(),
    );

    expect(first).toMatchObject({ code: "SPV-001", role: "SITE_SUPERVISOR" });
  });
});
