import { expect, it } from "vitest";

import { canFinish } from "./lane-hints";

const pass = { direction: "IN", state: "PASSING", loop_sensor: true, loop_lost: false };

it("shows Selesai only when no loop will end the pass", () => {
  expect(canFinish(pass)).toBe(false);
  expect(canFinish({ ...pass, loop_lost: true })).toBe(true);
  expect(canFinish({ ...pass, direction: "OUT", loop_lost: true })).toBe(true);
  expect(canFinish({ ...pass, state: "IDLE", loop_lost: true })).toBe(false);
  expect(canFinish({ ...pass, loop_sensor: false })).toBe(true);
  expect(canFinish({ ...pass, direction: "OUT", loop_sensor: false })).toBe(false); // as before
});
