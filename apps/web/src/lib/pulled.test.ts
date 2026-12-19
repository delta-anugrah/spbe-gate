import { describe, expect, it } from "vitest";

import { pulledKey } from "./pulled";

describe("what Tarik data brought", () => {
  it("is still running while the documents' round has not finished", () => {
    expect(pulledKey({ done: false, master: "ok" })).toBe("slow");
  });

  it.each([
    [undefined, "docs"],
    [null, "docs"],
    ["ok", "ok"],
    ["unsupported", "unsupported"],
    ["failed", "failed"],
  ] as const)("names the masters' outcome %s as %s", (master, key) => {
    expect(pulledKey({ done: true, master })).toBe(key);
  });
});
