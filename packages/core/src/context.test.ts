// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { currentContext, runWithContext } from "./context.js";

const tick = () => new Promise((resolve) => setTimeout(resolve, 5));

describe("request context", () => {
  it("is empty outside a run", () => {
    expect(currentContext()).toBeUndefined();
  });

  it("context is isolated between parallel async calls", async () => {
    const read = (requestId: string) =>
      runWithContext({ requestId }, async () => {
        await tick();
        return currentContext()?.requestId;
      });
    expect(await Promise.all([read("a"), read("b"), read("c")])).toEqual(["a", "b", "c"]);
  });

  it("returns the value of fn", () => {
    expect(runWithContext({ requestId: "x" }, () => 42)).toBe(42);
  });
});
