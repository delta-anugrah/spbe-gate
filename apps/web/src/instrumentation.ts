import type { Instrumentation } from "next";

/** Next calls this for every server error; the platform logs it as source=frontend (Node runtime only). */
export const onRequestError: Instrumentation.onRequestError = async (...args) => {
  // eslint-disable-next-line no-restricted-properties -- Next inlines NEXT_RUNTIME per bundle at build time; it is not runtime config.
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { onRequestError: logRequestError } = await import("./platform/request-error");
  await logRequestError(...args);
};
