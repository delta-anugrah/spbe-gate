// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { createRateLimiter } from "./rate-limit";

function steppingClock(startMs: number) {
  let at = startMs;
  const clock = { now: () => new Date(at) };
  return { clock, advance: (ms: number) => void (at += ms) };
}

describe("createRateLimiter", () => {
  it("allows the limit per key and then refuses", () => {
    const { clock } = steppingClock(0);
    const limiter = createRateLimiter({ limit: 2, windowMs: 1000, clock });
    expect([limiter.allow("a"), limiter.allow("a"), limiter.allow("a")]).toEqual([
      true,
      true,
      false,
    ]);
    expect(limiter.allow("b")).toBe(true);
  });

  it("starts a fresh window after windowMs", () => {
    const { clock, advance } = steppingClock(0);
    const limiter = createRateLimiter({ limit: 1, windowMs: 1000, clock });
    expect(limiter.allow("a")).toBe(true);
    expect(limiter.allow("a")).toBe(false);
    advance(1000);
    expect(limiter.allow("a")).toBe(true);
  });

  it("forgets the oldest key when too many keys arrive", () => {
    const { clock } = steppingClock(0);
    const limiter = createRateLimiter({ limit: 1, windowMs: 1000, clock, maxKeys: 2 });
    limiter.allow("a");
    limiter.allow("b");
    limiter.allow("c");
    expect(limiter.allow("a")).toBe(true);
  });
});
