import { afterEach, describe, expect, it, vi } from "vitest";

import { POST as forward } from "../app/api/[...path]/route";
import { allowed } from "./access";
import { decodedPath, safeSegments, unversioned } from "./edge-path";
import type { Grants } from "./permissions";

// a role that may drive a lane (lanes writes) but not Perangkat's relays nor Palang Darurat
const LANES: Grants = { gate: "EDIT", "gate-langsung": "EDIT" };
const SNEAK = [
  "/api/lanes/%2e%2e/io/barriers/IN-1/close",
  "/api/lanes/%2E%2E/io/barriers/IN-1/emergency",
  "/api/lanes/.%2e/io/barriers/IN-1/open",
  "/api/lanes/%2e/io/barriers",
  "/api/lanes/IN-1%2f..%2f..%2fio/barriers/IN-1/close",
  "/api/lanes/IN-1%5c..%5cio/barriers",
  "/api/lanes/IN-1%00/arrive",
  "/api/lanes/%E0%A4%A/arrive", // broken percent-encoding
];

describe("decodedPath", () => {
  it("decodes each segment and keeps an ordinary path as it is", () => {
    expect(decodedPath("/api/lanes/IN-1/arrive")).toBe("/api/lanes/IN-1/arrive");
    expect(decodedPath("/api/plates/B%201234%20CD")).toBe("/api/plates/B 1234 CD");
    expect(decodedPath("/")).toBe("/");
  });

  it("refuses a segment that would move the path the edge gets", () => {
    for (const path of SNEAK) expect(decodedPath(path), path).toBeNull();
  });

  it("is what the role check judges: the raw path looked like a lanes write, the decoded one is never asked", () => {
    const raw = "/api/lanes/%2e%2e/io/barriers/IN-1/close";
    expect(allowed("GATE_KEEPER", LANES, "POST", raw)).toBe(true); // the hole: judged raw
    expect(decodedPath(raw)).toBeNull();
    expect(allowed("GATE_KEEPER", LANES, "POST", "/api/io/barriers/IN-1/close")).toBe(false);
  });
});

describe("unversioned", () => {
  it("takes the public version off, and only in its exact spelling", () => {
    expect(unversioned("/api/v1/lanes/IN-1%2f/arrive")).toBe("/api/lanes/IN-1%2f/arrive");
    for (const same of ["/api/lanes", "/api/v1", "/api/%761/lanes", "/api/V1/lanes", "/gate"])
      expect(unversioned(same)).toBe(same);
    expect(unversioned("/api/v1/v1/lanes")).toBe("/api/v1/lanes"); // once, and no rule covers the rest
    expect(allowed("GATE_KEEPER", LANES, "POST", "/api/v1/lanes/IN-1/arrive")).toBe(false);
  });
});

describe("safeSegments", () => {
  it("refuses '.', '..' and a segment holding '/', '\\' or NUL, as Next hands them decoded", () => {
    expect(safeSegments(["lanes", "IN-1", "arrive"])).toEqual(["lanes", "IN-1", "arrive"]);
    for (const bad of [".", "..", "a/b", "a\\b", "a\0"])
      expect(safeSegments(["lanes", bad, "io"]), bad).toBeNull();
  });
});

describe("the /api forwarder", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("answers 404 and never calls the edge for a segment that would move the path", async () => {
    const edge = vi.fn();
    vi.stubGlobal("fetch", edge);
    for (const segment of ["..", ".", "a/b", "a\\b"]) {
      const path = ["lanes", segment, "io", "barriers", "IN-1", "close"];
      const req = new Request("http://localhost/api/x", { method: "POST" });
      const res = await forward(req, { params: Promise.resolve({ path }) });
      expect(res.status, segment).toBe(404);
    }
    expect(edge).not.toHaveBeenCalled();
  });
});
