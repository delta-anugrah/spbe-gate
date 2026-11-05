import { describe, expect, it } from "vitest";

import { allowed, isPublic } from "./access";

const ID = "0190f000-0000-7000-8000-000000000001";
const SUPERVISORS_ONLY = [
  ["POST", "/api/companies"],
  ["PATCH", `/api/vehicles/${ID}`],
  ["POST", "/api/documents"],
  ["POST", "/api/crews"],
  ["PUT", `/api/crews/${ID}/license`],
  ["POST", "/api/face/drafts"],
  ["GET", "/api/staff"],
  ["GET", "/perusahaan"],
  ["GET", "/daftar"],
] as const;

describe("who may do what", () => {
  it("lets a gate keeper work the gate, Proses and the face check, and read the data", () => {
    expect(allowed("GATE_KEEPER", "POST", "/api/lanes/IN-1/checklist")).toBe(true);
    expect(allowed("GATE_KEEPER", "POST", `/api/visits/${ID}/qc`)).toBe(true);
    expect(allowed("GATE_KEEPER", "POST", "/api/face/verify")).toBe(true);
    expect(allowed("GATE_KEEPER", "GET", "/api/vehicles")).toBe(true);
    expect(allowed("GATE_KEEPER", "GET", "/gate")).toBe(true);
    expect(allowed("GATE_KEEPER", "GET", "/gate-langsung")).toBe(true);
    expect(allowed("GATE_KEEPER", "GET", "/akun")).toBe(true);
    expect(allowed("GATE_KEEPER", "PUT", "/api/auth/pin")).toBe(true);
  });

  it("keeps the data, the crews and the staff for a supervisor", () => {
    for (const [method, path] of SUPERVISORS_ONLY) {
      expect(allowed("GATE_KEEPER", method, path), `${method} ${path}`).toBe(false);
      expect(allowed("SITE_SUPERVISOR", method, path), `${method} ${path}`).toBe(true);
    }
  });

  it("opens only the login and the framework's own files without a session", () => {
    expect(["/login", "/api/auth/login", "/_next/static/chunk.js"].every(isPublic)).toBe(true);
    expect(["/gate", "/api/vehicles", "/api/auth/me"].some(isPublic)).toBe(false);
  });
});
