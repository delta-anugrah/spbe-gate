// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { errorDigest } from "./error-digest";

describe("errorDigest", () => {
  it("returns the digest of a server error", () => {
    expect(errorDigest(Object.assign(new Error("db password leaked"), { digest: "123" }))).toBe(
      "123",
    );
  });

  it("returns nothing for values without a string digest", () => {
    expect(errorDigest(new Error("x"))).toBeUndefined();
    expect(errorDigest("boom")).toBeUndefined();
    expect(errorDigest(null)).toBeUndefined();
    expect(errorDigest({ digest: 42 })).toBeUndefined();
  });
});
