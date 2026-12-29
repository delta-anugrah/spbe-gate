import { describe, expect, it } from "vitest";

import { visitColumns } from "./log-columns";

const off = {
  doc_check: false,
  cargo_check: false,
  exit_check: false,
  kir_check: false,
  tag_check: false,
  exit_plate_check: false,
  live_gate: false,
  voice_rfid: false,
  voice_plate: false,
  voice_doc: false,
  voice_face: false,
  voice_gate: false,
  voice_apd: false,
  voice_facility: false,
  voice_plate_spell: false,
  plate_from_rfid: false,
  event_log: false,
  tablet_register: false,
  manager_hold: false,
  facility_check: false,
  crew_check: false,
  sop_exit: false,
  gi_cloud: false,
};

describe("visitColumns", () => {
  it("hides Dokumen and GR/GI while the switches are off or unknown", () => {
    for (const sw of [off, null]) {
      expect(visitColumns(sw)).not.toContain("document");
      expect(visitColumns(sw)).not.toContain("transaction");
    }
  });

  it("shows each column when its switch is on", () => {
    expect(visitColumns({ ...off, doc_check: true })).toContain("document");
    expect(visitColumns({ ...off, exit_check: true })).toContain("transaction");
  });
});
