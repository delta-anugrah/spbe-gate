import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { refusal, testPlates, unique } from "./testing";
import {
  createVehicle,
  deleteVehicle,
  epcOf,
  listVehicles,
  loseTag,
  setDetails,
  setTag,
} from "./vehicles";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const epc = (): string => `E2${unique()}${unique()}`;
const skidTank = (plate: string, tag?: string) => ({
  plate,
  type: "SKID_TANK" as const,
  company_code: "TRP-001",
  epc: tag,
});
const noDetails = { status: "ACTIVE" as const, kir_valid_until: null, capacity: null };

afterAll(() => db().end());

describe("vehicle details", () => {
  it("blocks a vehicle with its KIR date and capacity, then lets it in again", async () => {
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
    const details = { status: "BLOCKED" as const, kir_valid_until: "2026-12-31", capacity: 15000 };
    const blocked = await setDetails(db(), vehicle.id, details);
    const active = await setDetails(db(), vehicle.id, noDetails);

    expect(vehicle).toMatchObject(noDetails);
    expect(blocked).toMatchObject(details);
    expect(active).toMatchObject(noDetails);
  });

  it("counts an agent truck's capacity in whole cylinders", async () => {
    const plate = `T ${unique()}`;
    const truck = { plate, type: "AGENT_TRUCK" as const, company_code: "AGT-001" };
    const { id } = await createVehicle(db(), truck, testPlates);

    expect(await setDetails(db(), id, { ...noDetails, capacity: 560 })).toMatchObject({
      capacity: 560,
    });
    expect(await refusal(setDetails(db(), id, { ...noDetails, capacity: 5.5 }))).toEqual([
      422,
      "INVALID_INPUT",
    ]);
    expect(await refusal(setDetails(db(), NOBODY, noDetails))).toEqual([404, "VEHICLE_NOT_FOUND"]);
  });

  it("takes the capacity when a vehicle is added, whole cylinders for a truck", async () => {
    const tank = await createVehicle(
      db(),
      { ...skidTank(`T ${unique()}`), capacity: 15000.5 },
      testPlates,
    );
    expect(tank).toMatchObject({ capacity: 15000.5 });
    const truck = (capacity: number) => ({
      plate: `T ${unique()}`,
      type: "AGENT_TRUCK" as const,
      company_code: "AGT-001",
      capacity,
    });
    expect(await createVehicle(db(), truck(560), testPlates)).toMatchObject({ capacity: 560 });
    expect(await refusal(createVehicle(db(), truck(5.5), testPlates))).toEqual([
      422,
      "INVALID_INPUT",
    ]);
  });

  it("marks a lost tag, which the gate no longer knows, then takes a new one", async () => {
    const old = epc();
    const fresh = epc();
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`, old), testPlates);
    const lost = await loseTag(db(), vehicle.id);
    const twice = await refusal(loseTag(db(), vehicle.id));
    const again = await setTag(db(), vehicle.id, fresh);

    expect(lost.tags).toEqual([{ epc: old, status: "LOST" }]);
    expect(twice).toEqual([409, "NO_ACTIVE_TAG"]);
    expect(again.tags).toEqual([
      { epc: fresh, status: "ACTIVE" },
      { epc: old, status: "LOST" },
    ]);
  });
});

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
