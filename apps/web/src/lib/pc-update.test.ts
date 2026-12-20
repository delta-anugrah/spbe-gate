import { describe, expect, it } from "vitest";

import {
  POLL_ACTIVE_MS,
  POLL_IDLE_MS,
  type PcUpdate,
  pollMs,
  reasonKey,
  running,
  stepKey,
} from "./pc-update";

const idle: PcUpdate = { tersedia: true, versi_app: "0.1.6", diminta: null, hasil: "selesai" };

describe("the update card's polling and text", () => {
  it("polls every 3 s while a press waits or a run goes on, else every 30 s", () => {
    expect(pollMs(null)).toBe(POLL_IDLE_MS);
    expect(pollMs(idle)).toBe(POLL_IDLE_MS);
    expect(pollMs({ ...idle, diminta: "2026-12-20T02:00:00Z" })).toBe(POLL_ACTIVE_MS);
    expect(pollMs({ ...idle, hasil: "berjalan" })).toBe(POLL_ACTIVE_MS);
    expect(running({ ...idle, tersedia: false })).toBe(false);
  });

  it("names a finished result, else the step a run is at, else nothing", () => {
    expect(stepKey({ ...idle, hasil: "dikembalikan", langkah: "kembalikan" })).toBe(
      "results.dikembalikan",
    );
    expect(stepKey({ ...idle, hasil: "berjalan", langkah: "tunggu-lajur" })).toBe(
      "steps.tunggu-lajur",
    );
    expect(stepKey({ ...idle, hasil: null, langkah: null })).toBeNull();
    expect(stepKey({ ...idle, hasil: "aneh", langkah: "lain" })).toBeNull();
  });

  it("names the updater's known reasons only", () => {
    expect(reasonKey({ ...idle, kode: "tujuan-berubah" })).toBe("reasons.tujuan-berubah");
    expect(reasonKey({ ...idle, kode: "jeda" })).toBe("reasons.jeda");
    expect(reasonKey({ ...idle, kode: "lajur-sibuk" })).toBeNull();
    expect(reasonKey(idle)).toBeNull();
  });
});
