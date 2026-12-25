import { expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { allowed } from "./access";
import type { Actions, Grants } from "./permissions";

const ID = "0190f000-0000-7000-8000-000000000001";

it("leaves deleting documents, visits and passes to a Developer alone, whatever a role holds", () => {
  const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
  const actions: Actions = Object.fromEntries(
    FEATURES.flatMap((f) => (f.actions ? [[f.code, Object.keys(f.actions)]] : [])),
  );
  const holder = { role: "GATE_KEEPER", actions };
  for (const kind of ["documents", "visits", "logbook"]) {
    const path = `/api/${kind}/${ID}`;
    expect(allowed(holder, all, "DELETE", path), path).toBe(false);
    expect(allowed("DEVELOPER", {}, "DELETE", path), path).toBe(true);
  }
  expect(allowed(holder, all, "PATCH", `/api/documents/${ID}`)).toBe(true); // ubah stays
});
