import { describe, expect, it } from "vitest";

import { outputIn } from "./audio-output";

describe("outputIn", () => {
  it("takes tablet, gate or both and refuses anything else", () => {
    expect(outputIn.parse({ output: "gate" })).toEqual({ output: "gate" });
    expect(outputIn.safeParse({ output: "speaker" }).success).toBe(false);
    expect(outputIn.safeParse({}).success).toBe(false);
  });
});
