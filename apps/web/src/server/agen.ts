import "server-only";

import { readFile } from "node:fs/promises";

import { loadProcessConfig } from "@spbe-gate/core";
import { z } from "zod";

import type { TagSide } from "../lib/rfid";
import { frontendLogger } from "../platform/frontend-log";
import { HTTP, Problem } from "./http";

export const AGEN_TIMEOUT_MS = 45_000; // an activation calls the cloud, so it can take a while
const STATUS_TIMEOUT_MS = 5_000; // the status is local: a silent agent is a down agent
const REASON_MAX = 300;
const ALARMS_MAX = 50;

const text = z.string().min(1).max(REASON_MAX);
const refusal = z.object({ message: text });
const when = z.string().min(1).nullable();

const statusIn = z
  .object({
    activated: z.boolean(),
    name: text.nullable(),
    kind: text.nullable(),
    server: z.string().max(REASON_MAX),
    certificate_expires_at: when,
    last_report_at: when,
    // an older agent sends neither: absent reads as never
    last_documents_pull_at: when.optional(),
    last_master_pull_at: when.optional(),
    queue_size: z.number().int().nonnegative(),
    alarms: z.array(text).max(ALARMS_MAX),
  })
  .transform(
    ({
      certificate_expires_at,
      last_report_at,
      last_documents_pull_at,
      last_master_pull_at,
      queue_size,
      ...rest
    }) => ({
      ...rest,
      certificateExpiresAt: certificate_expires_at,
      lastReportAt: last_report_at,
      lastDocumentsPullAt: last_documents_pull_at ?? null,
      lastMasterPullAt: last_master_pull_at ?? null,
      queueSize: queue_size,
    }),
  );

const activatedIn = z
  .object({ name: text, certificate_expires_at: text })
  .transform(({ name, certificate_expires_at }) => ({
    name,
    certificateExpiresAt: certificate_expires_at,
  }));

export type AgenStatus = z.output<typeof statusIn>;

const down = (): Problem => new Problem(HTTP.BAD_GATEWAY, "AGEN_DOWN");

/** The agent's serah token, read on every call (never cached, never logged); unreadable or empty: the agent counts as down. */
async function token(): Promise<string> {
  const file = loadProcessConfig().AGEN_TOKEN_FILE;
  if (!file) throw down();
  const value = await readFile(file, "utf8").catch((error: NodeJS.ErrnoException) => {
    frontendLogger().warn({ code: error.code }, "agent token file unreadable"); // the errno only: missing or permissions, never the path or the token
    return "";
  });
  if (!value.trim()) throw down();
  return value.trim();
}

// the agent's names until 1.5.x: asked when it answers 404 to the new one
const OLD_PATHS: Readonly<Record<string, string>> = {
  "/documents/lookup": "/dokumen/cek",
  "/documents/sync": "/dokumen/tarik",
  "/rfid-tags": "/master/daftar_tag",
};

/** The agent's answer, or AGEN_DOWN: unreachable, too slow or not JSON are all the same to the person at the screen. */
async function ask(
  path: string,
  init: { method: string; body?: unknown },
  timeoutMs: number,
): Promise<{ status: number; json: unknown }> {
  const bearer = await token();
  try {
    const res = await fetch(`${loadProcessConfig().AGEN_URL}/v1/agent${path}`, {
      method: init.method,
      headers: {
        Authorization: `Bearer ${bearer}`,
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: AbortSignal.timeout(timeoutMs),
      redirect: "manual",
    });
    const old = OLD_PATHS[path];
    if (res.status === HTTP.NOT_FOUND && old) return await ask(old, init, timeoutMs);
    return { status: res.status, json: await res.json().catch(() => undefined) }; // a 401 or 429 may have no body
  } catch {
    throw down();
  }
}

/** `json` as `schema` says; an answer outside the contract is an agent we cannot trust (SEC-1). */
function expectShape<T>(schema: z.ZodType<T>, json: unknown): T {
  const result = schema.safeParse(json);
  if (!result.success) throw down();
  return result.data;
}

export async function agenStatus(timeoutMs: number = STATUS_TIMEOUT_MS): Promise<AgenStatus> {
  const { status, json } = await ask("/status", { method: "GET" }, timeoutMs);
  if (status !== HTTP.OK) throw down();
  return expectShape(statusIn, json);
}

export const CEK_TIMEOUT_MS = 3_500; // the operator waits at the form: past this, save as not checked
const STATUS_DOKUMEN = z.enum(["OPEN", "IN_USE", "CONSUMED", "CANCELLED"]);
const cekIn = z.union([
  z.object({ online: z.literal(false) }),
  z.object({
    online: z.literal(true),
    ada: z.boolean(),
    di_spbe_ini: z.boolean(),
    status: STATUS_DOKUMEN.nullable(),
    spbe_nama: text.nullable(),
    // an Import Excel draft the cloud has not sent yet (bpt 0.0.134, agen-lokasi 1.4.1); an older agent leaves it out
    belum_lengkap: z.boolean().optional(),
  }),
]);
export type CekDokumen = z.output<typeof cekIn>;

/** Whether the cloud already has this SPA/LO number at any SPBE (agen-lokasi asks it); any failure is `{online: false}`, never an error. */
export async function cekDokumen(
  type: string,
  number: string,
  timeoutMs: number = CEK_TIMEOUT_MS,
): Promise<CekDokumen> {
  try {
    const { status, json } = await ask(
      "/documents/lookup",
      { method: "POST", body: { type, number } },
      timeoutMs,
    );
    if (status !== HTTP.OK) return { online: false };
    const result = cekIn.safeParse(json);
    return result.success ? result.data : { online: false };
  } catch {
    return { online: false };
  }
}

export async function agenAktivasi(
  kode: string,
  timeoutMs: number = AGEN_TIMEOUT_MS,
): Promise<{ name: string; certificateExpiresAt: string }> {
  const { status, json } = await ask(
    "/activation",
    { method: "POST", body: { code: kode } },
    timeoutMs,
  );
  if (status === HTTP.CREATED) return expectShape(activatedIn, json);
  if (status === HTTP.UNPROCESSABLE) {
    throw new Problem(HTTP.UNPROCESSABLE, "ACTIVATION_FAILED", {
      message: expectShape(refusal, json).message,
    });
  }
  if (status === HTTP.CONFLICT || status === HTTP.TOO_MANY) {
    const said = refusal.safeParse(json);
    if (!said.success) throw new Problem(HTTP.CONFLICT, "ACTIVATION_BUSY_RETRY");
    throw new Problem(HTTP.CONFLICT, "ACTIVATION_BUSY", { message: said.data.message });
  }
  throw down();
}

const giIn = z.object({ gi_number: z.string().regex(/^[A-Za-z0-9._/-]{1,64}$/) });
export type GiAnswer = z.output<typeof giIn>;

/** The cloud's Good Issue for a counted agent truck (bpt.spbe.gi, through the agent): its number, or AGEN_DOWN on anything else. Called only with Setelan Gate's gi_cloud on: the agent's relay is not built yet. */
export async function agenGi(body: object, timeoutMs: number): Promise<GiAnswer> {
  const { status, json } = await ask("/gi", { method: "POST", body }, timeoutMs);
  if (status !== HTTP.OK) throw down();
  return expectShape(giIn, json);
}

const TAG_TIMEOUT_MS = 20_000; // the agent asks the cloud, which may be slow
const daftarTagIn = z.union([
  z.object({ online: z.literal(false) }),
  z.object({ online: z.literal(true), hasil: z.literal("baru"), id: z.uuid() }),
  z.object({ online: z.literal(true), hasil: z.literal("sudah") }),
  z.object({
    online: z.literal(true),
    hasil: z.literal("tolak"),
    alasan: z.enum(["tag-dipakai", "tag-ada", "sisi-dipakai", "kendaraan-tidak-ada", "batas"]),
  }),
]);
export type DaftarTag = z.output<typeof daftarTagIn>;
// tid stays out until the gate's reader reports one: never sent made up; sisi: the truck's side
export type TagBody = { vehicle_id: string; epc: string; oleh?: string; sisi?: TagSide };

/** The cloud registers a tag on a vehicle first (bpt, through the agent); `{online: false}` when the cloud is out of reach, AGEN_DOWN when the agent is. */
export async function agenDaftarTag(
  body: TagBody,
  timeoutMs: number = TAG_TIMEOUT_MS,
): Promise<DaftarTag> {
  const { status, json } = await ask("/rfid-tags", { method: "POST", body }, timeoutMs);
  if (status !== HTTP.OK) throw down();
  return expectShape(daftarTagIn, json);
}

const PULL_TIMEOUT_MS = 20_000; // the agent waits up to 15 s for its round to finish
const pulledIn = z.object({
  done: z.boolean(),
  // the masters' last round (companies, vehicles, crews, tags); an older agent sends none
  master: z.enum(["ok", "unsupported", "failed"]).nullable().optional(),
});
export type Pulled = z.output<typeof pulledIn>;

/** The sidebar's "Tarik data": the agent pulls SPA/LO and the masters from the cloud now; `done` false while that round still runs. Its 409/429 text goes to the person. */
export async function agenTarikDokumen(timeoutMs: number = PULL_TIMEOUT_MS): Promise<Pulled> {
  const { status, json } = await ask("/documents/sync", { method: "POST" }, timeoutMs);
  if (status === HTTP.OK) return expectShape(pulledIn, json);
  if (status === HTTP.CONFLICT || status === HTTP.TOO_MANY) {
    throw new Problem(status, "PULL_REFUSED", { message: expectShape(refusal, json).message });
  }
  throw down();
}
