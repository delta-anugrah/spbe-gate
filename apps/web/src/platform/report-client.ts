// managed by project-template: change it upstream
import {
  CLIENT_ERRORS_PATH,
  MAX_BODY_BYTES,
  MAX_DIGEST_CHARS,
  MAX_MESSAGE_CHARS,
  MAX_STACK_CHARS,
} from "./report-limits";

export interface ClientErrorInput {
  message: string;
  stack?: string | undefined;
  digest?: string | undefined;
}

const MAX_REPORTS_PER_PAGE = 10;
const UNKNOWN_ERROR = "unknown error";
let reportsSent = 0;
const reported = new WeakSet<object>();

/** The report as one JSON blob; the stack is halved until the blob fits the endpoint's body limit. */
function toBlob(input: ClientErrorInput): Blob {
  const message = input.message.slice(0, MAX_MESSAGE_CHARS);
  const digest = input.digest?.slice(0, MAX_DIGEST_CHARS);
  let stack = input.stack?.slice(0, MAX_STACK_CHARS);
  for (;;) {
    const body = JSON.stringify({
      message,
      ...(stack ? { stack } : {}),
      ...(digest ? { digest } : {}),
    });
    const blob = new Blob([body], { type: "application/json" });
    if (blob.size <= MAX_BODY_BYTES || !stack) return blob;
    stack = stack.slice(0, stack.length >> 1);
  }
}

/** Sends one error report to the web app's own endpoint with sendBeacon; never throws, and stops after a few per page. */
export function reportClientError(input: ClientErrorInput): void {
  if (reportsSent >= MAX_REPORTS_PER_PAGE) return;
  if (typeof navigator === "undefined" || typeof navigator.sendBeacon !== "function") return;
  reportsSent += 1;
  try {
    navigator.sendBeacon(CLIENT_ERRORS_PATH, toBlob(input));
  } catch {
    // A blocked beacon must never raise a second error.
  }
}

function textField(value: unknown, key: string): string | undefined {
  if (typeof value !== "object" || value === null || !(key in value)) return undefined;
  const found = (value as Record<string, unknown>)[key];
  return typeof found === "string" ? found : undefined;
}

function textOf(value: unknown): string {
  try {
    return String(value);
  } catch {
    return UNKNOWN_ERROR;
  }
}

/** Reports anything that was thrown: an Error, Next's error with a digest, a string, or nothing useful. */
export function reportThrown(error: unknown): void {
  if (typeof error === "object" && error !== null) {
    if (reported.has(error)) return;
    reported.add(error);
  }
  reportClientError({
    message: textField(error, "message") ?? textOf(error),
    stack: textField(error, "stack"),
    digest: textField(error, "digest"),
  });
}

/** Reports window errors and unhandled rejections; returns the function that stops listening. */
export function listenForErrors(target: EventTarget): () => void {
  const onError = (event: Event) => {
    const failure = event as ErrorEvent;
    const error: unknown = failure.error;
    if (error) reportThrown(error);
    else reportClientError({ message: failure.message || UNKNOWN_ERROR });
  };
  const onRejection = (event: Event) => reportThrown((event as PromiseRejectionEvent).reason);
  target.addEventListener("error", onError);
  target.addEventListener("unhandledrejection", onRejection);
  return () => {
    target.removeEventListener("error", onError);
    target.removeEventListener("unhandledrejection", onRejection);
  };
}
