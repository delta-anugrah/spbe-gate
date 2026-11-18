import { describe, expect, it } from "vitest";
import { ConfigError, loadConfig } from "./load.js";

const env = (extra: Record<string, string>) => ({ APP_ENV: "local", ...extra });

describe("AGEN_URL", () => {
  it("defaults to the agent's loopback address", () => {
    expect(loadConfig(env({})).AGEN_URL).toBe("http://127.0.0.1:8472");
  });

  it.each(["http://127.0.0.1:9000", "http://localhost:8472", "http://[::1]:8472"])(
    "accepts the loopback host %s",
    (url) => {
      expect(loadConfig(env({ AGEN_URL: url })).AGEN_URL).toBe(url);
    },
  );

  it.each([
    "http://192.168.1.10:8472",
    "https://agen.example.test",
    "http://127.0.0.1.evil.test:8472",
    "http://localhost.evil.test",
    "http://0.0.0.0:8472",
  ])("refuses %s, so the token cannot leave the PC", (url) => {
    expect(() => loadConfig(env({ AGEN_URL: url }))).toThrow(ConfigError);
  });
});
