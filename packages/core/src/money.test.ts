// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { toMinor } from "./money.js";

describe("money", () => {
  it("accepts an integer amount in minor units", () => {
    expect(toMinor(1250)).toBe(1250);
  });
  it("rejects a fraction", () => {
    expect(() => toMinor(1.5)).toThrow("integer");
  });
  it("rejects an unsafe integer", () => {
    expect(() => toMinor(2 ** 53)).toThrow("integer");
  });
});
