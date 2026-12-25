/** One call to this app's API, and the refusal it can end in; lib/api.ts names every call. */

import { practiceCall, practising } from "./practice/switch";

/** The public address of an API route: the proxy serves /api/v1/x with the handler of /api/x (server/edge-path.ts). */
export const API = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly params: Record<string, string | number> = {}, // the reason's details, for its text: ROLE_IN_USE's count; a list arrives comma-joined
  ) {
    super(reason);
  }
}

const HTTP_NO_CONTENT = 204;
const HTTP_UNAUTHORIZED = 401;
const HTTP_UNPROCESSABLE = 422;
export const LOGIN = "/auth/login";
const ME = "/auth/me";

/** A list of strings (ROLE_NOT_ALLOWED's roles) as one comma-joined string; anything else as it came. */
const joined = (value: unknown): unknown =>
  Array.isArray(value) && value.every((v) => typeof v === "string") ? value.join(",") : value;

function failure(body: unknown, status: number): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && "reason" in detail) {
    const params = Object.entries(detail)
      .map(([key, value]): [string, unknown] => [key, joined(value)])
      .filter(
        (entry): entry is [string, string | number] =>
          typeof entry[1] === "string" || typeof entry[1] === "number",
      );
    return new ApiError(status, String(detail.reason), Object.fromEntries(params));
  }
  return new ApiError(status, status === HTTP_UNPROCESSABLE ? "INVALID_INPUT" : `HTTP_${status}`);
}

export async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  // Belajar's practice: made-up answers, all but who is signed in
  if (practising() && path !== ME) return practiceCall<T>(path, init);
  const res = await fetch(`${API}${path}`, init);
  // the session ran out or the staff was switched off: sign in again, then come back here
  if (res.status === HTTP_UNAUTHORIZED && path !== LOGIN)
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  if (!res.ok) throw failure(await res.json().catch(() => null), res.status);
  return (res.status === HTTP_NO_CONTENT ? undefined : await res.json()) as T;
}

export function send(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}
