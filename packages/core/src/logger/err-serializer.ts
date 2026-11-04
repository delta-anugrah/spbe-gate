// managed by project-template: change it upstream
import { relative } from "node:path";
import { fileURLToPath } from "node:url";
import { isAppError } from "../errors/app-error.js";

export type SerializedError = {
  type: string;
  message: string;
  stack?: string;
  at?: string;
  cause?: SerializedError;
};

const MAX_CAUSE_DEPTH = 5;
const FRAME = /(?:\(|at )(?<file>(?:file:\/\/)?[^()\s]+):(?<line>\d+):\d+\)?$/;

function framePath(raw: string): string {
  return raw.startsWith("file://") ? fileURLToPath(raw) : raw;
}

function firstAppFrame(stack: string, repoRoot: string): string | undefined {
  for (const line of stack.split("\n").slice(1)) {
    const { file, line: lineNo } = FRAME.exec(line.trim())?.groups ?? {};
    if (!file || !lineNo) continue;
    if (file.startsWith("node:") || file.includes("node_modules")) continue;
    return `${relative(repoRoot, framePath(file))}:${lineNo}`;
  }
  return undefined;
}

/** An error may carry its own `at` (even an undefined one) when its stack is not a Node stack, as a browser report's is. */
function atOf(err: object, stack: unknown, repoRoot: string): unknown {
  if (Object.hasOwn(err, "at")) return (err as { at?: unknown }).at;
  return typeof stack === "string" ? firstAppFrame(stack, repoRoot) : undefined;
}

function typeOf(err: object): string {
  if (isAppError(err)) return `AppError:${String(err.code)}`;
  return err.constructor?.name ?? "Object";
}

function serializeAt(err: unknown, repoRoot: string, depth: number): SerializedError {
  if (typeof err !== "object" || err === null) {
    return { type: err === null ? "null" : typeof err, message: String(err) };
  }
  const { message, stack, cause } = err as { message?: unknown; stack?: unknown; cause?: unknown };
  const out: SerializedError = {
    type: typeOf(err),
    message: typeof message === "string" ? message : "",
  };
  if (typeof stack === "string") out.stack = stack;
  const at = atOf(err, stack, repoRoot);
  if (typeof at === "string" && at) out.at = at;
  if (cause !== undefined && depth < MAX_CAUSE_DEPTH) {
    out.cause = serializeAt(cause, repoRoot, depth + 1);
  }
  return out;
}

export function serializeError(err: unknown, repoRoot: string): SerializedError {
  return serializeAt(err, repoRoot, 0);
}
