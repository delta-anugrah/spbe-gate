// Features a role can hold: VIEW = pages + reads, EDIT = also writes (spec 5.2); codes copied in migration 0005.
export type Level = "VIEW" | "EDIT";

export type Feature = {
  code: string;
  menu: string | null; // the sidebar's link; several features may share one page, each its own tab there
  pages: string[];
  read: RegExp[];
  write: RegExp[];
  // writes a role holds one by one (role_actions), each on top of VIEW or EDIT; EDIT alone gives none of them
  actions?: Record<string, RegExp[]>;
  // POSTs that VIEW covers: they only fetch fresh data (the agent's "Tarik sekarang"), never change what the staff made
  refresh?: RegExp[];
  developerOnly?: true; // never given to another role, whatever role_permissions holds
  // requests this feature never covers though a write rule or an action matches: one method of a path left to another feature, or to the Developer (covered by none)
  except?: { method: string; path: RegExp }[];
};

/** Features off while their gate switch is off (Setelan Gate), for every role, the Developer too; no row of their own. */
export const SWITCHED: Readonly<
  Record<string, "doc_check" | "exit_check" | "live_gate" | "tablet_register">
> = {
  dokumen: "doc_check",
  proses: "exit_check",
  "gate-langsung": "live_gate", // the gate without simulation: once the gate's devices are installed
  "daftar-baru": "tablet_register", // the cloud's switch (Daftar dari tablet), stored by the master pull
};

/** The other way round: pages closed to every role but a Developer while their gate switch is on. The demo gate works the same lanes as the real one, so a tag picked there would open the real barrier. */
export const REPLACED: Readonly<Record<string, "live_gate">> = { gate: "live_gate" };

export const ALWAYS_PAGES: readonly string[] = ["/", "/akun", "/belajar", "/belajar/latihan"];
// the shell polls /api/health on every page for its status lights
export const ALWAYS_API: readonly RegExp[] = [/^\/api\/auth\/(me|logout|pin)$/, /^\/api\/health$/];

const LANES = /^\/api\/lanes(\/|$)/;
const VEHICLES = /^\/api\/vehicles$/;
const COMPANIES = /^\/api\/companies$/;
const VEHICLE_TAG = /^\/api\/vehicles\/[^/]+\/tag$/; // PUT Pasang tag, DELETE Tag hilang
const RFID_READERS = /^\/api\/rfid-readers$/; // the readers set on the Reader RFID page
const RFID_LIVE = /^\/api\/rfid\/readers$/; // what they read lately (the edge)
// the cameras, a lane's preview and the face in it (drawn over the preview by the tablet)
const FACE_CAMERAS = [/^\/api\/face\/cameras$/, /^\/api\/cameras\/[^/]+\/face(\.mjpg)?$/];
const FACE_SWITCH = /^\/api\/face\/cameras\/[^/]+$/;
const FACE_FRAME = /^\/api\/cameras\/[^/]+\/frame$/; // the tablet's own camera sends its frames
const PERAN_AKSES = "/developer/peran-akses";
const PERANGKAT = "/developer/perangkat";
// a vehicle, tag or plate the device simulation makes up: the real gate never sends them, its devices do
const SIMULATED = /^\/api\/lanes\/[^/]+\/(?:arrive|rfid|plate|plate-photo)$/;
const RECEIPT = /^\/api\/receipts\/[^/]+$/; // the bon's preview (edge)
const GATE = {
  // the barriers and loops: Palang Darurat's portals, their hold, and whether a loop is wired
  read: [
    LANES,
    VEHICLES,
    ...FACE_CAMERAS,
    /^\/api\/sop\/facility$/,
    RECEIPT,
    /^\/api\/io\/(?:barriers|loops)$/,
  ],
  write: [
    LANES,
    FACE_SWITCH,
    FACE_FRAME,
    // SOP-OPS-002 steps, each under the signed-in staff: the facility, BAST, verification, GI
    /^\/api\/sop\/(facility|visits\/[^/]+\/(handover|verify|goods-issue))$/,
    /^\/api\/receipts\/[^/]+\/print$/,
  ],
  // Palang Darurat: a barrier raised or lowered by hand at any time, with a reason (edge refuses a lowering onto a vehicle)
  actions: { barrier_emergency: [/^\/api\/io\/barriers\/[^/]+\/emergency$/] },
};

export const FEATURES: readonly Feature[] = [
  { code: "gate", menu: "/gate", pages: ["/gate"], ...GATE },
  {
    code: "gate-langsung",
    menu: "/gate-langsung",
    pages: ["/gate-langsung"],
    ...GATE,
    except: [{ method: "POST", path: SIMULATED }],
  },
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
    read: [/^\/api\/logbook(\/[^/]+)?$/, /^\/api\/lanes\/[^/]+\/photo\/[^/]+\/(plate|face)\.jpg$/],
    write: [],
  },
  { code: "skid-tank", menu: "/skid-tank", pages: ["/skid-tank"], read: [], write: [] },
  { code: "truk-agen", menu: "/truk-agen", pages: ["/truk-agen"], read: [], write: [] },
  // AMT (/): tab Daftarkan Wajah and tab Cek Wajah; "/" is always open, each tab shows for its feature
  {
    code: "uji-wajah",
    menu: "/",
    pages: ["/"],
    read: FACE_CAMERAS,
    write: [/^\/api\/face\/verify$/, FACE_SWITCH, FACE_FRAME],
  },
  {
    code: "daftar-wajah",
    menu: "/",
    pages: ["/"],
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
    read: [COMPANIES, /^\/api\/companies\/[^/]+$/], // one company's detail: its vehicles and crews
    write: [/^\/api\/companies(\/[^/]+)?$/],
  },
  {
    code: "kendaraan",
    menu: "/kendaraan",
    pages: ["/kendaraan"],
    // the readers: the Pasang tag dialog shows what the desk reader reads
    read: [VEHICLES, COMPANIES, RFID_LIVE, RFID_READERS],
    write: [/^\/api\/vehicles(\/[^/]+)?$/], // not a vehicle's /tag: tag-rfid's
  },
  {
    code: "dokumen",
    menu: "/dokumen",
    pages: ["/dokumen"],
    read: [/^\/api\/documents(\/pulled-at|\/[^/]+\/history)?$/, COMPANIES, VEHICLES],
    write: [],
    refresh: [/^\/api\/documents\/pull$/],
    actions: {
      buat_manual: [/^\/api\/documents$/], // the gate's "Buat dokumen manual" too
      ubah: [/^\/api\/documents\/[^/]+$/],
      batal: [/^\/api\/documents\/[^/]+\/cancel$/],
    },
    except: [{ method: "DELETE", path: /^\/api\/documents\/[^/]+$/ }], // Hapus is the Developer's
  },
  {
    // Daftar Baru: agent, truck with its tag, driver with Face ID, SPA/LO in one flow; only while the cloud allows it
    code: "daftar-baru",
    menu: "/daftar-baru",
    pages: ["/daftar-baru"],
    read: [
      COMPANIES,
      VEHICLES,
      /^\/api\/crews(\/licenses)?$/,
      ...FACE_CAMERAS,
      /^\/api\/face\/cameras\/[^/]+\/capture$/,
      RFID_LIVE,
      RFID_READERS,
    ],
    // no documents here: the SPA/LO step needs dokumen's buat_manual, so doc_check off still closes them
    write: [
      COMPANIES,
      VEHICLES,
      VEHICLE_TAG, // PUT only: binds the tag in the Kendaraan step
      /^\/api\/crews$/,
      /^\/api\/face\/drafts$/,
      FACE_SWITCH,
      FACE_FRAME,
    ],
    except: [{ method: "DELETE", path: VEHICLE_TAG }], // Tag hilang stays tag-rfid's (Developer-only)
  },
  {
    // Kendaraan's tab Pasang Tag: every reader (IN, OUT, the desk) waits for one new tag, then a confirmation binds it to a vehicle with fewer than 2 active tags; a third is refused
    code: "daftar-rfid",
    menu: "/kendaraan",
    pages: ["/kendaraan"],
    read: [VEHICLES, RFID_LIVE, RFID_READERS],
    write: [VEHICLE_TAG], // PUT only: Tag hilang stays tag-rfid's (Developer-only)
    except: [{ method: "DELETE", path: VEHICLE_TAG }],
  },
  {
    code: "petugas",
    menu: "/petugas",
    pages: ["/petugas"],
    read: [/^\/api\/staff$/, /^\/api\/roles$/], // the roles list: the form's role choices
    write: [/^\/api\/staff$/], // a new account only: another's PIN, switch-off and role stay a Developer's (no feature covers them)
  },
  // Peran & Akses: tab Peran and tab Hak Akses
  {
    code: "hak-akses",
    menu: PERAN_AKSES,
    pages: [PERAN_AKSES],
    read: [/^\/api\/permissions$/],
    write: [/^\/api\/permissions$/],
    developerOnly: true,
  },
  {
    code: "peran",
    menu: PERAN_AKSES,
    pages: [PERAN_AKSES],
    read: [/^\/api\/roles(\/|$)/],
    write: [/^\/api\/roles(\/|$)/],
    developerOnly: true,
  },
  {
    // Kendaraan's tab Cek Tag: a tag held up to a reader, then registered on the cloud and given to a vehicle (the desk antenna never reaches a lane)
    code: "tag-rfid",
    menu: "/kendaraan",
    pages: ["/kendaraan"],
    read: [RFID_LIVE, RFID_READERS, VEHICLES],
    // a vehicle's tag (Pasang tag, Tag hilang) and the one-time upload of older tags
    write: [VEHICLE_TAG, /^\/api\/rfid-tags\/cloud$/],
    developerOnly: true, // the cloud keys a truck by its tag: only our team registers one
  },
  // Perangkat: tab Reader RFID, Kamera ANPR, Palang and Loop (palang's), Rekaman, Cek Kamera Plat and Wajah Gagal (kamera-anpr's), Riwayat Putus (reader-rfid's)
  {
    code: "reader-rfid",
    menu: PERANGKAT,
    pages: [PERANGKAT],
    // an Electron reader's network as it reports it, and its relays, beep and network change (edge)
    read: [
      RFID_READERS,
      RFID_LIVE,
      /^\/api\/rfid\/readers\/[^/]+\/network$/,
      /^\/api\/device-outages$/, // tab Riwayat Putus, every kind of device
    ],
    write: [
      /^\/api\/rfid-readers(\/[^/]+)?$/,
      /^\/api\/rfid\/readers\/[^/]+\/(?:sim|relay|beep|network)$/,
    ],
    developerOnly: true,
  },
  {
    code: "kamera-anpr",
    menu: PERANGKAT,
    pages: [PERANGKAT],
    // the live view and the edge's status; a password goes through the web app, which audits it
    read: [
      /^\/api\/anpr-cameras$/,
      /^\/api\/anpr\/cameras$/,
      /^\/api\/anpr\/preview\.mjpg$/,
      /^\/api\/anpr\/capture(\.jpg)?$/, // the plates the live view reads, to try the camera
      /^\/api\/anpr\/scan$/, // whether the live view is still detecting, plate or not
      /^\/api\/plate-checks(\/[^/]+\/\d+\.jpg)?$/, // tab Cek Kamera Plat, each try's picture: the camera's misreads, never shown to the gate keeper
      /^\/api\/recording$/, // tab Rekaman; never under /api/anpr/ (plat's): recordings show drivers' faces
      /^\/api\/face-failures(\/[^/]+)?$/, // tab Wajah Gagal; never under /api/face/ (AMT's): the pictures are the Developer's alone
    ],
    write: [/^\/api\/anpr-cameras(\/[^/]+(\/(password|recording|read-area))?)?$/],
    developerOnly: true,
  },
  {
    // tab Palang and tab Loop: each lane's barrier relays and loop, and one click of a raise or lower relay to try it (a lowering onto a vehicle is refused)
    code: "palang",
    menu: PERANGKAT,
    pages: [PERANGKAT],
    // and the ESP32 bridge: the tablet or a laptop reaches the relay board through the PC for a while
    read: [/^\/api\/io\/(?:barriers|loops)$/, /^\/api\/io\/esp32-(?:access|traffic)$/],
    write: [
      /^\/api\/io\/barriers\/[^/]+\/(?:open|close|relays)$/,
      /^\/api\/io\/esp32-access$/,
      /^\/api\/io\/esp32-traffic\/inbox$/, // what the ESP32 sends the PC, for a while
    ],
    developerOnly: true,
  },
  {
    code: "setelan-gate",
    menu: "/developer/setelan-gate",
    pages: ["/developer/setelan-gate"],
    // gate switches, pages switched off, barrier per vehicle type, where voice plays (tablet reads it from the lane)
    read: [/^\/api\/(gate|page)-settings$/, /^\/api\/(barrier-rules|audio-output)$/],
    write: [
      /^\/api\/(gate|page)-settings$/,
      /^\/api\/(barrier-rules|audio-output)$/,
      /^\/api\/speaker\/test$/, // "Tes suara" (edge)
    ],
    developerOnly: true,
  },
  {
    // Uji Gate: tab Demo (the simulated gate) and tab Gate Keluar Saja, lane OUT started by hand, to try the exit with a truck that never came in (Abel 2026-12-22)
    code: "gate-keluar-saja",
    menu: "/developer/uji-gate",
    pages: ["/developer/uji-gate"],
    ...GATE,
    developerOnly: true,
  },
  {
    code: "aktivasi-pc",
    menu: "/developer/aktivasi-pc",
    pages: ["/developer/aktivasi-pc"],
    // and its "Pembaruan aplikasi" card: the updater's status, and "Cek pembaruan" (edge)
    read: [/^\/api\/pc\/status$/, /^\/api\/updates$/],
    write: [/^\/api\/pc\/activation$/, /^\/api\/updates\/checks$/],
    developerOnly: true,
  },
];

/** What a Developer may switch off (Setelan Gate, Halaman): not Developer-only, SWITCHED, or uji-wajah ("/" stays open). */
export const SWITCHABLE: readonly string[] = FEATURES.filter(
  (f) => !f.developerOnly && SWITCHED[f.code] === undefined && f.code !== "uji-wajah",
).map((f) => f.code);
