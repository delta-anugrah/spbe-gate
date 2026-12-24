import { describe, expect, it } from "vitest";

import { arrival } from "./arrival";
import { finish, finished, offer, offered } from "./progress";

function memory(): Pick<Storage, "getItem" | "setItem"> {
  const kept = new Map<string, string>();
  return { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => void kept.set(k, v) };
}

describe("progress", () => {
  it("keeps each staff's own missions, each once, in the list's order", () => {
    const store = memory();
    finish(store, "a", "out");
    finish(store, "a", "in");
    finish(store, "a", "in");
    expect(finished(store, "a")).toEqual(["in", "out"]);
    expect(finished(store, "b")).toEqual([]);
  });

  it("offers Belajar once", () => {
    const store = memory();
    expect(offered(store, "a")).toBe(false);
    offer(store, "a");
    expect(offered(store, "a")).toBe(true);
    expect(offered(store, "b")).toBe(false);
    expect(finished(store, "a")).toEqual([]);
  });
});

describe("arrival", () => {
  const lane = (state: "IDLE" | "IDENTIFYING", name = "IN-1") => ({ lane: name, state });

  it("tells a truck that came from one that already stood there", () => {
    const busy = arrival(new Set(), [lane("IDENTIFYING")]);
    expect(busy.came).toBe(false);
    const left = arrival(busy.empty, [lane("IDLE")]);
    expect(left.came).toBe(false);
    expect(arrival(left.empty, [lane("IDENTIFYING")]).came).toBe(true);
  });

  it("looks at each lane on its own", () => {
    const { empty } = arrival(new Set(), [lane("IDLE", "OUT-1"), lane("IDENTIFYING")]);
    expect(arrival(empty, [lane("IDENTIFYING", "IN-1")]).came).toBe(false);
    expect(arrival(empty, [lane("IDENTIFYING", "OUT-1")]).came).toBe(true);
  });
});
