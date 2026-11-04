// managed by project-template: change it upstream
import { z } from "zod";
import type { LoggerConfig } from "../logger/logger.js";
import { PROJECT } from "./project.js";
import { projectEnvSchema } from "./project-schema.js";
import { baseSchema, coreEnvSchema } from "./schema.js";

// Core keys come last, so a project key can never weaken a core one.
export const envSchema = z.object({ ...projectEnvSchema.shape, ...coreEnvSchema.shape });

type Env = Record<string, string | undefined>;
type ParsedEnv = z.infer<typeof envSchema>;

export type AppConfig = ParsedEnv & { project: string; release: string };

const SHORT_SHA_LENGTH = 7;
const FALLBACK_APP_ENV = "local";
const PLACEHOLDER_SECRET = "change-me";
const DEV_ONLY_FLAGS = ["AUTH_DEV_SESSIONS"];
const DEV_ENVS: readonly string[] = ["local", "test"];

export class ConfigError extends Error {
  readonly keys: readonly string[];

  constructor(keys: readonly string[]) {
    super(`invalid config, check these keys: ${keys.join(", ")}`);
    this.name = "ConfigError";
    this.keys = keys;
  }
}

function unsafeKeys(parsed: ParsedEnv): string[] {
  const devEnv = DEV_ENVS.includes(parsed.APP_ENV);
  const prod = parsed.APP_ENV === "prod";
  const entries: [string, unknown][] = Object.entries(parsed);
  return entries
    .filter(
      ([key, value]) =>
        (!devEnv && DEV_ONLY_FLAGS.includes(key) && value === true) ||
        (prod && typeof value === "string" && value.includes(PLACEHOLDER_SECRET)),
    )
    .map(([key]) => key);
}

function badKeys(error: z.ZodError): string[] {
  return [...new Set(error.issues.map((issue) => String(issue.path[0])))];
}

function releaseOf({ APP_VERSION, GIT_SHA }: { APP_VERSION: string; GIT_SHA: string }): string {
  return `${APP_VERSION}+${GIT_SHA.slice(0, SHORT_SHA_LENGTH)}`;
}

export function loadConfig(env: Env): AppConfig {
  const result = envSchema.safeParse(env);
  if (!result.success) throw new ConfigError(badKeys(result.error));
  const unsafe = unsafeKeys(result.data);
  if (unsafe.length > 0) throw new ConfigError(unsafe);
  return { ...result.data, project: PROJECT, release: releaseOf(result.data) };
}

/** Only what the logger needs, so a process without database or api settings (the web app) can still log. */
export function loadLoggerConfig(env: Env): LoggerConfig {
  const result = baseSchema.safeParse(env);
  if (!result.success) throw new ConfigError(badKeys(result.error));
  const { APP_ENV, LOG_LEVEL } = result.data;
  return { project: PROJECT, APP_ENV, LOG_LEVEL, release: releaseOf(result.data) };
}

export interface LoggerConfigRepair {
  config: LoggerConfig;
  /** The base keys that were missing or invalid and took their default. */
  invalid: string[];
}

/** Never throws: each valid base key is kept and only an invalid one takes its default, so a bad LOG_LEVEL cannot relabel env=prod. */
export function loadLoggerConfigOrDefaults(env: Env): LoggerConfigRepair {
  const invalid = Object.entries(baseSchema.shape)
    .filter(([key, schema]) => !schema.safeParse(env[key]).success)
    .map(([key]) => key);
  const repaired = { ...env };
  for (const key of invalid) repaired[key] = key === "APP_ENV" ? FALLBACK_APP_ENV : undefined;
  return { config: loadLoggerConfig(repaired), invalid };
}

export function loadProcessConfig(): AppConfig {
  return loadConfig(process.env);
}

export function loadProcessLoggerConfig(): LoggerConfig {
  return loadLoggerConfig(process.env);
}

export function loadProcessLoggerConfigOrDefaults(): LoggerConfigRepair {
  return loadLoggerConfigOrDefaults(process.env);
}
