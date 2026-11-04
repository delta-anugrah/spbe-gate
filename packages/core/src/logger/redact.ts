// managed by project-template: change it upstream
export const REDACT_CENSOR = "[REDACTED]";

export const REDACT_PATHS: readonly string[] = [
  "req.headers.authorization",
  "req.headers.cookie",
  "*.password",
  "*.token",
  "*.secret",
  "*.email",
  "*.phone",
  "err.*.password",
];
