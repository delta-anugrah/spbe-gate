import { afterAll, describe, expect, it } from "vitest";

import {
  anprSetup,
  createCamera,
  deleteCamera,
  readAreaIn,
  setCameraPassword,
  setCameraReadArea,
  setCameraRecording,
  updateCamera,
} from "./anpr-cameras";
import { db } from "./db";
import { HTTP, Problem } from "./http";
import { newStaff, refusal, unique } from "./testing";

afterAll(() => db().end());

const camera = (name: string, laneId: string) => ({
  name,
  lane_id: laneId,
  host: "192.168.1.64",
  port: 554,
  username: "admin",
  channel: 101 as const,
  brand: "hikvision" as const,
  enabled: true,
});

async function lane(code: string): Promise<string> {
  const found = (await anprSetup(db())).lanes.find((l) => l.code === code);
  if (!found) throw new Error(`seed lane ${code} missing`);
  return found.id;
}

describe("Kamera ANPR (anpr_cameras)", () => {
  it("saves a camera with the next code, one per lane, edits and deletes it softly", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const [laneIn, laneOut] = [await lane("IN-1"), await lane("OUT-1")];

    const saved = await createCamera(db(), dev.id, camera(`Plat ${unique()}`, laneIn));
    const twice = await refusal(createCamera(db(), dev.id, camera(`Lagi ${unique()}`, laneIn)));
    const moved = await updateCamera(db(), dev.id, saved.id, {
      ...camera(saved.name, laneOut),
      channel: 102,
      brand: "dahua",
    });
    await deleteCamera(db(), dev.id, saved.id);

    expect(saved).toMatchObject({ lane_code: "IN-1", has_password: false });
    expect(saved.code).toMatch(/^ANPR-\d{3,}$/);
    expect(twice).toEqual([409, "LANE_HAS_CAMERA"]);
    expect(saved).toMatchObject({ brand: "hikvision" });
    expect(moved).toMatchObject({ lane_code: "OUT-1", channel: 102, brand: "dahua" });
    expect((await anprSetup(db())).cameras.map((c) => c.id)).not.toContain(saved.id);
    expect(await refusal(deleteCamera(db(), dev.id, saved.id))).toEqual([
      404,
      "ANPR_CAMERA_NOT_FOUND",
    ]);
  });

  it("refuses a lane that is not one", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const unknown = "0190f000-0000-7000-8000-00000000dead";

    expect(await refusal(createCamera(db(), dev.id, camera(`X ${unique()}`, unknown)))).toEqual([
      422,
      "UNKNOWN_LANE",
    ]);
  });

  it("hands a password to the edge, audits who set it without it, and stops when the edge refuses", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const saved = await createCamera(db(), dev.id, camera(`Pw ${unique()}`, await lane("OUT-1")));
    const sealed: [string, string][] = [];

    const pw = { id: saved.id, password: "rahasia:1" };
    await setCameraPassword(db(), dev.id, pw, (code, password) => {
      sealed.push([code, password]);
      return Promise.resolve();
    });
    const down = await refusal(
      setCameraPassword(db(), dev.id, { ...pw, password: "x" }, () =>
        Promise.reject(new Problem(HTTP.BAD_GATEWAY, "PROCESS_DOWN")),
      ),
    );
    const audits = await db().query<{ detail: object }>(
      "SELECT detail FROM audit_akses WHERE action = 'ANPR_CAMERA_PASSWORD_SET' AND \"by\" = $1",
      [dev.id],
    );
    const stored = Buffer.from([0]); // stands for a password the edge sealed
    await db().query("UPDATE anpr_cameras SET password_enc = $2 WHERE id = $1", [saved.id, stored]);
    const renamed = await updateCamera(db(), dev.id, saved.id, {
      ...camera("Nama baru", saved.lane_id),
    });
    const moved = await updateCamera(db(), dev.id, saved.id, {
      ...camera("Nama baru", saved.lane_id),
      host: "192.168.1.65",
    });
    await deleteCamera(db(), dev.id, saved.id);

    expect([renamed.has_password, moved.has_password]).toEqual([true, false]); // never to a new host
    expect(sealed).toEqual([[saved.code, "rahasia:1"]]);
    expect(down).toEqual([502, "PROCESS_DOWN"]);
    expect(audits.rows.map((r) => r.detail)).toEqual([{ code: saved.code }]);
    expect(await refusal(setCameraPassword(db(), dev.id, pw))).toEqual([
      404,
      "ANPR_CAMERA_NOT_FOUND",
    ]);
  });

  it("switches a camera's recording off and on, audited, and refuses a deleted camera", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const saved = await createCamera(db(), dev.id, camera(`Rec ${unique()}`, await lane("IN-1")));
    const stored = async () =>
      (
        await db().query<{ recording: boolean }>(
          "SELECT recording FROM anpr_cameras WHERE id = $1",
          [saved.id],
        )
      ).rows[0]?.recording;

    const before = await stored();
    await setCameraRecording(db(), dev.id, saved.id, false);
    const off = await stored();
    await setCameraRecording(db(), dev.id, saved.id, true);
    const audits = await db().query<{ detail: object }>(
      "SELECT detail FROM audit_akses WHERE action = 'ANPR_CAMERA_RECORDING' AND \"by\" = $1 ORDER BY id",
      [dev.id],
    );
    await deleteCamera(db(), dev.id, saved.id);

    expect([before, off, await stored()]).toEqual([true, false, true]);
    expect(audits.rows.map((r) => r.detail)).toEqual([
      { code: saved.code, recording: false },
      { code: saved.code, recording: true },
    ]);
    expect(await refusal(setCameraRecording(db(), dev.id, saved.id, false))).toEqual([
      404,
      "ANPR_CAMERA_NOT_FOUND",
    ]);
  });

  it("sets and clears a camera's read area, audited, the list showing it", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const saved = await createCamera(db(), dev.id, camera(`Area ${unique()}`, await lane("IN-1")));
    const area = { x: 0.25, y: 0.5, w: 0.5, h: 0.4 };
    const listed = async () =>
      (await anprSetup(db())).cameras.find((c) => c.id === saved.id)?.read_area;

    await setCameraReadArea(db(), dev.id, saved.id, area);
    const set = await listed();
    await setCameraReadArea(db(), dev.id, saved.id, null);
    const cleared = await listed();
    const audits = await db().query<{ detail: object }>(
      "SELECT detail FROM audit_akses WHERE action = 'ANPR_CAMERA_READ_AREA' AND \"by\" = $1 ORDER BY id",
      [dev.id],
    );
    await deleteCamera(db(), dev.id, saved.id);

    expect([saved.read_area, set, cleared]).toEqual([null, area, null]);
    expect(audits.rows.map((r) => r.detail)).toEqual([
      { code: saved.code, area },
      { code: saved.code, area: null },
    ]);
    expect(await refusal(setCameraReadArea(db(), dev.id, saved.id, area))).toEqual([
      404,
      "ANPR_CAMERA_NOT_FOUND",
    ]);
  });

  it("refuses a read area past the picture, too thin, or with other fields", () => {
    for (const area of [
      { x: 0.6, y: 0, w: 0.5, h: 1 },
      { x: 0, y: 0, w: 0.01, h: 1 },
      { x: 0, y: 0, w: 1, h: 1, extra: 1 },
      { x: "0", y: 0, w: 1, h: 1 },
    ])
      expect(readAreaIn.safeParse({ area }).success).toBe(false);
    expect(readAreaIn.safeParse({ area: null }).success).toBe(true);
  });
});
