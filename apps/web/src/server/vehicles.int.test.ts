import { afterAll, describe, expect, it } from "vitest";

import { newId } from "@spbe-gate/core";

import type { DaftarTag, TagBody } from "./agen";
import { db } from "./db";
import { HTTP, Problem } from "./http";
import { refusal, testPlates, unique } from "./testing";
import {
  createVehicle,
  deleteVehicle,
  epcOf,
  listVehicles,
  loseTag,
  type RegisterTag,
  setDetails,
  setTag,
  uploadTags,
} from "./vehicles";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const epc = (): string => `E2${unique()}${unique()}`;
const skidTank = (plate: string) => ({
  plate,
  type: "SKID_TANK" as const,
  company_code: "TRP-001",
});
const noDetails = { status: "ACTIVE" as const, kir_valid_until: null, capacity: null };

/** A cloud that accepts every tag as new, or answers what `answer` says; it keeps what it was sent. */
function fakeCloud(
  answer: (body: TagBody) => DaftarTag = () => ({
    online: true,
    hasil: "baru",
    id: newId(),
  }),
) {
  const sent: TagBody[] = [];
  const cloud: RegisterTag = (body) => {
    sent.push(body);
    return Promise.resolve(answer(body));
  };
  return { cloud, sent };
}
const accepting = fakeCloud().cloud;

async function tagged(tag: string) {
  const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
  return setTag(db(), vehicle.id, tag, accepting);
}

const confirmedAt = async (tag: string) =>
  (
    await db().query<{ id: string; at: Date | null }>(
      "SELECT id, cloud_confirmed_at AS at FROM rfid_tags WHERE epc = $1",
      [tag],
    )
  ).rows[0];

/** A tag stored the way the gate stored one before the cloud registered tags. */
async function oldTag(vehicleId: string, tag: string): Promise<void> {
  const sql = `INSERT INTO rfid_tags (id, epc, vehicle_id, status, issued_at)
    VALUES ($1, $2, $3, 'ACTIVE', now())`;
  await db().query(sql, [newId(), tag, vehicleId]);
}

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
    const vehicle = await tagged(old);
    const lost = await loseTag(db(), vehicle.id, old);
    const twice = await refusal(loseTag(db(), vehicle.id, old));
    const again = await setTag(db(), vehicle.id, fresh, accepting);

    expect(lost.tags).toEqual([{ epc: old, status: "LOST" }]);
    expect(twice).toEqual([409, "NO_ACTIVE_TAG"]);
    expect(again.tags).toEqual([
      { epc: fresh, status: "ACTIVE" },
      { epc: old, status: "LOST" },
    ]);
  });
});

describe("vehicles", () => {
  it("registers a skid tank, the plate as the ANPR reads it, with no tag of its own", async () => {
    const plate = `t ${unique()}`;
    // an older client's epc is dropped by the schema: a tag reaches the gate only through the cloud
    const vehicle = await createVehicle(db(), skidTank(plate), testPlates);

    expect(vehicle).toMatchObject({
      plate: plate.toUpperCase(),
      type: "SKID_TANK",
      company_code: "TRP-001",
      company_name: "PT Trans Gas Nusantara",
      status: "ACTIVE",
      tags: [],
    });
    expect((await listVehicles(db())).map((v) => v.id)).toContain(vehicle.id);
  });

  it("registers a deleted vehicle again under its plate, and its old tag again", async () => {
    const plate = `T ${unique()}`;
    const tag = epc();
    const first = await createVehicle(db(), skidTank(plate), testPlates);
    await setTag(db(), first.id, tag, accepting);
    await deleteVehicle(db(), first.id);
    const gone = await listVehicles(db(), [first.id]);
    const again = await createVehicle(db(), skidTank(plate), testPlates);
    const tagged = await setTag(db(), again.id, tag, accepting);

    expect(gone).toEqual([]);
    expect(again.id).toBe(first.id);
    expect(tagged.tags).toEqual([{ epc: tag, status: "ACTIVE" }]);
  });

  it("keeps two active tags, refuses a third, and takes it once one is lost", async () => {
    const [first, second, third] = [epc(), epc(), epc()];
    const vehicle = await tagged(first);
    const both = await setTag(db(), vehicle.id, second, accepting);
    const { cloud, sent } = fakeCloud();
    const full = await refusal(setTag(db(), vehicle.id, third, cloud));
    await loseTag(db(), vehicle.id, first);
    const swapped = await setTag(db(), vehicle.id, third, accepting);

    expect(both.tags).toEqual([
      { epc: second, status: "ACTIVE" },
      { epc: first, status: "ACTIVE" },
    ]);
    expect(full).toEqual([409, "TAG_LIMIT"]);
    expect(sent).toEqual([]); // refused before the cloud hears of it
    expect(swapped.tags).toEqual([
      { epc: third, status: "ACTIVE" },
      { epc: second, status: "ACTIVE" },
      { epc: first, status: "LOST" },
    ]);
  });

  it("refuses what the gate could not tell apart or place", async () => {
    const plate = `T ${unique()}`;
    const tag = epc();
    const owner = await tagged(tag);
    const other = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
    const agentOwned = { ...skidTank(`T ${unique()}`), company_code: "AGT-001" };
    const { cloud, sent } = fakeCloud();
    await createVehicle(db(), skidTank(plate), testPlates);

    expect(await refusal(createVehicle(db(), skidTank(plate), testPlates))).toEqual([
      409,
      "PLATE_TAKEN",
    ]);
    expect(await refusal(setTag(db(), other.id, tag, cloud))).toEqual([409, "EPC_TAKEN"]);
    expect(await refusal(createVehicle(db(), agentOwned, testPlates))).toEqual([
      422,
      "COMPANY_TYPE_MISMATCH",
    ]);
    expect(await refusal(createVehicle(db(), skidTank("-"), testPlates))).toEqual([
      422,
      "BAD_PLATE",
    ]);
    expect(await refusal(setTag(db(), owner.id, "not hex", cloud))).toEqual([422, "BAD_EPC"]);
    expect(await refusal(setTag(db(), NOBODY, epc(), cloud))).toEqual([404, "VEHICLE_NOT_FOUND"]);
    expect(await refusal(deleteVehicle(db(), NOBODY))).toEqual([404, "VEHICLE_NOT_FOUND"]);
    expect(sent).toEqual([]); // the cloud never heard of a tag refused here
  });

  it("reads a tag the way a reader or its label prints it", () => {
    expect(epcOf("e2 80:11-70 0a")).toBe("E28011700A");
  });
});

describe("tags go to the cloud first", () => {
  it("sends the vehicle and the EPC, then keeps the cloud's id and marks the tag confirmed", async () => {
    const id = newId();
    const tag = epc();
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
    const { cloud, sent } = fakeCloud(() => ({ online: true, hasil: "baru", id }));

    await setTag(db(), vehicle.id, tag.toLowerCase(), cloud);

    expect(sent).toEqual([{ vehicle_id: vehicle.id, epc: tag }]);
    const stored = await confirmedAt(tag);
    expect(stored?.id).toBe(id);
    expect(stored?.at).toBeInstanceOf(Date);
  });

  it("stores a tag the cloud already had, under a local id", async () => {
    const tag = epc();
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
    const { cloud } = fakeCloud(() => ({ online: true, hasil: "sudah" }));

    expect((await setTag(db(), vehicle.id, tag, cloud)).tags).toEqual([
      { epc: tag, status: "ACTIVE" },
    ]);
    expect((await confirmedAt(tag))?.at).toBeInstanceOf(Date);
  });

  it.each([
    [{ online: false } as const, HTTP.UNAVAILABLE, "TAG_CLOUD_OFFLINE"],
    [{ online: true, hasil: "tolak", alasan: "tag-dipakai" } as const, 409, "TAG_CLOUD_TAKEN"],
    [{ online: true, hasil: "tolak", alasan: "tag-ada" } as const, 409, "TAG_CLOUD_HAS_TAG"],
    [
      { online: true, hasil: "tolak", alasan: "kendaraan-tidak-ada" } as const,
      409,
      "TAG_CLOUD_NO_VEHICLE",
    ],
    [{ online: true, hasil: "tolak", alasan: "batas" } as const, HTTP.TOO_MANY, "TAG_CLOUD_LIMIT"],
  ])("stores nothing when the cloud answers %j", async (answer, status, reason) => {
    const tag = epc();
    const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);

    expect(await refusal(setTag(db(), vehicle.id, tag, fakeCloud(() => answer).cloud))).toEqual([
      status,
      reason,
    ]);
    expect(await confirmedAt(tag)).toBeUndefined();
    expect((await listVehicles(db(), [vehicle.id]))[0]?.tags).toEqual([]);
  });

  it("keeps the old tag when the agent is down", async () => {
    const old = epc();
    const vehicle = await tagged(old);
    const down: RegisterTag = () => Promise.reject(new Problem(HTTP.BAD_GATEWAY, "AGEN_DOWN"));

    expect(await refusal(setTag(db(), vehicle.id, epc(), down))).toEqual([502, "AGEN_DOWN"]);
    expect((await listVehicles(db(), [vehicle.id]))[0]?.tags).toEqual([
      { epc: old, status: "ACTIVE" },
    ]);
  });
});

describe("uploadTags", () => {
  /** Old tags on fresh vehicles; earlier tests' old tags are confirmed first, so only these go. */
  async function oldTags(count: number): Promise<string[]> {
    await uploadTags(db(), accepting);
    const tags = Array.from({ length: count }, epc);
    for (const tag of tags) {
      const vehicle = await createVehicle(db(), skidTank(`T ${unique()}`), testPlates);
      await oldTag(vehicle.id, tag); // in order: the upload sends the oldest first
    }
    return tags;
  }

  it("sends each unconfirmed active tag once, reports each answer and marks the accepted ones", async () => {
    const [a, b, c] = await oldTags(3);
    const answers: Record<string, DaftarTag> = {
      [a!]: { online: true, hasil: "baru", id: newId() },
      [b!]: { online: true, hasil: "sudah" },
      [c!]: { online: true, hasil: "tolak", alasan: "kendaraan-tidak-ada" },
    };
    const { cloud, sent } = fakeCloud((body) => answers[body.epc]!);

    const report = await uploadTags(db(), cloud);

    expect(report.map((r) => [r.epc, r.outcome])).toEqual([
      [a, "baru"],
      [b, "sudah"],
      [c, "TAG_CLOUD_NO_VEHICLE"],
    ]);
    expect(sent.map((s) => s.epc)).toEqual([a, b, c]);
    expect((await confirmedAt(a!))?.at).toBeInstanceOf(Date);
    expect((await confirmedAt(b!))?.at).toBeInstanceOf(Date);
    expect((await confirmedAt(c!))?.at).toBeNull(); // offered again on the next upload
    const again = fakeCloud((body) => answers[body.epc]!);
    await uploadTags(db(), again.cloud);
    expect(again.sent.map((s) => s.epc)).toEqual([c]);
  });

  it.each([
    [{ online: true, hasil: "tolak", alasan: "batas" } as const, "TAG_CLOUD_LIMIT"],
    [{ online: false } as const, "TAG_CLOUD_OFFLINE"],
  ])("stops at %j", async (answer, outcome) => {
    const [first] = await oldTags(2);
    const { cloud, sent } = fakeCloud(() => answer);

    const report = await uploadTags(db(), cloud);

    expect(report).toEqual([expect.objectContaining({ epc: first, outcome })]);
    expect(sent).toHaveLength(1);
  });
});
