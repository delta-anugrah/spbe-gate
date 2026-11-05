// managed by project-template: change it upstream
import { createLogger } from "@spbe-gate/core";
import { describe, expect, it } from "vitest";
import { handleClientError } from "./report-server";

const CONFIG = {
  project: "demo",
  APP_ENV: "staging",
  release: "1.0.0+abc1234",
  LOG_LEVEL: "info",
} as const;

describe("handleClientError log line", () => {
  it("logs the plan 3 fields", async () => {
    const lines: Record<string, unknown>[] = [];
    const destination = {
      write: (text: string) => void lines.push(JSON.parse(text) as Record<string, unknown>),
    };
    const logger = createLogger({ config: CONFIG, source: "frontend", destination });
    const body = JSON.stringify({
      message: "boom",
      stack: "RangeError: boom\n    at run (http://web.test/a.js:1:1)",
    });
    const request = new Request("http://web.test/client-errors", { method: "POST", body });
    const response = await handleClientError(request, {
      logger,
      mapsDir: "/nonexistent",
      limiter: { allow: () => true },
      globalLimiter: { allow: () => true },
    });
    expect(response.status).toBe(204);
    const err = lines[0]?.err as Record<string, unknown>;
    expect(lines[0]).toMatchObject({
      level: "error",
      source: "frontend",
      project: "demo",
      env: "staging",
    });
    expect(err.type).toBe("RangeError");
    expect(err.message).toBe("boom");
    expect(err.stack).toBe("RangeError: boom\n    at run (http://web.test/a.js:1:1)");
    expect(err).not.toHaveProperty("at");
  });
});
