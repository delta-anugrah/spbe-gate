import { describe, expect, it } from "vitest";

import { manualBanner, scanButton } from "./lane-mode";

describe("manualBanner", () => {
  it("stays on for a manual lane, idle or busy, and off for an automatic one", () => {
    expect(manualBanner({ mode: "MANUAL" })).toBe(true);
    expect(manualBanner({ mode: "AUTO" })).toBe(false);
  });
});

describe("scanButton", () => {
  it("shows nothing on an automatic lane", () => {
    expect(scanButton({ mode: "AUTO", state: "IDLE", scan_left_s: null })).toBeNull();
  });

  it("offers Mulai scan on an idle manual lane", () => {
    expect(scanButton({ mode: "MANUAL", state: "IDLE", scan_left_s: null })).toBe("start");
  });

  it("counts down while the window is open", () => {
    expect(scanButton({ mode: "MANUAL", state: "IDLE", scan_left_s: 9 })).toBe("scanning");
  });

  it("hides once the pass started", () => {
    expect(scanButton({ mode: "MANUAL", state: "IDENTIFYING", scan_left_s: null })).toBeNull();
  });
});
