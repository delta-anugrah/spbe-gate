import { describe, expect, it } from "vitest";

import { createFailureLimit } from "./failure-limit";

const WINDOW_MS = 1_000;

function limitAt(limit: number, maxKeys?: number) {
  let now = 0;
  const clock = { now: () => new Date(now) };
  const fails = createFailureLimit({ limit, windowMs: WINDOW_MS, clock, maxKeys });
  return { fails, wait: (ms: number) => void (now += ms) };
}

describe("failure limit", () => {
  it("blocks a key only after its failures reach the limit", () => {
    const { fails } = limitAt(2);
    fails.fail("a");
    expect(fails.blocked("a")).toBe(false);
    fails.fail("a");
    expect(fails.blocked("a")).toBe(true);
    expect(fails.blocked("b")).toBe(false);
  });

  it("forgets failures once the window has passed", () => {
    const { fails, wait } = limitAt(1);
    fails.fail("a");
    wait(WINDOW_MS);
    expect(fails.blocked("a")).toBe(false);
  });

  it("starts over after clear", () => {
    const { fails } = limitAt(1);
    fails.fail("a");
    fails.clear("a");
    expect(fails.blocked("a")).toBe(false);
  });

  it("takes back one failure on forgive", () => {
    const { fails } = limitAt(2);
    fails.fail("a");
    fails.fail("a");
    fails.forgive("a");
    expect(fails.blocked("a")).toBe(false);
    fails.forgive("b");
    expect(fails.blocked("b")).toBe(false);
  });

  it("drops the oldest key when full", () => {
    const { fails } = limitAt(1, 1);
    fails.fail("a");
    fails.fail("b");
    expect(fails.blocked("a")).toBe(false);
    expect(fails.blocked("b")).toBe(true);
  });
});
