import { systemClock } from "@spbe-gate/core";
import { afterAll, expect, it } from "vitest";

import { db } from "./db";
import { plateChecks } from "./plate-checks";
import { passIn, plateCheck, step } from "./testing";

afterAll(() => db().end());

it("lists a day's plate camera reads beside the tags' plates, newest first, without a deleted pass", async () => {
  const day = "2026-06-02";
  const [first, later, deleted, before] = [
    await passIn("DISPATCH", "2026-06-01T17:01:00Z"), // 00:01 WIB, 2 June
    await passIn("RECEIVING", "2026-06-02T03:00:00Z"),
    await passIn("RECEIVING", "2026-06-02T04:00:00Z"),
    await passIn("RECEIVING", "2026-06-01T16:59:00Z"), // 23:59 WIB, 1 June
  ];
  const missed = { camera: null, same: null, claude: false };
  const ts = "2026-06-02T03:00:00Z";
  const seen = { by: "claude", plate: "D 8101 FS", text: "D8101FS" } as const;
  const tried = { n: 1, ts, ...seen, kept: false, same: false };
  const wrong = { camera: "D 8101 FS", same: false, claude: true, tries: [tried] };
  await plateCheck(first.attempt, { tag: first.plate, ...missed }, "2026-06-01T17:01:00Z");
  await plateCheck(later.attempt, { tag: later.plate, ...wrong }, "2026-06-02T03:00:00Z");
  await plateCheck(deleted.attempt, { tag: deleted.plate, ...wrong }, "2026-06-02T04:00:00Z");
  await plateCheck(before.attempt, { tag: before.plate, ...wrong }, "2026-06-01T16:59:00Z");
  await step(first.attempt, "DOC_CHECK", "2026-06-01T17:01:01Z");
  await db().query("UPDATE attempts SET deleted_at = now() WHERE id = $1", [deleted.attempt]);

  const checks = await plateChecks(db(), day, systemClock);

  // other runs on the same database leave their own passes that day
  const mine = [first, later, deleted, before].map((p) => p.attempt);
  expect(checks.filter((c) => mine.includes(c.attempt))).toEqual([
    expect.objectContaining({ attempt: later.attempt, lane: "IN-1", tag: later.plate, ...wrong }),
    expect.objectContaining({
      attempt: first.attempt,
      lane: "IN-1",
      tag: first.plate,
      ...missed,
      tries: [],
    }),
  ]);
});
