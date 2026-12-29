import { describe, expect, it } from "vitest";

import { ago, cloudLight as cloud, type Health, lights, relayDown } from "./health";

const health = (h: Partial<Health>): Health => ({ db: true, cameras: {}, ...h });
const empty = { pending: 0, oldest_age_s: null };

describe("the Cloud light", () => {
  it("is red when agen-lokasi has not reached the cloud lately, even with nothing waiting", () => {
    expect(cloud(health({ outbox: empty, cloud_online: false }))).toMatchObject({ ok: false });
  });

  it("is green with the cloud reached and nothing late", () => {
    expect(cloud(health({ outbox: empty, cloud_online: true })).ok).toBe(true);
    const fresh = { pending: 3, oldest_age_s: 10 };
    expect(cloud(health({ outbox: fresh, cloud_online: true }))).toMatchObject({
      ok: true,
      unsent: 3,
    });
  });

  it("is red with an event waiting past 5 minutes, and counts the unsent ones", () => {
    const late = { pending: 12, oldest_age_s: 301 };
    expect(cloud(health({ outbox: late, cloud_online: true }))).toMatchObject({
      ok: false,
      unsent: 12,
    });
  });

  it("keeps the edge-only answer working: no cloud_online is judged by the outbox", () => {
    expect(cloud(health({ outbox: empty })).ok).toBe(true);
  });

  it("is red and 'not activated' before activation", () => {
    expect(cloud(health({ outbox: null, cloud_online: false }))).toMatchObject({
      ok: false,
      inactive: true,
    });
  });
});

const T = "2026-12-18T03:00:00.000Z";
const before = (s: number): string => new Date(Date.parse(T) - s * 1000).toISOString();

describe("ago", () => {
  it("counts in the largest whole unit", () => {
    expect(ago(before(12), T)).toEqual({ unit: "seconds", count: 12 });
    expect(ago(before(3 * 60 + 59), T)).toEqual({ unit: "minutes", count: 3 });
    expect(ago(before(2 * 3600), T)).toEqual({ unit: "hours", count: 2 });
    expect(ago(before(3 * 86_400), T)).toEqual({ unit: "days", count: 3 });
  });

  it("never goes below zero and refuses an unreadable time", () => {
    expect(ago(before(-5), T)).toEqual({ unit: "seconds", count: 0 });
    expect(ago("kemarin", T)).toBeNull();
  });
});

describe("the lights' last-up times", () => {
  const rfid = { "RFID-001": true, "RFID-002": false };

  it("say nothing with an older edge and agent (no last_ok, no cloud_sync)", () => {
    const all = lights(health({ rfid, outbox: empty }));
    expect(all.map((l) => l.last)).toEqual([undefined, undefined, undefined, undefined]);
    expect(all.find((l) => l.key === "rfidReader")).toMatchObject({ down: ["RFID-002"] });
  });

  it("give each light its oldest device time, never beating any", () => {
    const all = lights(
      health({
        rfid,
        anpr: { "ANPR-001": true },
        io: { esp: true },
        last_ok: {
          db: T,
          rfid: { "RFID-001": T, "RFID-002": before(90) },
          anpr: { "ANPR-001": T },
          io: { esp: null },
        },
      }),
    );
    const by = Object.fromEntries(all.map((l) => [l.key, l]));
    expect(by.database?.last).toBe(T);
    expect(by.rfidReader?.last).toBe(before(90));
    expect(by.rfidReader?.times).toEqual([
      ["RFID-001", T],
      ["RFID-002", before(90)],
    ]);
    expect(by.ioModule?.last).toBeNull();
    expect(by.plateCamera?.last).toBe(T);
  });

  it("show a simulated device no time", () => {
    const rfidLight = lights(health({ last_ok: { db: T } })).find((l) => l.key === "rfidReader");
    expect(rfidLight).toMatchObject({ simulated: true });
    expect(rfidLight?.last).toBeUndefined();
  });

  it("give the Cloud light the heartbeat and both pulls, and no time when the agent is down", () => {
    const sync = { report_at: T, documents_pull_at: before(60), master_pull_at: null };
    const up = lights(health({ outbox: empty, cloud_online: true, cloud_sync: sync })).at(-1);
    expect(up).toMatchObject({
      key: "cloud",
      last: T,
      times: [
        ["report", T],
        ["documents", before(60)],
        ["master", null],
      ],
    });
    const down = lights(health({ outbox: empty, cloud_online: false, cloud_sync: null })).at(-1);
    expect(down?.last).toBeUndefined();
    expect(down?.times?.every(([, at]) => at === null)).toBe(true);
  });
});

it("tells a barrier relay that does not answer, and nothing without one", () => {
  const base = { db: true, cameras: {} };
  expect(relayDown({ ...base, io: { "relay-wifi": false } })).toBe(true);
  expect(relayDown({ ...base, io: { "relay-wifi": true } })).toBe(false);
  expect(relayDown(base)).toBe(false);
  expect(relayDown(null)).toBe(false);
});
