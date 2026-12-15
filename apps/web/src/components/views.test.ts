import { describe, expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { GROUPS, mayOpen, VIEWS } from "./views";

const ALL_ON = {
  doc_check: true,
  cargo_check: true,
  exit_check: true,
  kir_check: true,
  tag_check: true,
  live_gate: true,
};
const ids = (me: Parameters<typeof mayOpen>[0]): string[] =>
  VIEWS.filter((view) => mayOpen(me, view)).map((view) => view.id);

describe("the sidebar's entries", () => {
  it("each name a feature, and each feature with a menu has an entry", () => {
    const codes = FEATURES.map((feature) => feature.code);
    expect(VIEWS.every((view) => codes.includes(view.feature))).toBe(true);
    for (const feature of FEATURES.filter((f) => f.menu !== null))
      expect(VIEWS.find((view) => view.feature === feature.code)?.href).toBe(feature.menu);
  });

  it("show a role only what its grants hold", () => {
    expect(ids({ role: "CUSTOM", grants: { logbook: "VIEW" } })).toEqual(["logbook"]);
    expect(ids({ role: "CUSTOM", grants: {} })).toEqual([]);
  });

  it("show a Developer everything, the Developer group included", () => {
    expect(ids({ role: "DEVELOPER", grants: {}, switches: ALL_ON })).toHaveLength(VIEWS.length);
    const group = VIEWS.filter((view) => view.group === "developer").map((view) => view.href);
    expect(group).toEqual([
      "/developer/hak-akses",
      "/developer/peran",
      "/developer/reader-rfid",
      "/developer/kamera-anpr",
      "/developer/setelan-gate",
      "/developer/aktivasi-pc",
    ]);
    expect(GROUPS.at(-1)).toBe("developer");
  });

  it("hide Dokumen and Proses while their gate switch is off, from every role", () => {
    const grants = { dokumen: "EDIT", proses: "EDIT" } as const;
    expect(ids({ role: "CUSTOM", grants })).toEqual([]);
    expect(ids({ role: "DEVELOPER", grants: {} })).not.toContain("documents");
    const on = { ...ALL_ON, exit_check: false };
    expect(ids({ role: "CUSTOM", grants, switches: on })).toEqual(["documents"]);
  });

  it("ignore a developer feature a role holds a row for, as the proxy does", () => {
    expect(ids({ role: "CUSTOM", grants: { "hak-akses": "EDIT" } })).toEqual([]);
  });

  it("keep the Developer group from a role that holds no developer feature", () => {
    const grants = { gate: "EDIT", logbook: "VIEW" } as const;
    expect(ids({ role: "GATE_KEEPER", grants }).some((id) => id.startsWith("dev"))).toBe(false);
  });
});
