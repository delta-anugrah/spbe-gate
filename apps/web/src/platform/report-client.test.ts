// managed by project-template: change it upstream
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_BODY_BYTES } from "./report-limits";

type Beacon = { url: string; body: Blob };

let beacons: Beacon[] = [];
let accept = true;

async function load() {
  vi.resetModules();
  return import("./report-client");
}

async function lastReport(): Promise<Record<string, unknown>> {
  const last = beacons.at(-1);
  return JSON.parse(await (last?.body.text() ?? Promise.resolve("{}"))) as Record<string, unknown>;
}

beforeEach(() => {
  beacons = [];
  accept = true;
  vi.stubGlobal("navigator", {
    sendBeacon: (url: string, body: Blob) => {
      beacons.push({ url, body });
      return accept;
    },
  });
});

afterEach(() => vi.unstubAllGlobals());

describe("reportClientError", () => {
  it("sends the report to /client-errors as json with sendBeacon", async () => {
    const { reportClientError } = await load();
    reportClientError({ message: "boom", stack: "Error: boom\n    at x", digest: "d1" });
    expect(beacons).toHaveLength(1);
    expect(beacons[0]?.url).toBe("/client-errors");
    expect(beacons[0]?.body.type).toBe("application/json");
    expect(await lastReport()).toEqual({
      message: "boom",
      stack: "Error: boom\n    at x",
      digest: "d1",
    });
  });

  it("keeps every report under the body limit", async () => {
    const { reportClientError } = await load();
    reportClientError({ message: "é".repeat(5000), stack: "\u0001".repeat(9000) });
    expect(beacons[0]?.body.size).toBeLessThanOrEqual(MAX_BODY_BYTES);
  });

  it("stops after a fixed number of reports per page", async () => {
    const { reportClientError } = await load();
    for (let i = 0; i < 25; i += 1) reportClientError({ message: `m${i}` });
    expect(beacons.length).toBeGreaterThan(0);
    expect(beacons.length).toBeLessThan(25);
  });

  it("does nothing without sendBeacon", async () => {
    vi.stubGlobal("navigator", {});
    const { reportClientError } = await load();
    expect(() => reportClientError({ message: "boom" })).not.toThrow();
    expect(beacons).toHaveLength(0);
  });

  it("does not throw when sendBeacon does", async () => {
    vi.stubGlobal("navigator", {
      sendBeacon: () => {
        throw new Error("blocked");
      },
    });
    const { reportClientError } = await load();
    expect(() => reportClientError({ message: "boom" })).not.toThrow();
  });
});

describe("reportThrown", () => {
  it("reports message, stack and digest of an error", async () => {
    const { reportThrown } = await load();
    reportThrown(Object.assign(new TypeError("bad"), { digest: "abc" }));
    const report = await lastReport();
    expect(report.message).toBe("bad");
    expect(String(report.stack)).toContain("TypeError: bad");
    expect(report.digest).toBe("abc");
  });

  it("reports a thrown string and an empty value", async () => {
    const { reportThrown } = await load();
    reportThrown("plain text");
    expect((await lastReport()).message).toBe("plain text");
    reportThrown(undefined);
    expect((await lastReport()).message).toBe("undefined");
  });

  it("reports the same error object once", async () => {
    const { reportThrown } = await load();
    const error = new Error("twice");
    reportThrown(error);
    reportThrown(error);
    expect(beacons).toHaveLength(1);
  });
});

describe("listenForErrors", () => {
  it("reports window errors and unhandled rejections, and stops when cleaned up", async () => {
    const { listenForErrors } = await load();
    const target = new EventTarget();
    const stop = listenForErrors(target);
    target.dispatchEvent(
      Object.assign(new Event("error"), { error: new Error("sync"), message: "sync" }),
    );
    target.dispatchEvent(
      Object.assign(new Event("unhandledrejection"), { reason: new Error("async") }),
    );
    expect(beacons).toHaveLength(2);
    stop();
    target.dispatchEvent(
      Object.assign(new Event("error"), { error: new Error("late"), message: "late" }),
    );
    expect(beacons).toHaveLength(2);
  });

  it("falls back to the event message when the error object is hidden", async () => {
    const { listenForErrors } = await load();
    const target = new EventTarget();
    listenForErrors(target);
    target.dispatchEvent(
      Object.assign(new Event("error"), { error: null, message: "Script error." }),
    );
    expect((await lastReport()).message).toBe("Script error.");
  });
});
