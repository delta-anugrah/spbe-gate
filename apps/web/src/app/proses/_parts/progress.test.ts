import { describe, expect, it } from "vitest";

import { progressOf } from "./progress";

const reading = (phase: "START" | "END") => ({
  phase,
  level_pct: 80,
  pressure_kgcm2: 7,
  temp_c: 30,
  ts: "2026-11-04T02:00:00Z",
});

describe("progressOf", () => {
  it("a skid tank is done once its start and end readings are in", () => {
    expect(progressOf({ flow: "RECEIVING", unloading: [], qc: null })).toEqual({
      key: "unloadNone",
      done: false,
    });
    expect(progressOf({ flow: "RECEIVING", unloading: [reading("START")], qc: null })).toEqual({
      key: "unloadStart",
      done: false,
    });
    expect(
      progressOf({ flow: "RECEIVING", unloading: [reading("START"), reading("END")], qc: null }),
    ).toEqual({ key: "unloadDone", done: true });
  });

  it("an agent truck is done once its QC sampling is in", () => {
    const qc = { samples: [], agent_rep_name: "Budi", at: "2026-11-04T02:00:00Z" };
    expect(progressOf({ flow: "DISPATCH", unloading: [], qc: null })).toEqual({
      key: "qcNone",
      done: false,
    });
    expect(progressOf({ flow: "DISPATCH", unloading: [], qc })).toEqual({
      key: "qcDone",
      done: true,
    });
  });
});
