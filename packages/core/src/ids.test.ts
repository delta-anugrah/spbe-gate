// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { isUuid, newId } from "./ids.js";

const UUID_V7 = /^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe("ids", () => {
  it("creates v7 uuids", () => {
    expect(newId()).toMatch(UUID_V7);
  });
  it("keeps 1000 ids in creation order", () => {
    const ids = Array.from({ length: 1000 }, () => newId());
    expect([...ids].sort()).toEqual(ids);
    expect(new Set(ids).size).toBe(ids.length);
  });
  it("accepts a uuid", () => {
    expect(isUuid(newId())).toBe(true);
  });
  it("rejects a short string", () => {
    expect(isUuid("x")).toBe(false);
  });
  it("rejects a 10 kB string", () => {
    expect(isUuid(newId().repeat(300))).toBe(false);
  });
});
