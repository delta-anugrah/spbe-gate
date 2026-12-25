import { systemClock } from "@spbe-gate/core";
import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { logbook, steps } from "./logbook";
import {
  allowed,
  attemptOnly,
  barrierPress,
  newStaff,
  nowIso,
  passIn,
  passOut,
  plateCheck,
  step,
} from "./testing";

afterAll(() => db().end());

describe("logbook", () => {
  it("shows the visits of a day in the site time zone, newest first", async () => {
    const before = await passIn("RECEIVING", "2026-01-01T16:59:00Z"); // 23:59 WIB, 1 January
    const first = await passIn("DISPATCH", "2026-01-01T17:01:00Z"); // 00:01 WIB, 2 January
    const later = await passIn("RECEIVING", "2026-01-02T09:00:00Z");

    const { visits } = await logbook(db(), "2026-01-02", systemClock);
    const ids = visits.map((v) => v.id);

    expect(ids).not.toContain(before.visit);
    expect(ids.indexOf(later.visit)).toBeLessThan(ids.indexOf(first.visit));
    expect(visits.find((v) => v.id === first.visit)).toMatchObject({
      plate: first.plate,
      vehicle_type: "AGENT_TRUCK",
      flow: "DISPATCH",
      state: "IN_SITE",
      in_attempt_id: first.attempt,
      out_attempt_id: null,
      lane_in: "IN-1",
      lane_out: null,
      passing: false,
      manual: false,
    });
  });

  it("lists a day oldest first when asked", async () => {
    const first = await passIn("RECEIVING", "2026-05-01T02:00:00Z");
    const later = await passIn("DISPATCH", "2026-05-01T05:00:00Z");
    const early = await attemptOnly("IN-1", "2026-05-01T01:00:00Z", "REJECTED");
    const late = await attemptOnly("IN-1", "2026-05-01T06:00:00Z", "REJECTED");

    const { visits, attempts } = await logbook(db(), "2026-05-01", systemClock, "oldest");
    const at = (ids: string[], id: string) => ids.indexOf(id);
    const visitIds = visits.map((v) => v.id);
    const attemptIds = attempts.map((a) => a.id);

    expect(at(visitIds, first.visit)).toBeLessThan(at(visitIds, later.visit));
    expect(at(attemptIds, early)).toBeLessThan(at(attemptIds, late));
  });

  it("keeps a visit on the day it left, with its exit lane, and marks a gate keeper's allow", async () => {
    const pass = await passIn("RECEIVING", "2026-02-01T09:00:00Z"); // in on 1 February
    const out = await passOut(pass, "2026-02-02T03:00:00Z", "PASSED"); // out on 2 February
    await allowed(out);

    const { visits } = await logbook(db(), "2026-02-02", systemClock);

    expect(visits.find((v) => v.id === pass.visit)).toMatchObject({
      state: "COMPLETED",
      out_attempt_id: out,
      lane_out: "OUT-1",
      manual: true,
      passing: false,
    });
  });

  it("says a visit is passing while its last pass has not ended", async () => {
    const entering = await passIn("RECEIVING", "2026-03-01T02:00:00Z", null);
    const leaving = await passIn("DISPATCH", "2026-03-01T02:00:00Z");
    await passOut(leaving, "2026-03-01T03:00:00Z", null);

    const { visits } = await logbook(db(), "2026-03-01", systemClock);
    const passing = (id: string) => visits.find((v) => v.id === id)?.passing;

    expect([passing(entering.visit), passing(leaving.visit)]).toEqual([true, true]);
  });

  it("lists the passes that became no visit apart, and none that did", async () => {
    const turned = await attemptOnly("IN-1", "2026-04-01T02:00:00Z", "REJECTED");
    const waiting = await attemptOnly("OUT-1", "2026-04-01T02:05:00Z", null);
    const visit = await passIn("RECEIVING", "2026-04-01T02:10:00Z");

    const { attempts } = await logbook(db(), "2026-04-01", systemClock);

    expect(attempts.map((a) => a.id)).toEqual(expect.arrayContaining([turned, waiting]));
    expect(attempts.map((a) => a.id)).not.toContain(visit.attempt);
    expect(attempts.find((a) => a.id === waiting)).toMatchObject({
      lane: "OUT-1",
      direction: "OUT",
      outcome: null,
      ended_at: null,
    });
  });

  it("lists the day's barrier presses by hand with who pressed, never a pass's own barrier step", async () => {
    const keeper = await newStaff("GATE_KEEPER", "246802");
    const open = { source: "EMERGENCY", action: "open", which: "both", result: "done" };
    const pressed = await barrierPress("IN-1", "2026-06-01T03:00:00Z", {
      ...open,
      reason: "Evakuasi / kebakaran",
      staff_id: keeper.id,
    });
    const refused = await barrierPress("OUT-1", "2026-06-01T03:05:00Z", {
      ...open,
      action: "close",
      result: "LOOP_OCCUPIED",
      staff_id: null,
    });
    const other = await barrierPress("IN-1", "2026-06-02T03:00:00Z", { ...open, staff_id: null });
    const pass = await passIn("RECEIVING", "2026-06-01T04:00:00Z");
    await step(pass.attempt, "PASSING", "2026-06-01T04:00:01Z");

    const { presses } = await logbook(db(), "2026-06-01", systemClock, "oldest");
    const ids = presses.map((p) => p.id);

    expect(ids.indexOf(pressed)).toBeLessThan(ids.indexOf(refused));
    expect(ids).not.toContain(other);
    expect(presses.find((p) => p.id === pressed)).toMatchObject({
      lane: "IN-1",
      staff: keeper.name,
      payload: { source: "EMERGENCY", action: "open", reason: "Evakuasi / kebakaran" },
    });
    expect(presses.find((p) => p.id === refused)).toMatchObject({
      lane: "OUT-1",
      staff: null,
      payload: { action: "close", result: "LOOP_OCCUPIED" },
    });
  });

  it("is today by default", async () => {
    const pass = await passIn("RECEIVING", nowIso());

    expect((await logbook(db(), null, systemClock)).visits.map((v) => v.id)).toContain(pass.visit);
  });

  it("gives the steps of a pass in order, without the plate camera's read", async () => {
    const pass = await passIn("RECEIVING", nowIso());
    await step(pass.attempt, "DOC_CHECK", "2026-01-03T00:00:02Z");
    await step(pass.attempt, "IDENTIFYING", "2026-01-03T00:00:01Z");
    const misread = { tag: pass.plate, camera: "D 8101 FS", same: false, claude: false };
    await plateCheck(pass.attempt, misread, "2026-01-03T00:00:03Z");

    const moves = (await steps(db(), pass.attempt)).map((s) => [s.type, s.payload["to"]]);

    expect(moves).toEqual([
      ["STATE_CHANGE", "IDENTIFYING"],
      ["STATE_CHANGE", "DOC_CHECK"],
    ]);
  });
});
