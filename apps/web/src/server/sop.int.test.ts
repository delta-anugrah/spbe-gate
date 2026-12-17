import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { fixedClock, newId } from "@spbe-gate/core";
import { NextRequest } from "next/server";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import type { Staff } from "../lib/api";
import { authorize } from "./auth-gate";
import { db } from "./db";
import { parse } from "./http";
import { SESSION_COOKIE, sign } from "./session";
import {
  bastIn,
  facilityReady,
  postGi,
  recordBast,
  setFacility,
  signedIn,
  verifyLoad,
} from "./sop";
import { newStaff, nowIso, passIn, refusal, unique } from "./testing";

// pages switched off are one setting for the whole test DB, flipped by other files running beside this one
vi.mock("./page-settings", () => ({ disabledFeatures: () => Promise.resolve(new Set<string>()) }));

const PIN = "135792";
const JPEG = `data:image/jpeg;base64,${Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 0x10]).toString("base64")}`;
const clock = fixedClock("2026-12-17T08:00:00Z");
let dev: Staff;
let keeper: Staff;
let files: { dataDir: string; clock: typeof clock };
const bast = (extra: object) => ({
  number: "BAST-0007",
  finished_at: "2026-12-17T14:55:00+07:00",
  kg: "14950.5",
  ...extra,
});

beforeAll(async () => {
  dev = await newStaff("DEVELOPER", PIN);
  keeper = await newStaff("GATE_KEEPER", PIN);
  files = { dataDir: await mkdtemp(join(tmpdir(), "spbe-bast-")), clock };
});
afterAll(() => db().end());

const visitRow = async (id: string) =>
  (await db().query<Record<string, unknown>>("SELECT * FROM visits WHERE id = $1", [id])).rows[0];

describe("who acts: the signed-in staff", () => {
  it("records the session's staff, and refuses an account no longer in service", async () => {
    const gone = await newStaff("GATE_KEEPER", PIN);
    await db().query("UPDATE users SET deleted_at = now() WHERE id = $1", [gone.id]);

    expect((await signedIn(db(), keeper.id)).id).toBe(keeper.id);
    expect(await refusal(signedIn(db(), gone.id))).toEqual([401, "NOT_SIGNED_IN"]);
  });

  it("lets the gate keeper's own session post a SOP step, no second code and PIN", async () => {
    const request = (path: string) =>
      new NextRequest(`http://localhost${path}`, {
        method: "POST",
        headers: { cookie: `${SESSION_COOKIE}=${sign(keeper.id, "GATE_KEEPER")}` },
      });

    for (const path of ["/api/sop/facility", `/api/sop/visits/${newId()}/verify`])
      expect(await authorize(request(path))).toBe(keeper.id);
  });
});

describe("the facility switch", () => {
  it("is not ready until the gate keeper says so", async () => {
    await setFacility(db(), dev, false);
    expect(await facilityReady(db())).toBe(false);
    await setFacility(db(), dev, true);
    expect(await facilityReady(db())).toBe(true);
    await setFacility(db(), dev, false);
  });
});

describe("the BAST", () => {
  it("keeps every photo under the data dir, once, for a skid tank only", async () => {
    const { visit } = await passIn("RECEIVING", nowIso());
    const agent = await passIn("DISPATCH", nowIso());
    const two = { photos_jpeg: [JPEG, JPEG] };

    await recordBast(db(), visit, { ...bast(two), by: keeper }, files);
    const row = await visitRow(visit);
    const twice = await refusal(recordBast(db(), visit, { ...bast(two), by: keeper }, files));
    const wrong = await refusal(recordBast(db(), agent.visit, { ...bast(two), by: keeper }, files));
    const photos = row?.bast_photos as string[];

    expect(row).toMatchObject({
      bast_number: "BAST-0007",
      bast_kg: "14950.500",
      bast_manual: false,
    });
    expect(row?.bast_by_name).toBe(`${keeper.code} ${keeper.name}`);
    expect(photos).toHaveLength(2);
    expect(new Set(photos).size).toBe(2); // each page its own file
    for (const ref of photos) expect(await readFile(join(files.dataDir, ref))).toHaveLength(6);
    expect(twice).toEqual([409, "ALREADY_RECORDED"]);
    expect(wrong).toEqual([409, "NOT_RECEIVING"]);
  });

  it("records the manual form with its signers and reason, and refuses a non-JPEG among the photos", async () => {
    const { visit } = await passIn("RECEIVING", nowIso());
    const manual = { signers: "Budi, Sari", reason: "Kertas BAST basah, tidak bisa difoto" };
    const png = { photos_jpeg: [JPEG, "data:image/jpeg;base64,iVBORw0KGgo="] };

    expect(await refusal(recordBast(db(), visit, { ...bast(png), by: keeper }, files))).toEqual([
      422,
      "BAD_PHOTO",
    ]);
    await recordBast(db(), visit, { ...bast({ ...manual, photos_jpeg: [] }), by: keeper }, files);
    expect(await visitRow(visit)).toMatchObject({
      bast_manual: true,
      bast_photos: [],
      ...{ bast_signers: manual.signers, bast_reason: manual.reason },
    });
  });

  it("takes at most 10 photos, and no photo only with the manual form", () => {
    const many = (n: number, photo = JPEG) =>
      bast({ photos_jpeg: Array.from({ length: n }, () => photo) });
    expect(parse(bastIn, many(10)).photos_jpeg).toHaveLength(10);
    expect(() => parse(bastIn, many(11))).toThrow();
    expect(() => parse(bastIn, many(0))).toThrow();
    expect(() => parse(bastIn, many(5, "x".repeat(2_000_000)))).toThrow(); // 10 MB in all: past the proxy's cut
  });
});

/** An LO of 3 kg cylinders for the visit's truck, as a pulled document. */
async function lo(visit: string): Promise<void> {
  const doc = newId();
  await db().query(
    `INSERT INTO documents (id, type, number, site_id, company_id, vehicle_id, qty, uom, product,
       valid_from, valid_to, source)
     SELECT $1, 'LO', $2, vi.site_id, ve.company_id, ve.id, 560, 'CYL', 'LPG_3KG',
       now() - interval '1 day', now() + interval '1 day', 'CLOUD'
     FROM visits vi JOIN vehicles ve ON ve.id = vi.vehicle_id WHERE vi.id = $3`,
    [doc, `LO-${unique()}`, visit],
  );
  await db().query("UPDATE visits SET document_id = $2 WHERE id = $1", [visit, doc]);
}

describe("an agent truck's exit", () => {
  const count = (visit: string, qty: number) =>
    db().query("UPDATE visits SET cylinders_out = $2 WHERE id = $1", [visit, qty]);

  it("verifies, then queues the GI in manual mode with the cloud switch off", async () => {
    const { visit } = await passIn("DISPATCH", nowIso());
    const off = { cloud: false };

    expect(await refusal(postGi(db(), visit, keeper, off))).toEqual([409, "VERIFY_FIRST"]);
    await verifyLoad(db(), visit, dev);
    expect(await refusal(verifyLoad(db(), visit, dev))).toEqual([409, "ALREADY_RECORDED"]);
    expect(await refusal(postGi(db(), visit, keeper, off))).toEqual([409, "COUNT_FIRST"]);
    await count(visit, 560);

    expect(await postGi(db(), visit, keeper, off)).toEqual({ gi_number: null, state: "QUEUED" });
    expect(await visitRow(visit)).toMatchObject({
      gi_state: "QUEUED",
      verified_by_name: `${dev.code} ${dev.name}`,
    });
  });

  it("takes the cloud's number when it answers, and queues when it does not", async () => {
    const posted = await passIn("DISPATCH", nowIso());
    const silent = await passIn("DISPATCH", nowIso());
    for (const { visit } of [posted, silent]) {
      await lo(visit);
      await verifyLoad(db(), visit, dev);
      await count(visit, 560);
    }
    const sent: object[] = [];
    const ok = {
      cloud: true,
      post: (b: object) => {
        sent.push(b);
        return Promise.resolve({ gi_number: "GI-2026-000123" });
      },
    };
    const down = { cloud: true, post: () => Promise.reject(new Error("AGEN_DOWN")) };

    const got = await postGi(db(), posted.visit, keeper, ok);
    const late = await postGi(db(), silent.visit, keeper, down);

    expect(got).toEqual({ gi_number: "GI-2026-000123", state: "POSTED" });
    expect(sent[0]).toMatchObject({ visit_id: posted.visit, product: "LPG_3KG", qty: 560 });
    expect(late).toEqual({ gi_number: null, state: "QUEUED" });
    expect(await refusal(postGi(db(), posted.visit, keeper, ok))).toEqual([
      409,
      "ALREADY_RECORDED",
    ]);
  });

  it("asks the cloud once on a double tap, and takes over a claim left by a crash", async () => {
    const { visit } = await passIn("DISPATCH", nowIso());
    await lo(visit);
    await verifyLoad(db(), visit, dev);
    await count(visit, 560);
    let calls = 0;
    let answer: (a: { gi_number: string }) => void = () => undefined;
    const slow = {
      cloud: true,
      post: () => {
        calls += 1;
        return new Promise<{ gi_number: string }>((resolve) => (answer = resolve));
      },
    };
    const ok = { cloud: true, post: () => Promise.resolve({ gi_number: "GI-2026-000777" }) };

    const first = postGi(db(), visit, keeper, slow);
    await vi.waitFor(() => expect(calls).toBe(1)); // the first tap holds the claim, the cloud not answered yet
    expect(await refusal(postGi(db(), visit, keeper, slow))).toEqual([409, "GI_IN_PROGRESS"]);
    answer({ gi_number: "GI-2026-000777" });

    expect(await first).toEqual({ gi_number: "GI-2026-000777", state: "POSTED" });
    expect(calls).toBe(1);
    expect(await visitRow(visit)).toMatchObject({
      gi_state: "POSTED",
      gi_number: "GI-2026-000777",
    });

    const stale = await passIn("DISPATCH", nowIso());
    await lo(stale.visit);
    await verifyLoad(db(), stale.visit, dev);
    await count(stale.visit, 560);
    await db().query("UPDATE visits SET gi_state = 'PENDING', gi_at = now() WHERE id = $1", [
      stale.visit,
    ]);
    expect(await refusal(postGi(db(), stale.visit, keeper, ok))).toEqual([409, "GI_IN_PROGRESS"]);
    await db().query("UPDATE visits SET gi_at = now() - interval '2 minutes' WHERE id = $1", [
      stale.visit,
    ]);
    expect(await postGi(db(), stale.visit, keeper, ok)).toEqual({
      gi_number: "GI-2026-000777",
      state: "POSTED",
    });
  });
});
