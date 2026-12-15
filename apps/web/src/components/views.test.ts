import { describe, expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { GROUPS, mayOpen, VIEWS } from "./views";

type Who = { role: string; grants: Parameters<typeof mayOpen>[0]["grants"]; disabled?: string[] };
const ids = ({ disabled = [], ...me }: Who): string[] =>
  VIEWS.filter((view) => mayOpen({ ...me, disabled }, view)).map((view) => view.id);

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
    expect(ids({ role: "DEVELOPER", grants: {} })).toHaveLength(VIEWS.length);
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

  it("hide a page switched off from every role but a Developer", () => {
    const grants = { dokumen: "EDIT", proses: "EDIT" } as const;
    expect(ids({ role: "CUSTOM", grants, disabled: ["proses"] })).toEqual(["documents"]);
    expect(ids({ role: "CUSTOM", grants, disabled: ["dokumen", "proses"] })).toEqual([]);
    expect(ids({ role: "DEVELOPER", grants: {}, disabled: ["dokumen"] })).toContain("documents");
  });

  it("ignore a developer feature a role holds a row for, as the proxy does", () => {
    expect(ids({ role: "CUSTOM", grants: { "hak-akses": "EDIT" } })).toEqual([]);
  });

  it("keep the Developer group from a role that holds no developer feature", () => {
    const grants = { gate: "EDIT", logbook: "VIEW" } as const;
    expect(ids({ role: "GATE_KEEPER", grants }).some((id) => id.startsWith("dev"))).toBe(false);
  });
});
