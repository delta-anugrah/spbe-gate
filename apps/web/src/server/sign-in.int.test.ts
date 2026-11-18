import { hash } from "@node-rs/argon2";
import { newId } from "@spbe-gate/core";
import { afterAll, describe, expect, it, vi } from "vitest";

import { db } from "./db";
import { signIn } from "./sign-in";
import { newStaff, refusal, unique } from "./testing";

const PIN = "135790";
const WRONG = "000000";
const FIRST_PIN = "246813";
const DEFAULT_PIN = "123456";
const CODE_FAILS = 5;
const IP_FAILS = 20;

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

  it("stops a code after 5 wrong PINs in 5 minutes, the right PIN too", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    for (let i = 0; i < CODE_FAILS; i += 1)
      await refusal(signIn(db(), { code: staff.code, pin: WRONG }));

    expect(await refusal(signIn(db(), { code: staff.code, pin: PIN }))).toEqual([
      429,
      "TOO_MANY_TRIES",
    ]);
  });

  it("never counts a right PIN, and a right PIN clears the wrong ones", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    for (let i = 0; i < CODE_FAILS * 2; i += 1)
      expect(await signIn(db(), { code: staff.code, pin: PIN })).toEqual(staff);
    for (let i = 0; i < CODE_FAILS - 1; i += 1)
      await refusal(signIn(db(), { code: staff.code, pin: WRONG }));
    await signIn(db(), { code: staff.code, pin: PIN });
    await refusal(signIn(db(), { code: staff.code, pin: WRONG }));

    expect(await signIn(db(), { code: staff.code, pin: PIN })).toEqual(staff);
  });

  it("lets only 5 of many parallel guesses through to the PIN check", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    const guesses = Array.from({ length: CODE_FAILS * 2 }, () =>
      refusal(signIn(db(), { code: staff.code, pin: WRONG })),
    );
    const answers = await Promise.all(guesses);

    const wrong = answers.filter((answer) => JSON.stringify(answer) === '[401,"WRONG_PIN"]');
    expect(wrong).toHaveLength(CODE_FAILS);
  });

  it("stops an IP after 20 wrong PINs across codes, other IPs still get in", async () => {
    const ip = `198.51.100.${unique()}`;
    const staff = await newStaff("GATE_KEEPER", PIN);
    for (let i = 0; i < IP_FAILS; i += 1)
      await refusal(signIn(db(), { code: `NO-${unique()}`, pin: WRONG }, ip));

    expect(await refusal(signIn(db(), { code: staff.code, pin: PIN }, ip))).toEqual([
      429,
      "TOO_MANY_TRIES",
    ]);
    expect(await signIn(db(), { code: staff.code, pin: PIN }, "203.0.113.9")).toEqual(staff);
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

  it("never turns an SPV-001 that was given another role back into a supervisor", async () => {
    const supervisors = "UPDATE users SET deleted_at = now() WHERE role = 'SITE_SUPERVISOR'";
    await db().query(`${supervisors} AND deleted_at IS NULL`);
    const spv =
      "INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, 'SPV-001', 'Dev', 'DEVELOPER', $2) ON CONFLICT (code) DO UPDATE SET role = 'DEVELOPER', deleted_at = NULL, pin_hash = EXCLUDED.pin_hash";
    await db().query(spv, [newId(), await hash(FIRST_PIN)]);
    vi.stubEnv("SUPERVISOR_PIN", undefined);
    const attempt = await refusal(signIn(db(), { code: "SPV-001", pin: DEFAULT_PIN })).finally(() =>
      vi.unstubAllEnvs(),
    );

    expect(attempt).toEqual([401, "WRONG_PIN"]);
    const row = await db().query("SELECT role FROM users WHERE code = 'SPV-001'");
    expect(row.rows).toEqual([{ role: "DEVELOPER" }]);
    expect(await signIn(db(), { code: "SPV-001", pin: FIRST_PIN })).toMatchObject({
      role: "DEVELOPER",
    });
  });

  it("makes SPV-001 with PIN 123456 when SUPERVISOR_PIN is not set", async () => {
    await db().query("DELETE FROM users WHERE code = 'SPV-001' AND role <> 'SITE_SUPERVISOR'");
    const sql = "UPDATE users SET deleted_at = now() WHERE role = 'SITE_SUPERVISOR'";
    await db().query(`${sql} AND deleted_at IS NULL`);
    vi.stubEnv("SUPERVISOR_PIN", undefined);
    const first = await signIn(db(), { code: "SPV-001", pin: DEFAULT_PIN }).finally(() =>
      vi.unstubAllEnvs(),
    );

    expect(first).toMatchObject({ code: "SPV-001", role: "SITE_SUPERVISOR" });
  });
});
