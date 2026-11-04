import type * as CoreModule from "@spbe-gate/core";
import { afterEach, describe, expect, it, vi } from "vitest";

type Line = Record<string, unknown>;
type Core = typeof CoreModule;

let lines: Line[] = [];

// Loads the route fresh (its logger is built on the first report) with the log lines captured.
async function loadRoute() {
  vi.resetModules();
  vi.doMock("@spbe-gate/core", async (importOriginal) => {
    const core = await importOriginal<Core>();
    const destination = { write: (text: string) => void lines.push(JSON.parse(text) as Line) };
    const createLogger: Core["createLogger"] = (options) =>
      core.createLogger({ ...options, destination });
    return { ...core, createLogger };
  });
  return import("./route");
}

const report = () =>
  new Request("http://web.test/client-errors", {
    method: "POST",
    body: JSON.stringify({ message: "boom", stack: "TypeError: boom" }),
  });

afterEach(() => {
  lines = [];
  vi.unstubAllEnvs();
  vi.doUnmock("@spbe-gate/core");
});

describe("POST /client-errors", () => {
  it("logs a report when only APP_ENV is set, with no database settings", async () => {
    vi.stubEnv("APP_ENV", "local");
    vi.stubEnv("DATABASE_URL", undefined);
    vi.stubEnv("MIGRATOR_DATABASE_URL", undefined);
    const { POST } = await loadRoute();
    expect((await POST(report())).status).toBe(204);
    expect(lines).toHaveLength(1);
    expect(lines[0]).toMatchObject({
      level: "error",
      source: "frontend",
      env: "local",
      route: "/client-errors",
      msg: "client error",
    });
    expect(lines[0]?.requestId).toEqual(expect.any(String));
  });

  it("still logs the report, plus a warning, when the env is invalid", async () => {
    vi.stubEnv("APP_ENV", undefined);
    const { POST } = await loadRoute();
    expect((await POST(report())).status).toBe(204);
    expect(lines.map((line) => line.level)).toEqual(["warn", "error"]);
    expect(lines.every((line) => line.source === "frontend")).toBe(true);
    expect(lines[0]).toMatchObject({ keys: ["APP_ENV"] });
  });

  it("keeps env=prod when only LOG_LEVEL is invalid", async () => {
    vi.stubEnv("APP_ENV", "prod");
    vi.stubEnv("LOG_LEVEL", "loud");
    const { POST } = await loadRoute();
    expect((await POST(report())).status).toBe(204);
    expect(lines.map((line) => line.level)).toEqual(["warn", "error"]);
    expect(lines.every((line) => line.env === "prod")).toBe(true);
    expect(lines[0]).toMatchObject({ keys: ["LOG_LEVEL"] });
  });
});
