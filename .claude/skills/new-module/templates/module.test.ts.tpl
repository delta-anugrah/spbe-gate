import { describe, expect, it } from "vitest";
import { create{{Name}} } from "./{{name}}.js";

describe("{{name}}", () => {
  it("creates a {{name}} with the given id", () => {
    expect(create{{Name}}("a").id).toBe("a");
  });
  it("rejects an empty id", () => {
    expect(() => create{{Name}}("")).toThrow("id");
  });
});
