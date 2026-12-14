import "server-only";

import { createHmac, timingSafeEqual } from "node:crypto";

import { type Clock, loadProcessConfig, systemClock } from "@spbe-gate/core";
import { z } from "zod";

import type { StaffRole } from "../lib/api";
import { HTTP, Problem } from "./http";
import { ROLE_CODE } from "./role-code";

export const SESSION_COOKIE = "spbe_session";
// set by the proxy alone, after the session check; one sent by the client is dropped there
export const STAFF_HEADER = "x-staff-id";
const SESSION_MS = 28_800_000; // 8 hours, one shift (SPEC-EDGE section 7)
const MS_PER_S = 1000;

const sessionSchema = z.object({
  sid: z.uuid(), // the staff (users.id)
  role: z.string().regex(ROLE_CODE), // a roles.code
  exp: z.number(), // epoch ms
});
export type Session = z.infer<typeof sessionSchema>;

const mac = (payload: string): Buffer =>
  createHmac("sha256", loadProcessConfig().SESSION_SECRET).update(payload).digest();

/** The cookie value for a staff signed in now, good for 8 hours: base64url JSON, a dot, its HMAC. */
export function sign(sid: string, role: StaffRole, clock: Clock = systemClock): string {
  const session = { sid, role, exp: clock.now().getTime() + SESSION_MS };
  const payload = Buffer.from(JSON.stringify(session)).toString("base64url");
  return `${payload}.${mac(payload).toString("base64url")}`;
}

/** The session a cookie value holds; null when it is missing, forged, or past its 8 hours. */
export function verify(value: string | undefined, clock: Clock = systemClock): Session | null {
  const [payload = "", signature = ""] = (value ?? "").split(".");
  const given = Buffer.from(signature, "base64url");
  const expected = mac(payload);
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) return null;
  const json: unknown = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
  const session = sessionSchema.safeParse(json);
  return session.success && session.data.exp > clock.now().getTime() ? session.data : null;
}

/** httpOnly, this site only, over HTTPS only when served so (SEC-5). */
export function sessionCookie(req: Request) {
  // the PC SPBE serves HTTPS through deploy/pc-spbe/tls-proxy.mjs, which sets x-forwarded-proto; a spoofed one only hides the cookie from its own sender
  const secure =
    new URL(req.url).protocol === "https:" || req.headers.get("x-forwarded-proto") === "https";
  return {
    httpOnly: true,
    sameSite: "strict" as const,
    secure,
    path: "/",
    maxAge: SESSION_MS / MS_PER_S,
  };
}

/** The signed-in staff's id, as the proxy put it on the request. */
export function staffOf(req: Request): string {
  const id = req.headers.get(STAFF_HEADER);
  if (!id) throw new Problem(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
  return id;
}
