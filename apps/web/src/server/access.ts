import { ALWAYS_API, ALWAYS_PAGES, type Feature, FEATURES, type Level } from "../lib/features";
import { type Actions, DEVELOPER, type Grants } from "./permissions";

// Open without signing in: the login, its icons, the app manifest (installed before sign-in) and the framework's files.
const PUBLIC_PATHS = new Set(["/login", "/api/auth/login", "/icon.svg", "/manifest.webmanifest"]);
const PUBLIC_PREFIXES = ["/_next/", "/__nextjs", "/test-only/", "/icons/"]; // test-only answers 404 outside APP_ENV=test
const HOME = "/";

export function isPublic(path: string): boolean {
  return PUBLIC_PATHS.has(path) || PUBLIC_PREFIXES.some((prefix) => path.startsWith(prefix));
}

/** Whether a feature held at this level covers the request: its pages and reads on VIEW, its writes on EDIT too, an action's write only when that action is held. */
function covers(
  feature: Feature,
  level: Level,
  held: readonly string[],
  { method, path }: { method: string; path: string },
): boolean {
  if (!path.startsWith("/api/")) return feature.pages.includes(path);
  if (method === "GET" || method === "HEAD") return feature.read.some((rule) => rule.test(path));
  const action = Object.entries(feature.actions ?? {}).find(([, rules]) =>
    rules.some((rule) => rule.test(path)),
  );
  if (action) return held.includes(action[0]);
  return level === "EDIT" && feature.write.some((rule) => rule.test(path));
}

/** A role, or a role with the actions it holds (role_actions); a bare role holds none. */
export type Holder = string | { role: string; actions: Actions };

/** Whether the role may make this request (SEC-2): a Developer anything, others what their grants and actions cover, deny by default. */
export function allowed(holder: Holder, grants: Grants, method: string, path: string): boolean {
  const { role, actions } = typeof holder === "string" ? { role: holder, actions: {} } : holder;
  if (role === DEVELOPER) return true;
  if (path.startsWith("/api/")) {
    if (ALWAYS_API.some((rule) => rule.test(path))) return true;
  } else if (ALWAYS_PAGES.includes(path)) return true;
  return FEATURES.some((feature) => {
    const level = feature.developerOnly ? undefined : grants[feature.code];
    const held: readonly string[] = actions[feature.code] ?? [];
    return level !== undefined && covers(feature, level, held, { method, path });
  });
}

/** The grants without the features switched off: their pages, and the APIs no other held feature covers, are refused. */
export function heldGrants(grants: Grants, off: ReadonlySet<string>): Grants {
  return Object.fromEntries(Object.entries(grants).filter(([code]) => !off.has(code)));
}

/** Where a refused page sends the staff: the first feature page it may open, else the home page. */
export function firstPage(role: string, grants: Grants): string {
  const pages = FEATURES.flatMap((feature) => feature.pages);
  return pages.find((page) => allowed(role, grants, "GET", page)) ?? HOME;
}
