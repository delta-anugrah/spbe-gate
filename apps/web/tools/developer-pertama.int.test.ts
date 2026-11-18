import { afterAll, beforeEach, describe, expect, it } from "vitest";

import { db, inTx } from "../src/server/db";
import { nextCode } from "../src/server/codes";
import { PIN as WEB_PIN, signIn } from "../src/server/sign-in";
import { refusal } from "../src/server/testing";
import { buatDeveloper, PESAN_SUDAH_ADA, PIN } from "./developer-pertama.mjs";

const GOOD_PIN = "246813";
const NAME = "Abel Developer";
const DEV_CODE = /^DEV-\d{3,}$/;
const numberOf = (code: string): number => Number(code.split("-")[1]);

// the test DB lives on between runs: each test starts with no Developer in service
beforeEach(async () => {
  await db().query(
    "UPDATE users SET deleted_at = now() WHERE role = 'DEVELOPER' AND deleted_at IS NULL",
  );
});
afterAll(() => db().end());

async function lastDeveloperNumber(): Promise<number> {
  const sql = `SELECT COALESCE(max(substring(code from '-([0-9]+)$')::int), 0) AS n
    FROM users WHERE code LIKE 'DEV-%'`;
  return (await db().query<{ n: number }>(sql)).rows[0]?.n ?? 0;
}

describe("buatDeveloper", () => {
  it("makes the next DEV code, and that Developer signs in with the PIN it was given", async () => {
    const before = await lastDeveloperNumber();
    const { code } = await buatDeveloper(db(), NAME, GOOD_PIN);

    expect(code).toMatch(DEV_CODE);
    expect(numberOf(code)).toBe(before + 1);
    expect(await signIn(db(), { code, pin: GOOD_PIN })).toMatchObject({
      code,
      name: NAME,
      role: "DEVELOPER",
    });
    // the staff page numbers from the same place: the next code is the one after
    expect(await inTx(db(), (tx) => nextCode(tx, "users", "DEV"))).toBe(
      `DEV-${String(numberOf(code) + 1).padStart(3, "0")}`,
    );
  });

  it("refuses a second Developer in service, from the setup script", async () => {
    await buatDeveloper(db(), NAME, GOOD_PIN);

    await expect(buatDeveloper(db(), NAME, GOOD_PIN)).rejects.toThrow(PESAN_SUDAH_ADA);
    expect(PESAN_SUDAH_ADA).toBe(
      "Developer sudah ada. Tambah Developer berikutnya dari halaman Petugas.",
    );
  });

  it("lets only one of two runs at once make the first Developer", async () => {
    const runs = await Promise.all([
      refusal(buatDeveloper(db(), NAME, GOOD_PIN)),
      refusal(buatDeveloper(db(), NAME, GOOD_PIN)),
    ]);

    expect(runs.filter((run) => run instanceof Error)).toHaveLength(1);
    const sql =
      "SELECT count(*)::int AS n FROM users WHERE role = 'DEVELOPER' AND deleted_at IS NULL";
    expect((await db().query<{ n: number }>(sql)).rows[0]?.n).toBe(1);
  });

  it("refuses a PIN that is not 4 to 8 digits, and a short name", async () => {
    await expect(buatDeveloper(db(), NAME, "12ab")).rejects.toThrow(/PIN/);
    await expect(buatDeveloper(db(), NAME, "123")).rejects.toThrow(/PIN/);
    await expect(buatDeveloper(db(), NAME, "123456789")).rejects.toThrow(/PIN/);
    await expect(buatDeveloper(db(), "ab", GOOD_PIN)).rejects.toThrow(/Nama/);
    expect(
      (await db().query("SELECT 1 FROM users WHERE role = 'DEVELOPER' AND deleted_at IS NULL"))
        .rowCount,
    ).toBe(0);
  });

  it("writes one DEVELOPER_CREATED line in the access audit", async () => {
    const { code } = await buatDeveloper(db(), NAME, GOOD_PIN);

    const sql = `SELECT "by", detail FROM audit_akses
      WHERE action = 'DEVELOPER_CREATED' AND detail->>'code' = $1`;
    const rows = (await db().query<{ by: string | null; detail: { code: string } }>(sql, [code]))
      .rows;
    expect(rows).toHaveLength(1);
    expect(rows[0]?.by).toBeNull();
  });

  it("checks the PIN with the same rule as sign-in", () => {
    expect(PIN.source).toBe(WEB_PIN.source);
  });
});
