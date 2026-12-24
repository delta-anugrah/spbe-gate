import { describe, expect, it } from "vitest";

import { type PlateCheck, tally, tallyBy, triesOf, tryResult } from "./plate-checks";

describe("tally", () => {
  it("counts a truck the camera did not read apart from the ones it read", () => {
    const checks = [{ same: true }, { same: true }, { same: false }, { same: null }];

    expect(tally(checks)).toEqual({ same: 2, different: 1, missed: 1, read: 3 });
  });
});

describe("tries", () => {
  const base = { n: 1, ts: "2026-12-25T01:00:00Z", text: "", kept: false };
  const wrong = { ...base, by: "local", plate: "B 9732 UHY", same: false } as const;
  const old = { ...base, n: 2, by: "local", plate: "D 1 A", same: false, kept: true } as const;
  const right = { ...base, n: 3, by: "claude", plate: "B 9732 UWY", same: true } as const;
  const untagged = { ...base, by: "local", plate: "D 1 A", same: null } as const;
  const pass = { id: "", ts: "", lane: "IN-1", camera: null, same: null, claude: false };
  const checks: PlateCheck[] = [
    { ...pass, attempt: "a", tag: "B 9732 UWY", tries: [wrong, old, right] },
    { ...pass, attempt: "b", tag: null, tries: [untagged] },
  ];

  it("judges each model apart, only by a tag and never by a picture from before it", () => {
    const rows = triesOf(checks);

    expect(rows.map((r) => [r.attempt, r.n])).toEqual([
      ["a", 1],
      ["a", 2],
      ["a", 3],
      ["b", 1],
    ]);
    expect(tallyBy(rows, "local")).toEqual({ same: 0, different: 1, missed: 0, read: 1 });
    expect(tallyBy(rows, "claude")).toEqual({ same: 1, different: 0, missed: 0, read: 1 });
  });

  it("says when no tag can judge a plate", () => {
    expect(tryResult(untagged)).toBe("unknown");
    expect(tryResult({ plate: null, same: null })).toBe("missed");
  });
});
