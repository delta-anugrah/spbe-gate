import { describe, expect, it } from "vitest";

import { laneToFollow, seenStates } from "./follow";

describe("laneToFollow", () => {
  it("moves to the lane whose truck just arrived while the shown lane is idle", () => {
    expect(laneToFollow("IDLE", { "OUT-1": "IDLE" }, { "OUT-1": "IDENTIFYING" })).toBe("OUT-1");
    expect(laneToFollow("IDLE", {}, { "OUT-1": "VISIT_CHECK" })).toBe("OUT-1"); // first poll
  });

  it("keeps the screen while the shown lane has a truck of its own", () => {
    expect(laneToFollow("CHECKLIST", { "OUT-1": "IDLE" }, { "OUT-1": "IDENTIFYING" })).toBeNull();
    expect(laneToFollow("HOLD", { "OUT-1": "IDLE" }, { "OUT-1": "HOLD" })).toBeNull();
    expect(laneToFollow(null, { "OUT-1": "IDLE" }, { "OUT-1": "IDENTIFYING" })).toBeNull();
  });

  it("moves only once per arrival, so the gate keeper can go back", () => {
    expect(laneToFollow("IDLE", { "OUT-1": "HOLD" }, { "OUT-1": "HOLD" })).toBeNull();
    expect(laneToFollow("IDLE", { "OUT-1": "IDLE" }, { "OUT-1": "IDLE" })).toBeNull();
  });

  it("stays on the lane the gate keeper chose while the one just left still holds its truck", () => {
    const before = seenStates({ "OUT-1": "IDLE" }, "IN-1", "HOLD"); // IN-1 shown, then OUT-1 tapped
    expect(laneToFollow("IDLE", before, { "IN-1": "HOLD" })).toBeNull();
  });
});
