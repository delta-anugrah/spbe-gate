import { describe, expect, it } from "vitest";

import { cameraProblem } from "./browser-camera";
import { mirrored } from "./face-seen";

describe("the tablet's own camera", () => {
  it("names why the browser would not open it", () => {
    expect(cameraProblem({ name: "NotAllowedError" })).toBe("CAMERA_DENIED");
    expect(cameraProblem({ name: "NotFoundError" })).toBe("CAMERA_NOT_FOUND");
    expect(cameraProblem({ name: "NotReadableError" })).toBe("CAMERA_BUSY");
    expect(cameraProblem(new Error("boom"))).toBe("CAMERA_FAILED");
  });

  it("flips the face box with the front camera's mirrored picture", () => {
    expect(mirrored([0.125, 0.25, 0.25, 0.5])).toEqual([0.625, 0.25, 0.25, 0.5]);
  });
});
