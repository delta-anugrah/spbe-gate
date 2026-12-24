import { expect, it } from "vitest";

import { strays } from "./guard";

const LEAVE = true;
const OTHER = false;

it("drops quick taps that end on Keluar latihan, however long the burst", () => {
  const stray = strays();
  expect(stray(OTHER, 1000)).toBe(false);
  expect(stray(OTHER, 1250)).toBe(false);
  expect(stray(LEAVE, 1500)).toBe(true);
  expect(stray(LEAVE, 1750)).toBe(true);
  expect(stray(LEAVE, 3250)).toBe(false); // a press of its own
});

it("takes a press on Keluar latihan as the first one", () => {
  expect(strays()(LEAVE, 10)).toBe(false);
});
