// managed by project-template: change it upstream
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { runWithContext } from "../context.js";
import { AppError } from "../errors/app-error.js";
import { serializeError } from "./err-serializer.js";
import { createLogger, type LoggerConfig } from "./logger.js";
import { findRepoRoot } from "./repo-root.js";

const REPO_ROOT = fileURLToPath(new URL("../../../../", import.meta.url));
const CONFIG: LoggerConfig = {
  project: "demo",
  APP_ENV: "staging",
  release: "1.2.3+abc1234",
  LOG_LEVEL: "info",
};

type Line = Record<string, unknown> & { err?: Record<string, unknown> };

function capture(config: LoggerConfig = CONFIG) {
  const lines: Line[] = [];
  const destination = { write: (msg: string) => void lines.push(JSON.parse(msg) as Line) };
  const logger = createLogger({ config, source: "api", destination, repoRoot: REPO_ROOT });
  return { lines, logger };
}

describe("createLogger", () => {
  it("every line has project env release source", () => {
    const { lines, logger } = capture();
    logger.info("hello");
    expect(lines[0]).toMatchObject({
      project: "demo",
      env: "staging",
      release: "1.2.3+abc1234",
      source: "api",
      msg: "hello",
    });
    expect(typeof lines[0]?.time).toBe("string");
  });

  it("request lines carry requestId and route from context", () => {
    const { lines, logger } = capture();
    runWithContext({ requestId: "r-1", route: "/orders/:id", method: "GET", tenantId: "t1" }, () =>
      logger.info("in request"),
    );
    logger.info("outside");
    expect(lines[0]).toMatchObject({
      requestId: "r-1",
      route: "/orders/:id",
      method: "GET",
      tenantId: "t1",
    });
    expect(lines[0]).not.toHaveProperty("userId");
    expect(lines[1]).not.toHaveProperty("requestId");
  });

  it("error line has err.type err.message err.stack and at file:line", () => {
    const { lines, logger } = capture();
    logger.error({ err: new AppError("CONFLICT", "taken") }, "failed");
    const err = lines[0]?.err;
    expect(err?.type).toBe("AppError:CONFLICT");
    expect(err?.message).toBe("taken");
    expect(String(err?.stack)).toContain("logger.test.ts");
    expect(err?.at).toMatch(/^packages\/core\/src\/logger\/logger\.test\.ts:\d+$/);
    expect(lines[0]?.errorCode).toBe("CONFLICT");
  });

  it("plain error has its class name and INTERNAL code", () => {
    const { lines, logger } = capture();
    logger.error(new TypeError("bad"));
    expect(lines[0]?.err?.type).toBe("TypeError");
    expect(lines[0]?.errorCode).toBe("INTERNAL");
  });

  it("cause chain is serialized", () => {
    const root = new RangeError("root");
    const err = new Error("top", { cause: new Error("middle", { cause: root }) });
    const out = serializeError(err, REPO_ROOT);
    expect(out.cause?.message).toBe("middle");
    expect(out.cause?.cause?.type).toBe("RangeError");
    expect(out.cause?.cause?.cause).toBeUndefined();
  });

  it("stops the cause chain after 5 levels", () => {
    let err: Error = new Error("e0");
    for (let i = 1; i <= 8; i += 1) err = new Error(`e${i}`, { cause: err });
    let depth = 0;
    let node = serializeError(err, REPO_ROOT).cause;
    while (node) {
      depth += 1;
      node = node.cause;
    }
    expect(depth).toBe(5);
  });

  it("redacts secrets in nested objects and errors", () => {
    const { lines, logger } = capture();
    logger.info({
      req: { headers: { authorization: "Bearer canary-a", cookie: "sid=canary-b" } },
      user: { password: "canary-c", email: "canary-d@x.io", phone: "canary-e" },
      call: { token: "canary-f", secret: "canary-g" },
    });
    logger.error({ err: Object.assign(new Error("boom"), { password: "canary-h" }) });
    const text = JSON.stringify(lines);
    expect(text).not.toMatch(/canary/);
    expect(lines[0]).toMatchObject({ user: { password: "[REDACTED]" } });
  });

  it("level is the label", () => {
    const { lines, logger } = capture();
    logger.error("x");
    logger.warn("y");
    expect(lines.map((line) => line.level)).toEqual(["error", "warn"]);
  });

  it("prod never logs debug", () => {
    const { lines, logger } = capture({ ...CONFIG, APP_ENV: "prod", LOG_LEVEL: "debug" });
    logger.debug("hidden");
    logger.info("shown");
    expect(logger.level).toBe("info");
    expect(lines.map((line) => line.msg)).toEqual(["shown"]);
  });

  it("debug works outside prod", () => {
    const { lines, logger } = capture({ ...CONFIG, LOG_LEVEL: "debug" });
    logger.debug("visible");
    expect(lines).toHaveLength(1);
  });
});

describe("serializeError", () => {
  it("handles values that are not errors", () => {
    expect(serializeError("plain", REPO_ROOT)).toMatchObject({ type: "string", message: "plain" });
  });

  it("an error that carries its own at keeps it, and an empty own at means none", () => {
    const withAt = Object.assign(new Error("x"), { at: "apps/web/src/page.tsx:7" });
    expect(serializeError(withAt, REPO_ROOT).at).toBe("apps/web/src/page.tsx:7");
    const noAt = Object.assign(new Error("x"), { at: undefined });
    expect(serializeError(noAt, REPO_ROOT)).not.toHaveProperty("at");
  });

  it("skips node_modules and node: frames for at", () => {
    const err = new Error("x");
    err.stack = [
      "Error: x",
      "    at inner (node:internal/process/task_queues:95:5)",
      `    at lib (${REPO_ROOT}node_modules/pg/lib/client.js:10:3)`,
      `    at handler (file://${REPO_ROOT}apps/api/src/orders/routes.ts:42:7)`,
    ].join("\n");
    expect(serializeError(err, REPO_ROOT).at).toBe("apps/api/src/orders/routes.ts:42");
  });
});

describe("repo root", () => {
  it("finds the workspace root from a sub-package directory", () => {
    const exists = (path: string) => path === "/work/shop/pnpm-workspace.yaml";
    expect(findRepoRoot("/work/shop/packages/core/src/logger", exists)).toBe("/work/shop");
    expect(findRepoRoot("/work/shop/apps/api", exists)).toBe("/work/shop");
    expect(findRepoRoot("/elsewhere", exists)).toBeUndefined();
  });

  it("finds this repo from the logger folder", () => {
    const loggerDir = fileURLToPath(new URL(".", import.meta.url));
    expect(findRepoRoot(loggerDir)).toBe(REPO_ROOT.replace(/\/$/, ""));
  });

  it("default at is repo-relative without a repoRoot option", () => {
    const lines: Line[] = [];
    const destination = { write: (msg: string) => void lines.push(JSON.parse(msg) as Line) };
    createLogger({ config: CONFIG, source: "worker", destination }).error(new Error("x"));
    expect(lines[0]?.err?.at).toMatch(/^packages\/core\/src\/logger\/logger\.test\.ts:\d+$/);
  });
});
