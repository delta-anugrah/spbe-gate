// managed by project-template: change it upstream
import { PROJECT } from "../config/project.js";
import type { ErrorCode } from "./codes.js";

export type FieldError = { path: string; code: string };

// Symbol.for is global, so the brand survives duplicate copies of this module.
const BRAND = Symbol.for(`${PROJECT}.AppError`);

export class AppError extends Error {
  readonly code: ErrorCode;
  readonly fields?: FieldError[];
  readonly [BRAND] = true;

  constructor(
    code: ErrorCode,
    message: string,
    options: { fields?: FieldError[]; cause?: unknown } = {},
  ) {
    super(message, options.cause === undefined ? undefined : { cause: options.cause });
    this.name = "AppError";
    this.code = code;
    if (options.fields) this.fields = options.fields;
  }
}

export function isAppError(value: unknown): value is AppError {
  return typeof value === "object" && value !== null && BRAND in value;
}
