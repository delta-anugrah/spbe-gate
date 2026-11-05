import type { StaffRole } from "../lib/api";
import { GATE_KEEPER_PAGES } from "../lib/pages";

// Open without signing in: the login itself, its icon and the framework's own files.
const PUBLIC_PATHS = new Set(["/login", "/api/auth/login", "/icon.svg"]);
const PUBLIC_PREFIXES = ["/_next/", "/__nextjs", "/test-only/"]; // test-only answers 404 outside APP_ENV=test
// What a gate keeper may change: the lanes, the Proses records, the face check, the cameras, the ANPR, its own PIN.
const GATE_KEEPER_WRITES = [
  /^\/api\/lanes(\/|$)/,
  /^\/api\/visits\/[^/]+\/(unloading|qc)$/,
  /^\/api\/face\/(verify|cameras\/[^/]+)$/,
  /^\/api\/anpr\//,
  /^\/api\/auth\/(logout|pin)$/,
];

export function isPublic(path: string): boolean {
  return PUBLIC_PATHS.has(path) || PUBLIC_PREFIXES.some((prefix) => path.startsWith(prefix));
}

/** Whether the role may make this request: a supervisor anything, a gate keeper only what is listed (SEC-2). */
export function allowed(role: StaffRole, method: string, path: string): boolean {
  if (role === "SITE_SUPERVISOR") return true;
  if (!path.startsWith("/api/")) return GATE_KEEPER_PAGES.includes(path);
  if (method === "GET" || method === "HEAD") return !path.startsWith("/api/staff");
  return GATE_KEEPER_WRITES.some((rule) => rule.test(path));
}
