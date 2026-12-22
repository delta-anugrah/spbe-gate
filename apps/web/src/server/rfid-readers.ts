import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import {
  ELECTRON_LIMITS,
  repeatedAntennas,
  type RfidReader,
  type RfidReaderIn,
  type RfidSetup,
} from "../lib/rfid";
import { nextCode } from "./codes";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { audit } from "./roles";
import { safeText } from "./text";

// rfid_readers and rfid_antennas (edge migration 0010); the edge reconnects what changed within ~5 s
const NAME_MIN = 3;
const NAME_MAX = 60;
const ANTENNAS = { min: 1, max: 16 };
const RSSI = { min: -100, max: 0 };
const PORT_MAX = 65535;
const HOST = /^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/; // an IP address or a host name

const antennaIn = z.object({
  antenna: z.number().int().min(ANTENNAS.min).max(ANTENNAS.max),
  lane_id: z.uuid().nullable(),
  min_rssi: z.number().min(RSSI.min).max(RSSI.max),
});

const L = ELECTRON_LIMITS;
const channel = z.number().int().min(0).max(L.channelMax);

export const readerIn = z
  .object({
    name: safeText(z.string().trim().min(NAME_MIN).max(NAME_MAX)),
    driver: z.enum(["uhf_tcp", "electron_tcp", "sim"]),
    host: z.string().trim().regex(HOST),
    port: z.number().int().min(1).max(PORT_MAX),
    enabled: z.boolean(),
    // stored for every reader, applied by an Electron one only (migration 0035's CHECKs)
    power_dbm: z.number().int().min(0).max(L.powerMax),
    beep: z.boolean(),
    freq_min_ch: channel,
    freq_max_ch: channel,
    scan_time: z.number().int().min(L.scanMin).max(L.scanMax),
    strength_window_s: z.number().min(L.windowMin).max(L.windowMax),
    antennas: z
      .array(antennaIn)
      .min(1)
      .max(ANTENNAS.max)
      .refine((list) => repeatedAntennas(list).length === 0, "an antenna is set twice"),
  })
  .refine((r) => r.freq_min_ch <= r.freq_max_ch, {
    message: "the lowest frequency is above the highest",
    path: ["freq_min_ch"],
  });

const SETTINGS = "power_dbm, beep, freq_min_ch, freq_max_ch, scan_time, strength_window_s";
const settingsOf = (r: RfidReaderIn) => [
  r.power_dbm,
  r.beep,
  r.freq_min_ch,
  r.freq_max_ch,
  r.scan_time,
  r.strength_window_s,
];

const LIST = `
  SELECT r.id, r.code, r.name, r.driver, r.host, r.port, r.enabled,
    r.power_dbm, r.beep, r.freq_min_ch, r.freq_max_ch, r.scan_time, r.strength_window_s,
    COALESCE((SELECT json_agg(json_build_object('antenna', a.antenna, 'lane_id', a.lane_id,
                'lane_code', l.code, 'min_rssi', a.min_rssi) ORDER BY a.antenna)
              FROM rfid_antennas a LEFT JOIN lanes l ON l.id = a.lane_id
              WHERE a.reader_id = r.id), '[]') AS antennas
  FROM rfid_readers r
  WHERE r.deleted_at IS NULL AND ($1::uuid IS NULL OR r.id = $1)
  ORDER BY r.code`;
const LANES = "SELECT id, code FROM lanes WHERE deleted_at IS NULL ORDER BY code";

/** The readers in use, each with its antennas, and the lanes an antenna may serve. */
export async function rfidSetup(q: Queryable): Promise<RfidSetup> {
  const readers = (await q.query<RfidReader>(LIST, [null])).rows;
  const lanes = (await q.query<{ id: string; code: string }>(LANES)).rows;
  return { readers, lanes };
}

async function one(q: Queryable, id: string): Promise<RfidReader> {
  const [reader] = (await q.query<RfidReader>(LIST, [id])).rows;
  if (reader === undefined) throw new Problem(HTTP.NOT_FOUND, "RFID_READER_NOT_FOUND");
  return reader;
}

/** The antennas as given, after checking each lane is one in use (422 UNKNOWN_LANE). */
async function saveAntennas(tx: PoolClient, readerId: string, input: RfidReaderIn): Promise<void> {
  const lanes = [...new Set(input.antennas.flatMap((a) => (a.lane_id ? [a.lane_id] : [])))];
  const known =
    "SELECT count(*)::int AS n FROM lanes WHERE id = ANY($1::uuid[]) AND deleted_at IS NULL";
  if ((await tx.query<{ n: number }>(known, [lanes])).rows[0]?.n !== lanes.length)
    throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_LANE");
  await tx.query("DELETE FROM rfid_antennas WHERE reader_id = $1", [readerId]);
  const insert = `INSERT INTO rfid_antennas (reader_id, antenna, lane_id, min_rssi)
    VALUES ($1, $2, $3, $4)`;
  for (const a of input.antennas)
    await tx.query(insert, [readerId, a.antenna, a.lane_id, a.min_rssi]);
}

const detail = (code: string, input: RfidReaderIn) => ({ code, ...input });

/** A new reader, its code the next RFID-NNN; the edge connects it when enabled. */
export async function createReader(
  pool: Pool,
  by: string,
  input: RfidReaderIn,
): Promise<RfidReader> {
  const id = await inTx(pool, async (tx) => {
    const code = await nextCode(tx, "rfid_readers", "RFID");
    const readerId = newId();
    const sql = `INSERT INTO rfid_readers
        (id, code, name, driver, host, port, enabled, updated_by, ${SETTINGS})
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)`;
    const { name, driver, host, port, enabled } = input;
    const row = [readerId, code, name, driver, host, port, enabled, by, ...settingsOf(input)];
    await tx.query(sql, row);
    await saveAntennas(tx, readerId, input);
    await audit(tx, by, "RFID_READER_SAVED", detail(code, input));
    return readerId;
  });
  return one(pool, id);
}

/** The reader as given, its antennas replaced; the edge reconnects it when its address changed. */
export async function updateReader(
  pool: Pool,
  by: string,
  id: string,
  input: RfidReaderIn,
): Promise<RfidReader> {
  await inTx(pool, async (tx) => {
    const sql = `UPDATE rfid_readers SET name = $2, driver = $3, host = $4, port = $5, enabled = $6,
        updated_at = now(), updated_by = $7, power_dbm = $8, beep = $9, freq_min_ch = $10,
        freq_max_ch = $11, scan_time = $12, strength_window_s = $13
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const { name, driver, host, port, enabled } = input;
    const values = [id, name, driver, host, port, enabled, by, ...settingsOf(input)];
    const [row] = (await tx.query<{ code: string }>(sql, values)).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "RFID_READER_NOT_FOUND");
    await saveAntennas(tx, id, input);
    await audit(tx, by, "RFID_READER_SAVED", detail(row.code, input));
  });
  return one(pool, id);
}

/** Soft delete: the edge stops the reader, its code stays taken. */
export async function deleteReader(pool: Pool, by: string, id: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `UPDATE rfid_readers SET deleted_at = now(), updated_at = now(), updated_by = $2
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const [row] = (await tx.query<{ code: string }>(sql, [id, by])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "RFID_READER_NOT_FOUND");
    await audit(tx, by, "RFID_READER_DELETED", { code: row.code });
  });
}
