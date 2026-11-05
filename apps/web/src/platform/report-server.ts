// managed by project-template: change it upstream
import "server-only";
import { mapStack } from "./map-stack";
import type { Limiter } from "./rate-limit";
import {
  MAX_BODY_BYTES,
  MAX_DIGEST_CHARS,
  MAX_MESSAGE_CHARS,
  MAX_STACK_CHARS,
} from "./report-limits";
import { SCRUB_MARGIN, scrubLine, scrubText } from "./scrub";

export interface ReportFields {
  err: Error & { at?: string };
  digest?: string;
}

export interface ReportLogger {
  error(fields: ReportFields, msg: string): void;
}

export interface ClientErrorDeps {
  logger: ReportLogger;
  mapsDir: string;
  limiter: Limiter;
  /** One key for every client, charged only for well-formed reports that passed the per-client limit. */
  globalLimiter: Limiter;
}

interface Report {
  message: string;
  stack?: string | undefined;
  digest?: string | undefined;
}

const STATUS = { accepted: 204, badRequest: 400, tooLarge: 413, tooMany: 429 } as const;
const MAX_CLIENT_KEY_CHARS = 64;
const UNKNOWN_CLIENT = "unknown";
const FALLBACK_TYPE = "FrontendError";
const GLOBAL_KEY = "all";
// Only native names reach err.type; any other name a client sends would make a new error group (and alert).
const NATIVE_TYPES = new Set([
  "Error",
  "TypeError",
  "RangeError",
  "ReferenceError",
  "SyntaxError",
  "EvalError",
  "URIError",
  "AggregateError",
  "ChunkLoadError",
  "UnhandledRejection",
]);
const LEADING_TYPE = /^([A-Za-z_$][\w$]{0,63})(?::|$)/;

const reply = (status: number) => new Response(null, { status });

/** The address the nearest proxy appended; without a trusted proxy the header is client-controlled (see docs/TODO.md). */
function clientKey(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim();
  return forwarded ? forwarded.slice(0, MAX_CLIENT_KEY_CHARS) : UNKNOWN_CLIENT;
}

/** The body as text, or null once it passes the byte limit (read in chunks so a lying length header cannot help). */
async function readCapped(request: Request): Promise<string | null> {
  if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) return null;
  const reader = request.body?.getReader();
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return Buffer.concat(chunks).toString("utf8");
    size += value.byteLength;
    if (size > MAX_BODY_BYTES) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
}

function optionalString(value: unknown): string | undefined | null {
  if (value === undefined || typeof value === "string") return value;
  return null;
}

function parseReport(text: string): Report | undefined {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return undefined;
  }
  if (typeof data !== "object" || data === null || Array.isArray(data)) return undefined;
  const { message, stack, digest } = data as Record<string, unknown>;
  const stackText = optionalString(stack);
  const digestText = optionalString(digest);
  if (typeof message !== "string" || stackText === null || digestText === null) return undefined;
  return { message, stack: stackText, digest: digestText };
}

/** An error whose class name is the browser error's native type (else FrontendError), so err.type groups reports. */
function namedError(
  stack: string | undefined,
  message: string,
  at: string | undefined,
): Error & { at?: string } {
  const leading = stack === undefined ? undefined : LEADING_TYPE.exec(stack)?.[1];
  const type = leading !== undefined && NATIVE_TYPES.has(leading) ? leading : FALLBACK_TYPE;
  const Named = { [type]: class extends Error {} }[type] ?? Error;
  const err: Error & { at?: string } = new Named(message);
  if (stack === undefined) delete err.stack;
  else err.stack = stack;
  // An own `at` (even undefined) tells the logger not to derive one from a browser stack.
  err.at = at;
  return err;
}

async function logReport(report: Report, deps: ClientErrorDeps): Promise<void> {
  // The margin keeps an email that crosses the stack limit whole until it is scrubbed.
  const rawStack = report.stack?.slice(0, MAX_STACK_CHARS + SCRUB_MARGIN);
  const mapped = rawStack === undefined ? undefined : await mapStack(rawStack, deps.mapsDir);
  const stack = mapped && scrubText(mapped.stack, MAX_STACK_CHARS);
  const message = scrubLine(report.message, MAX_MESSAGE_CHARS);
  const digest = report.digest && scrubLine(report.digest, MAX_DIGEST_CHARS);
  deps.logger.error(
    { err: namedError(stack, message, mapped?.at), ...(digest ? { digest } : {}) },
    "client error",
  );
}

/** Takes one browser error report: 204 when logged, 400 for a bad body, 413 for a big one, 429 over a limit. */
export async function handleClientError(
  request: Request,
  deps: ClientErrorDeps,
): Promise<Response> {
  if (!deps.limiter.allow(clientKey(request))) return reply(STATUS.tooMany);
  const text = await readCapped(request);
  if (text === null) return reply(STATUS.tooLarge);
  const report = parseReport(text);
  if (!report) return reply(STATUS.badRequest);
  if (!deps.globalLimiter.allow(GLOBAL_KEY)) return reply(STATUS.tooMany);
  await logReport(report, deps);
  return reply(STATUS.accepted);
}
