import { describe, expect, it } from "vitest";

import { logColumns } from "./log-columns";

const off = {
  doc_check: false,
  cargo_check: false,
  exit_check: false,
  kir_check: false,
  tag_check: false,
  live_gate: false,
};

describe("logColumns", () => {
  it("hides Dokumen and GR/GI while the switches are off or unknown", () => {
    for (const sw of [off, null]) {
      expect(logColumns(sw)).not.toContain("document");
      expect(logColumns(sw)).not.toContain("transaction");
    }
  });

  it("shows each column when its switch is on", () => {
    expect(logColumns({ ...off, doc_check: true })).toContain("document");
    expect(logColumns({ ...off, exit_check: true })).toContain("transaction");
  });
});
