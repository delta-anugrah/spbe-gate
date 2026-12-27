import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { forgetFlow, loadFlow, NO_DRIVER, type SavedFlow, saveFlow } from "./saved-flow";

const NOW = 1_000_000_000;
const MINUTE = 60_000;

function memory(): Storage {
  const kept = new Map<string, string>();
  return {
    getItem: (k: string) => kept.get(k) ?? null,
    setItem: (k: string, v: string) => void kept.set(k, v),
    removeItem: (k: string) => void kept.delete(k),
  } as unknown as Storage;
}

const face = { token: "t", templates: 5 };
const driver = { adding: true, name: "Budi", consent: true, face, faceAt: NOW };
const flow = {
  step: "driver",
  company: { code: "AGT-001" },
  vehicle: null,
  crew: null,
  docs: [],
  driver,
  plate: "",
} as unknown as SavedFlow;

describe("Daftar Baru kept while another page is open", () => {
  let store: Storage;
  beforeEach(() => {
    store = memory();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("comes back as it was left", () => {
    saveFlow(store, flow);
    expect(loadFlow(store, "", NOW + MINUTE)).toEqual(flow);
  });

  it("asks for the face and the consent again once the PC has forgotten the face; the name stays", () => {
    saveFlow(store, flow);
    expect(loadFlow(store, "", NOW + 10 * MINUTE)?.driver).toEqual({
      ...driver,
      face: null,
      consent: false,
    });
  });

  it("starts fresh for another vehicle sent by the gate, not for the same one", () => {
    saveFlow(store, { ...flow, plate: "B 1 A" });
    expect(loadFlow(store, "D 2 B", NOW)).toBeNull();
    expect(loadFlow(store, "B 1 A", NOW)).not.toBeNull();
    expect(loadFlow(store, "", NOW)).not.toBeNull();
  });

  it("is gone after a reset, a sign-in, or when it cannot be read", () => {
    saveFlow(store, flow);
    saveFlow(store, { ...flow, company: null, driver: NO_DRIVER });
    expect(loadFlow(store, "", NOW)).toBeNull();
    saveFlow(store, flow);
    forgetFlow(store);
    expect(loadFlow(store, "", NOW)).toBeNull();
    store.setItem("daftar-baru:1", "{");
    expect(loadFlow(store, "", NOW)).toBeNull();
  });

  it("neither shows nor keeps anything on the practice page", () => {
    saveFlow(store, flow);
    vi.stubGlobal("window", { location: { pathname: "/belajar/latihan" } });
    expect(loadFlow(store, "", NOW)).toBeNull();
    saveFlow(store, { ...flow, step: "company" });
    vi.unstubAllGlobals();
    expect(loadFlow(store, "", NOW)?.step).toBe("driver");
  });
});
