import { describe, expect, it } from "vitest";

import { plateOk, typedPlate } from "./plate";

describe("a typed plate", () => {
  it("is upper-cased with single spaces as it is typed", () => {
    expect(typedPlate("b  1234 uji")).toBe("B 1234 UJI");
    expect(typedPlate(" ab")).toBe("AB");
  });

  it.each(["B 1234 UJI", "AB 1234 CD", "B 1234 A", "B 1234", "b9123kxa", " B 9123 KXA "])(
    "accepts %s",
    (plate) => expect(plateOk(plate)).toBe(true),
  );

  it.each([
    "",
    "B",
    "1234 UJI", // no region
    "ABC 1234 D", // three region letters
    "B 12345 A", // five digits
    "B 0123 A", // leading zero
    "B 1234 ABCD", // four series letters
    "B 12O4 UJI", // a letter in the number
    "B-1234-UJI",
    "B 1 2 3 4 UJI", // over 11 characters
  ])("refuses %s", (plate) => expect(plateOk(plate)).toBe(false));
});
