import "server-only";

import { readFile } from "node:fs/promises";

import { loadProcessConfig } from "@spbe-gate/core";
import { z } from "zod";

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
    queue_size: z.number().int().nonnegative(),
    alarms: z.array(text).max(ALARMS_MAX),
  })
  .transform(({ certificate_expires_at, last_report_at, queue_size, ...rest }) => ({
    ...rest,
    certificateExpiresAt: certificate_expires_at,
    lastReportAt: last_report_at,
    queueSize: queue_size,
  }));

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

/** The agent's answer, or AGEN_DOWN: unreachable, too slow or not JSON are all the same to the person at the screen. */
async function ask(
  path: string,
  init: { method: string; body?: unknown },
  timeoutMs: number,
): Promise<{ status: number; json: unknown }> {
  const bearer = await token();
  try {
    const res = await fetch(`${loadProcessConfig().AGEN_URL}/agent/v1${path}`, {
      method: init.method,
      headers: {
        Authorization: `Bearer ${bearer}`,
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: AbortSignal.timeout(timeoutMs),
      redirect: "manual",
    });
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
