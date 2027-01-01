import "server-only";

import { newId, systemClock } from "@spbe-gate/core";

import { frontendLogger } from "../platform/frontend-log";
import { db } from "./db";
import { decodedPath, unversioned } from "./edge-path";
import { STAFF_HEADER } from "./session";
import { IN_SERVICE } from "./staff";

// Rows for the cloud's Pantau SPBE under the event_log switch: sign-ins and work done, never what a wrong sign-in typed.
type Did = { what: string; act?: "ADD" | "CHANGE" | "REMOVE"; lane?: string };
type Row = {
  code: "SIGN_IN" | "SIGN_OUT" | "STAFF_ACTION";
  data: object;
  staff: { id: string } | { code: string };
  source?: string;
  lane?: string | undefined;
};

const MINUTE_MS = 60_000;
type Rule = readonly [method: string, path: RegExp, did: Did];
const RULES: readonly Rule[] = [
  ["POST", /^\/api\/companies$/, { what: "COMPANY", act: "ADD" }],
  ["PATCH", /^\/api\/companies\/[^/]+$/, { what: "COMPANY", act: "CHANGE" }],
  ["DELETE", /^\/api\/companies\/[^/]+$/, { what: "COMPANY", act: "REMOVE" }],
  ["POST", /^\/api\/vehicles$/, { what: "VEHICLE", act: "ADD" }],
  ["PATCH", /^\/api\/vehicles\/[^/]+$/, { what: "VEHICLE", act: "CHANGE" }],
  ["DELETE", /^\/api\/vehicles\/[^/]+$/, { what: "VEHICLE", act: "REMOVE" }],
  ["PUT", /^\/api\/vehicles\/[^/]+\/tag$/, { what: "TAG", act: "ADD" }],
  ["DELETE", /^\/api\/vehicles\/[^/]+\/tag$/, { what: "TAG", act: "REMOVE" }],
  ["POST", /^\/api\/crews$/, { what: "CREW", act: "ADD" }],
  ["PUT", /^\/api\/crews\/[^/]+\/(consent|license)$/, { what: "CREW", act: "CHANGE" }],
  ["POST", /^\/api\/crews\/[^/]+\/enroll$/, { what: "CREW", act: "CHANGE" }],
  ["DELETE", /^\/api\/crews\/[^/]+\/face$/, { what: "CREW", act: "CHANGE" }],
  ["DELETE", /^\/api\/crews\/[^/]+$/, { what: "CREW", act: "REMOVE" }],
  ["POST", /^\/api\/documents$/, { what: "DOCUMENT", act: "ADD" }],
  ["PATCH", /^\/api\/documents\/[^/]+$/, { what: "DOCUMENT", act: "CHANGE" }],
  ["POST", /^\/api\/documents\/[^/]+\/cancel$/, { what: "DOCUMENT", act: "CHANGE" }],
  ["DELETE", /^\/api\/documents\/[^/]+$/, { what: "DOCUMENT", act: "REMOVE" }],
  ["POST", /^\/api\/lanes\/(?<lane>[A-Za-z0-9._-]{1,20})\/scan$/, { what: "SCAN" }],
  ["POST", /^\/api\/lanes\/(?<lane>[A-Za-z0-9._-]{1,20})\/reset$/, { what: "RESET" }],
  ["POST", /^\/api\/lanes\/(?<lane>[A-Za-z0-9._-]{1,20})\/skip-rest$/, { what: "SKIP_REST" }],
];

/** What this request changes of a master, a document or a lane's scan; null for every other one. */
export function didWhat(method: string, pathname: string): Did | null {
  const path = decodedPath(unversioned(pathname));
  if (path === null) return null;
  const rule = RULES.find(([m, rx]) => m === method && rx.test(path));
  if (rule === undefined) return null;
  const [, rx, did] = rule;
  const lane = rx.exec(path)?.groups?.["lane"];
  return lane === undefined ? did : { ...did, lane };
}

const INSERT = `INSERT INTO site_events (id, code, at, lane, source_id, data)
  SELECT $1, $2, $3, $4, $5, $6::jsonb || coalesce(
    (SELECT jsonb_build_object('who', u.code, 'name', u.name, 'role', r.name)
     FROM users u JOIN roles r ON r.code = u.role WHERE u.id::text = $7 OR u.code = $8), '{}')
  WHERE EXISTS (SELECT 1 FROM gate_settings WHERE key = 'event_log' AND enabled)
  ON CONFLICT (source_id) DO NOTHING`;

/** Stored only while the switch is on; a failure is logged and never reaches the person at the tablet. */
async function store({ code, data, staff, source, lane }: Row): Promise<void> {
  const id = newId();
  const who = "id" in staff ? [staff.id, null] : [null, staff.code];
  const row = [id, code, systemClock.now(), lane ?? null, source ?? `staff:${id}`];
  try {
    await db().query(INSERT, [...row, JSON.stringify(data), ...who]);
  } catch (error) {
    frontendLogger().warn({ kind: (error as Error).name }, "staff event not stored");
  }
}

export const signedIn = (id: string) =>
  store({ code: "SIGN_IN", data: { result: "ok" }, staff: { id } });

export const signedOut = (id: string) => store({ code: "SIGN_OUT", data: {}, staff: { id } });

/** A refused sign-in: named only when the code is a staff's, and one row a minute each, however many tries. */
export async function signInFailed(typed: string): Promise<void> {
  const sql = `SELECT code FROM users WHERE code = $1 AND ${IN_SERVICE}`;
  const found = await db()
    .query<{ code: string }>(sql, [typed])
    .catch(() => undefined);
  const code = found?.rows[0]?.code ?? "";
  const minute = Math.floor(systemClock.now().getTime() / MINUTE_MS);
  const source = `staff:wrong:${code}:${minute}`;
  await store({ code: "SIGN_IN", data: { result: "wrong" }, staff: { code }, source });
}

/** The answer as it is; once it says done, the staff's action is stored beside it: the tablet never waits for that. */
export async function recorded(req: Request, answer: Promise<Response>): Promise<Response> {
  const res = await answer;
  const did = res.ok ? didWhat(req.method, new URL(req.url).pathname) : null;
  const id = req.headers.get(STAFF_HEADER);
  if (did && id) {
    const { lane, ...data } = did;
    void store({ code: "STAFF_ACTION", data, staff: { id }, lane });
  }
  return res;
}
