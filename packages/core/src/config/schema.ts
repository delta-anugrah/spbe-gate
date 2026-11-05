// managed by project-template: change it upstream
import { z } from "zod";

/** The keys every process needs, and the only ones a process that just logs (the web app) has to set. */
export const baseSchema = z.object({
  APP_ENV: z.enum(["local", "test", "staging", "prod"]),
  APP_VERSION: z.string().min(1).default("0.0.0"),
  GIT_SHA: z.string().min(1).default("unknown"),
  LOG_LEVEL: z.enum(["debug", "info", "warn", "error"]).default("info"),
});

export const coreEnvSchema = z.object({
  ...baseSchema.shape,
});
