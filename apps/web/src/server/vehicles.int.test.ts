import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { refusal, testPlates, unique } from "./testing";
import { createVehicle, deleteVehicle, epcOf, listVehicles, setTag } from "./vehicles";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const epc = (): string => `E2${unique()}${unique()}`;
const skidTank = (plate: string, tag?: string) => ({
  plate,
  type: "SKID_TANK" as const,
  company_code: "TRP-001",
  epc: tag,
});

afterAll(() => db().end());

describe("vehicles", () => {
  it("registers a skid tank with its tag, the plate as the ANPR reads it", async () => {
    const plate = `t ${unique()}`;
    const tag = epc();
    const vehicle = await createVehicle(db(), skidTank(plate, tag.toLowerCase()), testPlates);

    expect(vehicle).toMatchObject({
      plate: plate.toUpperCase(),
      type: "SKID_TANK",
      company_code: "TRP-001",
      company_name: "PT Trans Gas Nusantara",
      status: "ACTIVE",
      tags: [{ epc: tag, status: "ACTIVE" }],
    });
    expect((await listVehicles(db())).map((v) => v.id)).toContain(vehicle.id);
  });

  it("registers a deleted vehicle again under its plate, with its old tag", async () => {
    const plate = `T ${unique()}`;
    const tag = epc();
    const first = await createVehicle(db(), skidTank(plate, tag), testPlates);
    await deleteVehicle(db(), first.id);
    const gone = await listVehicles(db(), [first.id]);
    const again = await createVehicle(db(), skidTank(plate, tag), testPlates);

    expect(gone).toEqual([]);
    expect(again.id).toBe(first.id);
    expect(again.tags).toEqual([{ epc: tag, status: "ACTIVE" }]);
  });

  it("gives a vehicle a new tag for a lost one, and revokes the old one", async () => {
    const old = epc();
    const fresh = epc();
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`, old), testPlates);
    const updated = await setTag(db(), vehicle.id, fresh);

    expect(updated.tags).toEqual([
      { epc: fresh, status: "ACTIVE" },
      { epc: old, status: "REVOKED" },
    ]);
  });

  it("refuses what the gate could not tell apart or place", async () => {
    const plate = `T ${unique()}`;
    const tag = epc();
    const owner = await createVehicle(db(), skidTank(plate, tag), testPlates);
    const agentOwned = { ...skidTank(`T ${unique()}`), company_code: "AGT-001" };
    const sameTag = skidTank(`T ${unique()}`, tag);

    expect(await refusal(createVehicle(db(), skidTank(plate), testPlates))).toEqual([
      409,
      "PLATE_TAKEN",
    ]);
    expect(await refusal(createVehicle(db(), sameTag, testPlates))).toEqual([409, "EPC_TAKEN"]);
    expect(await refusal(createVehicle(db(), agentOwned, testPlates))).toEqual([
      422,
      "COMPANY_TYPE_MISMATCH",
    ]);
    expect(await refusal(createVehicle(db(), skidTank("-"), testPlates))).toEqual([
      422,
      "BAD_PLATE",
    ]);
    expect(await refusal(setTag(db(), owner.id, "not hex"))).toEqual([422, "BAD_EPC"]);
    expect(await refusal(deleteVehicle(db(), NOBODY))).toEqual([404, "VEHICLE_NOT_FOUND"]);
  });

  it("reads a tag the way a reader or its label prints it", () => {
    expect(epcOf("e2 80:11-70 0a")).toBe("E28011700A");
  });
});
