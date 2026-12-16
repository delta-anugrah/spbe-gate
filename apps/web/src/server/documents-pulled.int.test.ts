import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { pulledAt } from "./documents";

afterAll(() => db().end());

describe("pulled at", () => {
  it("is null before the first pull, then the site's wall time", async () => {
    const set = "UPDATE sync_state SET value = $1 WHERE key = 'docs_pulled_at'";
    await db().query(set, [""]);
    expect(await pulledAt(db())).toEqual({ at: null });
    await db().query(set, ["2026-12-16T03:04:05+00:00"]);
    expect(await pulledAt(db())).toEqual({ at: "10:04" });
  });
});
