import { describe, expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { GATE_WORK } from "../lib/learn/step";
import { allowed, heldGrants } from "../server/access";
import { inMenu, mayOpen } from "./may-open";
import { GROUPS, VIEWS } from "./views";

type Who = { role: string; grants: Parameters<typeof mayOpen>[0]["grants"]; disabled?: string[] };
const ids = ({ disabled = [], ...me }: Who): string[] =>
  VIEWS.filter((view) => mayOpen({ ...me, disabled }, view)).map((view) => view.id);

describe("the sidebar's entries", () => {
  it("each name a feature, and each feature with a menu has an entry (a merged page holds several)", () => {
    const codes = FEATURES.map((feature) => feature.code);
    const held = (view: (typeof VIEWS)[number]): readonly string[] => [
      view.feature,
      ...("also" in view ? view.also : []),
    ];
    expect(VIEWS.every((view) => held(view).every((code) => codes.includes(code)))).toBe(true);
    for (const feature of FEATURES.filter((f) => f.menu !== null))
      expect(VIEWS.find((view) => held(view).includes(feature.code))?.href).toBe(feature.menu);
  });

  it("open a merged page for any feature it holds", () => {
    expect(ids({ role: "CUSTOM", grants: { "tag-rfid": "EDIT" } })).toEqual([]); // Developer only
    expect(ids({ role: "CUSTOM", grants: { "daftar-wajah": "VIEW" } })).toEqual(["faceId"]);
    const both = { "uji-wajah": "EDIT", "daftar-wajah": "EDIT" } as const;
    expect(ids({ role: "CUSTOM", grants: both, disabled: ["uji-wajah"] })).toEqual(["faceId"]);
  });

  it("show a role only what its grants hold", () => {
    expect(ids({ role: "CUSTOM", grants: { logbook: "VIEW" } })).toEqual(["logbook"]);
    expect(ids({ role: "CUSTOM", grants: {} })).toEqual([]);
  });

  it("offer Belajar to whoever works a gate, the real one or the demo", () => {
    const works = (grants: Who["grants"]) =>
      mayOpen({ role: "CUSTOM", grants, disabled: [] }, GATE_WORK);
    expect(works({ "gate-langsung": "EDIT" })).toBe(true);
    expect(works({ gate: "VIEW" })).toBe(true);
    expect(works({ logbook: "VIEW" })).toBe(false);
  });

  it("show a Developer everything, the Developer group included", () => {
    expect(ids({ role: "DEVELOPER", grants: {} })).toHaveLength(VIEWS.length);
    const group = VIEWS.filter((view) => view.group === "developer").map((view) => view.href);
    expect(group).toEqual([
      "/developer/perangkat",
      "/developer/setelan-gate",
      "/developer/uji-gate",
      "/developer/peran-akses",
      "/developer/aktivasi-pc",
    ]);
    expect(GROUPS.at(-1)).toBe("developer");
  });

  it("hide a page switched off from every role but a Developer", () => {
    const grants = { dokumen: "EDIT", proses: "EDIT" } as const;
    expect(ids({ role: "CUSTOM", grants, disabled: ["proses"] })).toEqual(["documents"]);
    expect(ids({ role: "CUSTOM", grants, disabled: ["dokumen", "proses"] })).toEqual([]);
    expect(ids({ role: "DEVELOPER", grants: {}, disabled: ["logbook"] })).toContain("logbook");
  });

  it("hide a page whose gate switch is off from every role, a Developer too", () => {
    const disabled = ["dokumen", "proses", "gate-langsung"];
    const shown = ids({ role: "DEVELOPER", grants: {}, disabled });
    expect(shown).not.toContain("documents");
    expect(shown).not.toContain("process");
    expect(shown).not.toContain("gateLive");
    expect(shown).toContain("gate");
  });

  it("ignore a developer feature a role holds a row for, as the proxy does", () => {
    expect(ids({ role: "CUSTOM", grants: { "hak-akses": "EDIT" } })).toEqual([]);
  });

  it("show Tarik data exactly to who the server lets pull", () => {
    const all = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT" as const]));
    const cases: [string, Who["grants"], string[]][] = [
      ["GATE_KEEPER", { gate: "EDIT", logbook: "VIEW" }, []], // the seed: no Dokumen
      ["GATE_KEEPER", { gate: "EDIT", dokumen: "VIEW" }, []],
      ["GATE_KEEPER", { gate: "EDIT", dokumen: "VIEW" }, ["dokumen"]], // doc_check off
      ["DEVELOPER", all, []],
      ["DEVELOPER", all, ["dokumen"]],
    ];
    const seen = cases.map(([role, grants, disabled]) => {
      const sidebar = mayOpen({ role, grants, disabled }, { feature: "dokumen" });
      const held = heldGrants(grants, new Set(disabled));
      expect(allowed(role, held, "POST", "/api/documents/pull")).toBe(sidebar);
      return sidebar;
    });
    expect(seen).toEqual([false, true, false, true, false]);
  });

  it("are nine for a gate keeper on a gate with its devices, the demo gate a Developer's test only", () => {
    const grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT" as const]));
    const switches = { live_gate: true } as Parameters<typeof inMenu>[0]["switches"];
    // as the server answers: 0038's pages, Bongkar & QC's switch off, and the demo gate the real one replaces
    const disabled = ["skid-tank", "truk-agen", "plat", "proses", "gate"];
    const menu = (role: string, live = true) =>
      VIEWS.filter((v) =>
        inMenu({ role, grants, disabled, switches: { ...switches, live_gate: live } }, v),
      ).map((v) => v.id);
    expect(menu("GATE_KEEPER")).toEqual([
      ...["gateLive", "documents", "logbook"],
      ...["register", "vehicles", "faceId", "companies"],
      ...["staff", "learn"],
    ]);
    expect(menu("DEVELOPER")).not.toContain("gate");
    expect(menu("DEVELOPER", false)).toContain("gate");
    expect(menu("DEVELOPER")).toEqual(expect.arrayContaining(["tank", "truck", "plate"]));
  });

  it("keep the Developer group from a role that holds no developer feature", () => {
    const grants = { gate: "EDIT", logbook: "VIEW" } as const;
    expect(ids({ role: "GATE_KEEPER", grants }).some((id) => id.startsWith("dev"))).toBe(false);
  });
});
