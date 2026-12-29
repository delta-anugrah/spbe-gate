import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { FIRST_PING_MS, LOST_MS, PING_EVERY_MS, SLOW_MS, watchLink } from "./connection";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

/** Every link state told, over pings that answer after these waits (null: never, "fail": refused). */
async function told(waits: (number | null | "fail")[], runMs: number): Promise<string[]> {
  const seen: string[] = [];
  const ping = vi.fn((signal: AbortSignal) => {
    const wait = waits.length > 1 ? waits.shift() : waits[0];
    return new Promise<void>((resolve, reject) => {
      signal.addEventListener("abort", () => reject(new Error("aborted")));
      if (wait === "fail") reject(new TypeError("Failed to fetch"));
      else if (typeof wait === "number") setTimeout(resolve, wait);
    });
  });
  const stop = watchLink(ping, (link) => seen.push(link));
  await vi.advanceTimersByTimeAsync(FIRST_PING_MS + runMs);
  stop();
  return seen;
}

it("says nothing on a good link", async () => {
  expect(await told([50], 60_000)).toEqual([]);
});

it("says the signal is weak while an answer is still awaited, and clears on a quick one", async () => {
  expect(await told([SLOW_MS + 1000, 50], SLOW_MS)).toEqual(["slow"]);
  expect(await told([SLOW_MS + 1000, 50], SLOW_MS + 1000 + PING_EVERY_MS + 50)).toEqual([
    "slow",
    "good",
  ]);
});

it("says the tablet is cut off once an answer never comes, and clears when it is back", async () => {
  expect(await told([null, 50], LOST_MS)).toEqual(["slow", "lost"]);
  expect(await told([null, 50], LOST_MS + PING_EVERY_MS + 50)).toEqual(["slow", "lost", "good"]);
});

it("does not flash on one refused ping, only on two in a row", async () => {
  expect(await told(["fail", 50], 60_000)).toEqual([]);
  expect(await told(["fail"], PING_EVERY_MS)).toEqual(["lost"]);
});

it("stays cut off, without going back to weak, while the pings keep hanging", async () => {
  expect(await told([null], 60_000)).toEqual(["slow", "lost"]);
});
