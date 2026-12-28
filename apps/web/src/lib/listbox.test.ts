import { describe, expect, it } from "vitest";

import { keyAction, matching, moveActive, placeBelow, typeAhead } from "./listbox";

const OPEN = [false, true, false, false]; // the second option is disabled

describe("the select's keys", () => {
  it("steps over a disabled option and stops at the ends", () => {
    expect(moveActive("ArrowDown", 0, OPEN)).toBe(2);
    expect(moveActive("ArrowUp", 2, OPEN)).toBe(0);
    expect(moveActive("ArrowDown", 3, OPEN)).toBe(3);
    expect(moveActive("ArrowUp", 0, OPEN)).toBe(0);
  });

  it("jumps to the first and last enabled option", () => {
    expect(moveActive("Home", 3, [true, false, false])).toBe(1);
    expect(moveActive("End", 0, [false, false, true])).toBe(1);
  });

  it("opens on arrows, Enter and Space, and chooses, closes or moves once open", () => {
    expect(keyAction("ArrowDown", false, false, false)).toBe("open");
    expect(keyAction(" ", false, false, false)).toBe("open");
    expect(keyAction("End", false, false, false)).toBe("move");
    expect(keyAction("Enter", true, false, false)).toBe("choose");
    expect(keyAction("ArrowUp", true, false, true)).toBe("choose");
    expect(keyAction("Escape", true, false, false)).toBe("close");
    expect(keyAction("Escape", false, false, false)).toBeNull(); // a modal around it closes
    expect(keyAction("Tab", true, false, false)).toBe("commit");
    expect(keyAction("Tab", false, false, false)).toBeNull();
    expect(keyAction("b", false, false, false)).toBe("type");
    expect(keyAction(" ", true, true, false)).toBe("type");
  });

  it("leaves other keys alone", () => {
    expect(moveActive("a", 0, OPEN)).toBeNull();
  });

  it("finds an option by the first letters typed, the same letter again the next one", () => {
    const labels = ["Aktif", "Blokir", "Aman", "Baru"];
    expect(typeAhead(labels, [false, false, false, false], -1, "b")).toBe(1);
    expect(typeAhead(labels, [false, false, false, false], 1, "bb")).toBe(3);
    expect(typeAhead(labels, [false, false, false, false], 3, "b")).toBe(1); // wraps
    expect(typeAhead(labels, [false, false, false, false], 0, "am")).toBe(2);
    expect(typeAhead(labels, [false, true, false, false], -1, "b")).toBe(3);
    expect(typeAhead(labels, [false, false, false, false], 0, "x")).toBeNull();
  });
});

describe("a searched list", () => {
  it("finds the typed text anywhere, whatever its case and spaces", () => {
    const options = ["D 8083 FU · PT KHARISMA RADJA", "D 8265 FE · Kopana Bandung"].map(
      (label) => ({
        label,
      }),
    );
    const found = (q: string) => matching(options, q).map((o) => o.label.slice(0, 6));
    expect(found("d8083")).toEqual(["D 8083"]);
    expect(found("kopana ")).toEqual(["D 8265"]);
    expect(found("")).toHaveLength(2);
    expect(found("zz")).toEqual([]);
  });
});

describe("a popover's place", () => {
  const view = { width: 533, height: 837 }; // a portrait tablet

  it("opens under the field when it fits", () => {
    expect(
      placeBelow({ top: 100, bottom: 140, left: 20 }, { width: 200, height: 300 }, view),
    ).toEqual({
      top: 144,
      left: 20,
      maxHeight: 685,
    });
  });

  it("flips over the field near the bottom and stays on screen", () => {
    const spot = placeBelow(
      { top: 760, bottom: 800, left: 450 },
      { width: 200, height: 300 },
      view,
    );
    expect(spot).toEqual({ top: 456, left: 325, maxHeight: 748 });
  });

  it("scrolls when neither side has room for all of it", () => {
    const land = { width: 893, height: 477 };
    const spot = placeBelow({ top: 200, bottom: 240, left: 0 }, { width: 200, height: 900 }, land);
    expect(spot.maxHeight).toBe(225);
    expect(spot.top).toBe(244);
    expect(spot.left).toBe(8);
  });
});
