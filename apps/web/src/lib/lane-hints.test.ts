import { expect, it } from "vitest";

import { canFinish } from "./lane-hints";

const pass = { state: "PASSING", loop_sensor: true, loop_lost: false };

it("shows Selesai only when no loop will end the pass", () => {
  expect(canFinish(pass)).toBe(false);
  expect(canFinish({ ...pass, loop_lost: true })).toBe(true);
  expect(canFinish({ ...pass, state: "IDLE", loop_lost: true })).toBe(false);
  expect(canFinish({ ...pass, loop_sensor: false })).toBe(true);
  expect(canFinish({ ...pass, loop_short: true })).toBe(true);
  expect(canFinish({ ...pass, state: "IDLE", loop_short: true })).toBe(false);
});
