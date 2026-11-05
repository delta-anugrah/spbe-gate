// managed by project-template: change it upstream
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { createRateLimiter, type Limiter } from "./rate-limit";
import {
  MAX_BODY_BYTES,
  MAX_STACK_CHARS,
  REPORT_WINDOW_MS,
  REPORTS_PER_MINUTE_PER_CLIENT,
  REPORTS_PER_MINUTE_TOTAL,
} from "./report-limits";
import { handleClientError, type ReportFields, type ReportLogger } from "./report-server";

let logged: ReportFields[] = [];
let mapsDir = "";
const logger: ReportLogger = { error: (fields) => void logged.push(fields) };
const open: Limiter = { allow: () => true };
const shut: Limiter = { allow: () => false };

function post(body: string, headers: Record<string, string> = {}): Request {
  return new Request("http://web.test/client-errors", { method: "POST", body, headers });
}

const run = (request: Request, limiter = open, globalLimiter = open) =>
  handleClientError(request, { logger, mapsDir, limiter, globalLimiter });

beforeEach(() => {
  logged = [];
  mapsDir = mkdtempSync(join(tmpdir(), "report-"));
});

describe("handleClientError", () => {
  it("answers 204 and logs one error for a valid report", async () => {
    const response = await run(
      post(JSON.stringify({ message: "boom", stack: "TypeError: boom", digest: "d1" })),
    );
    expect(response.status).toBe(204);
    expect(logged).toHaveLength(1);
    expect(logged[0]?.err.message).toBe("boom");
    expect(logged[0]?.err.constructor.name).toBe("TypeError");
    expect(logged[0]?.digest).toBe("d1");
  });

  it("reporter rejects hostile input", async () => {
    const tooBig = JSON.stringify({ message: "x".repeat(MAX_BODY_BYTES) });
    expect((await run(post(tooBig))).status).toBe(413);
    const lying = post("{}", { "content-length": String(MAX_BODY_BYTES + 1) });
    expect((await run(lying)).status).toBe(413);
    expect((await run(post("{not json"))).status).toBe(400);
    expect((await run(post("[]"))).status).toBe(400);
    expect((await run(post(JSON.stringify({ stack: "no message" })))).status).toBe(400);
    expect((await run(post(JSON.stringify({ message: 5 })))).status).toBe(400);
    expect((await run(post(JSON.stringify({ message: "m", stack: ["x"] })))).status).toBe(400);
    expect((await run(post(JSON.stringify({ message: "m" })), shut)).status).toBe(429);
    expect(logged).toHaveLength(0);
  });

  it("escapes newlines in the message and the digest", async () => {
    await run(post(JSON.stringify({ message: "a\nb\r\nc", digest: "d\n1" })));
    expect(logged[0]?.err.message).toBe("a\\nb\\nc");
    expect(logged[0]?.digest).toBe("d\\n1");
  });

  it("scrubs emails and long digit runs from message and stack", async () => {
    const stack = "Error: x\n    at mail me@mail.example.test 123456789012";
    await run(post(JSON.stringify({ message: "me@mail.example.test 123456789012", stack })));
    const text = `${logged[0]?.err.message}\n${logged[0]?.err.stack}`;
    expect(text).not.toMatch(/mail\.example\.test|123456789012/);
  });

  it("scrubs an email that crosses the stack limit", async () => {
    const stack = `${"x".repeat(MAX_STACK_CHARS - 5)}ana@mail.example.test`;
    await run(post(JSON.stringify({ message: "m", stack })));
    expect(logged[0]?.err.stack).not.toContain("ana");
  });

  it("keeps the raw stack and sets no at when a path climbs out of the maps directory", async () => {
    writeFileSync(join(mapsDir, "..", "outside.js.map"), "{}");
    const stack = "Error: x\n    at run (http://web.test/_next/static/../outside.js:1:1)";
    await run(post(JSON.stringify({ message: "x", stack })));
    expect(logged[0]?.err.stack).toBe(stack);
    expect(logged[0]?.err.at).toBeUndefined();
    expect("at" in (logged[0]?.err ?? {})).toBe(true);
  });

  it("names only native error types and calls every other type FrontendError", async () => {
    for (const type of ["ChunkLoadError", "PaymentError", "x".repeat(40)]) {
      await run(post(JSON.stringify({ message: "m", stack: `${type}: m` })));
    }
    expect(logged.map((line) => line.err.constructor.name)).toEqual([
      "ChunkLoadError",
      "FrontendError",
      "FrontendError",
    ]);
  });

  it("caps well-formed reports across all clients after the per-client limit", async () => {
    const clock = { now: () => new Date(0) };
    const limits = (limit: number) =>
      createRateLimiter({ limit, windowMs: REPORT_WINDOW_MS, clock });
    const perClient = limits(REPORTS_PER_MINUTE_PER_CLIENT);
    const total = limits(REPORTS_PER_MINUTE_TOTAL);
    const body = JSON.stringify({ message: "m" });
    const from = (address: string) => ({ "x-forwarded-for": address });
    for (let i = 0; i < 200; i += 1) await run(post(body, from("192.0.2.1")), perClient, total);
    await run(post("{bad", from("192.0.2.3")), perClient, total);
    expect(logged).toHaveLength(REPORTS_PER_MINUTE_PER_CLIENT);
    expect((await run(post(body, from("192.0.2.2")), perClient, total)).status).toBe(204);
    expect(logged).toHaveLength(REPORTS_PER_MINUTE_PER_CLIENT + 1);
    for (let i = 0; i < REPORTS_PER_MINUTE_TOTAL; i += 1) {
      await run(post(body, from(`198.51.100.${i}`)), perClient, total);
    }
    expect(logged).toHaveLength(REPORTS_PER_MINUTE_TOTAL);
    expect((await run(post(body, from("203.0.113.9")), perClient, total)).status).toBe(429);
  });

  it("charges the global cap neither for a too large nor for a bad report", async () => {
    let charged = 0;
    const total: Limiter = { allow: () => ((charged += 1), true) };
    const tooBig = JSON.stringify({ message: "x".repeat(MAX_BODY_BYTES) });
    expect((await run(post(tooBig), open, total)).status).toBe(413);
    expect((await run(post("{bad"), open, total)).status).toBe(400);
    expect(charged).toBe(0);
    expect((await run(post(JSON.stringify({ message: "m" })), open, total)).status).toBe(204);
    expect(charged).toBe(1);
  });

  it("falls back to FrontendError when the stack names no usable type", async () => {
    await run(post(JSON.stringify({ message: "m", stack: "run@http://web.test/a.js:1:1" })));
    await run(post(JSON.stringify({ message: "m" })));
    expect(logged.map((line) => line.err.constructor.name)).toEqual([
      "FrontendError",
      "FrontendError",
    ]);
  });

  it("limits a client by the rightmost forwarded address", async () => {
    const seen: string[] = [];
    const recording: Limiter = { allow: (key: string) => (seen.push(key), true) };
    await run(post("{}", { "x-forwarded-for": "6.6.6.6, 10.0.0.1, 192.0.2.7" }), recording);
    await run(post("{}"), recording);
    expect(seen).toEqual(["192.0.2.7", "unknown"]);
  });

  it("maps a minified frame before logging", async () => {
    mkdirSync(join(mapsDir, "chunks"));
    const map = {
      version: 3,
      sources: ["turbopack:///[project]/apps/web/src/a.tsx"],
      names: [],
      mappings: "mGAAA",
    };
    writeFileSync(join(mapsDir, "chunks", "abc.js.map"), JSON.stringify(map));
    const stack = "Error: x\n    at run (http://web.test/_next/static/chunks/abc.js:1:100)";
    await run(post(JSON.stringify({ message: "x", stack })));
    expect(logged[0]?.err.at).toBe("apps/web/src/a.tsx:1");
  });
});
