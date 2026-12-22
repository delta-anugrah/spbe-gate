// The RFID readers set on the Reader RFID page (SPEC-EDGE §3.3) and what they read lately, from the edge.

import type { Vehicle } from "./api";
import { call, send } from "./call";

export type RfidDriver = "uhf_tcp" | "sim";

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
};

export type RfidReaderIn = Pick<RfidReader, "name" | "driver" | "host" | "port" | "enabled"> & {
  antennas: Omit<RfidAntenna, "lane_code">[];
};

export type RfidSetup = { readers: RfidReader[]; lanes: { id: string; code: string }[] };

export type SeenTag = {
  epc: string;
  antenna: number;
  rssi: number;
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
};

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
};

const MS_PER_S = 1000;
// the edge's rules too (server/rfid-readers.ts): the form saves nothing they would refuse
const LIMITS = { nameMin: 3, portMax: 65535, antennaMax: 16, rssiMin: -100 };

/** The Reader RFID form as typed: numbers stay text until saved; lane "" is the registration desk. */
export type ReaderForm = Pick<RfidReader, "name" | "driver" | "host" | "enabled"> & {
  port: string;
  antennas: { antenna: string; lane_id: string; min_rssi: string }[];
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

/** What the form saves, or null while something in it would be refused. */
export function readerInput(form: ReaderForm): RfidReaderIn | null {
  const port = whole(form.port, 1, LIMITS.portMax);
  const antennas = antennasIn(form.antennas);
  const name = form.name.trim();
  const host = form.host.trim();
  if (port === null || antennas === null || name.length < LIMITS.nameMin || !host) return null;
  return { name, driver: form.driver, host, port, enabled: form.enabled, antennas };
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

/** The side to preselect: the one free side, else none (the person picks). */
export const onlySide = (v: Vehicle): TagSide | "" => {
  const free = freeSides(v);
  return free.length === 1 ? (free[0] ?? "") : "";
};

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
