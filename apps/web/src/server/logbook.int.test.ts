import { systemClock } from "@spbe-gate/core";
import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { logbook, steps } from "./logbook";
import { nowIso, passIn, step } from "./testing";

afterAll(() => db().end());

describe("logbook", () => {
  it("shows the passes of a day in the site time zone, newest first, each with its visit", async () => {
    const before = await passIn("RECEIVING", "2026-01-01T16:59:00Z"); // 23:59 WIB, 1 January
    const first = await passIn("DISPATCH", "2026-01-01T17:01:00Z"); // 00:01 WIB, 2 January
    const later = await passIn("RECEIVING", "2026-01-02T09:00:00Z");

    const day = await logbook(db(), "2026-01-02", systemClock);
    const ids = day.map((a) => a.id);

    expect(ids).not.toContain(before.attempt);
    expect(ids).toEqual(expect.arrayContaining([first.attempt, later.attempt]));
    expect(ids.indexOf(later.attempt)).toBeLessThan(ids.indexOf(first.attempt));
    expect(day.find((a) => a.id === first.attempt)).toMatchObject({
      lane: "IN-1",
      direction: "IN",
      outcome: "PASSED",
      plate: first.plate,
      vehicle_type: "AGENT_TRUCK",
      visit: { id: first.visit, flow: "DISPATCH", state: "IN_SITE" },
    });
  });

  it("is today by default", async () => {
    const pass = await passIn("RECEIVING", nowIso());

    expect((await logbook(db(), null, systemClock)).map((a) => a.id)).toContain(pass.attempt);
  });

  it("gives the steps of a pass in order", async () => {
    const pass = await passIn("RECEIVING", nowIso());
    await step(pass.attempt, "DOC_CHECK", "2026-01-03T00:00:02Z");
    await step(pass.attempt, "IDENTIFYING", "2026-01-03T00:00:01Z");

    const moves = (await steps(db(), pass.attempt)).map((s) => [s.type, s.payload["to"]]);

    expect(moves).toEqual([
      ["STATE_CHANGE", "IDENTIFYING"],
      ["STATE_CHANGE", "DOC_CHECK"],
    ]);
  });
});
