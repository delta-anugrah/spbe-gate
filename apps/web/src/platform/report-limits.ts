// managed by project-template: change it upstream

// Shared by the browser reporter and the endpoint, so a report the browser builds always fits.
export const CLIENT_ERRORS_PATH = "/client-errors";
export const MAX_BODY_BYTES = 16_384;
export const MAX_MESSAGE_CHARS = 1_000;
export const MAX_STACK_CHARS = 8_000;
export const MAX_DIGEST_CHARS = 100;
// One process's in-memory report limits: per client address, and across all clients so an alert cannot flood.
export const REPORT_WINDOW_MS = 60_000;
export const REPORTS_PER_MINUTE_PER_CLIENT = 30;
export const REPORTS_PER_MINUTE_TOTAL = 120;
