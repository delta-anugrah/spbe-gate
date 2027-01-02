/** Typed calls to /api: the data routes are this app's (src/app/api), the rest go on to the edge processing service. */

import type { Facing } from "./browser-camera";
import { API, call, LOGIN, send } from "./call";
import type { Company, CompanyDetail } from "./companies";
import type {
  Document,
  DocumentChanges,
  DocumentEdit,
  DocumentInput,
  DocumentType,
} from "./documents";
import type { Level } from "./features";
import type { Health } from "./health";
import type { Logbook, LogOrder, LogStep } from "./logbook";
import type { PcContext } from "./pc";
import type { TagSide } from "./rfid";
import type { FaceHint, LaneHints } from "./lane-hints";
import type { LanePlate } from "./lane-retry";
import type { LaneSop } from "./sop";
import type { LaneVoice } from "./voice-player";

export { ApiError } from "./call";
export type { Company, CompanyDetail };
export type { Document, DocumentChanges, DocumentEdit, DocumentInput, DocumentType };

export type Role = "AMT" | "DRIVER";

/** "Tarik data"'s answer: the documents' round finished, and the masters' last outcome (null or absent: unknown). */
export type Pulled = { done: boolean; master?: "ok" | "unsupported" | "failed" | null };

export type StaffRole = string; // a roles.code: DEVELOPER, GATE_KEEPER or one made on Peran

export type Staff = { id: string; code: string; name: string; role: StaffRole };

/** A staff as the Petugas list shows it, with its role's name. */
export type StaffListed = Staff & { roleName: string };

/** A row of the Petugas list. */
export type StaffEntry = StaffListed & { created_at: string };

/** The signed-in staff with its role's name and grants (feature code to level), the features switched off, and this PC's switches and site. */
export type Me = StaffListed &
  PcContext & {
    grants: Record<string, Level>;
    actions: Record<string, string[]>; // feature code to the actions held in it
    disabled: string[];
  };

export type RoleInfo = {
  code: string;
  name: string;
  builtIn: boolean;
  codePrefix: string; // the staff codes' prefix: ADM gives ADM-001
};

export type RoleRow = RoleInfo & { staffCount: number }; // accounts holding it, switched-off ones too

/** The Hak Akses table: every feature and role (locked: never changed here) and each role's grants. */
export type Matrix = {
  features: { code: string; locked: boolean; actions: string[] }[];
  roles: { code: string; name: string; locked: boolean }[];
  grants: Record<string, Record<string, Level>>;
  actions: Record<string, Record<string, string[]>>; // role to feature to the actions held
};

export type GrantChange = { role: string; feature: string; level: Level | null };
export type ActionChange = { role: string; feature: string; action: string; on: boolean };

export type Crew = {
  id: string;
  code: string;
  name: string;
  role: Role;
  company_code: string;
  company_name: string;
  consent: boolean;
  templates: number;
  created_at: string; // UTC ISO-8601: when it was registered; a row from the cloud, when it first reached this PC
};

export type CrewLicense = {
  id: string; // the crew
  license_no: string | null; // the SIM
  license_valid_until: string | null; // YYYY-MM-DD, its last valid day (WIB)
};

export type VerifyResult = FaceHint & {
  reason: string;
  crew: Crew | null;
  score: number;
  live_score: number;
  frames_used: number;
};

// on false: switched off (closed), or for the tablet's own camera not sent from this device; facing: that camera's side
export type FaceCamera = { lane: string; on: boolean; tablet: boolean; facing?: Facing };

export type FaceDraft = { token: string; templates: number }; // a face taken before its crew is saved

export type VehicleType = "SKID_TANK" | "AGENT_TRUCK" | "OWNER"; // OWNER: Truk BPT, the site's own (no document at the gate)

export type Vehicle = {
  id: string;
  plate: string; // as the ANPR reads it, e.g. "B 9123 KXA"
  plate_key: string;
  type: VehicleType;
  company_code: string;
  company_name: string;
  status: "ACTIVE" | "BLOCKED"; // BLOCKED: held at the gate
  kir_valid_until: string | null; // YYYY-MM-DD, the KIR's last valid day (WIB)
  created_at: string;
  capacity: number | null; // kg (skid tank) or cylinders (agent truck)
  // RFID tags, the ACTIVE ones (at most MAX_TAGS) first; side null: an older tag, not set yet
  tags: { epc: string; status: string; side: TagSide | null }[];
};

export type VehicleDetails = Pick<Vehicle, "status" | "kir_valid_until" | "capacity">;

export type LaneState =
  | "IDLE"
  | "IDENTIFYING"
  | "DOC_CHECK"
  | "FACE_CHECK"
  | "CHECKLIST"
  | "OPENING"
  | "PASSING"
  | "HOLD"
  | "REJECTED"
  | "VISIT_CHECK" // lane OUT: looking for the vehicle's visit inside
  | "EXIT_CHECK"; // lane OUT: waiting for the amount (cylinders / kg)

export type LaneInfo = { id: string; direction: string; purpose: string; face_required: boolean };

export type Lane = LaneVoice & {
  lane: string;
  direction: "IN" | "OUT";
  state: LaneState;
  since: string | null;
  attempt_id: string | null;
  flow: "RECEIVING" | "DISPATCH" | null;
  vehicle: { id: string; plate: string; type: string } | null;
  rfid_epc: string | null;
  plate: string | null; // read by the ANPR or typed
  document: { type: string; number: string; qty: number; uom: string } | null;
  // a typed number that failed the check (code DOC_*): shown only, never the visit's document
  typed_document?: { type: string; number: string; code: string } | null;
  crew: { code: string; name: string } | null;
  face: ({ reason: string; score: number; live: number } & FaceHint) | null;
  hold: string | null;
  can_allow: boolean;
  flags: string[];
  barrier: "open" | "closed" | "fault" | "unknown"; // fault: its relay did not answer the last command; unknown: not moved since the PC started
  visit_id: string | null; // lane OUT: the visit found for the vehicle
  loop_sensor: boolean; // an IO module's loop ends the pass; without it the tablet's Selesai does
} & LaneSop & // the optional checks this pass runs (a step left out is not shown) and the SOP checklist
  LaneHints & // the camera retries the edge takes now, and an idle lane's notices
  LanePlate; // the plate camera's read: Claude reading, and who read the plate

export type QcSample = { weight_kg: number; leak_ok: boolean };

export type Reading = {
  phase: "START" | "END";
  level_pct: number;
  pressure_kgcm2: number;
  temp_c: number;
};

export type Visit = {
  id: string;
  flow: "RECEIVING" | "DISPATCH";
  state: "IN_SITE" | "COMPLETED" | "CANCELLED";
  plate: string;
  vehicle_type: string;
  company: string;
  document: string | null; // number
  document_qty: number | null;
  uom: "KG" | "CYL" | null;
  crew: string | null;
  gate_in_at: string; // UTC ISO-8601
  gate_out_at: string | null;
  flags: string[];
  unloading: (Reading & { ts: string })[];
  qc: { samples: QcSample[]; agent_rep_name: string; at: string } | null;
  transaction: {
    kind: "GR" | "GI";
    qty: number;
    uom: string;
    qty_document: number | null;
    variance: number | null;
  } | null;
};

export type AnprSource = { id: string; label: string; video: boolean }; // video: can play/pause

export type PlateCapture = {
  plate: string;
  key: string;
  conf: number;
  raw_text: string;
  at: string; // UTC ISO-8601: when this plate was first read
  vehicle: { plate: string; type: string; company: string } | null;
};

// a lane action with no body: the lane as it stands after it
const LOGIN_TIMEOUT_MS = 20_000; // the browser alone waits minutes on a dead WiFi; a weak one took up to 6.6 s to answer
const laneUrl = (id: string, action: string) => `/lanes/${encodeURIComponent(id)}/${action}`;
const lanePost = (id: string, action: string) =>
  call<Lane>(laneUrl(id, action), { method: "POST" });

export const edge = {
  login: (code: string, pin: string) =>
    call<Staff>(LOGIN, {
      ...send("POST", { code, pin }),
      signal: AbortSignal.timeout(LOGIN_TIMEOUT_MS),
    }),
  logout: () => call<void>("/auth/logout", { method: "POST" }),
  me: () => call<Me>("/auth/me"),
  changeOwnPin: (current: string, pin: string) =>
    call<void>("/auth/pin", send("PUT", { current, pin })),
  staff: () => call<StaffEntry[]>("/staff"),
  createStaff: (body: { name: string; role: StaffRole; pin: string; code?: string }) =>
    call<Staff>("/staff", send("POST", body)),
  setStaffPin: (id: string, pin: string) => call<void>(`/staff/${id}/pin`, send("PUT", { pin })),
  deactivateStaff: (id: string) => call<void>(`/staff/${id}`, { method: "DELETE" }),
  changeStaffRole: (id: string, role: StaffRole) =>
    call<Staff>(`/staff/${id}/role`, send("PUT", { role })),
  roles: () => call<RoleRow[]>("/roles"),
  createRole: (body: { name: string; codePrefix: string; copyFrom?: string }) =>
    call<RoleInfo>("/roles", send("POST", body)),
  renameRole: (code: string, name: string) =>
    call<RoleInfo>(`/roles/${encodeURIComponent(code)}`, send("PATCH", { name })),
  deleteRole: (code: string) =>
    call<void>(`/roles/${encodeURIComponent(code)}`, { method: "DELETE" }),
  matrix: () => call<Matrix>("/permissions"),
  saveMatrix: (changes: GrantChange[], actions: ActionChange[] = []) =>
    call<Matrix>("/permissions", send("PUT", { changes, actions })),
  crews: () => call<Crew[]>("/crews"),
  crewLicenses: () => call<CrewLicense[]>("/crews/licenses"),
  setCrewLicense: (id: string, body: Omit<CrewLicense, "id">) =>
    call<CrewLicense>(`/crews/${id}/license`, send("PUT", body)),
  companies: () => call<Company[]>("/companies"),
  createCompany: (body: { name: string; kind: Company["kind"] }) =>
    call<Company>("/companies", send("POST", body)),
  renameCompany: (id: string, name: string) =>
    call<Company>(`/companies/${id}`, send("PATCH", { name })),
  company: (id: string) => call<CompanyDetail>(`/companies/${id}`),
  deleteCompany: (id: string) => call<void>(`/companies/${id}`, { method: "DELETE" }),
  faceCameras: () => call<FaceCamera[]>("/face/cameras"),
  setFaceCamera: (lane: string, on: boolean) =>
    call<FaceCamera>(`/face/cameras/${encodeURIComponent(lane)}`, send("PUT", { on })),
  createCrew: (body: {
    name: string;
    role: Role;
    company_code: string;
    consent: boolean;
    face_token?: string;
  }) => call<Crew>("/crews", send("POST", body)),
  captureFace: (lane: string, consent: boolean) =>
    call<FaceDraft>(`/face/drafts?lane=${encodeURIComponent(lane)}`, send("POST", { consent })),
  setConsent: (id: string, consent: boolean) =>
    call<Crew>(`/crews/${id}/consent`, send("PUT", { consent })),
  enroll: (id: string, lane: string) =>
    call<{ templates: number }>(`/crews/${id}/enroll?lane=${encodeURIComponent(lane)}`, {
      method: "POST",
    }),
  deleteFace: (id: string) => call<void>(`/crews/${id}/face`, { method: "DELETE" }),
  deleteCrew: (id: string) => call<void>(`/crews/${id}`, { method: "DELETE" }),
  verify: (lane: string) => call<VerifyResult>("/face/verify", send("POST", { lane })),
  health: () => call<Health>("/health"),
  vehicles: () => call<Vehicle[]>("/vehicles"),
  createVehicle: (body: Pick<Vehicle, "plate" | "type" | "company_code" | "capacity">) =>
    call<Vehicle>("/vehicles", send("POST", body)),
  // with a side: Pasang tag on that side of the truck; without: Tag hilang of that tag, by epc
  vehicleTag: (id: string, epc: string, side?: TagSide) =>
    call<Vehicle>(`/vehicles/${id}/tag`, send(side ? "PUT" : "DELETE", { epc, side })),
  setVehicleDetails: (id: string, body: VehicleDetails) =>
    call<Vehicle>(`/vehicles/${id}`, send("PATCH", body)),
  deleteVehicle: (id: string) => call<void>(`/vehicles/${id}`, { method: "DELETE" }),
  documents: () => call<Document[]>("/documents"),
  createDocument: (body: DocumentInput) => call<Document>("/documents", send("POST", body)),
  cancelDocument: (id: string, reason: string) =>
    call<Document>(`/documents/${id}/cancel`, send("POST", { reason })),
  editDocument: (id: string, body: DocumentChanges) =>
    call<Document>(`/documents/${id}`, send("PATCH", body)),
  documentHistory: (id: string) => call<DocumentEdit[]>(`/documents/${id}/history`),
  documentsPulledAt: () => call<{ at: string | null }>("/documents/pulled-at"), // HH:MM, the site's time
  pullData: () => call<Pulled>("/documents/pull", { method: "POST" }), // the sidebar's "Tarik data"
  laneDocument: (id: string, type: "SPA" | "LO", number: string) =>
    call<Lane>(`/lanes/${encodeURIComponent(id)}/document`, send("POST", { type, number })),
  lanes: () => call<LaneInfo[]>("/lanes"),
  lane: (id: string) => call<Lane>(`/lanes/${encodeURIComponent(id)}`),
  laneArrive: (id: string) => lanePost(id, "arrive"),
  laneLeave: (id: string) => lanePost(id, "leave"),
  laneReset: (id: string) => lanePost(id, "reset"),
  laneRfid: (id: string, epc: string) => call<Lane>(laneUrl(id, "rfid"), send("POST", { epc })),
  lanePlate: (id: string, plate: string) =>
    call<Lane>(`/lanes/${encodeURIComponent(id)}/plate`, send("POST", { plate })),
  lanePlatePhoto: (id: string, photo: File) => {
    const form = new FormData();
    form.append("photo", photo);
    return call<Lane & { plate_read: { conf: number; raw_text: string } }>(
      `/lanes/${encodeURIComponent(id)}/plate-photo`,
      { method: "POST", body: form },
    );
  },
  laneChecklist: (
    id: string,
    body: { apd_ok: boolean; seal_ok?: boolean; qty_ok?: boolean; notes?: string },
  ) => call<Lane>(`/lanes/${encodeURIComponent(id)}/checklist`, send("POST", body)),
  laneApd: (id: string) => lanePost(id, "ppe"), // the APD box ticked: its clip at once
  laneOverride: (id: string, action: "allow" | "reject", reason: string) =>
    call<Lane>(`/lanes/${encodeURIComponent(id)}/override`, send("POST", { action, reason })),
  laneExitQty: (id: string, qty: number | null) =>
    call<Lane>(laneUrl(id, "exit-qty"), send("POST", qty === null ? {} : { qty })),
  laneRecheck: (id: string) => lanePost(id, "recheck"),
  visits: () => call<Visit[]>("/visits"), // the vehicles inside
  recordUnloading: (id: string, reading: Reading) =>
    call<Visit>(`/visits/${id}/unloading`, send("POST", reading)),
  recordQc: (
    id: string,
    body: { samples: QcSample[]; agent_rep_name: string; signature_png: string },
  ) => call<Visit>(`/visits/${id}/qc`, send("POST", body)),
  logbook: (day: string, order: LogOrder) => call<Logbook>(`/logbook?day=${day}&order=${order}`), // day YYYY-MM-DD, WIB
  logbookSteps: (attempt: string) => call<LogStep[]>(`/logbook/${attempt}`),
  anprSources: () => call<AnprSource[]>("/anpr/sources"),
  playback: (source: string) =>
    call<{ playing: boolean }>(`/anpr/playback?source=${encodeURIComponent(source)}`),
  setPlayback: (source: string, playing: boolean) =>
    call<{ playing: boolean }>("/anpr/playback", send("PUT", { source, playing })),
  plateCapture: (source: string) =>
    call<PlateCapture | null>(`/anpr/capture?source=${encodeURIComponent(source)}`),
};

// plain: nothing drawn over the camera, the crew's own view while their face is taken
export const facePreviewUrl = (lane: string, plain = false) =>
  `${API}/cameras/${encodeURIComponent(lane)}/face.mjpg${plain ? "?plain=true" : ""}`;
export const platePreviewUrl = (source: string) =>
  `${API}/anpr/preview.mjpg?source=${encodeURIComponent(source)}`;
// `at` in the URL: the picture is fetched again only when a different plate was read
export const plateCaptureUrl = (source: string, at: string) =>
  `${API}/anpr/capture.jpg?source=${encodeURIComponent(source)}&v=${encodeURIComponent(at)}`;
