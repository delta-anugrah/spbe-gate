import { afterAll, describe, expect, it } from "vitest";

import { anprSetup, createCamera, deleteCamera, updateCamera } from "./anpr-cameras";
import { db } from "./db";
import { newStaff, refusal, unique } from "./testing";

afterAll(() => db().end());

const camera = (name: string, laneId: string) => ({
  name,
  lane_id: laneId,
  host: "192.168.1.64",
  port: 554,
  username: "admin",
  channel: 101 as const,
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
    });
    await deleteCamera(db(), dev.id, saved.id);

    expect(saved).toMatchObject({ lane_code: "IN-1", has_password: false });
    expect(saved.code).toMatch(/^ANPR-\d{3,}$/);
    expect(twice).toEqual([409, "LANE_HAS_CAMERA"]);
    expect(moved).toMatchObject({ lane_code: "OUT-1", channel: 102 });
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
});
