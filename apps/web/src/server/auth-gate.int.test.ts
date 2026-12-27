import { newId } from "@spbe-gate/core";
import { NextRequest, NextResponse } from "next/server";
import { afterAll, describe, expect, it, vi } from "vitest";

import { proxy } from "../proxy";
import { authorize } from "./auth-gate";
import { db } from "./db";
import { createRole, saveMatrix } from "./roles";
import { sign, SESSION_COOKIE, STAFF_HEADER } from "./session";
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

/** What the proxy answers the request (a POST) to `path`: the HTTP status it refuses with, or 200 when it lets it through. */
async function post(cookie: string, path: string, method = "POST"): Promise<number> {
  const request = new NextRequest(`http://localhost${path}`, {
    method,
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
    expect(await post(cookie, `/api/v1/documents/${DOC}`, "PATCH")).toBe(403);
    expect(await post(cookie, `/api/documents/${DOC}/cancel`)).toBe(403);
  });

  it("each action opens its own path only", async () => {
    const cookie = await signedInWith(["ubah"]);
    expect(await post(cookie, `/api/v1/documents/${DOC}`, "PATCH")).toBe(200);
    expect(await post(cookie, `/api/documents/${DOC}/cancel`)).toBe(403);
    expect(await post(cookie, "/api/documents")).toBe(403);
  });
});

describe("a path that would move on the way to the edge", () => {
  it("is refused 404 before any role check when a decoded segment holds '/', '\\' or NUL", async () => {
    const cookie = await signedInWith(["buat_manual"]);
    for (const path of [
      "/api/documents/x%2f..%2f..%2fio/barriers/IN-1/close",
      "/api/documents/x%5c..%5cio",
      "/api/documents/x%00",
    ])
      expect(await post(cookie, path), path).toBe(404);
    expect(await post(cookie, "/api/documents")).toBe(200);
  });

  it("judges /api/v1/x as /api/x, sneaky spellings of either included", async () => {
    const cookie = await signedInWith(["buat_manual"]);
    expect(await post(cookie, "/api/v1/documents")).toBe(200);
    expect(await post(cookie, "/api/v1/io/barriers/IN-1/close")).toBe(403);
    expect(await post(cookie, "/api/v1/documents/x%2f..%2f..%2fio")).toBe(404);
    for (const path of ["/api/%761/documents", "/api/V1/documents", "/api/v1/v1/documents"])
      expect(await post(cookie, path), path).toBe(403);
  });

  it("the proxy passes /api/v1/x on (next.config.ts rewrites it) with the staff it signed in, never one the caller sent", async () => {
    const cookie = await signedInWith(["buat_manual"]);
    const answer = await proxy(
      new NextRequest("http://localhost/api/v1/documents?a=1", {
        method: "POST",
        headers: { cookie: `${SESSION_COOKIE}=${cookie}`, [STAFF_HEADER]: "forged" },
      }),
    );
    expect(answer.headers.get("x-middleware-rewrite")).toBeNull(); // a rewrite here is a 500 behind HTTPS
    const staff = answer.headers.get(`x-middleware-request-${STAFF_HEADER}`);
    expect(staff).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("judges %2e%2e as the path it becomes, never as the path it is written under", async () => {
    const cookie = await signedInWith(["buat_manual"]);
    // the URL folds %2e%2e as it does .. (WHATWG): this is a POST to /api/io/barriers/IN-1/close
    for (const path of ["/api/documents/%2e%2e/io/barriers/IN-1/close", "/api/documents/%2E%2E"])
      expect(await post(cookie, path), path).not.toBe(200);
  });
});

/** Where the proxy sends a GET of `path`: its redirect target (path and query), or null when it lets it through. */
async function landing(cookie: string | null, path: string): Promise<string | null> {
  const headers: Record<string, string> = cookie ? { cookie: `${SESSION_COOKIE}=${cookie}` } : {};
  const answer = await authorize(new NextRequest(`http://localhost${path}`, { headers }));
  if (!(answer instanceof NextResponse)) return null;
  const to = new URL(answer.headers.get("location") ?? "");
  return to.pathname + to.search;
}

describe("where the app opens", () => {
  it("signs in from the home page or START with no next, so the sign-in lands on the gate", async () => {
    expect(await landing(null, "/")).toBe("/login");
    expect(await landing(null, "/mulai")).toBe("/login");
    expect(await landing(null, "/logbook")).toBe("/login?next=%2Flogbook");
  });

  it("answers a voice clip with the clip for any role, never with a redirect to its page", async () => {
    const cookie = await signedInWith([]);
    expect(await landing(cookie, "/suara/eja_a.mp3")).toBeNull();
    expect(await landing(cookie, "/suarakan")).not.toBeNull();
  });

  it("sends START on to a page the role may open", async () => {
    const cookie = await signedInWith([]); // dokumen only: no gate, so Face ID
    expect(await landing(cookie, "/mulai")).toBe("/");
  });
});
