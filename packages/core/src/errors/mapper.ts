// managed by project-template: change it upstream
import { isAppError, type FieldError } from "./app-error.js";
import { ERROR_CODES, type ErrorCode } from "./codes.js";
import { PROJECT_SAFE_MESSAGES } from "./project-codes.js";

export const SAFE_MESSAGES: Record<ErrorCode, string> = {
  ...PROJECT_SAFE_MESSAGES,
  VALIDATION: "The request is not valid.",
  UNAUTHENTICATED: "Authentication is required.",
  FORBIDDEN: "You are not allowed to do this.",
  NOT_FOUND: "The resource was not found.",
  CONFLICT: "The request conflicts with the current state.",
  IDEMPOTENCY_IN_PROGRESS: "A request with this idempotency key is still running.",
  IDEMPOTENCY_MISMATCH: "This idempotency key was used with a different request.",
  PAYLOAD_TOO_LARGE: "The request body is too large.",
  RATE_LIMITED: "Too many requests.",
  INTERNAL: "Something went wrong.",
  UNAVAILABLE: "The service is temporarily unavailable.",
};

export type ErrorResponse = {
  status: number;
  body: {
    error: {
      code: ErrorCode;
      message: string;
      requestId: string;
      fields?: FieldError[];
    };
  };
};

const SQLSTATE = /^[0-9A-Z]{5}$/;

// Detects a Postgres error by its SQLSTATE `code`, so core never imports pg.
function codeFromSqlState(err: unknown): ErrorCode | undefined {
  if (typeof err !== "object" || err === null) return undefined;
  const state = (err as { code?: unknown }).code;
  if (typeof state !== "string" || !SQLSTATE.test(state)) return undefined;
  if (state === "23505" || state === "23503") return "CONFLICT";
  if (state === "57P01" || state.startsWith("08")) return "UNAVAILABLE";
  return undefined;
}

function isErrorCode(value: unknown): value is ErrorCode {
  return typeof value === "string" && Object.hasOwn(ERROR_CODES, value);
}

export function errorCodeOf(err: unknown): ErrorCode {
  if (isAppError(err)) return isErrorCode(err.code) ? err.code : "INTERNAL";
  return codeFromSqlState(err) ?? "INTERNAL";
}

export function toErrorResponse(err: unknown, requestId: string): ErrorResponse {
  const code = errorCodeOf(err);
  const fields = isAppError(err) && code === "VALIDATION" ? err.fields : undefined;
  const error = { code, message: SAFE_MESSAGES[code], requestId };
  return {
    status: ERROR_CODES[code],
    body: {
      error: fields
        ? { ...error, fields: fields.map(({ path, code: c }) => ({ path, code: c })) }
        : error,
    },
  };
}
