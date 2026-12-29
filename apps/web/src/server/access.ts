import {
  ALWAYS_API,
  ALWAYS_PAGES,
  type Feature,
  FEATURES,
  type Level,
  SWITCHED,
} from "../lib/features";
import { type Actions, DEVELOPER, type Grants } from "./permissions";

// Open without signing in: the login, the ping that times the WiFi (it says nothing), its icons, the app manifest (installed before sign-in), the voice clips (no page of a role: guarded, each clip was redirected to the whole gate page) and the framework's files.
const PUBLIC_PATHS = new Set([
  "/login",
  "/api/auth/login",
  "/api/ping",
  "/icon.svg",
  "/manifest.webmanifest",
]);
const PUBLIC_PREFIXES = ["/_next/", "/__nextjs", "/test-only/", "/icons/", "/suara/"]; // test-only answers 404 outside APP_ENV=test
const HOME = "/";
/** Where the app opens and a sign-in lands (no page of its own): the gate, see startPage. */
export const START = "/mulai";
const GATES = ["/gate-langsung", "/gate"]; // the live gate first, the demo one while live_gate is off

export function isPublic(path: string): boolean {
  return PUBLIC_PATHS.has(path) || PUBLIC_PREFIXES.some((prefix) => path.startsWith(prefix));
}

/** Whether the feature leaves this method of the path to another feature, or to the Developer. */
const excepted = (feature: Feature, method: string, path: string): boolean =>
  (feature.except ?? []).some((e) => e.method === method && e.path.test(path));

/** The action (role_actions) that guards writes to the path, if any. */
const actionOf = (feature: Feature, path: string): string | undefined =>
  Object.entries(feature.actions ?? {}).find(([, rules]) =>
    rules.some((rule) => rule.test(path)),
  )?.[0];

/** Whether a feature held at this level covers the request: its pages, reads and refreshes on VIEW, its writes on EDIT too, an action's write only when that action is held. */
function covers(
  feature: Feature,
  level: Level,
  held: readonly string[],
  { method, path }: { method: string; path: string },
): boolean {
  if (!path.startsWith("/api/")) return feature.pages.includes(path);
  if (method === "GET" || method === "HEAD") return feature.read.some((rule) => rule.test(path));
  if (method === "POST" && (feature.refresh ?? []).some((rule) => rule.test(path))) return true;
  if (excepted(feature, method, path)) return false;
  const action = actionOf(feature, path);
  if (action !== undefined) return held.includes(action);
  return level === "EDIT" && feature.write.some((rule) => rule.test(path));
}

/** A Developer may make anything (every action held) but what only features off by their gate switch cover (missing from its grants). */
function developerAllowed(grants: Grants, method: string, path: string): boolean {
  const covering = FEATURES.filter((feature) =>
    covers(feature, "EDIT", Object.keys(feature.actions ?? {}), { method, path }),
  );
  const gatedOff = (code: string) => SWITCHED[code] !== undefined && grants[code] === undefined;
  return covering.length === 0 || covering.some((feature) => !gatedOff(feature.code));
}

/** A role, or a role with the actions it holds (role_actions); a bare role holds none. */
export type Holder = string | { role: string; actions: Actions };

/** Whether the role may make this request (SEC-2): a Developer anything but a gate-switched-off page, others what their grants and actions cover, deny by default. */
export function allowed(holder: Holder, grants: Grants, method: string, path: string): boolean {
  const { role, actions } = typeof holder === "string" ? { role: holder, actions: {} } : holder;
  if (path.startsWith("/api/")) {
    if (ALWAYS_API.some((rule) => rule.test(path))) return true;
  } else if (ALWAYS_PAGES.includes(path)) return true;
  if (role === DEVELOPER) return developerAllowed(grants, method, path);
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

/** Where START sends the staff: the first gate page it may open, else the home page (Face ID). */
export function startPage(role: string, grants: Grants): string {
  return GATES.find((page) => allowed(role, grants, "GET", page)) ?? HOME;
}

/** Where a refused page sends the staff: the first feature page it may open, else the home page. */
export function firstPage(role: string, grants: Grants): string {
  const pages = FEATURES.flatMap((feature) => feature.pages);
  return pages.find((page) => allowed(role, grants, "GET", page)) ?? HOME;
}
