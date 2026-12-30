import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { db } from "./db";
import { STAFF_HEADER } from "./session";
import { recorded, signedIn, signedOut, signInFailed } from "./staff-events";
import { newStaff, unique } from "./testing";

vi.mock("server-only", () => ({}));

const PIN = "135790";
const KEEPER = { role: "Petugas Gate" };

const turn = (on: boolean) =>
  db().query(
    `INSERT INTO gate_settings (key, enabled) VALUES ('event_log', $1)
     ON CONFLICT (key) DO UPDATE SET enabled = $1`,
    [on],
  );
const rows = async (who: string) => {
  const sql = `SELECT code, lane, data, revision, sent_at FROM site_events
    WHERE data->>'who' = $1 ORDER BY at, id`;
  return (await db().query<{ code: string; lane: string | null; data: object }>(sql, [who])).rows;
};
const act = (id: string, method: string, path: string, status: number) =>
  recorded(
    new Request(`http://gate${path}`, { method, headers: { [STAFF_HEADER]: id } }),
    Promise.resolve(new Response(null, { status })),
  );

beforeEach(() => turn(true));
afterAll(async () => {
  await turn(false);
  await db().end();
});

describe("staff events", () => {
  it("stores the sign-in and the sign-out with the staff, new to the cloud", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    const who = { who: staff.code, name: staff.name, ...KEEPER };
    await signedIn(staff.id);
    await signedOut(staff.id);

    const fresh = { lane: null, revision: 1, sent_at: null };
    expect(await rows(staff.code)).toEqual([
      { code: "SIGN_IN", data: { ...who, result: "ok" }, ...fresh },
      { code: "SIGN_OUT", data: who, ...fresh },
    ]);
  });

  it("stores nothing while the switch is off", async () => {
    await turn(false);
    const staff = await newStaff("GATE_KEEPER", PIN);
    await signedIn(staff.id);

    expect(await rows(staff.code)).toEqual([]);
  });

  it("keeps a wrong sign-in once a minute, and never what was typed", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    const typed = `RAHASIA-${unique()}`;
    for (let i = 0; i < 3; i += 1) await signInFailed(staff.code);
    await signInFailed(typed);

    const kept = await rows(staff.code);
    expect(kept.length).toBeGreaterThanOrEqual(1);
    expect(kept.length).toBeLessThanOrEqual(2); // two when the minute turned in between
    expect(kept[0]).toMatchObject({ code: "SIGN_IN", data: { result: "wrong" } });
    const all = await db().query("SELECT source_id, data::text FROM site_events");
    expect(JSON.stringify(all.rows)).not.toContain(typed);
  });

  it("stores an action that was done, not one that was refused", async () => {
    const staff = await newStaff("GATE_KEEPER", PIN);
    const refusedAnswer = await act(staff.id, "POST", "/api/v1/companies", 422);
    await act(staff.id, "POST", "/api/v1/lanes/IN-1/scan", 200);

    expect(refusedAnswer.status).toBe(422);
    const scan = { what: "SCAN", who: staff.code, name: staff.name, ...KEEPER };
    await vi.waitFor(async () =>
      expect(await rows(staff.code)).toMatchObject([
        { code: "STAFF_ACTION", lane: "IN-1", data: scan },
      ]),
    );
  });

  it("never fails the request when it cannot be stored", async () => {
    await expect(signedIn("not-a-staff")).resolves.toBeUndefined();
    const query = vi.spyOn(db(), "query").mockRejectedValue(new Error("away"));
    await expect(signedIn("x")).resolves.toBeUndefined();
    await expect(signInFailed("x")).resolves.toBeUndefined();
    query.mockRestore();
  });
});
