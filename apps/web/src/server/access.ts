import {
  ALWAYS_API,
  ALWAYS_PAGES,
  type Feature,
  FEATURES,
  type Level,
  SWITCHED,
} from "../lib/features";
import { DEVELOPER, type Grants } from "./permissions";

// Open without signing in: the login, its icons, the app manifest (installed before sign-in) and the framework's files.
const PUBLIC_PATHS = new Set(["/login", "/api/auth/login", "/icon.svg", "/manifest.webmanifest"]);
const PUBLIC_PREFIXES = ["/_next/", "/__nextjs", "/test-only/", "/icons/"]; // test-only answers 404 outside APP_ENV=test
const HOME = "/";

export function isPublic(path: string): boolean {
  return PUBLIC_PATHS.has(path) || PUBLIC_PREFIXES.some((prefix) => path.startsWith(prefix));
}

/** Whether a feature held at this level covers the request: its pages and reads on VIEW, its writes on EDIT too. */
function covers(feature: Feature, level: Level, method: string, path: string): boolean {
  if (!path.startsWith("/api/")) return feature.pages.includes(path);
  if (method === "GET" || method === "HEAD") return feature.read.some((rule) => rule.test(path));
  return level === "EDIT" && feature.write.some((rule) => rule.test(path));
}

/** A Developer may make anything but what only features off by their gate switch cover (missing from its grants). */
function developerAllowed(grants: Grants, method: string, path: string): boolean {
  const covering = FEATURES.filter((feature) => covers(feature, "EDIT", method, path));
  const gatedOff = (code: string) => SWITCHED[code] !== undefined && grants[code] === undefined;
  return covering.length === 0 || covering.some((feature) => !gatedOff(feature.code));
}

/** Whether the role may make this request (SEC-2): a Developer anything but a gate-switched-off page, others what their grants cover, deny by default. */
export function allowed(role: string, grants: Grants, method: string, path: string): boolean {
  if (path.startsWith("/api/")) {
    if (ALWAYS_API.some((rule) => rule.test(path))) return true;
  } else if (ALWAYS_PAGES.includes(path)) return true;
  if (role === DEVELOPER) return developerAllowed(grants, method, path);
  return FEATURES.some((feature) => {
    const level = feature.developerOnly ? undefined : grants[feature.code];
    return level !== undefined && covers(feature, level, method, path);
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
