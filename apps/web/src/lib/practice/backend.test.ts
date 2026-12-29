import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Lane, Vehicle } from "../api";
import type { PcContext } from "../pc";
import { type Backend, createBackend, type Screen } from "./backend";
import { READ_MS } from "./gate";

type Switches = PcContext["switches"];
const OFF = { doc_check: false, exit_check: false, exit_plate_check: false } as Switches;
const now = () => new Date("2026-12-25T03:00:00Z");

let backend: Backend;
const start = (switches: Partial<Switches> = {}, screen: Screen = "gate") => {
  backend = createBackend({ switches: { ...OFF, ...switches }, screen, now });
};

async function send<T>(path: string, body?: object, method = body ? "POST" : "GET"): Promise<T> {
  const said = backend.answer(path, { method, body: body && JSON.stringify(body) });
  await vi.advanceTimersByTimeAsync(300);
  return (await said) as T;
}
const lane = (id = "IN-1") => send<Lane>(`/lanes/${id}`);
const wait = (ms: number) => vi.advanceTimersByTimeAsync(ms);

beforeEach(() => {
  vi.useFakeTimers();
  start();
});
afterEach(() => {
  backend.stop();
  vi.useRealTimers();
});

describe("a truck going in", () => {
  it("reads the tag, then the plate, and waits there for the lesson", async () => {
    backend.cue("truckIn");
    expect((await lane()).state).toBe("IDENTIFYING");
    await wait(READ_MS.plate);
    expect(await lane()).toMatchObject({ plate: "B 9123 KXA", vehicle: { plate: "B 9123 KXA" } });
    await wait(60_000);
    expect((await lane()).state).toBe("IDENTIFYING");
  });

  it("goes through document, face and checklist to an open barrier, then empties", async () => {
    start({ doc_check: true });
    backend.cue("truckIn");
    await wait(READ_MS.plate);
    backend.cue("checkIn");
    expect((await lane()).state).toBe("DOC_CHECK");
    await send("/lanes/IN-1/document", { type: "LO", number: "LO-CONTOH-001" });
    expect((await lane()).state).toBe("FACE_CHECK");
    await wait(READ_MS.face);
    expect(await lane()).toMatchObject({ state: "CHECKLIST", crew: { name: "Budi Santoso" } });
    const open = await send<Lane>("/lanes/IN-1/checklist", { apd_ok: true });
    expect(open).toMatchObject({ state: "PASSING", barrier: "open" });
    backend.cue("leaveIn");
    expect(await lane()).toMatchObject({ state: "IDLE", barrier: "closed", vehicle: null });
  });

  it("skips the document while its check is off, and takes a cue once", async () => {
    backend.cue("truckIn");
    backend.cue("checkIn");
    expect((await lane()).state).toBe("FACE_CHECK");
    await wait(READ_MS.face);
    backend.cue("checkIn");
    expect((await lane()).state).toBe("CHECKLIST");
  });
});

describe("a truck going out", () => {
  it("opens by itself, or after the amount while exit_check is on", async () => {
    backend.cue("truckOut");
    backend.cue("checkOut");
    await wait(READ_MS.visit);
    expect((await lane("OUT-1")).barrier).toBe("open");

    start({ exit_check: true });
    backend.cue("truckOut");
    backend.cue("checkOut");
    await wait(READ_MS.visit);
    expect((await lane("OUT-1")).state).toBe("EXIT_CHECK");
    expect((await send<Lane>("/lanes/OUT-1/exit-qty", { qty: 560 })).barrier).toBe("open");
  });
});

describe("a truck with a failed check", () => {
  it("passes after another look at the face", async () => {
    backend.cue("failedFace");
    expect(await lane()).toMatchObject({ flags: ["FACE_MISMATCH"], face_rescan: true });
    await send("/lanes/IN-1/retry-face", {});
    await wait(READ_MS.face);
    expect(await lane()).toMatchObject({ state: "CHECKLIST", flags: [] });
  });

  it("opens from the checklist, and an unknown truck stops when refused", async () => {
    backend.cue("failedTag");
    expect(await lane()).toMatchObject({ state: "CHECKLIST", flags: ["RFID_MISSING"] });
    const on = await send<Lane>("/lanes/IN-1/checklist", { apd_ok: true, notes: "tag copot" });
    expect(on.barrier).toBe("open");
    backend.cue("heldStranger");
    expect((await lane()).can_allow).toBe(false);
    const off = await send<Lane>("/lanes/IN-1/override", { action: "reject", reason: "asing" });
    expect(off).toMatchObject({ state: "REJECTED", barrier: "closed" });
  });
});

describe("Daftar Baru", () => {
  it("keeps the agent, its truck with a tag, and its driver", async () => {
    start({}, "register");
    const pt = await send<{ code: string }>("/companies", { name: "PT Maju", kind: "AGENT" });
    expect(pt.code).toBe("AGT-002");
    const truck = await send<Vehicle>("/vehicles", {
      plate: "d1234abc",
      type: "AGENT_TRUCK",
      company_code: pt.code,
      capacity: null,
    });
    expect(truck).toMatchObject({ plate: "D 1234 ABC", company_name: "PT Maju", tags: [] });
    expect(await send("/rfid/readers")).toMatchObject([{ reads: [] }]);
    backend.cue("tagHeld");
    const [reader] = await send<{ reads: { epc: string }[] }[]>("/rfid/readers");
    const epc = reader?.reads[0]?.epc ?? "";
    const tagged = await send<Vehicle>(`/vehicles/${truck.id}/tag`, { epc, side: "SOPIR" }, "PUT");
    expect(tagged.tags).toEqual([{ epc, status: "ACTIVE", side: "SOPIR" }]);

    const draft = backend.answer("/face/drafts?lane=IN-1", { method: "POST", body: "{}" });
    await wait(400);
    expect(await send("/face/cameras/IN-1/capture")).toMatchObject({ needed: 5, photos: 0 });
    await wait(5000);
    expect(await draft).toEqual({ token: "latihan", templates: 5 });
    expect(await send("/face/cameras/IN-1/capture")).toBeNull();
    await send("/crews", { name: "Asep", role: "DRIVER", company_code: pt.code });
    expect(await send("/crews")).toMatchObject([{}, { name: "Asep", code: "DRV-002" }]);
  });
});

describe("what the practice does not know", () => {
  it("is refused, so it can never be passed on to the edge", async () => {
    const asks: [string, string][] = [
      ["GET", "/staff"],
      ["DELETE", "/companies/x"],
      ["POST", "/lanes/IN-1/plate"],
      ["POST", "/lanes/IN-9/arrive"],
      ["POST", "/io/barriers/IN-1/emergency"],
    ];
    for (const [method, path] of asks) {
      const said = expect(backend.answer(path, { method })).rejects.toThrow("no practice answer");
      await wait(300);
      await said;
    }
  });
});
