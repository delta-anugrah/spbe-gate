/** One call to this app's /api, and the refusal it can end in; lib/api.ts names every call. */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly params: Record<string, string | number> = {}, // the reason's details, for its text: ROLE_IN_USE's count
  ) {
    super(reason);
  }
}

const HTTP_NO_CONTENT = 204;
const HTTP_UNAUTHORIZED = 401;
const HTTP_UNPROCESSABLE = 422;
export const LOGIN = "/auth/login";

function failure(body: unknown, status: number): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && "reason" in detail) {
    const params = Object.entries(detail).filter(
      (entry): entry is [string, string | number] =>
        typeof entry[1] === "string" || typeof entry[1] === "number",
    );
    return new ApiError(status, String(detail.reason), Object.fromEntries(params));
  }
  return new ApiError(status, status === HTTP_UNPROCESSABLE ? "INVALID_INPUT" : `HTTP_${status}`);
}

export async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  // the session ran out or the staff was switched off: sign in again, then come back here
  if (res.status === HTTP_UNAUTHORIZED && path !== LOGIN)
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  if (!res.ok) throw failure(await res.json().catch(() => null), res.status);
  return (res.status === HTTP_NO_CONTENT ? undefined : await res.json()) as T;
}

export function send(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}
