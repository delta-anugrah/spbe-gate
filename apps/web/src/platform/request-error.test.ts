// managed by project-template: change it upstream
import { createLogger } from "@spbe-gate/core";
import { describe, expect, it } from "vitest";
import { requestErrorHandler } from "./request-error";

const CONFIG = {
  project: "demo",
  APP_ENV: "staging",
  release: "1.0.0+abc1234",
  LOG_LEVEL: "info",
} as const;
const REQUEST_ID = "0b6f8e0a-6a8c-4f3e-9d6b-2f1c3a4b5c6d";
const CONTEXT = {
  routerKind: "App Router",
  routePath: "/orders/[id]",
  routeType: "render",
  revalidateReason: undefined,
} as const;

function capture() {
  const lines: Record<string, unknown>[] = [];
  const destination = {
    write: (text: string) => void lines.push(JSON.parse(text) as Record<string, unknown>),
  };
  const logger = createLogger({ config: CONFIG, source: "frontend", destination });
  return { lines, onRequestError: requestErrorHandler(() => logger) };
}

describe("onRequestError", () => {
  it("logs a server error as source=frontend with the digest and the plan 3 fields", async () => {
    const { lines, onRequestError } = capture();
    const err = Object.assign(new TypeError("db down"), { digest: "4242" });
    const headers = { "x-request-id": REQUEST_ID, cookie: "session=secret-cookie" };
    await onRequestError(err, { path: "/orders/7?token=t0p", method: "GET", headers }, CONTEXT);
    expect(lines).toHaveLength(1);
    expect(lines[0]).toMatchObject({
      level: "error",
      source: "frontend",
      project: "demo",
      env: "staging",
      release: "1.0.0+abc1234",
      requestId: REQUEST_ID,
      route: "/orders/[id]",
      method: "GET",
      digest: "4242",
      msg: "server error",
    });
    expect(lines[0]?.err).toMatchObject({ type: "TypeError", message: "db down" });
    expect(JSON.stringify(lines[0])).not.toMatch(/secret-cookie|t0p|headers/);
  });

  it("makes a new request ID when the header is missing or not a UUID", async () => {
    const { lines, onRequestError } = capture();
    const request = { path: "/", method: "POST", headers: { "x-request-id": ["a", "b"] } };
    await onRequestError(new Error("x"), request, CONTEXT);
    expect(lines[0]?.requestId).toMatch(/^[0-9a-f-]{36}$/);
    expect(lines[0]).not.toHaveProperty("digest");
  });
});
