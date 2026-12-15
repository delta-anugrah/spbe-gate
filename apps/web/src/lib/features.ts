// Features a role can hold: VIEW = pages + reads, EDIT = also writes (spec 5.2); codes copied in migration 0005.
export type Level = "VIEW" | "EDIT";

export type Feature = {
  code: string;
  menu: string | null; // the sidebar's link
  pages: string[];
  read: RegExp[];
  write: RegExp[];
  // writes a role holds one by one (role_actions), each on top of VIEW or EDIT; EDIT alone gives none of them
  actions?: Record<string, RegExp[]>;
  developerOnly?: true; // never given to another role, whatever role_permissions holds
};

/** Features off while their gate switch is off (Setelan Gate), like a page switched off; no row of their own. */
export const SWITCHED: Readonly<Record<string, "doc_check" | "exit_check" | "live_gate">> = {
  dokumen: "doc_check",
  proses: "exit_check",
  "gate-langsung": "live_gate", // the gate without simulation: once the gate's devices are installed
};

export const ALWAYS_PAGES: readonly string[] = ["/", "/akun"];
// the shell polls /api/health on every page for its status lights
export const ALWAYS_API: readonly RegExp[] = [/^\/api\/auth\/(me|logout|pin)$/, /^\/api\/health$/];

const LANES = /^\/api\/lanes(\/|$)/;
const VEHICLES = /^\/api\/vehicles$/;
const COMPANIES = /^\/api\/companies$/;
const RFID_READERS = /^\/api\/rfid-readers$/; // the readers set on the Reader RFID page
const RFID_LIVE = /^\/api\/rfid\/readers$/; // what they read lately (the edge)
// the cameras, a lane's preview and the face in it (drawn over the preview by the tablet)
const FACE_CAMERAS = [/^\/api\/face\/cameras$/, /^\/api\/cameras\/[^/]+\/face(\.mjpg)?$/];
const FACE_SWITCH = /^\/api\/face\/cameras\/[^/]+$/;
const FACE_FRAME = /^\/api\/cameras\/[^/]+\/frame$/; // the tablet's own camera sends its frames
const GATE = { read: [LANES, VEHICLES, ...FACE_CAMERAS], write: [LANES, FACE_SWITCH, FACE_FRAME] };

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
    write: [/^\/api\/face\/verify$/, FACE_SWITCH, FACE_FRAME],
  },
  {
    code: "daftar-wajah",
    menu: "/daftar",
    pages: ["/daftar"],
    read: [
      /^\/api\/crews(\/licenses)?$/,
      COMPANIES,
      ...FACE_CAMERAS,
      /^\/api\/face\/cameras\/[^/]+\/capture$/,
    ],
    write: [/^\/api\/crews(\/|$)/, /^\/api\/face\/drafts$/, FACE_SWITCH, FACE_FRAME],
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
    read: [/^\/api\/documents(\/pulled-at|\/[^/]+\/history)?$/, COMPANIES, VEHICLES],
    write: [],
    actions: {
      buat_manual: [/^\/api\/documents$/], // the gate's "Buat dokumen manual" too
      ubah: [/^\/api\/documents\/[^/]+\/edit$/],
      batal: [/^\/api\/documents\/[^/]+\/cancel$/],
    },
  },
  {
    code: "petugas",
    menu: "/petugas",
    pages: ["/petugas"],
    read: [/^\/api\/staff$/, /^\/api\/roles$/], // the roles list: the form's role choices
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
    // a tag held up to a reader, then given to a vehicle (the desk antenna never reaches a lane)
    code: "tag-rfid",
    menu: "/tag-rfid",
    pages: ["/tag-rfid"],
    read: [RFID_LIVE, RFID_READERS, VEHICLES],
    write: [/^\/api\/vehicles\/[^/]+\/tag$/],
  },
  {
    code: "reader-rfid",
    menu: "/developer/reader-rfid",
    pages: ["/developer/reader-rfid"],
    read: [RFID_READERS, RFID_LIVE],
    write: [/^\/api\/rfid-readers(\/[^/]+)?$/, /^\/api\/rfid\/readers\/[^/]+\/sim$/],
    developerOnly: true,
  },
  {
    code: "kamera-anpr",
    menu: "/developer/kamera-anpr",
    pages: ["/developer/kamera-anpr"],
    // the live view and the edge's status; a password goes through the web app, which audits it
    read: [/^\/api\/anpr-cameras$/, /^\/api\/anpr\/cameras$/, /^\/api\/anpr\/preview\.mjpg$/],
    write: [/^\/api\/anpr-cameras(\/[^/]+(\/password)?)?$/],
    developerOnly: true,
  },
  {
    code: "setelan-gate",
    menu: "/developer/setelan-gate",
    pages: ["/developer/setelan-gate"],
    // the gate switches and the pages switched off (Halaman)
    read: [/^\/api\/(gate|page)-settings$/],
    write: [/^\/api\/(gate|page)-settings$/],
    developerOnly: true,
  },
  {
    code: "aktivasi-pc",
    menu: "/developer/aktivasi-pc",
    pages: ["/developer/aktivasi-pc"],
    read: [/^\/api\/pc\/status$/],
    write: [/^\/api\/pc\/aktivasi$/],
    developerOnly: true,
  },
];

/** What a Developer may switch off (Setelan Gate, Halaman): not Developer-only, SWITCHED, or uji-wajah ("/" stays open). */
export const SWITCHABLE: readonly string[] = FEATURES.filter(
  (f) => !f.developerOnly && SWITCHED[f.code] === undefined && f.code !== "uji-wajah",
).map((f) => f.code);
