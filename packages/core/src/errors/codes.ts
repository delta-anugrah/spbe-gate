// managed by project-template: change it upstream
import { PROJECT_ERROR_CODES } from "./project-codes.js";

export const CORE_ERROR_CODES = {
  VALIDATION: 400,
  UNAUTHENTICATED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  CONFLICT: 409,
  IDEMPOTENCY_IN_PROGRESS: 409,
  IDEMPOTENCY_MISMATCH: 422,
  PAYLOAD_TOO_LARGE: 413,
  RATE_LIMITED: 429,
  INTERNAL: 500,
  UNAVAILABLE: 503,
} as const;

// Core codes come last, so a project code can never change what a core code means.
export const ERROR_CODES = { ...PROJECT_ERROR_CODES, ...CORE_ERROR_CODES } as const;

export type ErrorCode = keyof typeof ERROR_CODES;
