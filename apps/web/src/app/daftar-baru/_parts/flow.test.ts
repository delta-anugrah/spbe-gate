import { describe, expect, it } from "vitest";

import { activeTag, canGoOn, doneSteps, openStep, type Picks, stepBy } from "./flow";

const none = { company: null, vehicle: null, crew: null, docs: [] } as unknown as Picks;
const picked = { ...none, company: {}, vehicle: { tags: [] }, crew: {} } as unknown as Picks;

describe("Daftar Baru's steps", () => {
  it("goes on only with each step's pick; the document step may be skipped", () => {
    expect(["company", "vehicle", "driver"].map((s) => canGoOn(none, s as never))).toEqual([
      false,
      false,
      false,
    ]);
    expect(canGoOn(none, "document")).toBe(true);
    expect(canGoOn(picked, "driver")).toBe(true);
  });

  it("marks done what was picked, the documents once past them", () => {
    expect([...doneSteps(picked, "document")]).toEqual(["company", "vehicle", "driver"]);
    expect(doneSteps(picked, "summary").has("document")).toBe(true);
  });

  it("falls back to the first step whose pick is gone", () => {
    expect(openStep(picked, "summary")).toBe("summary");
    expect(openStep({ ...picked, vehicle: null }, "summary")).toBe("vehicle");
    expect(openStep(none, "driver")).toBe("company");
  });

  it("steps forward and back without leaving the five", () => {
    expect(stepBy("company", 1)).toBe("vehicle");
    expect(stepBy("company", -1)).toBe("company");
    expect(stepBy("summary", 1)).toBe("summary");
  });

  it("names the active tag only", () => {
    const v = {
      tags: [
        { epc: "OLD", status: "REPLACED" },
        { epc: "E1", status: "ACTIVE" },
      ],
    };
    expect(activeTag(v as never)).toBe("E1");
    expect(activeTag({ tags: [] } as never)).toBeUndefined();
  });
});
