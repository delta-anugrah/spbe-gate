import { describe, expect, it } from "vitest";

import { outputIn } from "./audio-output";

describe("outputIn", () => {
  it("takes tablet, gate or both at 75, 85 or 100 % and refuses anything else", () => {
    expect(outputIn.parse({ output: "gate", speed: 85 })).toEqual({ output: "gate", speed: 85 });
    expect(outputIn.safeParse({ output: "speaker", speed: 85 }).success).toBe(false);
    expect(outputIn.safeParse({ output: "gate", speed: 50 }).success).toBe(false);
    expect(outputIn.safeParse({ output: "gate" }).success).toBe(false);
    expect(outputIn.safeParse({}).success).toBe(false);
  });
});
