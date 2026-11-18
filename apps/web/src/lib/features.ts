/**
 * What a role can be given: each feature's pages, its reads (GET) and its writes. A role holds a feature at
 * VIEW (pages + reads) or EDIT (also writes); an API no feature lists is the Developer's alone (spec 5.2).
 * The feature codes are copied in edge/migrations/versions/0005_hak_akses.py.
 */
export type Level = "VIEW" | "EDIT";

export type Feature = {
  code: string;
  menu: string | null; // the sidebar's link
  pages: string[];
  read: RegExp[];
  write: RegExp[];
  developerOnly?: true; // never given to another role, whatever role_permissions holds
};

export const ALWAYS_PAGES: readonly string[] = ["/", "/akun"];
// the shell polls /api/health on every page for its status lights
export const ALWAYS_API: readonly RegExp[] = [/^\/api\/auth\/(me|logout|pin)$/, /^\/api\/health$/];

const LANES = /^\/api\/lanes(\/|$)/;
const VEHICLES = /^\/api\/vehicles$/;
const COMPANIES = /^\/api\/companies$/;
const FACE_CAMERAS = [/^\/api\/face\/cameras$/, /^\/api\/cameras\/[^/]+\/face\.mjpg$/];
const FACE_SWITCH = /^\/api\/face\/cameras\/[^/]+$/;
const GATE = { read: [LANES, VEHICLES, ...FACE_CAMERAS], write: [LANES, FACE_SWITCH] };

export const FEATURES: readonly Feature[] = [
  { code: "gate", menu: "/gate", pages: ["/gate"], ...GATE },
  { code: "gate-langsung", menu: "/gate-langsung", pages: ["/gate-langsung"], ...GATE },
  {
    code: "proses",
    menu: "/proses",
    pages: ["/proses"],
    read: [/^\/api\/visits$/],
    write: [/^\/api\/visits\/[^/]+\/(unloading|qc)$/],
  },
  {
    code: "logbook",
    menu: "/logbook",
    pages: ["/logbook"],
    read: [/^\/api\/logbook(\/[^/]+)?$/],
    write: [],
  },
  { code: "skid-tank", menu: "/skid-tank", pages: ["/skid-tank"], read: [], write: [] },
  { code: "truk-agen", menu: "/truk-agen", pages: ["/truk-agen"], read: [], write: [] },
  {
    code: "uji-wajah",
    menu: "/",
    pages: ["/"],
    read: FACE_CAMERAS,
    write: [/^\/api\/face\/verify$/, FACE_SWITCH],
  },
  {
    code: "daftar-wajah",
    menu: "/daftar",
    pages: ["/daftar"],
    read: [/^\/api\/crews(\/licenses)?$/, COMPANIES, ...FACE_CAMERAS],
    write: [/^\/api\/crews(\/|$)/, /^\/api\/face\/drafts$/, FACE_SWITCH],
  },
  {
    code: "plat",
    menu: "/plat",
    pages: ["/plat"],
    read: [/^\/api\/anpr\//],
    write: [/^\/api\/anpr\//],
  },
  {
    code: "perusahaan",
    menu: "/perusahaan",
    pages: ["/perusahaan"],
    read: [COMPANIES],
    write: [/^\/api\/companies(\/[^/]+)?$/],
  },
  {
    code: "kendaraan",
    menu: "/kendaraan",
    pages: ["/kendaraan"],
    read: [VEHICLES, COMPANIES],
    write: [/^\/api\/vehicles(\/|$)/],
  },
  {
    code: "dokumen",
    menu: "/dokumen",
    pages: ["/dokumen"],
    read: [/^\/api\/documents$/, COMPANIES, VEHICLES],
    write: [/^\/api\/documents(\/[^/]+\/cancel)?$/],
  },
  {
    code: "petugas",
    menu: "/petugas",
    pages: ["/petugas"],
    read: [/^\/api\/staff$/],
    write: [/^\/api\/staff(\/|$)/],
  },
  {
    code: "hak-akses",
    menu: "/developer/hak-akses",
    pages: ["/developer/hak-akses"],
    read: [/^\/api\/permissions$/],
    write: [/^\/api\/permissions$/],
    developerOnly: true,
  },
  {
    code: "peran",
    menu: "/developer/peran",
    pages: ["/developer/peran"],
    read: [/^\/api\/roles(\/|$)/],
    write: [/^\/api\/roles(\/|$)/],
    developerOnly: true,
  },
  {
    code: "aktivasi-pc",
    menu: "/developer/aktivasi-pc",
    pages: ["/developer/aktivasi-pc"],
    read: [/^\/api\/pc(\/|$)/],
    write: [/^\/api\/pc(\/|$)/],
    developerOnly: true,
  },
];
