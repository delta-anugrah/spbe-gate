import { describe, expect, it } from "vitest";

import { message } from "./messages";

describe("message", () => {
  it("shows the gate keeper Indonesian text for an API reason code", () => {
    expect(message("NO_CONSENT")).toBe("Crew belum memberi persetujuan data biometrik");
  });

  it("still says something useful for a code it does not know", () => {
    expect(message("SOMETHING_NEW")).toBe("Terjadi kesalahan (SOMETHING_NEW)");
  });
});
