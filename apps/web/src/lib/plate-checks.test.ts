import { describe, expect, it } from "vitest";

import { tally } from "./plate-checks";

describe("tally", () => {
  it("counts a truck the camera did not read apart from the ones it read", () => {
    const checks = [{ same: true }, { same: true }, { same: false }, { same: null }];

    expect(tally(checks)).toEqual({ same: 2, different: 1, missed: 1, read: 3 });
  });
});
