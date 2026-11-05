// managed by project-template: change it upstream
const REDIRECT_STATUSES = new Set(["301", "302", "303", "307", "308"]);
const SEE_OTHER = "303";
const CREDENTIAL_HEADERS = ["authorization", "cookie", "proxy-authorization"];

export type Hop = { url: string; init: RequestInit & { headers: Headers } };

function nextMethod(status: string, method: string): string {
  if (status === SEE_OTHER && method !== "HEAD") return "GET";
  if ((status === "301" || status === "302") && method === "POST") return "GET";
  return method;
}

/** The request a 3xx response points to, with the fetch spec's method and credential rules. */
export function nextHop(response: Response, current: Hop): Hop | undefined {
  const status = String(response.status);
  const location = response.headers.get("location");
  if (!REDIRECT_STATUSES.has(status) || location === null) return undefined;
  const url = new URL(location, current.url);
  const method = (current.init.method ?? "GET").toUpperCase();
  const headers = new Headers(current.init.headers);
  if (url.origin !== new URL(current.url).origin) {
    CREDENTIAL_HEADERS.forEach((name) => headers.delete(name));
  }
  const nextMethodName = nextMethod(status, method);
  const init = { ...current.init, method: nextMethodName, headers };
  if (nextMethodName !== method) {
    init.body = null;
    headers.delete("content-type");
  }
  return { url: url.href, init };
}
