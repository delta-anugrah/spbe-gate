// managed by project-template: change it upstream
import "server-only";
import { runWithContext } from "@spbe-gate/core";
import type { Instrumentation } from "next";
import { errorDigest } from "./error-digest";
import { frontendLogger, requestIdFrom } from "./frontend-log";

export interface RequestErrorLogger {
  error(fields: { err: unknown; digest?: string }, msg: string): void;
}

/** Logs a server error (component, route handler, action) with its digest; never the request body or headers. */
export function requestErrorHandler(
  getLogger: () => RequestErrorLogger,
): Instrumentation.onRequestError {
  return (err, request, context) => {
    const requestId = requestIdFrom(request.headers["x-request-id"]);
    const digest = errorDigest(err);
    runWithContext({ requestId, route: context.routePath, method: request.method }, () =>
      getLogger().error({ err, ...(digest ? { digest } : {}) }, "server error"),
    );
  };
}

export const onRequestError = requestErrorHandler(frontendLogger);
