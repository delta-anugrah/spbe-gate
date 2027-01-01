import { describe, expect, it, vi } from "vitest";

import { didWhat } from "./staff-events";

vi.mock("server-only", () => ({}));

const ID = "019b6a10-0000-7000-8000-000000000001";

describe("what a staff did", () => {
  it.each([
    ["POST", "/api/v1/companies", { what: "COMPANY", act: "ADD" }],
    ["PATCH", `/api/v1/companies/${ID}`, { what: "COMPANY", act: "CHANGE" }],
    ["DELETE", `/api/v1/vehicles/${ID}`, { what: "VEHICLE", act: "REMOVE" }],
    ["PUT", `/api/v1/vehicles/${ID}/tag`, { what: "TAG", act: "ADD" }],
    ["DELETE", `/api/v1/vehicles/${ID}/tag`, { what: "TAG", act: "REMOVE" }],
    ["POST", "/api/v1/crews", { what: "CREW", act: "ADD" }],
    ["POST", `/api/v1/crews/${ID}/enroll`, { what: "CREW", act: "CHANGE" }],
    ["DELETE", `/api/v1/crews/${ID}/face`, { what: "CREW", act: "CHANGE" }],
    ["POST", "/api/documents", { what: "DOCUMENT", act: "ADD" }],
    ["POST", `/api/v1/documents/${ID}/cancel`, { what: "DOCUMENT", act: "CHANGE" }],
    ["POST", "/api/v1/lanes/IN-1/scan", { what: "SCAN", lane: "IN-1" }],
    ["POST", "/api/v1/lanes/OUT-1/reset", { what: "RESET", lane: "OUT-1" }],
    ["POST", "/api/v1/lanes/OUT-1/skip-rest", { what: "SKIP_REST", lane: "OUT-1" }],
  ])("%s %s", (method, path, did) => {
    expect(didWhat(method, path)).toEqual(did);
  });

  it.each([
    ["GET", "/api/v1/companies"],
    ["POST", "/api/v1/documents/pull"],
    ["DELETE", "/api/v1/lanes/IN-1/scan"],
    ["POST", "/api/v1/lanes/IN-1/checklist"],
    ["POST", "/api/v1/face/drafts"],
    ["PUT", "/api/v1/auth/pin"],
    ["POST", "/api/v1/companies/%"],
  ])("not %s %s", (method, path) => {
    expect(didWhat(method, path)).toBeNull();
  });
});
