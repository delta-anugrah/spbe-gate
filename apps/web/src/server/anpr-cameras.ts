import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import {
  ANPR_BRANDS,
  ANPR_CHANNELS,
  type AnprCamera,
  type AnprCameraIn,
  type AnprSetup,
  type ReadArea,
  validArea,
} from "../lib/anpr-cameras";
import { nextCode } from "./codes";
import { processUrl } from "./config";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { audit } from "./roles";
import { safeText } from "./text";

// anpr_cameras (edge migration 0011); a password only passes through to the edge, which seals it (ADR 0004)
const NAME_MIN = 3;
const NAME_MAX = 60;
const USER_MAX = 64;
const PORT_MAX = 65535;
const HOST = /^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/; // an IP address or a host name
const LOGIN = /^[^\s:@/]+$/; // the RTSP address carries it before the "@"
const PASSWORD_MAX = 128;

export const cameraIn = z.object({
  name: safeText(z.string().trim().min(NAME_MIN).max(NAME_MAX)),
  lane_id: z.uuid(),
  host: z.string().trim().regex(HOST),
  port: z.number().int().min(1).max(PORT_MAX),
  username: z.string().trim().min(1).max(USER_MAX).regex(LOGIN),
  channel: z.literal(ANPR_CHANNELS),
  brand: z.enum(ANPR_BRANDS),
  enabled: z.boolean(),
});

const LIST = `
  SELECT c.id, c.code, c.name, c.lane_id, l.code AS lane_code, c.host, c.port, c.username,
    c.channel, c.brand, c.enabled, c.password_enc IS NOT NULL AS has_password, c.read_area
  FROM anpr_cameras c JOIN lanes l ON l.id = c.lane_id
  WHERE c.deleted_at IS NULL AND ($1::uuid IS NULL OR c.id = $1)
  ORDER BY c.code`;
const LANES = "SELECT id, code FROM lanes WHERE deleted_at IS NULL ORDER BY code";

/** The plate cameras in use, each with its lane, and the lanes one may watch. */
export async function anprSetup(q: Queryable): Promise<AnprSetup> {
  const cameras = (await q.query<AnprCamera>(LIST, [null])).rows;
  const lanes = (await q.query<{ id: string; code: string }>(LANES)).rows;
  return { cameras, lanes };
}

async function one(q: Queryable, id: string): Promise<AnprCamera> {
  const [camera] = (await q.query<AnprCamera>(LIST, [id])).rows;
  if (camera === undefined) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
  return camera;
}

/** 422 UNKNOWN_LANE for a lane not in use, 409 LANE_HAS_CAMERA when another camera watches it. */
async function checkLane(
  tx: PoolClient,
  input: AnprCameraIn,
  except: string | null,
): Promise<void> {
  const lane = "SELECT 1 FROM lanes WHERE id = $1 AND deleted_at IS NULL";
  if (!(await tx.query(lane, [input.lane_id])).rowCount)
    throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_LANE");
  const taken = `SELECT 1 FROM anpr_cameras WHERE lane_id = $1 AND deleted_at IS NULL
    AND ($2::uuid IS NULL OR id <> $2)`;
  if ((await tx.query(taken, [input.lane_id, except])).rowCount)
    throw new Problem(HTTP.CONFLICT, "LANE_HAS_CAMERA");
}

const fields = (i: AnprCameraIn) => [
  i.name,
  i.lane_id,
  i.host,
  i.port,
  i.username,
  i.channel,
  i.enabled,
  i.brand,
];

/** A new camera, its code the next ANPR-NNN; it reads once the edge has its password. */
export async function createCamera(
  pool: Pool,
  by: string,
  input: AnprCameraIn,
): Promise<AnprCamera> {
  const id = await inTx(pool, async (tx) => {
    const code = await nextCode(tx, "anpr_cameras", "ANPR");
    await checkLane(tx, input, null);
    const cameraId = newId();
    const sql = `INSERT INTO anpr_cameras
        (id, code, name, lane_id, host, port, username, channel, enabled, brand, updated_by)
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)`;
    await tx.query(sql, [cameraId, code, ...fields(input), by]);
    await audit(tx, by, "ANPR_CAMERA_SAVED", { code, ...input });
    return cameraId;
  });
  return one(pool, id);
}

/** The camera as given; the edge reopens its stream when the address changed. */
export async function updateCamera(
  pool: Pool,
  by: string,
  id: string,
  input: AnprCameraIn,
): Promise<AnprCamera> {
  await inTx(pool, async (tx) => {
    await tx.query("LOCK TABLE anpr_cameras IN SHARE ROW EXCLUSIVE MODE"); // one camera per lane
    await checkLane(tx, input, id);
    const sql = `UPDATE anpr_cameras SET name = $2, lane_id = $3, host = $4, port = $5,
        username = $6, channel = $7, enabled = $8, brand = $9, updated_at = now(), updated_by = $10,
        password_enc = CASE WHEN (host, port, username) = ($4, $5, $6) THEN password_enc END
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const [row] = (await tx.query<{ code: string }>(sql, [id, ...fields(input), by])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
    await audit(tx, by, "ANPR_CAMERA_SAVED", { code: row.code, ...input });
  });
  return one(pool, id);
}

/** Soft delete: the edge closes the stream and the lane goes back to its config camera. */
export async function deleteCamera(pool: Pool, by: string, id: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `UPDATE anpr_cameras SET deleted_at = now(), updated_at = now(), updated_by = $2
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const [row] = (await tx.query<{ code: string }>(sql, [id, by])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
    await audit(tx, by, "ANPR_CAMERA_DELETED", { code: row.code });
  });
}

export const recordingIn = z.object({ recording: z.boolean() });

/** Tab Rekaman's switch: the recorder (its own service) starts or stops this camera within ~35 s. */
export async function setCameraRecording(
  pool: Pool,
  by: string,
  id: string,
  recording: boolean,
): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `UPDATE anpr_cameras SET recording = $2, updated_at = now(), updated_by = $3
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const [row] = (await tx.query<{ code: string }>(sql, [id, recording, by])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
    await audit(tx, by, "ANPR_CAMERA_RECORDING", { code: row.code, recording });
  });
}

const fraction = z.number().min(0).max(1);
export const readAreaIn = z.strictObject({
  area: z
    .strictObject({ x: fraction, y: fraction, w: fraction, h: fraction })
    .refine(validArea, "READ_AREA")
    .nullable(),
});

/** The part of the picture the camera's plate read looks at (null: all of it); the edge takes it within ~5 s. */
export async function setCameraReadArea(
  pool: Pool,
  by: string,
  id: string,
  area: ReadArea | null,
): Promise<void> {
  await inTx(pool, async (tx) => {
    const sql = `UPDATE anpr_cameras SET read_area = $2::jsonb, updated_at = now(), updated_by = $3
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const value = area === null ? null : JSON.stringify(area);
    const [row] = (await tx.query<{ code: string }>(sql, [id, value, by])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
    await audit(tx, by, "ANPR_CAMERA_READ_AREA", { code: row.code, area });
  });
}

export const passwordIn = z.object({ password: z.string().min(1).max(PASSWORD_MAX) });

/** Hands a camera's password to the edge, which seals it; 404 for a camera the edge does not know. */
export type SealOnEdge = (code: string, password: string) => Promise<void>;

export const sealOnEdge: SealOnEdge = async (code, password) => {
  const res = await fetch(processUrl(`/anpr-secrets/${encodeURIComponent(code)}`), {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ password }),
  }).catch(() => null);
  if (res?.status === HTTP.NOT_FOUND) throw new Problem(HTTP.NOT_FOUND, "ANPR_CAMERA_NOT_FOUND");
  if (!res?.ok) throw new Problem(HTTP.BAD_GATEWAY, "PROCESS_DOWN");
};

/** A new password for the camera, sealed by the edge first (never stored here), then audited without it. */
export async function setCameraPassword(
  pool: Pool,
  by: string,
  { id, password }: { id: string; password: string },
  seal: SealOnEdge = sealOnEdge,
): Promise<void> {
  const { code } = await one(pool, id);
  await seal(code, password);
  await inTx(pool, async (tx) => {
    const sql = "UPDATE anpr_cameras SET updated_at = now(), updated_by = $2 WHERE id = $1";
    await tx.query(sql, [id, by]);
    await audit(tx, by, "ANPR_CAMERA_PASSWORD_SET", { code });
  });
}
