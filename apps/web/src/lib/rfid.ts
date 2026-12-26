// The RFID readers set on the Reader RFID page (SPEC-EDGE §3.3) and what they read lately, from the edge.

import type { Vehicle } from "./api";
import { ApiError, call, send } from "./call";

export type RfidDriver = "uhf_tcp" | "electron_tcp" | "sim";

export type RfidAntenna = {
  antenna: number;
  lane_id: string | null; // null: a registration desk, its reads never reach a lane
  lane_code: string | null;
  min_rssi: number; // dBm
};

export type RfidReader = {
  id: string;
  code: string; // RFID-001, …
  name: string;
  driver: RfidDriver;
  host: string;
  port: number;
  enabled: boolean;
  antennas: RfidAntenna[];
} & ElectronSettings;

/** What only an Electron HW-VX6346KL reader applies (migration 0035); every reader stores them. */
export type ElectronSettings = {
  power_dbm: number; // 0..30
  beep: boolean;
  freq_min_ch: number; // 0..11, the MHz is 920.125 + 0.25 N
  freq_max_ch: number; // >= freq_min_ch; equal: one fixed frequency, else hopping
  scan_time: number; // 3..255, in 100 ms
  strength_window_s: number; // 0.5..10: the seconds of polls a read's strength % counts over
};

export const ELECTRON_DEFAULTS: ElectronSettings = {
  power_dbm: 30,
  beep: true, // the owner's pick (2026-12-22): the gate keeper hears a read
  freq_min_ch: 0,
  freq_max_ch: 11,
  scan_time: 3,
  strength_window_s: 2,
};

// the edge's rules too (server/rfid-readers.ts)
export const ELECTRON_LIMITS = {
  powerMax: 30,
  channelMax: 11,
  scanMin: 3,
  scanMax: 255,
  windowMin: 0.5,
  windowMax: 10,
};

const FREQ_BASE_MHZ = 920.125;
const FREQ_STEP_MHZ = 0.25;

/** A frequency channel's MHz: 0 is 920.125, 11 is 922.875. */
export const channelMhz = (ch: number): number => FREQ_BASE_MHZ + ch * FREQ_STEP_MHZ;

export type RfidReaderIn = Pick<RfidReader, "name" | "driver" | "host" | "port" | "enabled"> &
  ElectronSettings & { antennas: Omit<RfidAntenna, "lane_code">[] };

export type RfidSetup = { readers: RfidReader[]; lanes: { id: string; code: string }[] };

export type SeenTag = {
  epc: string;
  antenna: number;
  strength: number; // 0..100: % of the reader's recent polls that saw the tag (GRIT: from its RSSI)
  rssi: number | null; // dBm; null: the reader sends none (Electron)
  count: number;
  first: string; // ISO UTC
  last: string;
};

/** A running reader, as the edge sees it: connected or why not, and its tags of the last 30 s. */
export type ReaderLive = {
  code: string;
  connected: boolean;
  error: string | null; // a fault code (lib/device-fault.ts), never the exception text
  reads: SeenTag[];
  firmware: string | null; // what the reader reports; null: unknown or not an Electron
  power_dbm: number | null;
};

/** An Electron reader's network as it reports it. */
export type ReaderNetwork = {
  ip: string;
  netmask: string;
  gateway: string;
  port: number;
  dhcp: boolean;
  mac: string;
};

export type ReaderNetworkIn = Pick<ReaderNetwork, "ip" | "netmask" | "gateway" | "port">;

// one local tag sent to the cloud by the one-time upload: baru, sudah, or the error code it was refused with
export type TagUpload = { epc: string; plate: string; outcome: string };

export const rfid = {
  setup: () => call<RfidSetup>("/rfid-readers"),
  uploadTags: () => call<TagUpload[]>("/rfid-tags/cloud", { method: "POST" }),
  create: (reader: RfidReaderIn) => call<RfidReader>("/rfid-readers", send("POST", reader)),
  update: (id: string, reader: RfidReaderIn) =>
    call<RfidReader>(`/rfid-readers/${id}`, send("PUT", reader)),
  remove: (id: string) => call<void>(`/rfid-readers/${id}`, { method: "DELETE" }),
  live: () => call<ReaderLive[]>("/rfid/readers"),
  simTag: (code: string, epc: string, antenna: number) =>
    call<void>(`/rfid/readers/${encodeURIComponent(code)}/sim`, send("POST", { epc, antenna })),
  // an Electron reader's own actions (edge); relays are not stored: a reader reboot releases them
  relay: (code: string, relay1: boolean, relay2: boolean) =>
    call<void>(`/rfid/readers/${encodeURIComponent(code)}/relay`, send("POST", { relay1, relay2 })),
  beep: (code: string) =>
    call<void>(`/rfid/readers/${encodeURIComponent(code)}/beep`, send("POST", { times: 1 })),
  network: (code: string) =>
    call<ReaderNetwork>(`/rfid/readers/${encodeURIComponent(code)}/network`),
  setNetwork: (code: string, net: ReaderNetworkIn) =>
    call<void>(`/rfid/readers/${encodeURIComponent(code)}/network`, send("POST", net)),
};

/** Why an Electron reader action failed, in a word the page has a text for; null: any other failure. */
export function readerActionFailure(e: unknown): "notFound" | "notElectron" | "offline" | null {
  if (!(e instanceof ApiError)) return null;
  const by: Record<number, "notFound" | "notElectron" | "offline"> = {
    404: "notFound",
    409: "notElectron",
    503: "offline",
  };
  return by[e.status] ?? null;
}

/** A read's strength band: below 40 % Lemah, 40..79 Sedang, 80 and up Kuat. */
export const STRENGTH = { medium: 40, strong: 80 } as const;
export type StrengthLevel = "weak" | "medium" | "strong";

export const strengthLevel = (pct: number): StrengthLevel =>
  pct >= STRENGTH.strong ? "strong" : pct >= STRENGTH.medium ? "medium" : "weak";

/** A read's RSSI as shown beside its strength; null when the reader sends none. */
export const rssiText = (rssi: number | null): string | null =>
  rssi === null ? null : `${rssi} dBm`;

const MS_PER_S = 1000;
// the edge's rules too (server/rfid-readers.ts): the form saves nothing they would refuse
const LIMITS = { nameMin: 3, portMax: 65535, antennaMax: 16, rssiMin: -100 };

/** The Reader RFID form as typed: numbers stay text until saved; lane "" is the registration desk. */
export type ReaderForm = Pick<RfidReader, "name" | "driver" | "host" | "enabled" | "beep"> & {
  port: string;
  antennas: { antenna: string; lane_id: string; min_rssi: string }[];
  power_dbm: string;
  freq_min_ch: string;
  freq_max_ch: string;
  scan_s: string; // seconds, one decimal: scan_time / 10
  strength_window_s: string;
};

const whole = (text: string, min: number, max: number): number | null => {
  const n = Number(text);
  return text.trim() !== "" && Number.isInteger(n) && n >= min && n <= max ? n : null;
};

function antennasIn(rows: ReaderForm["antennas"]): RfidReaderIn["antennas"] | null {
  const out = [];
  for (const row of rows) {
    const antenna = whole(row.antenna, 1, LIMITS.antennaMax);
    const rssi = Number(row.min_rssi);
    if (antenna === null || row.min_rssi.trim() === "" || rssi < LIMITS.rssiMin || rssi > 0)
      return null;
    out.push({ antenna, lane_id: row.lane_id || null, min_rssi: rssi });
  }
  return repeatedAntennas(out).length === 0 ? out : null;
}

const SCAN_PER_S = 10;
const L = ELECTRON_LIMITS;
const ONE_DECIMAL = /^\d+(?:\.\d)?$/;

/** Seconds with at most one decimal as whole tenths (scan_time), or null. */
const tenthsOf = (text: string): number | null =>
  ONE_DECIMAL.test(text.trim())
    ? whole(String(Math.round(Number(text) * SCAN_PER_S)), L.scanMin, L.scanMax)
    : null;

/** A decimal in [min, max], or null. */
const between = (text: string, min: number, max: number): number | null => {
  const n = Number(text);
  return text.trim() !== "" && n >= min && n <= max ? n : null;
};

/** The Electron settings as typed, or null while one is out of range (min channel above max too). */
export function electronIn(form: ReaderForm): ElectronSettings | null {
  const power_dbm = whole(form.power_dbm, 0, L.powerMax);
  const freq_min_ch = whole(form.freq_min_ch, 0, L.channelMax);
  const freq_max_ch = whole(form.freq_max_ch, 0, L.channelMax);
  const scan_time = tenthsOf(form.scan_s);
  const win = between(form.strength_window_s, L.windowMin, L.windowMax);
  if (power_dbm === null || freq_min_ch === null || freq_max_ch === null) return null;
  if (freq_min_ch > freq_max_ch || scan_time === null || win === null) return null;
  return {
    power_dbm,
    beep: form.beep,
    freq_min_ch,
    freq_max_ch,
    scan_time,
    strength_window_s: win,
  };
}

/** What the form saves, or null while something in it would be refused. */
export function readerInput(form: ReaderForm): RfidReaderIn | null {
  const port = whole(form.port, 1, LIMITS.portMax);
  const antennas = antennasIn(form.antennas);
  const electron = electronIn(form);
  const name = form.name.trim();
  const host = form.host.trim();
  if (port === null || antennas === null || electron === null) return null;
  if (name.length < LIMITS.nameMin || !host) return null;
  return { name, driver: form.driver, host, port, enabled: form.enabled, ...electron, antennas };
}

/** A stored reader as the form edits it. */
export const formOfReader = (r: RfidReader): ReaderForm => ({
  ...r,
  port: String(r.port),
  antennas: r.antennas.map((a) => ({
    antenna: String(a.antenna),
    lane_id: a.lane_id ?? "",
    min_rssi: String(a.min_rssi),
  })),
  power_dbm: String(r.power_dbm),
  freq_min_ch: String(r.freq_min_ch),
  freq_max_ch: String(r.freq_max_ch),
  scan_s: String(r.scan_time / SCAN_PER_S),
  strength_window_s: String(r.strength_window_s),
});

/** A stored reader as it is saved again, at another address (Ubah jaringan). */
export const readerAt = (r: RfidReader, host: string, port: number): RfidReaderIn => ({
  name: r.name,
  driver: r.driver,
  enabled: r.enabled,
  power_dbm: r.power_dbm,
  beep: r.beep,
  freq_min_ch: r.freq_min_ch,
  freq_max_ch: r.freq_max_ch,
  scan_time: r.scan_time,
  strength_window_s: r.strength_window_s,
  host,
  port,
  antennas: r.antennas.map((a) => ({
    antenna: a.antenna,
    lane_id: a.lane_id,
    min_rssi: a.min_rssi,
  })),
});

const IPV4 = /^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/;

/** The Ubah jaringan form as typed. */
export type NetworkForm = { ip: string; netmask: string; gateway: string; port: string };

/** What Ubah jaringan sends, or null while an address or the port is not one. */
export function networkInput(form: NetworkForm): ReaderNetworkIn | null {
  const net = { ip: form.ip.trim(), netmask: form.netmask.trim(), gateway: form.gateway.trim() };
  const port = whole(form.port, 1, LIMITS.portMax);
  if (port === null || !Object.values(net).every((v) => IPV4.test(v))) return null;
  return { ...net, port };
}

/** The antenna numbers given more than once (a reader has each antenna once). */
export function repeatedAntennas(antennas: { antenna: number }[]): number[] {
  const seen = new Set<number>();
  const twice = new Set<number>();
  for (const { antenna } of antennas) (seen.has(antenna) ? twice : seen).add(antenna);
  return [...twice];
}

/** Whole seconds from `iso` to `now`, never below 0 (a clock a little ahead). */
export const secondsAgo = (iso: string, now: number): number =>
  Math.max(0, Math.floor((now - Date.parse(iso)) / MS_PER_S));

/** A vehicle opens the gate with any of at most this many ACTIVE tags (Abel 2026-12-22); the cloud refuses a third too. */
export const MAX_TAGS = 2;

/** The vehicle's ACTIVE tags, newest first. */
export const activeTags = (v: Vehicle): Vehicle["tags"] =>
  v.tags.filter((t) => t.status === "ACTIVE");

/** The side of the truck a tag is stuck on, named from the truck (never flips with the viewer): the driver's or the co-driver's (Abel 2026-12-22). */
export const TAG_SIDES = ["SOPIR", "KENEK"] as const;
export type TagSide = (typeof TAG_SIDES)[number];

/** The sides no ACTIVE tag of the vehicle holds yet; a tag with no side (older) takes none. */
export const freeSides = (v: Vehicle): TagSide[] =>
  TAG_SIDES.filter((s) => !activeTags(v).some((t) => t.side === s));

/** The side a new tag is stored on, never asked for (Abel 2026-12-25): the driver's, or the co-driver's for a second tag, since the PC and the cloud keep one tag a side. */
export const nextSide = (v: Vehicle): TagSide => freeSides(v)[0] ?? "SOPIR";

/** The vehicle whose active tag this is, if any. */
export const ownerOf = (vehicles: Vehicle[], epc: string): Vehicle | undefined =>
  vehicles.find((v) => v.tags.some((t) => t.epc === epc && t.status === "ACTIVE"));

/** The plate a read tag belongs to, and whether that vehicle is held at the gate; null: not registered. */
export function tagPlate(
  vehicles: Vehicle[],
  epc: string,
): { plate: string; blocked: boolean } | null {
  const owner = ownerOf(vehicles, epc);
  return owner ? { plate: owner.plate, blocked: owner.status === "BLOCKED" } : null;
}
