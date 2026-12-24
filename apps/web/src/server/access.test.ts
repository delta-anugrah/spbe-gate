import { describe, expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { allowed, firstPage, heldGrants, isPublic, startPage } from "./access";
import type { Actions, Grants } from "./permissions";

const ID = "0190f000-0000-7000-8000-000000000001";
// the seed of edge/migrations/versions/0005_hak_akses.py
const GATE_KEEPER: Grants = {
  gate: "EDIT",
  "gate-langsung": "EDIT",
  proses: "EDIT",
  logbook: "VIEW",
  "uji-wajah": "EDIT",
  plat: "EDIT",
};
const SUPERVISOR: Grants = Object.fromEntries(
  FEATURES.filter((f) => !f.developerOnly).map((f) => [f.code, "EDIT"]),
);
// a role that held EDIT on dokumen before migration 0013 holds every action of it
const ALL_ACTIONS: Actions = Object.fromEntries(
  FEATURES.flatMap((f) => (f.actions ? [[f.code, Object.keys(f.actions)]] : [])),
);
const gateKeeper = (method: string, path: string) =>
  allowed("GATE_KEEPER", GATE_KEEPER, method, path);
const SUPERVISORS_ONLY = [
  ["POST", "/api/companies"],
  ["PATCH", `/api/vehicles/${ID}`],
  ["POST", "/api/documents"],
  ["POST", "/api/crews"],
  ["PUT", `/api/crews/${ID}/license`],
  ["POST", "/api/face/drafts"],
  ["GET", "/api/face/cameras/IN-1/capture"],
  ["GET", "/api/staff"],
  ["GET", "/perusahaan"],
  ["GET", "/kendaraan"],
] as const;

describe("who may do what", () => {
  it("lets a gate keeper work the gate, Proses and the face check, and read what they show", () => {
    expect(gateKeeper("POST", "/api/lanes/IN-1/checklist")).toBe(true);
    expect(gateKeeper("POST", `/api/visits/${ID}/qc`)).toBe(true);
    expect(gateKeeper("POST", "/api/face/verify")).toBe(true);
    expect(allowed("GATE_KEEPER", { logbook: "VIEW" }, "POST", "/api/cameras/IN-1/frame")).toBe(
      false,
    );
    expect(gateKeeper("GET", "/api/vehicles")).toBe(true);
    expect(gateKeeper("GET", "/api/cameras/IN-1/face")).toBe(true);
    expect(gateKeeper("POST", "/api/cameras/IN-1/frame")).toBe(true); // the tablet's own camera
    expect(gateKeeper("GET", "/gate")).toBe(true);
    expect(gateKeeper("GET", "/gate-langsung")).toBe(true);
    expect(gateKeeper("GET", "/akun")).toBe(true);
    expect(gateKeeper("PUT", "/api/auth/pin")).toBe(true);
    expect(gateKeeper("GET", "/api/health")).toBe(true);
  });

  it("keeps the data, the crews and the staff for a supervisor", () => {
    for (const [method, path] of SUPERVISORS_ONLY) {
      expect(gateKeeper(method, path), `${method} ${path}`).toBe(false);
      const holder = { role: "SITE_SUPERVISOR", actions: ALL_ACTIONS };
      const supervisor = allowed(holder, SUPERVISOR, method, path);
      expect(supervisor, `${method} ${path}`).toBe(true);
    }
  });

  it("guards a feature's actions one by one, each only while the feature is held", () => {
    const buatSaja: Actions = { dokumen: ["buat_manual"] };
    const may = (grants: Grants, actions: Actions, method: string, path: string) =>
      allowed({ role: "PETUGAS_DOKUMEN", actions }, grants, method, path);
    expect(may({ dokumen: "VIEW" }, buatSaja, "POST", "/api/documents")).toBe(true);
    expect(may({ dokumen: "VIEW" }, buatSaja, "PATCH", `/api/documents/${ID}`)).toBe(false);
    expect(may({ dokumen: "VIEW" }, buatSaja, "POST", `/api/documents/${ID}/cancel`)).toBe(false);
    expect(may({ dokumen: "EDIT" }, {}, "POST", "/api/documents")).toBe(false); // EDIT alone no longer writes
    expect(may({}, buatSaja, "POST", "/api/documents")).toBe(false); // an action without the feature
    expect(may({ dokumen: "VIEW" }, {}, "GET", `/api/documents/${ID}/history`)).toBe(true);
    expect(may({ dokumen: "VIEW" }, {}, "GET", "/api/documents/pulled-at")).toBe(true);
    expect(may({ dokumen: "VIEW" }, {}, "POST", "/api/documents/pull")).toBe(true); // a refresh: VIEW is enough
    expect(may({}, {}, "POST", "/api/documents/pull")).toBe(false);
    expect(may({ dokumen: "VIEW" }, {}, "GET", "/api/documents/pull")).toBe(false);
    expect(allowed("DEVELOPER", { dokumen: "EDIT" }, "PATCH", `/api/documents/${ID}`)).toBe(true); // every action, while Dokumen is not switched off
    expect(allowed("DEVELOPER", {}, "PATCH", `/api/documents/${ID}`)).toBe(false);
  });

  it("opens a merged page for either of its features, and each tab's APIs for its own", () => {
    const vehicles: Grants = { kendaraan: "EDIT" };
    expect(allowed("SITE_SUPERVISOR", vehicles, "GET", "/kendaraan")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", vehicles, "GET", "/api/rfid/readers")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", vehicles, "PATCH", `/api/vehicles/${ID}`)).toBe(true);
    const register: Grants = { "daftar-wajah": "EDIT" };
    expect(allowed("SITE_SUPERVISOR", register, "GET", "/")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", register, "POST", "/api/face/verify")).toBe(false);
  });

  it("keeps the RFID readers and every tag write (the cloud's registry) for a Developer", () => {
    const desk: Grants = { "tag-rfid": "EDIT", kendaraan: "EDIT" };
    for (const [method, path] of [
      ["PUT", `/api/vehicles/${ID}/tag`],
      ["DELETE", `/api/vehicles/${ID}/tag`],
      ["POST", "/api/rfid-tags/cloud"],
    ]) {
      expect(allowed("GATE_KEEPER", desk, method!, path!), `${method} ${path}`).toBe(false);
      expect(allowed("DEVELOPER", {}, method!, path!), `${method} ${path}`).toBe(true);
    }
    expect(allowed("GATE_KEEPER", desk, "GET", "/api/rfid/readers")).toBe(true); // kendaraan's
    expect(allowed("SITE_SUPERVISOR", desk, "POST", "/api/rfid-readers")).toBe(false);
    const greedy: Grants = { "reader-rfid": "EDIT" };
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/developer/perangkat")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/rfid/readers/RFID-001/sim")).toBe(
      false,
    );
    expect(allowed("DEVELOPER", {}, "PUT", `/api/rfid-readers/${ID}`)).toBe(true);
    const tools = ["relay", "beep", "network"].map((a) => `/api/rfid/readers/RFID-001/${a}`);
    expect(tools.map((p) => allowed("DEVELOPER", {}, "POST", p))).toEqual([true, true, true]);
    expect(tools.some((p) => allowed("SITE_SUPERVISOR", greedy, "POST", p))).toBe(false);
  });

  it("keeps the plate cameras and their passwords for a Developer", () => {
    const plate: Grants = { plat: "EDIT", "kamera-anpr": "EDIT" };
    expect(allowed("SITE_SUPERVISOR", plate, "GET", "/api/anpr/cameras")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", plate, "PUT", "/api/anpr-secrets/ANPR-001")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", plate, "POST", "/api/anpr-cameras")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", plate, "PUT", `/api/anpr-cameras/${ID}/password`)).toBe(
      false,
    );
    expect(allowed("DEVELOPER", {}, "PUT", `/api/anpr-cameras/${ID}/password`)).toBe(true);
    expect(allowed("DEVELOPER", {}, "DELETE", `/api/anpr-cameras/${ID}`)).toBe(true);
    const area = `/api/anpr-cameras/${ID}/read-area`;
    expect(allowed("SITE_SUPERVISOR", plate, "PUT", area)).toBe(false);
    expect(allowed("DEVELOPER", {}, "PUT", area)).toBe(true);
  });

  it("keeps the recordings (drivers' faces), their switch and the plate checks for a Developer, plat or not", () => {
    const plate: Grants = { plat: "EDIT", "kamera-anpr": "EDIT" };
    const sw = `/api/anpr-cameras/${ID}/recording`;
    expect(allowed("SITE_SUPERVISOR", plate, "GET", "/api/recording")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", plate, "GET", "/api/plate-checks")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", plate, "PUT", sw)).toBe(false);
    expect(allowed("DEVELOPER", {}, "GET", "/api/recording")).toBe(true);
    expect(allowed("DEVELOPER", {}, "GET", "/api/plate-checks")).toBe(true);
    expect(allowed("DEVELOPER", {}, "PUT", sw)).toBe(true);
  });

  it("keeps the barrier per vehicle type and the barrier buttons for a Developer", () => {
    const greedy: Grants = { "setelan-gate": "EDIT", palang: "EDIT" };
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/barrier-rules")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "PUT", "/api/barrier-rules")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/io/barriers/IN-1/open")).toBe(false);
    expect(allowed("DEVELOPER", {}, "PUT", "/api/barrier-rules")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "PUT", "/api/audio-output")).toBe(false);
    expect(allowed("DEVELOPER", {}, "PUT", "/api/audio-output")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/speaker/test")).toBe(false);
    expect(allowed("DEVELOPER", {}, "POST", "/api/speaker/test")).toBe(true);
    expect(allowed("DEVELOPER", {}, "POST", "/api/io/barriers/IN-1/open")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/io/barriers/IN-1/close")).toBe(false);
    expect(allowed("DEVELOPER", {}, "POST", "/api/io/barriers/IN-1/close")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "PUT", "/api/io/barriers/IN-1/relays")).toBe(false);
    expect(allowed("DEVELOPER", {}, "PUT", "/api/io/barriers/IN-1/relays")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/io/esp32-traffic")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/io/esp32-traffic/inbox")).toBe(false);
    expect(allowed("DEVELOPER", {}, "POST", "/api/io/esp32-traffic/inbox")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/io/loops")).toBe(false);
    expect(allowed("DEVELOPER", {}, "GET", "/api/io/loops")).toBe(true);
    expect(allowed("DEVELOPER", {}, "GET", "/api/anpr/capture.jpg")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/io/esp32-access")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/io/esp32-access")).toBe(false);
    expect(allowed("DEVELOPER", {}, "POST", "/api/io/esp32-access")).toBe(true);
  });

  it("gives a Developer everything, whatever its grants", () => {
    expect(allowed("DEVELOPER", {}, "POST", "/api/roles")).toBe(true);
    expect(allowed("DEVELOPER", {}, "GET", "/developer/peran-akses")).toBe(true);
  });

  it("opens a feature's page and reads on VIEW, its writes only on EDIT", () => {
    const viewer: Grants = { logbook: "VIEW", proses: "VIEW" };
    expect(allowed("AUDITOR", viewer, "GET", "/logbook")).toBe(true);
    expect(allowed("AUDITOR", viewer, "GET", "/api/logbook")).toBe(true);
    expect(allowed("AUDITOR", viewer, "GET", "/api/visits")).toBe(true);
    expect(allowed("AUDITOR", viewer, "POST", `/api/visits/${ID}/qc`)).toBe(false);
    expect(allowed("AUDITOR", viewer, "GET", "/gate")).toBe(false);
    const face = (level: "VIEW" | "EDIT") =>
      allowed("AUDITOR", { "uji-wajah": level }, "POST", "/api/cameras/IN-1/frame");
    expect([face("VIEW"), face("EDIT")]).toEqual([false, true]);
  });

  it("refuses an API no feature owns, and a Developer-only feature to anyone else", () => {
    expect(allowed("SITE_SUPERVISOR", SUPERVISOR, "GET", "/api/rahasia")).toBe(false);
    const greedy: Grants = { "hak-akses": "EDIT", peran: "EDIT", "aktivasi-pc": "EDIT" };
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/developer/peran-akses")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "PUT", "/api/permissions")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/roles")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "PATCH", "/api/roles/ADMIN_SPBE")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/permissions")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "POST", "/api/pc/activation")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", greedy, "GET", "/api/pc/status")).toBe(false);
  });

  it("keeps Gate Keluar Saja (lane OUT started by hand) for a Developer", () => {
    const greedy: Grants = { ...GATE_KEEPER, "gate-keluar-saja": "EDIT" };
    expect(allowed("GATE_KEEPER", greedy, "GET", "/developer/gate-keluar-saja")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", SUPERVISOR, "GET", "/developer/gate-keluar-saja")).toBe(
      false,
    );
    expect(allowed("DEVELOPER", {}, "GET", "/developer/gate-keluar-saja")).toBe(true);
    // with live_gate off its lanes stay open to a Developer: this page, not gate-langsung, covers them
    expect(allowed("DEVELOPER", { gate: "EDIT" }, "POST", "/api/lanes/OUT-1/arrive")).toBe(true);
  });

  it("keeps the app update card for a Developer: a gate keeper neither reads it nor asks", () => {
    const greedy: Grants = { ...GATE_KEEPER, "aktivasi-pc": "EDIT" };
    expect(allowed("GATE_KEEPER", greedy, "GET", "/api/updates")).toBe(false);
    expect(allowed("GATE_KEEPER", greedy, "POST", "/api/updates/checks")).toBe(false);
    expect(allowed("DEVELOPER", {}, "GET", "/api/updates")).toBe(true);
    expect(allowed("DEVELOPER", {}, "POST", "/api/updates/checks")).toBe(true);
    // the updater's hold is the edge's, behind agen-lokasi's token; no feature opens it to a browser
    expect(allowed("GATE_KEEPER", greedy, "POST", "/api/maintenance-hold")).toBe(false);
  });

  it("lets Petugas read the roles list for its form, never change a role", () => {
    const staff: Grants = { petugas: "EDIT" };
    expect(allowed("SITE_SUPERVISOR", staff, "GET", "/api/roles")).toBe(true);
    expect(allowed("SITE_SUPERVISOR", staff, "POST", "/api/roles")).toBe(false);
    expect(allowed("SITE_SUPERVISOR", staff, "DELETE", "/api/roles/ADMIN_SPBE")).toBe(false);
  });

  it("lets Petugas list and add staff, and leaves another's PIN, switch-off and role to a Developer", () => {
    const staff: Grants = { petugas: "EDIT" };
    expect(allowed("GATE_KEEPER", staff, "GET", "/api/staff")).toBe(true);
    expect(allowed("GATE_KEEPER", staff, "POST", "/api/staff")).toBe(true);
    for (const [method, path] of [
      ["PUT", `/api/staff/${ID}/pin`],
      ["DELETE", `/api/staff/${ID}`],
      ["PUT", `/api/staff/${ID}/role`],
    ] as const) {
      expect(allowed("GATE_KEEPER", staff, method, path), `${method} ${path}`).toBe(false);
      expect(allowed("DEVELOPER", {}, method, path), `${method} ${path}`).toBe(true);
    }
    expect(allowed("GATE_KEEPER", staff, "PUT", "/api/auth/pin")).toBe(true); // one's own PIN
  });

  it("sends a refused page to the first page the role may open", () => {
    expect(firstPage("GATE_KEEPER", GATE_KEEPER)).toBe("/gate");
    expect(firstPage("AUDITOR", { logbook: "VIEW" })).toBe("/logbook");
    expect(firstPage("NOBODY", {})).toBe("/");
  });

  it("opens on the live gate, the demo gate while live_gate is off, else Face ID", () => {
    expect(startPage("GATE_KEEPER", GATE_KEEPER)).toBe("/gate-langsung");
    expect(startPage("GATE_KEEPER", heldGrants(GATE_KEEPER, new Set(["gate-langsung"])))).toBe(
      "/gate",
    );
    expect(startPage("AUDITOR", { logbook: "VIEW" })).toBe("/");
  });

  it("refuses a page switched off and the APIs only it covers, keeps shared ones and the Developer", () => {
    const off = new Set(["logbook", "perusahaan", "daftar-baru"]); // daftar-baru: tablet_register off, as by default
    const held = heldGrants(SUPERVISOR, off);
    const supervisor = (method: string, path: string) =>
      allowed("SITE_SUPERVISOR", held, method, path);
    expect(supervisor("GET", "/logbook")).toBe(false);
    expect(supervisor("GET", "/api/logbook")).toBe(false);
    expect(supervisor("POST", "/api/companies")).toBe(false); // only Perusahaan writes companies
    expect(supervisor("GET", "/api/companies")).toBe(true); // Kendaraan reads them too
    expect(supervisor("GET", "/kendaraan")).toBe(true);
    expect(supervisor("GET", "/akun")).toBe(true);
    expect(allowed("DEVELOPER", heldGrants({}, off), "GET", "/logbook")).toBe(true);
  });

  it("refuses a Developer a page off by its gate switch and the APIs only it covers", () => {
    const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
    const dev = heldGrants(all, new Set(["proses", "dokumen", "gate-langsung", "logbook"]));
    const developer = (method: string, path: string) => allowed("DEVELOPER", dev, method, path);
    expect(developer("GET", "/proses")).toBe(false);
    expect(developer("GET", "/api/visits")).toBe(false);
    expect(developer("POST", `/api/visits/${ID}/unloading`)).toBe(false);
    expect(developer("GET", "/dokumen")).toBe(false);
    expect(developer("POST", "/api/documents")).toBe(false);
    expect(developer("POST", "/api/documents/pull")).toBe(false);
    expect(developer("GET", "/gate-langsung")).toBe(false);
    expect(developer("GET", "/api/lanes")).toBe(true); // the gate reads them too
    expect(developer("GET", "/api/companies")).toBe(true);
    expect(developer("GET", "/logbook")).toBe(true); // a page switched off stays open to it
    expect(developer("GET", "/api/rahasia")).toBe(true);
    expect(firstPage("DEVELOPER", dev)).toBe("/gate");
  });

  it("sends a refused page past the pages switched off", () => {
    expect(firstPage("GATE_KEEPER", heldGrants(GATE_KEEPER, new Set(["gate"])))).toBe(
      "/gate-langsung",
    );
    expect(firstPage("AUDITOR", heldGrants({ logbook: "VIEW" }, new Set(["logbook"])))).toBe("/");
  });

  it("opens only the login and the framework's own files without a session", () => {
    expect(
      [
        "/login",
        "/api/auth/login",
        "/_next/static/chunk.js",
        "/manifest.webmanifest",
        "/icons/icon-192.png",
      ].every(isPublic),
    ).toBe(true);
    expect(["/gate", "/api/vehicles", "/api/auth/me"].some(isPublic)).toBe(false);
  });
});

describe("SOP-OPS-002 on the gate tablet", () => {
  const viewer: Grants = { gate: "VIEW" }; // a role made on the tablet that only watches the gate
  const steps = [
    `/api/sop/facility`,
    `/api/sop/visits/${ID}/handover`,
    `/api/sop/visits/${ID}/verify`,
    `/api/sop/visits/${ID}/goods-issue`,
    `/api/receipts/${ID}/print`,
  ];

  it("keeps every SOP step to gate EDIT, the signed-in gate keeper's (no second code and PIN)", () => {
    for (const path of steps) {
      expect(allowed("PENGAMAT", viewer, "POST", path)).toBe(false);
      expect(gateKeeper("POST", path)).toBe(true);
    }
    expect(gateKeeper("POST", "/api/sop/visits/x/y/handover")).toBe(false);
  });

  it("lets gate VIEW read the facility and the bon", () => {
    expect(allowed("PENGAMAT", viewer, "GET", "/api/sop/facility")).toBe(true);
    expect(allowed("PENGAMAT", viewer, "GET", `/api/receipts/${ID}`)).toBe(true);
  });
});
