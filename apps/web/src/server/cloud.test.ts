import type { Clock } from "@spbe-gate/core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CEK_REST_MS, CLOUD_STALE_MS, cloudFresh, cloudHealth, quickCek } from "./cloud";

const status = vi.hoisted(() => vi.fn());
vi.mock("./agen", () => ({ agenStatus: status, cekDokumen: vi.fn() }));

const T0 = Date.parse("2026-12-18T03:00:00Z");
const TAKEN = {
  online: true,
  ada: true,
  di_spbe_ini: false,
  status: "OPEN",
  spbe_nama: "SPBE Cianjur",
} as const;

let now: number;
const clock: Clock = { now: () => new Date(now) };
const reported = (msAgo: number | null, activated = true): void =>
  void status.mockResolvedValue({
    activated,
    lastReportAt: msAgo === null ? null : new Date(now - msAgo).toISOString(),
  });

beforeEach(() => {
  now = T0;
  status.mockReset();
  reported(30_000);
});

describe("cloudFresh", () => {
  it("is true within 150 s of the last report and false past it, never reported or unreadable", () => {
    expect(cloudFresh(new Date(T0 - CLOUD_STALE_MS + 1_000).toISOString(), new Date(T0))).toBe(
      true,
    );
    expect(cloudFresh(new Date(T0 - CLOUD_STALE_MS - 1_000).toISOString(), new Date(T0))).toBe(
      false,
    );
    expect(cloudFresh(null, new Date(T0))).toBe(false);
    expect(cloudFresh("kemarin", new Date(T0))).toBe(false);
  });
});

describe("cloudHealth", () => {
  it("follows the agent's heartbeat and asks it with a short limit", async () => {
    expect((await cloudHealth(clock)).cloud_online).toBe(true);
    expect(status).toHaveBeenCalledWith(1_000);
    reported(CLOUD_STALE_MS + 1_000);
    expect((await cloudHealth(clock)).cloud_online).toBe(false);
  });

  it("passes on the agent's last report and pulls", async () => {
    const at = new Date(T0 - 30_000).toISOString();
    status.mockResolvedValue({
      activated: true,
      lastReportAt: at,
      lastDocumentsPullAt: at,
      lastMasterPullAt: null,
    });
    expect((await cloudHealth(clock)).cloud_sync).toEqual({
      report_at: at,
      documents_pull_at: at,
      master_pull_at: null,
    });
  });

  it("counts an agent that is down as offline, with no sync times", async () => {
    status.mockRejectedValue(new Error("AGEN_DOWN"));
    expect(await cloudHealth(clock)).toEqual({ cloud_online: false, cloud_sync: null });
  });
});

describe("quickCek", () => {
  it("asks the cloud while the agent reaches it", async () => {
    const ask = vi.fn().mockResolvedValue(TAKEN);
    expect(await quickCek(clock, ask)("LO", "LO/1")).toEqual(TAKEN);
    expect(ask).toHaveBeenCalledWith("LO", "LO/1");
  });

  it.each([
    ["an old heartbeat", CLOUD_STALE_MS + 1_000],
    ["no heartbeat yet", null],
  ])("answers offline at once after %s, without asking the cloud", async (_name, msAgo) => {
    reported(msAgo);
    const ask = vi.fn().mockResolvedValue(TAKEN);
    expect(await quickCek(clock, ask)("LO", "LO/1")).toEqual({ online: false });
    expect(ask).not.toHaveBeenCalled();
  });

  it("still asks through an agent that is down or not activated: its own check fails at once", async () => {
    const ask = vi.fn().mockResolvedValue({ online: false });
    reported(null, false);
    await quickCek(clock, ask)("LO", "LO/1");
    status.mockRejectedValue(new Error("AGEN_DOWN"));
    await quickCek(clock, ask)("LO", "LO/2");
    expect(ask).toHaveBeenCalledTimes(2);
  });

  it("skips the cloud for a minute after a check that found none, then asks again", async () => {
    const ask = vi.fn().mockResolvedValueOnce({ online: false }).mockResolvedValue(TAKEN);
    const cek = quickCek(clock, ask);
    expect(await cek("LO", "LO/1")).toEqual({ online: false });
    now += CEK_REST_MS - 1_000;
    reported(30_000);
    expect(await cek("LO", "LO/2")).toEqual({ online: false });
    expect(ask).toHaveBeenCalledTimes(1);
    now += 1_000;
    reported(30_000);
    expect(await cek("LO", "LO/3")).toEqual(TAKEN);
  });
});
