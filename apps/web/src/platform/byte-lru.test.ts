// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { createByteLru } from "./byte-lru";

describe("createByteLru", () => {
  it("evicts the least recently used value when the bytes run out", () => {
    const cache = createByteLru<string>(10);
    cache.set("a", "A", 4);
    cache.set("b", "B", 4);
    expect(cache.get("a")).toBe("A");
    cache.set("c", "C", 4);
    expect([cache.get("a"), cache.get("b"), cache.get("c")]).toEqual(["A", undefined, "C"]);
  });

  it("does not store a value bigger than the whole cache", () => {
    const cache = createByteLru<string>(10);
    cache.set("a", "A", 4);
    cache.set("huge", "H", 11);
    expect(cache.get("huge")).toBeUndefined();
    expect(cache.get("a")).toBe("A");
  });

  it("counts a replaced value once", () => {
    const cache = createByteLru<string>(10);
    cache.set("a", "A1", 6);
    cache.set("a", "A2", 6);
    cache.set("b", "B", 4);
    expect([cache.get("a"), cache.get("b")]).toEqual(["A2", "B"]);
  });
});
