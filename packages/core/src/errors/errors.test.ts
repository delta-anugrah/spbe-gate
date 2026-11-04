// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { PROJECT } from "../config/project.js";
import { AppError, isAppError } from "./app-error.js";
import { CORE_ERROR_CODES, ERROR_CODES } from "./codes.js";
import { SAFE_MESSAGES, toErrorResponse } from "./mapper.js";
import { PROJECT_ERROR_CODES } from "./project-codes.js";

describe("errors", () => {
  it("brand survives a second copy of the module", () => {
    const copy = { [Symbol.for(`${PROJECT}.AppError`)]: true, code: "NOT_FOUND" };
    expect(isAppError(copy)).toBe(true);
    expect(isAppError(new Error("x"))).toBe(false);
    expect(isAppError(null)).toBe(false);
    expect(isAppError(new AppError("NOT_FOUND", "x"))).toBe(true);
  });

  it("keeps project codes apart from core codes, each an error status with a message", () => {
    for (const [code, status] of Object.entries<number>(PROJECT_ERROR_CODES)) {
      expect(Object.keys(CORE_ERROR_CODES)).not.toContain(code);
      expect(status).toBeGreaterThanOrEqual(400);
      expect(status).toBeLessThan(600);
    }
    for (const code of Object.keys(ERROR_CODES)) {
      expect(SAFE_MESSAGES[code as keyof typeof ERROR_CODES]).toBeTruthy();
    }
  });

  it("maps every code to its status", () => {
    for (const [code, status] of Object.entries(ERROR_CODES)) {
      const res = toErrorResponse(new AppError(code as keyof typeof ERROR_CODES, "m"), "r1");
      expect(res.status).toBe(status);
      expect(res.body.error.code).toBe(code);
    }
  });

  it("unknown error becomes generic 500 without its message", () => {
    const res = toErrorResponse(new Error("canary-123"), "r1");
    expect(res.status).toBe(500);
    expect(res.body).toEqual({
      error: { code: "INTERNAL", message: "Something went wrong.", requestId: "r1" },
    });
    expect(JSON.stringify(res)).not.toContain("canary-123");
  });

  it("never leaks an AppError message", () => {
    const res = toErrorResponse(new AppError("FORBIDDEN", "canary-456"), "r1");
    expect(JSON.stringify(res)).not.toContain("canary-456");
  });

  it("pg unique violation maps to 409", () => {
    const res = toErrorResponse(
      Object.assign(new Error("dup canary-789"), { code: "23505" }),
      "r1",
    );
    expect(res.status).toBe(409);
    expect(res.body.error.code).toBe("CONFLICT");
    expect(JSON.stringify(res)).not.toContain("canary-789");
  });

  it("maps other SQLSTATEs", () => {
    const status = (code: string) => toErrorResponse({ code }, "r").status;
    expect(status("23503")).toBe(409);
    expect(status("57P01")).toBe(503);
    expect(status("08006")).toBe(503);
    expect(status("42P01")).toBe(500);
    expect(status("ECONNRESET")).toBe(500);
  });

  it("validation lists fields only", () => {
    const err = new AppError("VALIDATION", "bad canary-1", {
      fields: [{ path: "amount", code: "too_small", message: "secret" } as never],
    });
    const res = toErrorResponse(err, "r1");
    expect(res.status).toBe(400);
    expect(res.body.error.fields).toEqual([{ path: "amount", code: "too_small" }]);
    expect(Object.keys(res.body.error).sort()).toEqual(["code", "fields", "message", "requestId"]);
  });

  it("omits fields on non-validation errors", () => {
    const err = new AppError("CONFLICT", "x", { fields: [{ path: "a", code: "b" }] });
    expect("fields" in toErrorResponse(err, "r").body.error).toBe(false);
  });

  it("an AppError with an unknown code falls back to INTERNAL", () => {
    const fake = { [Symbol.for(`${PROJECT}.AppError`)]: true, code: "TEAPOT", message: "canary-9" };
    const res = toErrorResponse(fake, "r1");
    expect(res.status).toBe(500);
    expect(res.body.error).toEqual({
      code: "INTERNAL",
      message: "Something went wrong.",
      requestId: "r1",
    });
  });

  it("keeps the cause", () => {
    const cause = new Error("root");
    expect(new AppError("INTERNAL", "x", { cause }).cause).toBe(cause);
  });
});
