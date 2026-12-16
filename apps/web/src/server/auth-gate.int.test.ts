import { newId } from "@spbe-gate/core";
import { NextRequest, NextResponse } from "next/server";
import { afterAll, describe, expect, it, vi } from "vitest";

import { authorize } from "./auth-gate";
import { db } from "./db";
import { createRole, saveMatrix } from "./roles";
import { sign, SESSION_COOKIE } from "./session";
import { newStaff } from "./testing";

// doc_check is one switch for the whole test DB, flipped by the gate-settings files running beside this one
vi.mock("./page-settings", () => ({ disabledFeatures: () => Promise.resolve(new Set<string>()) }));

const BY = newId();
const DOC = newId();
// not the 'Uji %' names other files clean up while this one runs
const MINE = "NOT built_in AND name LIKE 'Gerbang %'";
const letters = (n: number): string =>
  Array.from({ length: n }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join(
    "",
  );

/** A made role holding dokumen VIEW and exactly these actions, and a staff signed in with it. */
async function signedInWith(actions: string[]): Promise<string> {
  const role = await createRole(db(), BY, {
    name: `Gerbang ${letters(8)}`,
    codePrefix: letters(4),
  });
  const ticks = actions.map((action) => ({
    role: role.code,
    feature: "dokumen",
    action,
    on: true,
  }));
  await saveMatrix(db(), BY, [{ role: role.code, feature: "dokumen", level: "VIEW" }], ticks);
  const staff = await newStaff(role.code, "135790");
  return sign(staff.id, role.code);
}

/** What the proxy answers a POST to `path`: the HTTP status it refuses with, or 200 when it lets it through. */
async function post(cookie: string, path: string): Promise<number> {
  const request = new NextRequest(`http://localhost${path}`, {
    method: "POST",
    headers: { cookie: `${SESSION_COOKIE}=${cookie}` },
  });
  const answer = await authorize(request);
  return answer instanceof NextResponse ? answer.status : 200;
}

afterAll(async () => {
  await db().query(`DELETE FROM users WHERE role IN (SELECT code FROM roles WHERE ${MINE})`);
  await db().query(`DELETE FROM roles WHERE ${MINE}`);
  await db().end();
});

describe("document actions at the proxy", () => {
  it("a role with buat_manual only makes a document, but neither edits nor cancels one", async () => {
    const cookie = await signedInWith(["buat_manual"]);
    expect(await post(cookie, "/api/documents")).toBe(200);
    expect(await post(cookie, `/api/documents/${DOC}/edit`)).toBe(403);
    expect(await post(cookie, `/api/documents/${DOC}/cancel`)).toBe(403);
  });

  it("each action opens its own path only", async () => {
    const cookie = await signedInWith(["ubah"]);
    expect(await post(cookie, `/api/documents/${DOC}/edit`)).toBe(200);
    expect(await post(cookie, `/api/documents/${DOC}/cancel`)).toBe(403);
    expect(await post(cookie, "/api/documents")).toBe(403);
  });
});
