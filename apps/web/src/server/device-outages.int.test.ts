import { newId } from "@spbe-gate/core";
import { afterAll, expect, it } from "vitest";

import { db } from "./db";
import { deviceOutages } from "./device-outages";
import { unique } from "./testing";

afterAll(() => db().end());

const clock = { now: () => new Date("2026-06-03T00:00:00Z") };

async function row(device: string, status: string, ts: string): Promise<void> {
  const sql = "INSERT INTO device_heartbeats (id, device_id, status, ts) VALUES ($1, $2, $3, $4)";
  await db().query(sql, [newId(), device, status, ts]);
}

it("lists the outages that touch the days, newest first, one still open until now", async () => {
  const run = unique();
  const relay = `relay:${run}`; // a code may hold a colon
  await row(`io:${relay}`, "DOWN", "2026-05-31T10:00:00Z"); // over before 2 June WIB
  await row(`io:${relay}`, "UP", "2026-05-31T11:00:00Z");
  await row(`io:${relay}`, "DOWN", "2026-06-01T16:00:00Z"); // from 1 June into 2 June WIB
  await row(`io:${relay}`, "UP", "2026-06-01T17:30:00Z");
  await row(`rfid:${run}`, "DOWN", "2026-06-02T03:00:00Z");
  await row(`rfid:${run}`, "REMOVED", "2026-06-02T03:01:00Z");
  await row(`anpr:${run}`, "DOWN", "2026-06-02T04:00:00Z");
  await row(`cameras:${run}`, "DOWN", "2026-06-02T17:00:00Z"); // 3 June WIB

  const found = await deviceOutages(db(), { from: "2026-06-02", to: "2026-06-02" }, clock);

  expect(
    found
      .filter((o) => o.code.endsWith(run))
      .map((o) => [o.kind, o.code, o.up === null, o.removed, o.seconds]),
  ).toEqual([
    ["anpr", run, true, false, 72_000],
    ["rfid", run, false, true, 60],
    ["io", relay, false, false, 5400],
  ]);
});
