// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { ConfigError, loadConfig, loadLoggerConfig, loadLoggerConfigOrDefaults } from "./load.js";
import { PROJECT } from "./project.js";
import { projectEnvSchema } from "./project-schema.js";
import { coreEnvSchema } from "./schema.js";

const SECRET = "s3cret-value-never-printed";
const MINIMAL_ENV = {
  APP_ENV: "local",
};

function configError(env: Record<string, string | undefined>): ConfigError {
  try {
    loadConfig(env);
  } catch (error) {
    if (error instanceof ConfigError) return error;
    throw error;
  }
  throw new Error("expected a ConfigError");
}

describe("loadConfig", () => {
  it("parses a minimal local env", () => {
    const config = loadConfig(MINIMAL_ENV);
    expect(config).toMatchObject({
      APP_ENV: "local",
      APP_VERSION: "0.0.0",
      GIT_SHA: "unknown",
      LOG_LEVEL: "info",
      project: PROJECT,
    });
  });
  it("lists bad keys without values", () => {
    const error = configError({ ...MINIMAL_ENV, LOG_LEVEL: SECRET });
    expect(error.message).toContain("LOG_LEVEL");
    expect(error.message).not.toContain(SECRET);
  });
  it("lists a missing required key", () => {
    expect(configError({}).keys).toContain("APP_ENV");
  });
  it("builds release from version and sha", () => {
    const config = loadConfig({ ...MINIMAL_ENV, APP_VERSION: "1.2.3", GIT_SHA: "abcdef123" });
    expect(config.release).toBe("1.2.3+abcdef1");
  });
});

describe("loadLoggerConfig", () => {
  it("needs only the base keys, never database or api settings", () => {
    expect(
      loadLoggerConfig({ APP_ENV: "staging", APP_VERSION: "1.2.3", GIT_SHA: "abcdef0123456" }),
    ).toEqual({
      project: PROJECT,
      APP_ENV: "staging",
      LOG_LEVEL: "info",
      release: "1.2.3+abcdef0",
    });
  });
  it("lists a missing or bad base key without values", () => {
    expect(() => loadLoggerConfig({})).toThrow(ConfigError);
    expect.assertions(4);
    try {
      loadLoggerConfig({ APP_ENV: "local", LOG_LEVEL: SECRET });
    } catch (error) {
      expect(error).toBeInstanceOf(ConfigError);
      expect((error as ConfigError).keys).toEqual(["LOG_LEVEL"]);
      expect((error as ConfigError).message).not.toContain(SECRET);
    }
  });
});

describe("loadLoggerConfigOrDefaults", () => {
  it("keeps the valid keys and defaults only the invalid one", () => {
    const { config, invalid } = loadLoggerConfigOrDefaults({
      APP_ENV: "prod",
      LOG_LEVEL: "loud",
      APP_VERSION: "2.0.0",
    });
    expect(invalid).toEqual(["LOG_LEVEL"]);
    expect(config).toMatchObject({ APP_ENV: "prod", LOG_LEVEL: "info", release: "2.0.0+unknown" });
  });
  it("falls back to local only when APP_ENV itself is missing or invalid", () => {
    expect(loadLoggerConfigOrDefaults({}).config.APP_ENV).toBe("local");
    const bad = loadLoggerConfigOrDefaults({ APP_ENV: "production" });
    expect(bad.invalid).toEqual(["APP_ENV"]);
    expect(bad.config.APP_ENV).toBe("local");
  });
  it("reports nothing for a valid env", () => {
    expect(loadLoggerConfigOrDefaults({ APP_ENV: "staging" }).invalid).toEqual([]);
  });
});

describe("project env keys", () => {
  it("never redefine a core key", () => {
    for (const key of Object.keys(projectEnvSchema.shape)) {
      expect(Object.keys(coreEnvSchema.shape)).not.toContain(key);
    }
  });
});
