// managed by project-template: change it upstream
import { pino, type DestinationStream, type Logger } from "pino";
import type { AppConfig } from "../config/load.js";
import { currentContext } from "../context.js";
import { errorCodeOf } from "../errors/mapper.js";
import { serializeError } from "./err-serializer.js";
import { REDACT_CENSOR, REDACT_PATHS } from "./redact.js";
import { defaultRepoRoot } from "./repo-root.js";

export type { Logger } from "pino";
export type LogSource = "api" | "worker" | "frontend";
export type LoggerConfig = Pick<AppConfig, "project" | "APP_ENV" | "release" | "LOG_LEVEL">;

export type LoggerOptions = {
  config: LoggerConfig;
  source: LogSource;
  destination?: DestinationStream;
  repoRoot?: string;
};

function levelFor(config: LoggerConfig): string {
  return config.APP_ENV === "prod" && config.LOG_LEVEL === "debug" ? "info" : config.LOG_LEVEL;
}

function contextFields(): Record<string, string> {
  const ctx = currentContext();
  if (!ctx) return {};
  return Object.fromEntries(
    Object.entries(ctx).filter((entry): entry is [string, string] => entry[1] !== undefined),
  );
}

function lineFields(mergeObject: object): Record<string, string> {
  const fields = contextFields();
  if ("err" in mergeObject) fields.errorCode = errorCodeOf(mergeObject.err);
  return fields;
}

export function createLogger(opts: LoggerOptions): Logger {
  const { config, source, destination } = opts;
  const repoRoot = opts.repoRoot ?? defaultRepoRoot();
  return pino(
    {
      level: levelFor(config),
      base: { project: config.project, env: config.APP_ENV, release: config.release, source },
      timestamp: pino.stdTimeFunctions.isoTime,
      formatters: { level: (label) => ({ level: label }) },
      mixin: lineFields,
      serializers: { err: (err: unknown) => serializeError(err, repoRoot) },
      redact: { paths: [...REDACT_PATHS], censor: REDACT_CENSOR },
    },
    destination ?? pino.destination(1),
  );
}
