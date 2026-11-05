import { join } from "node:path";
import { runWithContext, systemClock } from "@spbe-gate/core";
import { frontendLogger, requestIdFrom } from "../../platform/frontend-log";
import { createRateLimiter } from "../../platform/rate-limit";
import {
  CLIENT_ERRORS_PATH,
  REPORT_WINDOW_MS,
  REPORTS_PER_MINUTE_PER_CLIENT,
  REPORTS_PER_MINUTE_TOTAL,
} from "../../platform/report-limits";
import { handleClientError } from "../../platform/report-server";

const SOURCE_MAPS_DIR = ".sourcemaps";

const limiter = createRateLimiter({
  limit: REPORTS_PER_MINUTE_PER_CLIENT,
  windowMs: REPORT_WINDOW_MS,
  clock: systemClock,
});
const globalLimiter = createRateLimiter({
  limit: REPORTS_PER_MINUTE_TOTAL,
  windowMs: REPORT_WINDOW_MS,
  clock: systemClock,
});

/** Browser error reports (sendBeacon) land here; they are logged as source=frontend. */
export function POST(request: Request): Promise<Response> {
  const requestId = requestIdFrom(request.headers.get("x-request-id"));
  return runWithContext({ requestId, route: CLIENT_ERRORS_PATH, method: "POST" }, () =>
    handleClientError(request, {
      logger: frontendLogger(),
      mapsDir: join(process.cwd(), SOURCE_MAPS_DIR),
      limiter,
      globalLimiter,
    }),
  );
}
