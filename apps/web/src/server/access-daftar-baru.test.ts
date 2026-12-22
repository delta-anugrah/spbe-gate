import { describe, expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { allowed, heldGrants } from "./access";
import type { Grants } from "./permissions";

const ID = "0190f000-0000-7000-8000-000000000001";
// migration 0027 gives GATE_KEEPER daftar-baru at EDIT; heldGrants drops it while tablet_register is off
const KEEPER: Grants = { gate: "EDIT", "gate-langsung": "EDIT", "daftar-baru": "EDIT" };

describe("Daftar Baru (the cloud's tablet_register)", () => {
  const on = (method: string, path: string) => allowed("GATE_KEEPER", KEEPER, method, path);
  const off = (method: string, path: string) =>
    allowed("GATE_KEEPER", heldGrants(KEEPER, new Set(["daftar-baru"])), method, path);
  const flow = [
    ["GET", "/daftar-baru"],
    ["POST", "/api/companies"],
    ["POST", "/api/vehicles"],
    ["PUT", `/api/vehicles/${ID}/tag`],
    ["POST", "/api/crews"],
    ["POST", "/api/face/drafts"],
    ["GET", "/api/face/cameras/IN-1/capture"],
  ] as const;

  it("lets a gate keeper run the whole flow, the tag included, only while the switch is on", () => {
    for (const [method, path] of flow) {
      expect(on(method, path)).toBe(true);
      expect(off(method, path)).toBe(false);
    }
  });

  it("opens nothing else: no other company or vehicle write, no crew delete, no cloud tag upload", () => {
    expect(on("PATCH", `/api/vehicles/${ID}`)).toBe(false);
    expect(on("PATCH", `/api/companies/${ID}`)).toBe(false);
    expect(on("DELETE", `/api/crews/${ID}`)).toBe(false);
    expect(on("POST", "/api/rfid-tags/cloud")).toBe(false);
    expect(on("POST", "/api/documents")).toBe(false); // dokumen's buat_manual, under doc_check
    expect(on("POST", `/api/documents/${ID}/cancel`)).toBe(false);
  });

  it("binds a tag but never marks one lost: DELETE stays tag-rfid's, Developer-only", () => {
    expect(on("PUT", `/api/vehicles/${ID}/tag`)).toBe(true);
    expect(on("DELETE", `/api/vehicles/${ID}/tag`)).toBe(false);
    const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
    expect(allowed("DEVELOPER", all, "DELETE", `/api/vehicles/${ID}/tag`)).toBe(true);
  });

  it("hides the page from a Developer while the switch is off", () => {
    const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
    const dev = heldGrants(all, new Set(["daftar-baru"]));
    expect(allowed("DEVELOPER", dev, "GET", "/daftar-baru")).toBe(false);
    expect(allowed("DEVELOPER", dev, "PUT", `/api/vehicles/${ID}/tag`)).toBe(true); // tag-rfid's
  });
});
