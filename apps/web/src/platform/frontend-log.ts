// managed by project-template: change it upstream
import "server-only";
import {
  createLogger,
  isUuid,
  loadProcessLoggerConfigOrDefaults,
  newId,
  type Logger,
} from "@spbe-gate/core";

let logger: Logger | undefined;

/** The source=frontend logger, built on first use so `next build` never needs the runtime config; it reads only the logger's keys. */
export function frontendLogger(): Logger {
  if (logger) return logger;
  const { config, invalid } = loadProcessLoggerConfigOrDefaults();
  logger = createLogger({ config, source: "frontend" });
  if (invalid.length > 0) {
    logger.warn({ keys: invalid }, "invalid logger env keys, frontend logs use defaults for them");
  }
  return logger;
}

/** The caller's request ID when it is a UUID, otherwise a new one. */
export function requestIdFrom(sent: unknown): string {
  return typeof sent === "string" && isUuid(sent) ? sent : newId();
}
