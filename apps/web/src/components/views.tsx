import type { ReactNode } from "react";

import { GATE_WORK } from "../lib/learn/step";

/** The sidebar's groups, top to bottom; their names are messages shell.groups.<id>. */
export const GROUPS = ["gate", "data", "other", "developer"] as const;
export type Group = (typeof GROUPS)[number];

/** The sidebar, one entry per page; the labels are messages shell.nav.<id>. */
export const VIEWS = [
  {
    id: "gate",
    href: "/gate",
    group: "gate",
    feature: "gate",
    demo: true, // the simulated gate: named like the real one, badged (Abel 2026-12-16)
    icon: (
      <>
        <path d="M5 21V4" />
        <path d="M2 21h6" />
        <path d="M5 7h16v3H5" />
        <path d="M10 7l-2 3M15 7l-2 3M20 7l-2 3" />
      </>
    ),
  },
  {
    id: "gateLive",
    href: "/gate-langsung",
    group: "gate",
    feature: "gate-langsung",
    icon: (
      <>
        <path d="M5 21V4" />
        <path d="M2 21h6" />
        <path d="M5 7h16v3H5" />
        <path d="M10 7l-2 3M15 7l-2 3M20 7l-2 3" />
        <circle cx="19" cy="17" r="2.5" />
      </>
    ),
  },
  {
    id: "process",
    href: "/proses",
    group: "gate",
    feature: "proses",
    icon: (
      <>
        <circle cx="12" cy="13" r="8" />
        <path d="M12 13l4-3" />
        <path d="M9 3h6" />
      </>
    ),
  },
  {
    id: "documents",
    href: "/dokumen",
    group: "gate",
    feature: "dokumen",
    icon: (
      <>
        <path d="M6 2h8l5 5v15H6z" />
        <path d="M14 2v5h5" />
        <path d="M9 12h7M9 16h7" />
      </>
    ),
  },
  {
    id: "logbook",
    href: "/logbook",
    group: "gate",
    feature: "logbook",
    icon: (
      <>
        <path d="M5 3h12a2 2 0 0 1 2 2v16H7a2 2 0 0 1-2-2z" />
        <path d="M5 19a2 2 0 0 1 2-2h12" />
        <path d="M9 7h6M9 11h6" />
      </>
    ),
  },
  {
    id: "register",
    href: "/daftar-baru",
    group: "data",
    feature: "daftar-baru", // shown only while the cloud's tablet_register switch is on
    icon: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 8v8M8 12h8" />
      </>
    ),
  },
  {
    id: "vehicles",
    href: "/kendaraan",
    group: "data",
    feature: "kendaraan",
    also: ["daftar-rfid", "tag-rfid"],
    icon: (
      <>
        <path d="M2 6h12v10H2z" />
        <path d="M14 9h4.5l3.5 3.5V16h-8" />
        <circle cx="6.5" cy="17.5" r="1.8" />
        <circle cx="17.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  {
    id: "faceId",
    href: "/",
    group: "data",
    feature: "daftar-wajah",
    also: ["uji-wajah"],
    icon: (
      <>
        <path d="M3 8V6a3 3 0 0 1 3-3h2" />
        <path d="M16 3h2a3 3 0 0 1 3 3v2" />
        <path d="M21 16v2a3 3 0 0 1-3 3h-2" />
        <path d="M8 21H6a3 3 0 0 1-3-3v-2" />
        <path d="M9 9.5v1M15 9.5v1" />
        <path d="M9 15.5c1.7 1.3 4.3 1.3 6 0" />
      </>
    ),
  },
  {
    id: "companies",
    href: "/perusahaan",
    group: "data",
    feature: "perusahaan",
    icon: (
      <>
        <path d="M4 21V4h9v17" />
        <path d="M13 9h7v12" />
        <path d="M2 21h20" />
        <path d="M7 8h3M7 12h3M7 16h3M16 13h1M16 17h1" />
      </>
    ),
  },
  {
    id: "staff",
    href: "/petugas",
    group: "other",
    feature: "petugas",
    icon: (
      <>
        <rect x="4" y="3" width="16" height="18" rx="2" />
        <circle cx="12" cy="10" r="3" />
        <path d="M8 17c1.5-2 6.5-2 8 0" />
      </>
    ),
  },
  {
    id: "learn",
    href: "/belajar",
    group: "other",
    ...GATE_WORK,
    icon: (
      <>
        <path d="M3 9l9-4 9 4-9 4-9-4z" />
        <path d="M7 11v5c1.5 1.3 3 2 5 2s3.5-.7 5-2v-5M21 9v5" />
      </>
    ),
  },
  {
    id: "tank",
    href: "/skid-tank",
    group: "other",
    feature: "skid-tank",
    icon: (
      <>
        <path d="M3 15v-5a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v5" />
        <path d="M17 10h2.5l2.5 3v2h-5" />
        <path d="M2 15h20" />
        <circle cx="6.5" cy="17.5" r="1.8" />
        <circle cx="17.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  {
    id: "truck",
    href: "/truk-agen",
    group: "other",
    feature: "truk-agen",
    icon: (
      <>
        <path d="M3.5 15V8.5a1.75 1.75 0 0 1 3.5 0V15" />
        <path d="M9 15V8.5a1.75 1.75 0 0 1 3.5 0V15" />
        <path d="M5.25 6.75V5M10.75 6.75V5" />
        <path d="M15 15V9h3.5l3.5 3.5V15" />
        <path d="M2 15h20" />
        <circle cx="6.5" cy="17.5" r="1.8" />
        <circle cx="17.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  {
    id: "plate",
    href: "/plat",
    group: "other",
    feature: "plat",
    icon: (
      <>
        <rect x="2" y="7" width="20" height="10" rx="2" />
        <path d="M6 12h3M11 12h2M15 12h3" />
      </>
    ),
  },
  {
    id: "devDevices",
    href: "/developer/perangkat",
    group: "developer",
    feature: "reader-rfid",
    also: ["kamera-anpr", "palang"],
    icon: (
      <>
        <rect x="3" y="8" width="18" height="10" rx="2" />
        <path d="M8 8V5M16 8V5M7 13h3" />
      </>
    ),
  },
  {
    id: "devGateSettings",
    href: "/developer/setelan-gate",
    group: "developer",
    feature: "setelan-gate",
    icon: (
      <>
        <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
        <circle cx="16" cy="7" r="2" />
        <circle cx="10" cy="17" r="2" />
      </>
    ),
  },
  {
    id: "devGateTest",
    href: "/developer/uji-gate",
    group: "developer",
    feature: "gate-keluar-saja",
    icon: (
      <>
        <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4" />
        <path d="M10 12H3m3-4-4 4 4 4" />
      </>
    ),
  },
  {
    id: "devAccess",
    href: "/developer/peran-akses",
    group: "developer",
    feature: "peran",
    also: ["hak-akses"],
    icon: (
      <>
        <rect x="4" y="10" width="16" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
      </>
    ),
  },
  {
    id: "devPcs",
    href: "/developer/aktivasi-pc",
    group: "developer",
    feature: "aktivasi-pc",
    icon: (
      <>
        <rect x="3" y="4" width="18" height="12" rx="2" />
        <path d="M8 20h8M12 16v4" />
      </>
    ),
  },
] as const satisfies readonly {
  id: string;
  href: string;
  group: Group;
  feature: string;
  also?: readonly string[]; // the other features merged into this page, each a tab there
  demo?: boolean; // a "demo" badge beside its name
  icon: ReactNode;
}[];

export type View = (typeof VIEWS)[number]["id"];
