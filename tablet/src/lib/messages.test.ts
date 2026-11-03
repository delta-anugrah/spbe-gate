import { describe, expect, it } from "vitest";

import { ApiError } from "./api";
import { errorText, message } from "./messages";

describe("errorText", () => {
  it("shows the edge's reason in Indonesian, and any other failure as an unreachable edge", () => {
    expect(errorText(new ApiError(409, "NO_CONSENT"))).toBe("Crew belum memberi persetujuan data biometrik");
    expect(errorText(new TypeError("Failed to fetch"))).toBe("Edge tidak bisa dihubungi");
  });
});

describe("message", () => {
  it("shows the gate keeper Indonesian text for an API reason code", () => {
    expect(message("NO_CONSENT")).toBe("Crew belum memberi persetujuan data biometrik");
  });

  it("still says something useful for a code it does not know", () => {
    expect(message("SOMETHING_NEW")).toBe("Terjadi kesalahan (SOMETHING_NEW)");
  });
});
