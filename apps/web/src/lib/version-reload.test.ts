import { describe, expect, it } from "vitest";

import { shouldReload } from "./version-reload";

describe("the tablet's reload after a site PC update", () => {
  it("reloads once the PC runs another release than the page", () => {
    expect(shouldReload("0.1.7", "0.1.6", null)).toBe(true);
    expect(shouldReload("v0.1.7", "0.1.7", null)).toBe(false); // the edge's .versi keeps the v
  });

  it("never loops: once reloaded for a release it waits for the next", () => {
    expect(shouldReload("0.1.7", "0.1.6", "0.1.7")).toBe(false);
    expect(shouldReload("0.1.8", "0.1.6", "0.1.7")).toBe(true);
  });

  it("does nothing without both versions (a dev checkout, an older edge)", () => {
    expect(shouldReload(null, "0.1.6", null)).toBe(false);
    expect(shouldReload(undefined, "0.1.6", null)).toBe(false);
    expect(shouldReload("0.1.7", "", null)).toBe(false);
  });
});
